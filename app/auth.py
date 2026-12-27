"""千幕账号与会话（Casdoor 主责，本机业务表做作品归属镜像）。

需求：账号和权限由 Casdoor 负责；Casdoor 用 SQLite（`data/casdoor.db`），与千幕业务库
`data/qianmu.sqlite` 分开。本模块：
- 登录校验、账号创建、停用、改密、角色分配调用 `pipeline/casdoor.py` 走本机 Casdoor 服务；
- 本地 `accounts` / `sessions` 表只保留作品归属、目录隔离与登录会话：登录成功后按 Casdoor 的
  角色（admin/user/reviewer）同步本地记录；Casdoor 暂不可用时回落到本机 PBKDF2 哈希，
  首次登录成功的旧本机账号会顺带补建到 Casdoor。
- 首个管理员沿用 `local` 账号键以保留已有作品；会话存在 SQLite，以 HttpOnly Cookie 维持登录。
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from app.db import connect, now

COOKIE_NAME = "qianmu_session"
SESSION_DAYS = 30
ITERATIONS = 120000
ROLES = ("admin", "user", "reviewer")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, digest = str(stored).split("$")
        if algo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), int(rounds)).hex()
        return hmac.compare_digest(calc, digest)
    except Exception:  # noqa: BLE001
        return False


def init_auth() -> None:
    conn = connect()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            disabled INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            account TEXT NOT NULL,
            username TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    columns = {str(item["name"]) for item in conn.execute("PRAGMA table_info(accounts)").fetchall()}
    for column in ("display_name", "email", "avatar"):
        if column not in columns:
            conn.execute(f"ALTER TABLE accounts ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    conn.commit()
    conn.close()


def _public(row: Any) -> dict[str, Any]:
    keys = set(row.keys()) if hasattr(row, "keys") else set()
    return {
        "id": str(row["id"]),
        "username": str(row["username"]),
        "role": str(row["role"]),
        "disabled": bool(row["disabled"]),
        "created_at": str(row["created_at"]),
        "display_name": str(row["display_name"]) if "display_name" in keys and row["display_name"] else str(row["username"]),
        "email": str(row["email"]) if "email" in keys and row["email"] else "",
        "avatar": str(row["avatar"]) if "avatar" in keys and row["avatar"] else "",
    }


def accounts_exist() -> bool:
    init_auth()
    conn = connect()
    count = conn.execute("SELECT COUNT(*) AS n FROM accounts").fetchone()["n"]
    conn.close()
    return int(count) > 0


def list_accounts() -> list[dict[str, Any]]:
    init_auth()
    conn = connect()
    rows = conn.execute("SELECT * FROM accounts ORDER BY created_at ASC").fetchall()
    conn.close()
    return [_public(row) for row in rows]


def get_account(account_id: str) -> dict[str, Any] | None:
    init_auth()
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    return _public(row) if row else None


def _row_by_username(username: str) -> Any:
    init_auth()
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE username = ?", (str(username or "").strip(),)).fetchone()
    conn.close()
    return row


def _sync_local_account(
    username: str,
    role: str,
    disabled: bool = False,
    password: str = "",
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按 Casdoor 的结果维护本地账号镜像（作品归属与目录隔离仍按本地 id）。"""
    init_auth()
    name = str(username or "").strip()
    role_value = str(role or "user")
    if role_value not in ROLES:
        role_value = "user"
    profile = profile or {}
    display_name = str(profile.get("display_name") or name)
    email = str(profile.get("email") or "")
    avatar = str(profile.get("avatar") or "")
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM accounts WHERE username = ?", (name,)).fetchone()
        if row:
            updates: list[str] = []
            params: list[Any] = []
            if str(row["role"]) != role_value:
                updates.append("role = ?")
                params.append(role_value)
            if bool(row["disabled"]) != bool(disabled):
                updates.append("disabled = ?")
                params.append(1 if disabled else 0)
            if password:
                updates.append("password_hash = ?")
                params.append(hash_password(password))
            if str(row["display_name"] or "") != display_name:
                updates.append("display_name = ?")
                params.append(display_name)
            if str(row["email"] or "") != email:
                updates.append("email = ?")
                params.append(email)
            if str(row["avatar"] or "") != avatar:
                updates.append("avatar = ?")
                params.append(avatar)
            if updates:
                params.append(str(row["id"]))
                conn.execute(f"UPDATE accounts SET {', '.join(updates)} WHERE id = ?", params)
                conn.commit()
            aid = str(row["id"])
        else:
            aid = f"u-{uuid.uuid4().hex[:8]}"
            pwd = password or secrets.token_urlsafe(18)
            conn.execute(
                "INSERT INTO accounts (id, username, password_hash, role, disabled, created_at, display_name, email, avatar) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (aid, name, hash_password(pwd), role_value, 1 if disabled else 0, now(), display_name, email, avatar),
            )
            conn.commit()
        updated = conn.execute("SELECT * FROM accounts WHERE username = ?", (name,)).fetchone()
        return _public(updated)
    finally:
        conn.close()


