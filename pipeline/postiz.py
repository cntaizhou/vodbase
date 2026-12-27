from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from app.paths import CONFIG, ROOT, RUNTIME, ensure_dirs
from app.db import log_op, now

DEPLOY_DIR = ROOT / "deploy" / "postiz"
COMPOSE_FILE = DEPLOY_DIR / "docker-compose.yml"
DATA_DIR = RUNTIME / "postiz"
ENV_FILE = DATA_DIR / ".env"
CONFIG_FILE = CONFIG / "postiz.local.json"
DEFAULT_URL = "http://127.0.0.1:4007"
POSTIZ_LICENSE = "AGPL-3.0"
POSTIZ_REPO = "https://github.com/gitroomhq/postiz-app"


def _docker_exe() -> str:
    found = shutil.which("docker")
    if found:
        return found
    for candidate in (Path("D:/docker/resources/bin/docker.exe"), Path("C:/Program Files/Docker/Docker/resources/bin/docker.exe")):
        if candidate.is_file():
            return str(candidate)
    return ""


def _run(cmd: list[str], timeout: int = 120, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout, env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", "command not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timeout")


def _docker_running() -> bool:
    docker = _docker_exe()
    if not docker:
        return False
    proc = _run([docker, "info", "--format", "{{.ServerVersion}}"], timeout=20)
    return proc.returncode == 0 and bool((proc.stdout or "").strip())


def ensure_docker_daemon(wait_seconds: int = 90) -> bool:
    if _docker_running():
        return True
    if os.name == "nt":
        candidates = [Path("D:/docker/Docker Desktop.exe"), Path("C:/Program Files/Docker/Docker/Docker Desktop.exe")]
        for exe in candidates:
            if exe.is_file():
                try:
                    subprocess.Popen([str(exe)], cwd=str(exe.parent))
                    break
                except Exception:  # noqa: BLE001
                    pass
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        time.sleep(3)
        if _docker_running():
            return True
    return False


def ensure_env() -> dict[str, str]:
    ensure_dirs()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for sub in ("config", "uploads", "postgres", "redis", "temporal-postgres", "temporal-elasticsearch"):
        (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)
    if not ENV_FILE.is_file():
        env = {
            "POSTIZ_URL": DEFAULT_URL,
            "POSTIZ_JWT_SECRET": secrets.token_hex(32),
            "POSTIZ_DB_PASSWORD": secrets.token_urlsafe(24).replace(":", "").replace("/", "").replace("+", ""),
            "POSTIZ_DISABLE_REGISTRATION": "false",
        }
        ENV_FILE.write_text("\n".join(f"{k}={v}" for k, v in env.items()) + "\n", encoding="utf-8")
        return env
    env: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()
    if "POSTIZ_DB_PASSWORD" not in env:
        env["POSTIZ_DB_PASSWORD"] = secrets.token_urlsafe(24).replace(":", "").replace("/", "").replace("+", "")
    if "POSTIZ_JWT_SECRET" not in env:
        env["POSTIZ_JWT_SECRET"] = secrets.token_hex(32)
    env.setdefault("POSTIZ_URL", DEFAULT_URL)
    env.setdefault("POSTIZ_DISABLE_REGISTRATION", "false")
    ENV_FILE.write_text("\n".join(f"{k}={v}" for k, v in env.items()) + "\n", encoding="utf-8")
    return env


def _compose(args: list[str], timeout: int = 900, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    docker = _docker_exe()
    if not docker:
        return subprocess.CompletedProcess(["docker"], 127, "", "没有找到 Docker。")
    ensure_env()
    env = os.environ.copy()
    env.update(env_extra or {})
    cmd = [docker, "compose", "--env-file", str(ENV_FILE), "-f", str(COMPOSE_FILE), *args]
    return _run(cmd, timeout=timeout, env=env)


def _http_reachable(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "qianmu-postiz-check"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as response:
            return 200 <= int(response.status) < 600
    except urllib.error.HTTPError:
        return True
    except Exception:  # noqa: BLE001
        return False


def status() -> dict[str, Any]:
    env = ensure_env()
    docker = _docker_exe()
    daemon = _docker_running()
    pg_dir = DATA_DIR / "postgres"
    installed = COMPOSE_FILE.is_file() and ENV_FILE.is_file() and pg_dir.is_dir() and any(pg_dir.iterdir())
    ps_out = ""
    running = False
    if daemon:
        proc = _compose(["ps", "--format", "json"], timeout=30)
        ps_out = (proc.stdout or "").strip()
        running = proc.returncode == 0 and bool(ps_out)
    url = str(load_config().get("base_url") or env.get("POSTIZ_URL") or DEFAULT_URL)
    reachable = _http_reachable(url)
    return {
        "available": bool(docker and daemon),
        "docker": docker,
        "docker_running": daemon,
        "installed": installed,
        "running": running,
        "reachable": reachable,
        "url": url,
        "data_dir": str(DATA_DIR.relative_to(ROOT)).replace("\\", "/"),
        "compose_file": str(COMPOSE_FILE.relative_to(ROOT)).replace("\\", "/"),
        "license": POSTIZ_LICENSE,
        "repo": POSTIZ_REPO,
        "postgres": "postgres:17-alpine（数据在 runtime/postiz/postgres）",
        "redis": "redis:7.2（数据在 runtime/postiz/redis）",
        "temporal": "temporalio/auto-setup 1.28.1 + PostgreSQL 16（数据在 runtime/postiz/temporal-postgres）",
        "note": "Postiz 是官方自托管容器服务，发帖和排期独立运行；数据没有改成 SQLite。没有抖音、小红书、B 站、视频号通道，不接入国内非官方上传方案。",
    }


def install_postiz(auto_start: bool = True) -> dict[str, Any]:
    if not COMPOSE_FILE.is_file():
        raise RuntimeError("缺少 deploy/postiz/docker-compose.yml")
    if not _docker_exe():
        raise RuntimeError("没有找到 Docker，无法安装 Postiz。")
    if not ensure_docker_daemon():
        raise RuntimeError("Docker 引擎没有启动。请先启动 Docker Desktop 再重试。")
    ensure_env()
    docker = _docker_exe()
    inspect = _run([docker, "image", "inspect", "ghcr.io/gitroomhq/postiz-app:latest", "--format", "{{.Id}}"], timeout=20)
    pulled = False
    if not (inspect.returncode == 0 and (inspect.stdout or "").strip()):
        pull = _compose(["pull"], timeout=1800)
        if pull.returncode != 0:
            raise RuntimeError("拉取 Postiz 镜像失败：" + ((pull.stderr or pull.stdout or "").strip().splitlines()[-1:] or ["未知错误"])[0][:200])
        pulled = True
    result: dict[str, Any] = {"ok": True, "pulled": pulled, "image_local": True}
    if auto_start:
        up = up_postiz()
        result.update(up)
    log_op(action="安装 Postiz", reason="本机自托管安装（PostgreSQL + Redis + Temporal）", target="海外发布")
    return result


def up_postiz() -> dict[str, Any]:
    if not ensure_docker_daemon():
        raise RuntimeError("Docker 引擎没有启动，无法启动 Postiz。")
    ensure_env()
    proc = _compose(["up", "-d"], timeout=900)
    if proc.returncode != 0:
        raise RuntimeError("启动 Postiz 失败：" + ((proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or ["未知错误"])[0][:200])
    url = str(load_config().get("base_url") or ensure_env().get("POSTIZ_URL") or DEFAULT_URL)
    deadline = time.time() + 180
    while time.time() < deadline:
        if _http_reachable(url, timeout=2.0):
            break
        time.sleep(3)
    log_op(action="启动 Postiz", reason="本机服务", target="海外发布")
    return {"ok": True, "started": True, "reachable": _http_reachable(url), "url": url, **status()}


def down_postiz() -> dict[str, Any]:
    proc = _compose(["down"], timeout=180)
    if proc.returncode != 0:
        raise RuntimeError("停止 Postiz 失败：" + ((proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or ["未知错误"])[0][:200])
    log_op(action="停止 Postiz", reason="本机服务", target="海外发布")
    return {"ok": True, "stopped": True, **status()}


def load_config() -> dict[str, Any]:
    data: dict[str, Any] = {"base_url": DEFAULT_URL, "api_key": "", "enabled": True}
    if CONFIG_FILE.is_file():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update({k: raw.get(k, data[k]) for k in data})
        except Exception:  # noqa: BLE001
            pass
    return data


def _mask(value: str) -> str:
    text = str(value or "")
    if not text:
        return ""
    if len(text) <= 8:
        return "*" * len(text)
    return text[:3] + "*" * (len(text) - 6) + text[-3:]


def public_config() -> dict[str, Any]:
    cfg = load_config()
    return {
        "base_url": cfg.get("base_url") or DEFAULT_URL,
        "enabled": bool(cfg.get("enabled", True)),
        "has_key": bool(cfg.get("api_key")),
        "api_key_masked": _mask(str(cfg.get("api_key") or "")),
        "api_base": (str(cfg.get("base_url") or DEFAULT_URL).rstrip("/")) + "/api/public/v1",
        "license": POSTIZ_LICENSE,
        "repo": POSTIZ_REPO,
        "note": "Postiz API 密钥只保存在本机 config/postiz.local.json，界面只显示掩码。",
    }


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    if "base_url" in data:
        url = str(data.get("base_url") or DEFAULT_URL).strip().rstrip("/")
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("Postiz 地址要以 http:// 或 https:// 开头")
        cfg["base_url"] = url
    if "api_key" in data and data.get("api_key") not in (None, ""):
        cfg["api_key"] = str(data["api_key"]).strip()
    if "clear_key" in data and data.get("clear_key"):
        cfg["api_key"] = ""
    if "enabled" in data:
        cfg["enabled"] = bool(data.get("enabled"))
    ensure_dirs()
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return public_config()


def _api_base() -> str:
    cfg = load_config()
    return str(cfg.get("base_url") or DEFAULT_URL).rstrip("/") + "/api/public/v1"


def _request(method: str, path: str, payload: Any | None = None, timeout: int = 25, raw_auth: bool = False) -> Any:
    cfg = load_config()
    key = str(cfg.get("api_key") or "").strip()
    if not key:
        raise RuntimeError("还没有填写 Postiz API 密钥。请先在 Postiz 网页里创建 API 密钥并保存到本机配置。")
    url = _api_base() + path
    headers = {"Authorization": key if raw_auth else f"Bearer {key}", "Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="ignore")
            return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        try:
            detail = json.loads(body).get("msg") or json.loads(body).get("message") or body
        except Exception:  # noqa: BLE001
            detail = body
        raise RuntimeError(f"Postiz 返回 {exc.code}：{str(detail)[:200]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"连不上 Postiz（{_api_base()}）：{exc.reason}") from exc


def test_connection() -> dict[str, Any]:
    try:
        me = _request("GET", "/me")
        integrations = _request("GET", "/integrations")
        return {"ok": True, "me": me, "integrations": integrations if isinstance(integrations, list) else []}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def list_integrations() -> list[dict[str, Any]]:
    data = _request("GET", "/integrations")
    if not isinstance(data, list):
        return []
    return [
        {
            "id": item.get("id"),
            "name": item.get("name") or item.get("identifier") or item.get("id"),
            "identifier": item.get("identifier") or "",
            "disabled": bool(item.get("disabled")),
            "picture": item.get("picture") or "",
            "customer": (item.get("customer") or {}).get("name") if isinstance(item.get("customer"), dict) else "",
        }
        for item in data
        if isinstance(item, dict) and item.get("id")
    ]


def upload_media(file_path: Path) -> dict[str, Any]:
    import httpx

    cfg = load_config()
    key = str(cfg.get("api_key") or "").strip()
    if not key:
        raise RuntimeError("还没有填写 Postiz API 密钥")
    target = Path(file_path)
    if not target.is_file():
        raise RuntimeError("要上传的宣发文件不存在")
    url = _api_base() + "/upload"
    proxies = None
    with httpx.Client(timeout=180, trust_env=False) as client:
        with target.open("rb") as handle:
            files = {"file": (target.name, handle, "application/octet-stream")}
            response = client.post(url, headers={"Authorization": key}, files=files)
    if response.status_code >= 400:
        raise RuntimeError(f"Postiz 上传失败（{response.status_code}）：{response.text[:200]}")
    data = response.json()
    if not isinstance(data, dict) or not (data.get("id") and data.get("path")):
        raise RuntimeError("Postiz 上传返回不完整")
    return {"id": str(data.get("id")), "path": str(data.get("path")), "name": target.name}


def publish_post(
    *,
    integration_id: str,
    content: str,
    media_path: Path | None,
    when: str,
    date_iso: str,
) -> dict[str, Any]:
    media = upload_media(media_path) if media_path else None
    value: dict[str, Any] = {"content": content, "image": [media] if media else []}
    body = {
        "type": when,
        "shortLink": False,
        "date": date_iso,
        "tags": [],
        "posts": [
            {
                "integration": {"id": integration_id},
                "value": [value],
                "settings": {},
            }
        ],
    }
    result = _request("POST", "/posts", body, timeout=60)
    return {"result": result, "media": media}


def list_posts(limit: int = 20) -> list[dict[str, Any]]:
    data = _request("GET", "/posts?page=0&limit=20")
    if isinstance(data, dict):
        rows = data.get("posts") or data.get("results") or data.get("data") or []
    elif isinstance(data, list):
        rows = data
    else:
        rows = []
    return rows[:limit] if isinstance(rows, list) else []


# ---- 千幕作品接入：成片确认 + 宣发确认 + 已导出 之后才允许海外发布 ----

def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except Exception:  # noqa: BLE001
        return str(path).replace("\\", "/")


def _output_root_for(pid: str) -> Path:
    from models.store import output_root

    return output_root() / "local" / pid


def _media_candidates(pid: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    from pipeline import project as proj

    folder = proj._dir(pid)
    out_dir = _output_root_for(pid)
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(path: Path, label: str, kind: str = "file") -> None:
        try:
            if not path.is_file() or path.stat().st_size <= 0:
                return
            rel = _rel(path)
            if rel in seen:
                return
            seen.add(rel)
            items.append({"label": label, "name": path.name, "path": rel, "kind": kind, "size": path.stat().st_size})
        except OSError:
            return

    promo_dir = folder / "宣发"
    if promo_dir.is_dir():
        for path in sorted(promo_dir.rglob("*")):
            add(path, "宣发/" + path.name, "promo")
    for key, label in (
        ("export_file", "导出的成片"),
        ("sample_file", "导出的样片"),
    ):
        rel = str(payload.get(key) or "").strip()
        if rel:
            add(ROOT / rel, label, "export")
    deliverables = payload.get("deliverables") or {}
    for key, label in (("cover", "交付封面"), ("captions", "交付字幕"), ("master", "无字幕母带")):
        rel = str(deliverables.get(key) or "").strip()
        if rel:
            add(ROOT / rel, label, "deliverable")
    for key, label in (("cover_file", "选定封面"), ("platform_exports", "平台规格")):
        if key == "cover_file":
            rel = str(payload.get(key) or "").strip()
            if rel:
                add(folder / rel, label, "deliverable")
    for ratio, rel in (payload.get("platform_exports") or {}).items():
        if isinstance(rel, str):
            add(ROOT / rel, f"平台规格 {ratio}", "deliverable")
    for item in payload.get("ad_versions") or []:
        if isinstance(item, dict) and item.get("file"):
            add(ROOT / str(item["file"]), f"广告版本 {item.get('duration')}s {item.get('aspect')}", "deliverable")
    add(folder / "final.mp4", "作品成片", "export")
    add(out_dir / "成片.mp4", "输出目录成片", "export")
    return items


def _publish_eligibility(pid: str, payload: dict[str, Any]) -> dict[str, Any]:
    from pipeline import project as proj

    folder = proj._dir(pid)
    job = payload.get("job") or {}
    film_confirmed = bool(payload.get("film_confirmed"))
    promo_confirmed = bool(job.get("promo_authorized"))
    promo_dir = folder / "宣发"
    promo_files = [p for p in promo_dir.rglob("*") if p.is_file()] if promo_dir.is_dir() else []
    exported = bool(
        payload.get("export_file")
        or payload.get("sample_file")
        or payload.get("platform_exports")
        or payload.get("ad_versions")
        or promo_files
    )
    reasons: list[str] = []
    if not film_confirmed:
        reasons.append("成片还没有确认，不能做海外发布。先看成片并确认成片。")
    if not promo_confirmed:
        reasons.append("宣发还没有确认。先在导出台勾选「所有者已确认可宣发」并保存接活信息。")
    if not exported:
        reasons.append("还没有已导出的宣发内容。先导出成片或样片，或把宣发文件放入作品「宣发」文件夹。")
    return {
        "eligible": not reasons,
        "reasons": reasons,
        "film_confirmed": film_confirmed,
        "promo_confirmed": promo_confirmed,
        "exported": exported,
        "promo_files": len(promo_files),
    }


def _safe_media(pid: str, media: str) -> Path | None:
    from pipeline import project as proj

    text = str(media or "").strip()
    if not text:
        return None
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    resolved = candidate.resolve()
    root_resolved = ROOT.resolve()
    if root_resolved not in resolved.parents and resolved != root_resolved:
        raise RuntimeError("宣发文件必须在开发目录内")
    folder = proj._dir(pid).resolve()
    out_dir = _output_root_for(pid).resolve()
    allowed = (
        folder == resolved
        or folder in resolved.parents
        or out_dir == resolved
        or out_dir in resolved.parents
    )
    if not allowed:
        raise RuntimeError("只能选择这部作品或它输出目录里的宣发文件")
    if not resolved.is_file():
        raise RuntimeError("选中的宣发文件不存在")
    if resolved.suffix.lower() in {".exe", ".bat", ".cmd", ".ps1", ".py", ".js", ".json"}:
        raise RuntimeError("这个文件类型不能作为发帖素材上传")
    return resolved


def _normalize_when(action: str, schedule_at: str) -> tuple[str, str]:
    from datetime import datetime, timedelta, timezone

    tz = timezone(timedelta(hours=8))
    act = str(action or "now").strip()
    if act not in {"draft", "now", "schedule"}:
        raise RuntimeError("发布方式只能是存草稿、立即发布或排期")
    if act != "schedule":
        return act, datetime.now(tz).isoformat(timespec="seconds")
    raw = str(schedule_at or "").strip()
    if not raw:
        raise RuntimeError("排期发布要填写时间")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RuntimeError("排期时间格式不对，请用例如 2026-12-26T10:00 这样的时间") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    if dt.timestamp() < time.time() - 60:
        raise RuntimeError("排期时间不能早于现在")
    return "schedule", dt.isoformat(timespec="seconds")


def project_publish_view(pid: str) -> dict[str, Any]:
    from pipeline import project as proj

    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    eligibility = _publish_eligibility(pid, payload)
    channels: list[dict[str, Any]] = []
    channel_error = ""
    cfg = public_config()
    st = status()
    if cfg.get("has_key") and st.get("running"):
        try:
            channels = list_integrations()
        except Exception as exc:  # noqa: BLE001
            channel_error = str(exc)
    elif not st.get("running"):
        channel_error = "Postiz 还没有启动。可在设置页安装/启动 Postiz。"
    elif not cfg.get("has_key"):
        channel_error = "还没有填写 Postiz API 密钥。请在设置页的「海外发布（Postiz）」里保存。"
    return {
        "project_id": pid,
        "eligibility": eligibility,
        "media": _media_candidates(pid, payload),
        "channels": channels,
        "channel_error": channel_error,
        "postiz": {"status": st, "config": cfg},
        "history": list(payload.get("postiz_posts") or []),
        "note": "海外发布只做发帖和排期，不是广告买量。必须在成片确认、宣发确认并已导出之后由作品所有者核对帖子再发布或排期；宣发确认不等于已经发布。",
    }


def publish_project(pid: str, data: dict[str, Any]) -> dict[str, Any]:
    from pipeline import project as proj

    row = proj._payload(pid)
    payload = row.get("payload") or {}
    eligibility = _publish_eligibility(pid, payload)
    if not eligibility.get("eligible"):
        raise RuntimeError("；".join(eligibility.get("reasons") or ["还不能做海外发布"]))
    cfg = load_config()
    if not cfg.get("enabled", True):
        raise RuntimeError("Postiz 已停用，先在设置里启用")
    if not str(cfg.get("api_key") or "").strip():
        raise RuntimeError("还没有填写 Postiz API 密钥，请先在设置保存")
    integration_id = str(data.get("integration_id") or "").strip()
    if not integration_id:
        raise RuntimeError("请先选择要发布的频道")
    content = str(data.get("content") or "").strip()
    media_path = _safe_media(pid, str(data.get("media") or ""))
    if not content and not media_path:
        raise RuntimeError("帖子内容或宣发文件至少填一项")
    when, date_iso = _normalize_when(str(data.get("action") or "now"), str(data.get("schedule_at") or ""))
    channels = list_integrations()
    channel = next((item for item in channels if str(item.get("id")) == integration_id), None)
    if not channel:
        raise RuntimeError("选中的 Postiz 频道不存在或已断开")
    outcome = publish_post(
        integration_id=integration_id,
        content=content,
        media_path=media_path,
        when=when,
        date_iso=date_iso,
    )
    result = outcome.get("result") or {}
    record = {
        "at": now(),
        "action": when,
        "integration_id": integration_id,
        "integration_name": channel.get("name") or integration_id,
        "identifier": channel.get("identifier") or "",
        "content": content[:2000],
        "media": _rel(media_path) if media_path else "",
        "date": date_iso,
        "result": result if isinstance(result, (dict, list)) else str(result),
        "post_id": str(result.get("id") or result.get("postId") or "") if isinstance(result, dict) else "",
    }
    history = list(payload.get("postiz_posts") or [])
    history.insert(0, record)
    payload["postiz_posts"] = history[:100]
    proj._persist(row, payload, row.get("step") or "export", row.get("status") or "已提交海外发布")
    label = {"draft": "保存草稿", "now": "立即发布", "schedule": "排期发布"}.get(when, when)
    log_op(project_id=pid, action="海外发布（Postiz）", reason=f"{label} · 频道 {record['integration_name']}", target="导出台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "海外发布（Postiz）", f"{label} · 频道 {record['integration_name']}", "导出台")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "post": record, "history": payload["postiz_posts"], "media": outcome.get("media")}


def start_install_async() -> dict[str, Any]:
    import threading

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state_file = DATA_DIR / "install-state.json"
    if state_file.is_file():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
            if prev.get("state") == "running" and time.time() - float(prev.get("started_ts") or 0) < 1800:
                return {"scheduled": True, "state": "running", "note": "Postiz 正在后台安装中，请稍候刷新状态。"}
        except Exception:  # noqa: BLE001
            pass

    def worker() -> None:
        state_file.write_text(json.dumps({"state": "running", "started_ts": time.time(), "at": now()}, ensure_ascii=False), encoding="utf-8")
        try:
            install_postiz(auto_start=True)
            state_file.write_text(json.dumps({"state": "done", "finished_ts": time.time(), "at": now()}, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            state_file.write_text(
                json.dumps({"state": "failed", "error": str(exc)[:300], "finished_ts": time.time(), "at": now()}, ensure_ascii=False),
                encoding="utf-8",
            )

    threading.Thread(target=worker, name="postiz-install", daemon=True).start()
    return {"scheduled": True, "state": "running", "note": "已开始后台安装 Postiz：会拉取镜像并启动 PostgreSQL、Redis、Temporal 和 Postiz，请稍候。"}


def install_state() -> dict[str, Any]:
    state_file = DATA_DIR / "install-state.json"
    if not state_file.is_file():
        return {"state": "idle"}
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"state": "idle"}


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="pipeline.postiz")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("status")
    sub.add_parser("install")
    sub.add_parser("up")
    sub.add_parser("down")
    sub.add_parser("test")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "status":
            out: Any = {"status": status(), "config": public_config(), "install": install_state()}
        elif args.cmd == "install":
            out = install_postiz(auto_start=True)
        elif args.cmd == "up":
            out = up_postiz()
        elif args.cmd == "down":
            out = down_postiz()
        elif args.cmd == "test":
            out = test_connection()
        else:
            out = {"ok": False, "error": "未知命令"}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
