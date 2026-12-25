"""千幕本机账号与会话。

需求以 Casdoor 负责账号权限；本机尚未安装 Casdoor 服务，这里先用标准库实现一套最小可用的
本机账号体系：首个管理员沿用 `local` 账号键以保留已有作品，后续账号各自独立目录与数据；
密码用 PBKDF2 加盐哈希存储，会话存在 SQLite，以 HttpOnly Cookie 维持登录。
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
    conn.commit()
    conn.close()


def _public(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "username": str(row["username"]),
        "role": str(row["role"]),
        "disabled": bool(row["disabled"]),
        "created_at": str(row["created_at"]),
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
        raise ValueError("角色只能是管理员或普通用户")
    aid = account_id or f"u-{uuid.uuid4().hex[:8]}"
    conn = connect()
    try:
        exists = conn.execute("SELECT id FROM accounts WHERE username = ?", (name,)).fetchone()
        if exists:
            raise ValueError("这个账号名已经存在")
        conn.execute(
            "INSERT INTO accounts (id, username, password_hash, role, disabled, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (aid, name, hash_password(pwd), role_value, now()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM accounts WHERE id = ?", (aid,)).fetchone()
    finally:
        conn.close()
    return _public(row)


def authenticate(username: str, password: str) -> dict[str, Any] | None:
    init_auth()
    conn = connect()
    row = conn.execute("SELECT * FROM accounts WHERE username = ?", (str(username or "").strip(),)).fetchone()
    conn.close()
    if not row or row["disabled"]:
        return None
    if not verify_password(str(password or ""), str(row["password_hash"])):
        return None
    return _public(row)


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
    if not row:
        conn.close()
        raise ValueError("没有这个账号")
    if not verify_password(str(old_password or ""), str(row["password_hash"])):
        conn.close()
        raise ValueError("原密码不对")
    conn.execute("UPDATE accounts SET password_hash = ? WHERE id = ?", (hash_password(pwd), account_id))
    conn.commit()
    conn.close()


def reset_password(account_id: str, new_password: str) -> None:
    pwd = _check_password(new_password)
    conn = connect()
    row = conn.execute("SELECT id FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if not row:
        conn.close()
        raise ValueError("没有这个账号")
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
    conn.execute("UPDATE accounts SET disabled = ? WHERE id = ?", (1 if disabled else 0, account_id))
    if disabled:
        conn.execute("DELETE FROM sessions WHERE account = ?", (account_id,))
    conn.commit()
    updated = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    return _public(updated)
