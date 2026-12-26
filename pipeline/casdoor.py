"""Casdoor 账号与权限服务（千幕账号和权限的主责服务）。

需求：账号和权限由 Casdoor 负责；Casdoor 用 SQLite，库文件 `data/casdoor.db` 与千幕业务库
`data/qianmu.sqlite` 分开。本机部署在 `runtime/casdoor/extracted`（Casdoor v4.38.0 Windows 版，
内嵌前端 + SQLite）。千幕把「登录校验、账号增删停用、改密、角色」交给 Casdoor，自己的
`accounts` 表只保留作品归属与目录隔离用的账号记录（角色随 Casdoor 同步）。

Casdoor 内的约定：
- 组织 `qianmu`，应用 `app-qianmu`（关闭自助注册，账号由千幕管理员在千幕里添加）
- 角色 `qianmu-admin` / `qianmu-user` / `qianmu-reviewer`，成员存成 `qianmu/<用户名>`
- Casdoor 自带的 `built-in/admin` 仅作为本机管理接口的超级管理员，不直接用于千幕登录
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from app.paths import CONFIG, DATA, ROOT, RUNTIME, ensure_dirs

CASDOOR_ROOT = RUNTIME / "casdoor"
CONFIG_FILE = CONFIG / "casdoor.local.json"
PID_FILE = CASDOOR_ROOT / "casdoor.pid"
DB_PATH = DATA / "casdoor.db"

VERSION = "v4.38.0"
SOURCE_URL = "https://github.com/casdoor/casdoor"
RELEASE_URL = "https://github.com/casdoor/casdoor/releases/tag/v4.38.0"
ORG_NAME = "qianmu"
APP_NAME = "app-qianmu"
ROLE_ADMIN = "qianmu-admin"
ROLE_USER = "qianmu-user"
ROLE_REVIEWER = "qianmu-reviewer"
ROLE_LABELS = {
    ROLE_ADMIN: "千幕管理员",
    ROLE_USER: "千幕普通用户",
    ROLE_REVIEWER: "千幕审阅人",
}
ROLE_TO_QIANMU = {
    ROLE_ADMIN: "admin",
    ROLE_USER: "user",
    ROLE_REVIEWER: "reviewer",
}
QIANMU_TO_ROLE = {value: key for key, value in ROLE_TO_QIANMU.items()}

DEFAULT_CONFIG: dict[str, Any] = {
    "base_url": "http://127.0.0.1:8000",
    "port": 8000,
    "organization": ORG_NAME,
    "application": APP_NAME,
    "client_id": "",
    "client_secret": "",
    "super_user": "admin",
    "super_password": "qianmu123",
    "init_admin_password": "qianmu123",
    "qianmu_base_url": "http://127.0.0.1:8765",
    "db_path": "data/casdoor.db",
    "version": VERSION,
    "source_url": SOURCE_URL,
}

APP_FORM_CSS = """body { background: #f4f1ea !important; }
.login-panel, .login-panel-content { border-radius: 14px; }
.login-button { background: #1f4d3a !important; border-color: #1f4d3a !important; }
.login-logo { display: none; }
"""

_daemon_lock = threading.Lock()
_admin_lock = threading.Lock()
_admin_client: httpx.Client | None = None


class CasdoorUnavailable(RuntimeError):
    """Casdoor 没装、没启动或网络不通。"""


class CasdoorError(RuntimeError):
    """Casdoor 返回了业务错误。"""


def _iso_now() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00")


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:  # noqa: BLE001
        return str(path)


# ---------------------------------------------------------------------------
# 配置与安装位置
# ---------------------------------------------------------------------------


def load_config() -> dict[str, Any]:
    ensure_dirs()
    data = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.is_file():
        try:
            saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                data.update({k: v for k, v in saved.items() if k in DEFAULT_CONFIG})
        except Exception:  # noqa: BLE001
            pass
    return data


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    merged = dict(DEFAULT_CONFIG)
    merged.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    CONFIG_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return merged


def _find_exe() -> Path | None:
    candidates = [
        CASDOOR_ROOT / "extracted" / "casdoor.exe",
        CASDOOR_ROOT / "casdoor.exe",
    ]
    for item in candidates:
        if item.is_file():
            return item
    if CASDOOR_ROOT.is_dir():
        for found in CASDOOR_ROOT.rglob("casdoor.exe"):
            return found
    return None


def app_root() -> Path | None:
    exe = _find_exe()
    return exe.parent if exe else None


def installed() -> bool:
    return _find_exe() is not None


def default_admin_password() -> str:
    return str(load_config().get("init_admin_password") or "qianmu123")


def callback_url(cfg: dict[str, Any] | None = None) -> str:
    cfg = cfg or load_config()
    base = str(cfg.get("qianmu_base_url") or "http://127.0.0.1:8765").rstrip("/")
    return base + "/api/auth/casdoor/callback"


def _allowed_redirects(cfg: dict[str, Any]) -> list[str]:
    url = callback_url(cfg)
    result = [url]
    if "127.0.0.1" in url:
        alt = url.replace("127.0.0.1", "localhost")
        if alt not in result:
            result.append(alt)
    return result


def _apply_app_branding(app: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """让 Casdoor 登录页与千幕风格一致，并登记千幕 OAuth 回调地址。"""
    updated = dict(app)
    redirects = list(updated.get("redirectUris") or [])
    changed = False
    for uri in _allowed_redirects(cfg):
        if uri not in redirects:
            redirects.append(uri)
            changed = True
    targets = {
        "redirectUris": redirects,
        "displayName": "千幕",
        "homepageUrl": str(cfg.get("qianmu_base_url") or "http://127.0.0.1:8765").rstrip("/"),
        "enableSignUp": False,
        "enableSigninSession": True,
        "enablePassword": True,
        "cookieExpireInHours": 720,
        "enableAutoSignin": True,
        "formCss": APP_FORM_CSS,
    }
    for key, value in targets.items():
        if updated.get(key) != value:
            updated[key] = value
            changed = True
    return {"app": updated, "changed": changed}


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.6):
            return True
    except OSError:
        return False


def _health(cfg: dict[str, Any] | None = None) -> bool:
    cfg = cfg or load_config()
    try:
        with httpx.Client(timeout=2.5, trust_env=False) as client:
            res = client.get(str(cfg["base_url"]).rstrip("/") + "/api/health")
            return res.status_code < 400
    except Exception:  # noqa: BLE001
        return False


def is_running() -> bool:
    cfg = load_config()
    return _port_open(int(cfg["port"])) and _health(cfg)


def status() -> dict[str, Any]:
    cfg = load_config()
    exe = _find_exe()
    root = app_root()
    return {
        "installed": bool(exe),
        "running": is_running(),
        "version": VERSION,
        "package": f"Casdoor {VERSION}（Apache-2.0，Windows 版内嵌前端）",
        "release_url": RELEASE_URL,
        "base_url": cfg["base_url"],
        "port": int(cfg["port"]),
        "organization": cfg["organization"],
        "application": cfg["application"],
        "exe": _rel(exe) if exe else "",
        "app_root": _rel(root) if root else "",
        "db": _rel(DB_PATH),
        "db_exists": DB_PATH.is_file(),
        "config": _rel(CONFIG_FILE),
    }


# ---------------------------------------------------------------------------
# 服务启停
# ---------------------------------------------------------------------------


def _write_app_conf(cfg: dict[str, Any]) -> Path:
    root = app_root()
    if not root:
        raise CasdoorUnavailable("Casdoor 服务尚未安装到 runtime/casdoor/extracted。")
    conf_dir = root / "conf"
    conf_dir.mkdir(parents=True, exist_ok=True)
    (root / "logs").mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    dsn = f"file:{DB_PATH.resolve().as_posix()}?_pragma=busy_timeout(15000)&_pragma=journal_mode(WAL)"
    lines = [
        "appname = casdoor",
        f"httpport = {int(cfg['port'])}",
        "runmode = prod",
        "copyrequestbody = true",
        "driverName = sqlite",
        f"dataSourceName = {dsn}",
        "dbName = casdoor",
        "tableNamePrefix =",
        "showSql = false",
        "redisEndpoint =",
        "defaultStorageProvider =",
        "isCloudIntranet = false",
        'authState = "casdoor"',
        'socks5Proxy = ""',
        "verificationCodeTimeout = 10",
        "initScore = 0",
        "logPostOnly = true",
        "isUsernameLowered = false",
        "origin =",
        "originFrontend =",
        'staticBaseUrl = ""',
        "isDemoMode = false",
        "batchSize = 100",
        "showGithubCorner = false",
        "forceLanguage = zh",
        "defaultLanguage = zh",
        "defaultApplication = app-built-in",
        "maxItemsForFlatMenu = 7",
        "enableErrorMask = false",
        "enableGzip = true",
        "inactiveTimeoutMinutes =",
        "ldapServerPort = 389",
        'ldapsCertId = ""',
        "ldapsServerPort = 636",
        "radiusServerPort = 1812",
        'radiusDefaultOrganization = "built-in"',
        'radiusSecret = "secret"',
        'quota = {"organization": -1, "user": -1, "application": -1, "provider": -1}',
        'logConfig = {"adapter":"file", "filename": "logs/casdoor.log", "maxdays":99999, "perm":"0770"}',
        "initDataNewOnly = false",
        'initDataFile = "./init_data.json"',
        'frontendBaseDir = "./web/build"',
        f"initAdminPassword = {cfg['init_admin_password']}",
    ]
    conf = conf_dir / "app.conf"
    conf.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return conf


def ensure_daemon(timeout: float = 90.0) -> bool:
    """确保本机 Casdoor 在 http://127.0.0.1:8000 运行；没运行就启动并等待健康检查。"""
    cfg = load_config()
    if is_running():
        return True
    with _daemon_lock:
        if is_running():
            return True
        exe = _find_exe()
        if not exe:
            raise CasdoorUnavailable("Casdoor 服务尚未安装到 runtime/casdoor/extracted。")
        root = app_root()
        assert root is not None
        _write_app_conf(cfg)
        log_path = CASDOOR_ROOT / "run.out.log"
        CASDOOR_ROOT.mkdir(parents=True, exist_ok=True)
        log_file = log_path.open("a", encoding="utf-8", errors="ignore")
        creation = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        proc = subprocess.Popen(
            [str(exe)],
            cwd=str(root),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=creation,
        )
        PID_FILE.write_text(str(proc.pid), encoding="utf-8")
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.8)
            if proc.poll() is not None:
                tail = ""
                try:
                    tail = log_path.read_text(encoding="utf-8", errors="ignore")[-300:]
                except Exception:  # noqa: BLE001
                    pass
                raise CasdoorUnavailable(f"Casdoor 启动后退出（exit {proc.returncode}）。{tail}")
            if is_running():
                return True
        raise CasdoorUnavailable(f"等待 Casdoor 启动超时（{int(timeout)} 秒），可查看 {_rel(log_path)}")


def _read_pid() -> int:
    if not PID_FILE.is_file():
        return 0
    try:
        return int(PID_FILE.read_text(encoding="utf-8").strip())
    except Exception:  # noqa: BLE001
        return 0


def stop_daemon() -> dict[str, Any]:
    """停止本机 Casdoor 服务（备份、恢复、停止千幕时先停它，保证 SQLite 落盘一致）。"""
    cfg = load_config()
    pid = _read_pid()
    was_running = is_running()
    if not pid and was_running and os.name == "nt":
        # 没有 pid 文件时，按端口找监听进程
        try:
            out = subprocess.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=10,
            ).stdout
            needle = f":{int(cfg['port'])}"
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[1].endswith(needle) and parts[3].upper() == "LISTENING":
                    pid = int(parts[4])
                    break
        except Exception:  # noqa: BLE001
            pass
    if pid:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=15)
            else:
                os.kill(pid, 15)
        except Exception:  # noqa: BLE001
            pass
        for _ in range(30):
            if not _port_open(int(cfg["port"])):
                break
            time.sleep(0.25)
    PID_FILE.unlink(missing_ok=True)
    _reset_admin_client()
    return {"stopped": bool(pid), "pid": pid, "running": is_running()}