def sso_login(profile: dict[str, Any]) -> dict[str, Any]:
    """Casdoor 单点登录回调成功后同步本地账号并返回（停用账号抛 ValueError）。"""
    if str(profile.get("status") or "") == "disabled":
        raise ValueError("这个账号已停用。")
    username = str(profile.get("username") or "").strip()
    if not username:
        raise ValueError("Casdoor 没有返回登录用户名。")
    info = {
        "display_name": profile.get("display_name") or username,
        "email": profile.get("email") or "",
        "avatar": profile.get("avatar") or "",
    }
    return _sync_local_account(username, str(profile.get("role") or "user"), False, profile=info)


def _check_password(password: str) -> str:
    value = str(password or "")
    if len(value) < 4:
        raise ValueError("密码至少 4 位")
    return value


def _check_username(username: str) -> str:
    value = str(username or "").strip()
    if len(value) < 2 or len(value) > 32:
        raise ValueError("账号名要 2 到 32 个字符")
    if any(ch.isspace() for ch in value):
        raise ValueError("账号名不能包含空白")
    return value


def _casdoor():
    from pipeline import casdoor

    return casdoor


def _casdoor_sync_create(username: str, password: str, role: str, overwrite_password: bool = True) -> dict[str, Any]:
    """把账号同步到 Casdoor。Casdoor 未安装时返回跳过；已安装但操作失败时抛 ValueError。"""
    casdoor = _casdoor()
    if not casdoor.installed():
        return {"synced": False, "note": "Casdoor 未安装，暂用本机账号哈希"}
    try:
        casdoor.ensure_provisioned()
        if casdoor.get_user(username):
            casdoor.set_user_role(username, role)
            if overwrite_password:
                casdoor.set_password(username, password)
            return {"synced": True, "existed": True}
        casdoor.create_user(username, password, role)
        return {"synced": True, "existed": False}
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Casdoor 账号同步失败：{str(exc)[:160]}") from exc


def sync_with_casdoor() -> dict[str, Any]:
    """启动时幂等同步：拉起 Casdoor、初始化组织/应用/角色，并把本地账号补建到 Casdoor。"""
    casdoor = _casdoor()
    if not casdoor.installed():
        return {"ok": False, "note": "Casdoor 未安装，使用本机账号哈希。"}
    try:
        casdoor.ensure_daemon(timeout=90)
        info = casdoor.ensure_provisioned()
        remote = {item["username"] for item in casdoor.list_users()}
        synced = 0
        for row in list_accounts():
            if row["username"] in remote:
                continue
            pwd = casdoor.default_admin_password() if row["username"] == "admin" else secrets.token_urlsafe(12)
            casdoor.create_user(row["username"], pwd, row["role"])
            synced += 1
        return {"ok": True, **info, "synced_legacy": synced}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "note": f"Casdoor 同步失败：{str(exc)[:180]}"}


def using_default_password() -> bool:
    """首个管理员是否仍在使用初始密码（用于界面提醒尽快改密码）。"""
    init_auth()
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE id = 'local'").fetchone()
    conn.close()
    if not row:
        return False
    return verify_password("qianmu123", str(row["password_hash"]))


def create_first_admin(username: str, password: str) -> dict[str, Any]:
    if accounts_exist():
        raise ValueError("已经有管理员账号，请直接登录")
    return create_account(username, password, role="admin", account_id="local")


def create_account(username: str, password: str, role: str = "user", account_id: str = "") -> dict[str, Any]:
    init_auth()
    name = _check_username(username)
    pwd = _check_password(password)
    role_value = str(role or "user")
    if role_value not in ROLES:
        raise ValueError("角色只能是管理员、普通用户或审阅人")
    aid = account_id or f"u-{uuid.uuid4().hex[:8]}"
    conn = connect()
    try:
        exists = conn.execute("SELECT id FROM accounts WHERE username = ?", (name,)).fetchone()
        if exists:
            raise ValueError("这个账号名已经存在")
        conn.execute(
            "INSERT INTO accounts (id, username, password_hash, role, disabled, created_at, display_name) VALUES (?, ?, ?, ?, 0, ?, ?)",
            (aid, name, hash_password(pwd), role_value, now(), name),
        )
        conn.commit()
    finally:
        conn.close()
    try:
        _casdoor_sync_create(name, pwd, role_value, overwrite_password=True)
    except ValueError:
        # 回滚本地记录，避免两边不一致
        conn = connect()
        conn.execute("DELETE FROM accounts WHERE id = ?", (aid,))
        conn.commit()
        conn.close()
        raise
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (aid,)).fetchone()
    conn.close()
    return _public(row)


def authenticate(username: str, password: str) -> dict[str, Any] | None:
    init_auth()
    uname = str(username or "").strip()
    pwd = str(password or "")
    casdoor_result: dict[str, Any] | None = None
    try:
        casdoor = _casdoor()
        if casdoor.installed():
            try:
                casdoor_result = casdoor.verify_login(uname, pwd)
            except casdoor.CasdoorUnavailable:
                casdoor_result = None
    except Exception:  # noqa: BLE001
        casdoor_result = None

    if casdoor_result is not None:
        status = str(casdoor_result.get("status") or "")
        if status == "ok":
            account = _sync_local_account(
                uname,
                str(casdoor_result.get("role") or "user"),
                False,
                password=pwd,
                profile={
                    "display_name": casdoor_result.get("display_name") or uname,
                    "email": casdoor_result.get("email") or "",
                    "avatar": casdoor_result.get("avatar") or "",
                },
            )
            return account
        if status == "disabled":
            row = _row_by_username(uname)
            if row:
                _sync_local_account(uname, str(row["role"]), True)
            return None
        # Casdoor 判定密码不对：仍给旧本机账号一次本机哈希核验（便于账号尚未补建到 Casdoor 时过渡）

    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE username = ?", (uname,)).fetchone()
    conn.close()
    if not row or row["disabled"]:
        return None
    if not verify_password(pwd, str(row["password_hash"])):
        return None
    account = _public(row)
    # 本机核验通过：补建到 Casdoor（密码相同），之后登录走 Casdoor
    try:
        _casdoor_sync_create(uname, pwd, account["role"], overwrite_password=False)
    except ValueError:
        pass
    return account


def is_assigned_reviewer(account: dict[str, Any] | None, project: dict[str, Any] | None) -> bool:
    if not account or not project:
        return False
    payload = project.get("payload") or {}
    names = {str(item).strip().lower() for item in (payload.get("reviewers") or []) if str(item).strip()}
    if not names:
        return False
    uname = str(account.get("username") or "").strip().lower()
    aid = str(account.get("id") or "").strip().lower()
    return uname in names or aid in names


def assigned_projects(account: dict[str, Any]) -> list[dict[str, Any]]:
    from pipeline import project as proj

    rows: list[dict[str, Any]] = []
    conn = connect()
    items = conn.execute("SELECT id FROM projects").fetchall()
    conn.close()
    for item in items:
        row = proj.get_project(str(item["id"]))
        if not row:
            continue
        if is_assigned_reviewer(account, row):
            rows.append(row)
    return rows