# ---------------------------------------------------------------------------
# Casdoor HTTP 客户端与管理员会话
# ---------------------------------------------------------------------------


def _client(cfg: dict[str, Any]) -> httpx.Client:
    return httpx.Client(base_url=str(cfg["base_url"]).rstrip("/"), timeout=15, trust_env=False)


def _reset_admin_client() -> None:
    global _admin_client
    with _admin_lock:
        if _admin_client is not None:
            try:
                _admin_client.close()
            except Exception:  # noqa: BLE001
                pass
        _admin_client = None


def _new_admin_client(cfg: dict[str, Any]) -> httpx.Client:
    client = _client(cfg)
    try:
        res = client.post(
            "/api/login",
            json={
                "application": "app-built-in",
                "organization": "built-in",
                "username": cfg["super_user"],
                "password": cfg["super_password"],
                "type": "login",
                "autoSignin": True,
            },
        )
        data = res.json()
    except Exception as exc:  # noqa: BLE001
        client.close()
        raise CasdoorUnavailable(f"连接 Casdoor 失败：{str(exc)[:120]}") from exc
    if str(data.get("status")) != "ok":
        client.close()
        raise CasdoorError(f"Casdoor 超级管理员登录失败：{data.get('msg') or data.get('code') or '未知原因'}")
    return client


def _admin() -> httpx.Client:
    global _admin_client
    with _admin_lock:
        if _admin_client is not None:
            return _admin_client
    cfg = load_config()
    client = _new_admin_client(cfg)
    with _admin_lock:
        if _admin_client is None:
            _admin_client = client
        else:
            client.close()
        return _admin_client


def _admin_request(method: str, path: str, **kwargs: Any) -> Any:
    last_error = ""
    for attempt in range(2):
        try:
            client = _admin()
            res = client.request(method, path, **kwargs)
            payload = res.json()
        except CasdoorUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001
            _reset_admin_client()
            last_error = str(exc)[:160]
            continue
        if str(payload.get("status")) == "ok":
            return payload.get("data")
        message = str(payload.get("msg") or payload.get("code") or "Casdoor 返回错误")
        if attempt == 0 and ("login first" in message.lower() or "session" in message.lower() or "unauthorized" in message.lower()):
            _reset_admin_client()
            last_error = message
            continue
        raise CasdoorError(message)
    raise CasdoorUnavailable(f"Casdoor 管理接口不可用：{last_error}")


def _admin_get(path: str, params: dict[str, Any] | None = None) -> Any:
    return _admin_request("GET", path, params=params or {})


def _admin_post(path: str, *, json_body: Any = None, params: dict[str, Any] | None = None, data: dict[str, Any] | None = None) -> Any:
    kwargs: dict[str, Any] = {}
    if params:
        kwargs["params"] = params
    if json_body is not None:
        kwargs["json"] = json_body
    if data is not None:
        kwargs["data"] = data
    return _admin_request("POST", path, **kwargs)