def create_session(account_id: str = "local") -> tuple[str, dict[str, Any]]:
    account = get_account(account_id)
    if not account:
        raise ValueError("没有这个账号")
    if account["disabled"]:
        raise ValueError("这个账号已停用")
    token = secrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    conn = connect()
    conn.execute(
        "INSERT INTO sessions (token, account, username, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
        (token, account["id"], account["username"], expires, now()),
    )
    conn.commit()
    conn.close()
    return token, account


def lookup_session(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    init_auth()
    conn = connect()
    row = conn.execute("SELECT * FROM sessions WHERE token = ?", (str(token),)).fetchone()
    conn.close()
    if not row:
        return None
    if str(row["expires_at"]) < now():
        delete_session(token)
        return None
    account = get_account(str(row["account"]))
    if not account or account["disabled"]:
        return None
    return account


def delete_session(token: str) -> None:
    if not token:
        return
    conn = connect()
    conn.execute("DELETE FROM sessions WHERE token = ?", (str(token),))
    conn.commit()
    conn.close()


def change_password(account_id: str, old_password: str, new_password: str) -> None:
    pwd = _check_password(new_password)
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    if not row:
        raise ValueError("没有这个账号")
    username = str(row["username"])
    old_ok = verify_password(str(old_password or ""), str(row["password_hash"]))
    casdoor_old_ok = False
    casdoor = _casdoor()
    if casdoor.installed():
        try:
            result = casdoor.verify_login(username, str(old_password or ""))
            casdoor_old_ok = str(result.get("status") or "") == "ok"
        except Exception:  # noqa: BLE001
            casdoor_old_ok = False
        if not old_ok and not casdoor_old_ok:
            raise ValueError("原密码不对")
        try:
            casdoor.ensure_provisioned()
            casdoor.set_password(username, pwd)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Casdoor 改密失败：{str(exc)[:160]}") from exc
    elif not old_ok:
        raise ValueError("原密码不对")
    conn = connect()
    conn.execute("UPDATE accounts SET password_hash = ? WHERE id = ?", (hash_password(pwd), account_id))
    conn.commit()
    conn.close()


def reset_password(account_id: str, new_password: str) -> None:
    pwd = _check_password(new_password)
    conn = connect()
    row = conn.execute("SELECT id, username FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    if not row:
        raise ValueError("没有这个账号")
    username = str(row["username"])
    casdoor = _casdoor()
    if casdoor.installed():
        try:
            casdoor.ensure_provisioned()
            if not casdoor.get_user(username):
                casdoor.create_user(username, pwd, "user")
            else:
                casdoor.set_password(username, pwd)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Casdoor 重置密码失败：{str(exc)[:160]}") from exc
    conn = connect()
    conn.execute("UPDATE accounts SET password_hash = ? WHERE id = ?", (hash_password(pwd), account_id))
    conn.execute("DELETE FROM sessions WHERE account = ?", (account_id,))
    conn.commit()
    conn.close()


def set_disabled(account_id: str, disabled: bool) -> dict[str, Any]:
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if not row:
        conn.close()
        raise ValueError("没有这个账号")
    if disabled and row["role"] == "admin":
        admins = conn.execute(
            "SELECT COUNT(*) AS n FROM accounts WHERE role = 'admin' AND disabled = 0 AND id != ?",
            (account_id,),
        ).fetchone()["n"]
        if int(admins) == 0:
            conn.close()
            raise ValueError("至少要保留一个可用的管理员账号")
    username = str(row["username"])
    casdoor = _casdoor()
    if casdoor.installed():
        try:
            casdoor.ensure_provisioned()
            if not casdoor.get_user(username):
                raise RuntimeError("Casdoor 里没有这个账号")
            casdoor.set_disabled(username, bool(disabled))
        except Exception as exc:  # noqa: BLE001
            conn.close()
            raise ValueError(f"Casdoor 停用/启用账号失败：{str(exc)[:160]}") from exc
    conn.execute("UPDATE accounts SET disabled = ? WHERE id = ?", (1 if disabled else 0, account_id))
    if disabled:
        conn.execute("DELETE FROM sessions WHERE account = ?", (account_id,))
    conn.commit()
    updated = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    return _public(updated)