# ---------------------------------------------------------------------------
# 组织、应用、角色初始化
# ---------------------------------------------------------------------------


def _get_optional(path: str, params: dict[str, Any]) -> Any:
    """读取可能不存在的对象：Casdoor 对不存在对象常返回 ok + null。"""
    try:
        return _admin_get(path, params)
    except CasdoorError as exc:
        text = str(exc).lower()
        if "doesn't exist" in text or "not found" in text or "no such" in text:
            return None
        raise


def _roles_map(org: str) -> dict[str, dict[str, Any]]:
    rows = _admin_get("/api/get-roles", {"owner": org}) or []
    return {str(item.get("name")): item for item in rows if isinstance(item, dict)}


def ensure_provisioned() -> dict[str, Any]:
    """幂等初始化：组织 qianmu、应用 app-qianmu、三个角色、千幕管理员账号。"""
    cfg = load_config()
    org_name = str(cfg["organization"])
    app_name = str(cfg["application"])
    ensure_daemon()

    org = _get_optional("/api/get-organization", {"id": f"admin/{org_name}"})
    if not org:
        base = _get_optional("/api/get-organization", {"id": "admin/built-in"}) or {}
        new_org = dict(base)
        new_org.update(
            {
                "owner": "admin",
                "name": org_name,
                "displayName": "千幕",
                "createdTime": _iso_now(),
                "defaultAvatar": "",
                "tags": [],
            }
        )
        _admin_post("/api/add-organization", json_body=new_org)

    app = _get_optional("/api/get-application", {"id": f"admin/{app_name}"})
    if not app:
        base = _get_optional("/api/get-application", {"id": "admin/app-built-in"}) or {}
        client_id = secrets.token_hex(10)
        client_secret = secrets.token_hex(20)
        new_app = dict(base)
        new_app.update(
            {
                "owner": "admin",
                "name": app_name,
                "displayName": "千幕",
                "organization": org_name,
                "cert": base.get("cert") or "cert-built-in",
                "clientId": client_id,
                "clientSecret": client_secret,
                "redirectUris": _allowed_redirects(cfg),
                "homepageUrl": str(cfg.get("qianmu_base_url") or "http://127.0.0.1:8765").rstrip("/"),
                "enableSignUp": False,
                "enableSigninSession": True,
                "enablePassword": True,
                "cookieExpireInHours": 720,
                "enableAutoSignin": True,
                "formCss": APP_FORM_CSS,
            }
        )
        _admin_post("/api/add-application", json_body=new_app)
        cfg["client_id"] = client_id
        cfg["client_secret"] = client_secret
        save_config(cfg)
    else:
        if not cfg.get("client_id") or not cfg.get("client_secret"):
            cfg["client_id"] = str(app.get("clientId") or "")
            cfg["client_secret"] = str(app.get("clientSecret") or "")
            save_config(cfg)
        branding = _apply_app_branding(app, cfg)
        if branding["changed"]:
            _admin_post("/api/update-application", params={"id": f"admin/{app_name}"}, json_body=branding["app"])

    existing = _roles_map(org_name)
    for role_name, label in ROLE_LABELS.items():
        if role_name in existing:
            continue
        _admin_post(
            "/api/add-role",
            json_body={
                "owner": org_name,
                "name": role_name,
                "displayName": label,
                "description": "千幕账号角色",
                "users": [],
                "groups": [],
                "domains": [],
                "isEnabled": True,
                "createdTime": _iso_now(),
            },
        )

    # 千幕管理员账号：首次创建用初始密码，之后不覆盖用户在千幕里改过的密码
    admin_name = "admin"
    if not _get_optional("/api/get-user", {"id": f"{org_name}/{admin_name}"}):
        _create_user_raw(admin_name, default_admin_password(), "admin")
    else:
        _write_role_users(admin_name, "admin")
    cfg = load_config()
    return {
        "organization": org_name,
        "application": app_name,
        "roles": list(ROLE_LABELS.keys()),
        "admin_user": f"{org_name}/{admin_name}",
        "base_url": cfg["base_url"],
    }


# ---------------------------------------------------------------------------
# 用户与角色
# ---------------------------------------------------------------------------


def _user_id(username: str) -> str:
    return f"{load_config()['organization']}/{username}"


def _write_role_users(username: str, qianmu_role: str) -> None:
    cfg = load_config()
    org = str(cfg["organization"])
    target = QIANMU_TO_ROLE.get(str(qianmu_role), ROLE_USER)
    roles = _roles_map(org)
    user_id = f"{org}/{username}"
    for role_name, role in roles.items():
        if role_name not in ROLE_TO_QIANMU:
            continue
        users = list(role.get("users") or [])
        if role_name == target:
            if user_id not in users:
                users.append(user_id)
                changed = True
            else:
                changed = False
        else:
            if user_id in users:
                users = [item for item in users if item != user_id]
                changed = True
            else:
                changed = False
        if changed:
            payload = dict(role)
            payload["users"] = users
            _admin_post("/api/update-role", params={"id": f"{org}/{role_name}"}, json_body=payload)


def _create_user_raw(username: str, password: str, qianmu_role: str) -> dict[str, Any]:
    cfg = load_config()
    org = str(cfg["organization"])
    user = {
        "owner": org,
        "name": username,
        "displayName": username,
        "password": password,
        "type": "normal-user",
        "isAdmin": False,
        "isForbidden": False,
        "isDeleted": False,
        "email": "",
        "phone": "",
        "signupApplication": str(cfg["application"]),
        "createdTime": _iso_now(),
    }
    _admin_post("/api/add-user", json_body=user)
    _write_role_users(username, qianmu_role)
    return {"username": username, "role": str(qianmu_role)}


def create_user(username: str, password: str, role: str = "user") -> dict[str, Any]:
    """在 Casdoor 的 qianmu 组织里建账号并分配角色（千幕角色：admin/user/reviewer）。"""
    ensure_provisioned()
    if _get_optional("/api/get-user", {"id": _user_id(username)}):
        raise CasdoorError("Casdoor 里已经有这个账号名")
    return _create_user_raw(username, password, role)


def get_user(username: str) -> dict[str, Any] | None:
    data = _get_optional("/api/get-user", {"id": _user_id(username)})
    return data if isinstance(data, dict) else None


def list_users() -> list[dict[str, Any]]:
    cfg = load_config()
    org = str(cfg["organization"])
    users = _admin_get("/api/get-users", {"owner": org}) or []
    roles = _roles_map(org)
    member_role: dict[str, str] = {}
    for role in roles.values():
        name = str(role.get("name"))
        qname = ROLE_TO_QIANMU.get(name)
        if not qname:
            continue
        for item in role.get("users") or []:
            if "/" in str(item):
                member_role[str(item).split("/", 1)[1]] = qname
    result: list[dict[str, Any]] = []
    for user in users:
        if not isinstance(user, dict):
            continue
        uname = str(user.get("name") or "")
        if not uname or user.get("isDeleted"):
            continue
        result.append(
            {
                "username": uname,
                "role": member_role.get(uname, "user"),
                "disabled": bool(user.get("isForbidden")),
            }
        )
    return result


def set_user_role(username: str, qianmu_role: str) -> None:
    _write_role_users(username, qianmu_role)


def set_password(username: str, new_password: str) -> None:
    """管理员重置密码（不要求旧密码，用本机超级管理员会话调用）。"""
    ensure_daemon()
    cfg = load_config()
    _admin_post(
        "/api/set-password",
        data={
            "userOwner": str(cfg["organization"]),
            "userName": username,
            "newPassword": new_password,
        },
    )


def set_disabled(username: str, disabled: bool) -> None:
    ensure_daemon()
    user = get_user(username)
    if not user:
        raise CasdoorError("Casdoor 里没有这个账号")
    user["isForbidden"] = bool(disabled)
    _admin_post("/api/update-user", params={"id": _user_id(username)}, json_body=user)


# ---------------------------------------------------------------------------
# 登录校验（千幕登录页调用）
# ---------------------------------------------------------------------------


def _role_from_user(user: dict[str, Any]) -> str:
    names = {str(item.get("name")) for item in (user.get("roles") or []) if isinstance(item, dict)}
    if ROLE_ADMIN in names:
        return "admin"
    if ROLE_REVIEWER in names:
        return "reviewer"
    return "user"


def verify_login(username: str, password: str) -> dict[str, Any]:
    """用 Casdoor 校验用户名密码。

    返回：
      {"status": "ok", "username": ..., "role": "admin|user|reviewer"}
      {"status": "invalid", "message": ...}
      {"status": "disabled", "message": ...}
    服务没装/没启动/连不上时抛 CasdoorUnavailable，由调用方决定是否回落本机哈希。
    """
    cfg = load_config()
    if not installed():
        raise CasdoorUnavailable("Casdoor 服务未安装")
    if not is_running():
        ensure_daemon(timeout=20)
    client = _client(cfg)
    try:
        try:
            res = client.post(
                "/api/login",
                json={
                    "application": str(cfg["application"]),
                    "organization": str(cfg["organization"]),
                    "username": username,
                    "password": password,
                    "type": "login",
                    "autoSignin": True,
                },
            )
            payload = res.json()
        except Exception as exc:  # noqa: BLE001
            raise CasdoorUnavailable(f"连接 Casdoor 失败：{str(exc)[:120]}") from exc
        if str(payload.get("status")) != "ok":
            code = str(payload.get("code") or "")
            msg = str(payload.get("msg") or "")
            if code == "account-disabled" or "forbidden" in msg.lower() or "disabled" in msg.lower():
                return {"status": "disabled", "message": "这个账号已停用。"}
            return {"status": "invalid", "message": "账号或密码不对。"}
        try:
            account_res = client.get("/api/get-account")
            account_payload = account_res.json()
        except Exception as exc:  # noqa: BLE001
            raise CasdoorUnavailable(f"读取 Casdoor 账号信息失败：{str(exc)[:120]}") from exc
        if str(account_payload.get("status")) != "ok" or not isinstance(account_payload.get("data"), dict):
            raise CasdoorUnavailable("Casdoor 没有返回账号信息")
        user = account_payload["data"]
        if bool(user.get("isForbidden")):
            return {"status": "disabled", "message": "这个账号已停用。"}
        return {
            "status": "ok",
            "username": str(user.get("name") or username),
            "role": _role_from_user(user),
            "is_admin": bool(user.get("isAdmin")),
            "display_name": str(user.get("displayName") or ""),
            "email": str(user.get("email") or ""),
            "avatar": str(user.get("avatar") or ""),
        }
    finally:
        client.close()


# ---------------------------------------------------------------------------
# OAuth2 / OIDC 授权码单点登录（Casdoor 托管登录页）
# ---------------------------------------------------------------------------


def ensure_callback_registered(redirect_uri: str) -> None:
    """把当前访问来源的回调地址补登记到 Casdoor 应用，避免换主机名/端口后被拒。"""
    cfg = load_config()
    app = _get_optional("/api/get-application", {"id": f"admin/{cfg['application']}"})
    if not app:
        return
    redirects = list(app.get("redirectUris") or [])
    if redirect_uri and redirect_uri not in redirects:
        redirects.append(redirect_uri)
        branding = _apply_app_branding(app, cfg)["app"]
        branding["redirectUris"] = redirects
        _admin_post("/api/update-application", params={"id": f"admin/{cfg['application']}"}, json_body=branding)


def authorize_url(state: str, redirect_uri: str = "") -> str:
    """生成 Casdoor 托管登录页地址（授权码模式）。"""
    cfg = load_config()
    if not installed():
        raise CasdoorUnavailable("Casdoor 服务尚未安装。")
    ensure_provisioned()
    cfg = load_config()
    redirect = str(redirect_uri or callback_url(cfg))
    from urllib.parse import urlencode

    query = urlencode(
        {
            "client_id": cfg["client_id"],
            "response_type": "code",
            "redirect_uri": redirect,
            "scope": "openid profile email",
            "state": state,
        }
    )
    return f"{str(cfg['base_url']).rstrip('/')}/login/oauth/authorize?{query}"


def exchange_code(code: str, redirect_uri: str = "") -> dict[str, Any]:
    """用授权码换 token，再读取用户资料与角色。"""
    cfg = load_config()
    if not installed():
        raise CasdoorUnavailable("Casdoor 服务尚未安装。")
    if not is_running():
        ensure_daemon(timeout=20)
    redirect = str(redirect_uri or callback_url(cfg))
    base = str(cfg["base_url"]).rstrip("/")
    try:
        with httpx.Client(base_url=base, timeout=20, trust_env=False) as client:
            res = client.post(
                "/api/login/oauth/access_token",
                data={
                    "client_id": cfg["client_id"],
                    "client_secret": cfg["client_secret"],
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect,
                },
            )
            token_payload = res.json()
            access_token = str(token_payload.get("access_token") or "")
            if not access_token:
                data = token_payload.get("data") if isinstance(token_payload.get("data"), dict) else {}
                access_token = str(data.get("access_token") or "")
            if not access_token:
                raise CasdoorError("Casdoor 授权码换取令牌失败：" + str(token_payload.get("error_description") or token_payload.get("msg") or token_payload.get("error") or "未知原因"))
            info_payload: dict[str, Any] = {}
            try:
                info_res = client.get("/api/userinfo", headers={"Authorization": f"Bearer {access_token}"})
                info_json = info_res.json()
                if isinstance(info_json, dict):
                    info_payload = info_json
            except Exception:  # noqa: BLE001
                info_payload = {}
            username = str(info_payload.get("preferred_username") or info_payload.get("name") or "")
            if not username:
                acc_res = client.get("/api/get-account", headers={"Authorization": f"Bearer {access_token}"})
                acc_json = acc_res.json()
                if str(acc_json.get("status")) == "ok" and isinstance(acc_json.get("data"), dict):
                    username = str(acc_json["data"].get("name") or "")
    except (CasdoorUnavailable, CasdoorError):
        raise
    except Exception as exc:  # noqa: BLE001
        raise CasdoorUnavailable(f"Casdoor 单点登录换取令牌失败：{str(exc)[:120]}") from exc
    if not username:
        raise CasdoorError("Casdoor 没有返回登录用户名。")
    user = get_user(username) or {}
    role = _role_from_user(user) if user else "user"
    return {
        "status": "disabled" if bool(user.get("isForbidden")) else "ok",
        "username": username,
        "role": role,
        "display_name": str(user.get("displayName") or info_payload.get("name") or ""),
        "email": str(user.get("email") or info_payload.get("email") or ""),
        "avatar": str(user.get("avatar") or info_payload.get("picture") or ""),
    }
