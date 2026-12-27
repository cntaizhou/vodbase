from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from app.paths import DB_PATH, ensure_dirs
from app.runtime_ctx import current_account, current_source

SHANGHAI = timezone(timedelta(hours=8))


def now() -> str:
    return datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = connect()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            subtype TEXT NOT NULL,
            status TEXT NOT NULL,
            step TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            payload TEXT NOT NULL,
            account TEXT NOT NULL DEFAULT 'local'
        );
        CREATE TABLE IF NOT EXISTS usage_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT,
            provider TEXT,
            model TEXT,
            capability TEXT,
            tier TEXT,
            stage TEXT,
            key_mask TEXT,
            elapsed_ms INTEGER,
            ok INTEGER,
            detail TEXT,
            tokens_in INTEGER NOT NULL DEFAULT 0,
            tokens_out INTEGER NOT NULL DEFAULT 0,
            seconds REAL NOT NULL DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS conversations (
            project_id TEXT PRIMARY KEY,
            messages TEXT NOT NULL,
            draft TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS op_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT,
            account TEXT NOT NULL,
            actor TEXT NOT NULL,
            source TEXT NOT NULL,
            action TEXT NOT NULL,
            reason TEXT,
            target TEXT,
            detail TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account TEXT NOT NULL,
            pattern TEXT NOT NULL,
            count INTEGER NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(account, pattern)
        );
        CREATE TABLE IF NOT EXISTS style_templates (
            id TEXT PRIMARY KEY,
            account TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS vision_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT NOT NULL,
            shot_id TEXT,
            stage TEXT NOT NULL,
            round_no INTEGER NOT NULL,
            ok INTEGER NOT NULL,
            skipped INTEGER NOT NULL,
            model TEXT,
            summary TEXT,
            detail TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account TEXT NOT NULL,
            project_id TEXT,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT,
            target TEXT,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS trash (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            subtype TEXT NOT NULL,
            status TEXT NOT NULL,
            step TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            payload TEXT NOT NULL,
            account TEXT NOT NULL DEFAULT 'local',
            deleted_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    cols = {item[1] for item in conn.execute("PRAGMA table_info(projects)").fetchall()}
    if "account" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN account TEXT NOT NULL DEFAULT 'local'")
        conn.commit()
    usage_cols = {item[1] for item in conn.execute("PRAGMA table_info(usage_log)").fetchall()}
    for col, ddl in (
        ("tokens_in", "ALTER TABLE usage_log ADD COLUMN tokens_in INTEGER NOT NULL DEFAULT 0"),
        ("tokens_out", "ALTER TABLE usage_log ADD COLUMN tokens_out INTEGER NOT NULL DEFAULT 0"),
        ("seconds", "ALTER TABLE usage_log ADD COLUMN seconds REAL NOT NULL DEFAULT 0"),
    ):
        if col not in usage_cols:
            conn.execute(ddl)
            conn.commit()
    conn.close()


def save_project(row: dict[str, Any]) -> None:
    data = dict(row)
    data.setdefault("account", current_account())
    conn = connect()
    conn.execute(
        """
        INSERT INTO projects(id, name, kind, subtype, status, step, created_at, updated_at, payload, account)
        VALUES(:id, :name, :kind, :subtype, :status, :step, :created_at, :updated_at, :payload, :account)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            status=excluded.status,
            step=excluded.step,
            updated_at=excluded.updated_at,
            payload=excluded.payload,
            account=COALESCE(projects.account, excluded.account)
        """,
        data,
    )
    conn.commit()
    conn.close()


def get_project(pid: str) -> dict[str, Any] | None:
    conn = connect()
    cur = conn.execute("SELECT * FROM projects WHERE id=?", (pid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    data["payload"] = json.loads(data["payload"])
    return data


def list_projects(account: str | None = None) -> list[dict[str, Any]]:
    conn = connect()
    if account:
        rows = conn.execute(
            "SELECT id, name, kind, subtype, status, step, created_at, updated_at, account FROM projects WHERE account=? ORDER BY updated_at DESC",
            (account,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, name, kind, subtype, status, step, created_at, updated_at, account FROM projects ORDER BY updated_at DESC"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


ACCOUNT = "local"


def load_conversation(project_id: str) -> dict[str, Any]:
    conn = connect()
    cur = conn.execute("SELECT messages, draft, updated_at FROM conversations WHERE project_id=?", (project_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return {"project_id": project_id, "messages": [], "draft": {}, "updated_at": ""}
    return {
        "project_id": project_id,
        "messages": json.loads(row["messages"] or "[]"),
        "draft": json.loads(row["draft"] or "{}"),
        "updated_at": row["updated_at"],
    }


def save_conversation(project_id: str, messages: list[dict[str, Any]], draft: dict[str, Any] | None = None) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO conversations(project_id, messages, draft, updated_at)
        VALUES(?, ?, ?, ?)
        ON CONFLICT(project_id) DO UPDATE SET
            messages=excluded.messages,
            draft=excluded.draft,
            updated_at=excluded.updated_at
        """,
        (project_id, json.dumps(messages, ensure_ascii=False), json.dumps(draft or {}, ensure_ascii=False), now()),
    )
    conn.commit()
    conn.close()


def log_op(
    *,
    project_id: str = "",
    account: str = "",
    actor: str = "陈景天",
    source: str = "",
    action: str,
    reason: str = "",
    target: str = "",
    detail: str = "",
) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO op_log(project_id, account, actor, source, action, reason, target, detail, created_at)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (project_id, account or current_account(), actor, source or current_source(), action, reason, target, detail[:800], now()),
    )
    conn.commit()
    conn.close()


def list_ops(
    project_id: str = "",
    limit: int = 40,
    offset: int = 0,
    action: str = "",
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if project_id:
        clauses.append("project_id=?")
        params.append(project_id)
    if action:
        clauses.append("action LIKE ?")
        params.append(f"%{action}%")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = connect()
    rows = conn.execute(
        f"SELECT * FROM op_log {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        (*params, max(1, min(int(limit), 500)), max(0, int(offset))),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def count_ops(project_id: str = "", action: str = "") -> int:
    clauses: list[str] = []
    params: list[Any] = []
    if project_id:
        clauses.append("project_id=?")
        params.append(project_id)
    if action:
        clauses.append("action LIKE ?")
        params.append(f"%{action}%")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = connect()
    row = conn.execute(f"SELECT COUNT(*) AS n FROM op_log {where}", tuple(params)).fetchone()
    conn.close()
    return int(row["n"] or 0) if row else 0


def bump_habit(account: str, pattern: str, note: str = "") -> dict[str, Any]:
    conn = connect()
    stamp = now()
    conn.execute(
        """
        INSERT INTO habits(account, pattern, count, note, created_at, updated_at)
        VALUES(?, ?, 1, ?, ?, ?)
        ON CONFLICT(account, pattern) DO UPDATE SET
            count=habits.count + 1,
            note=CASE WHEN excluded.note != '' THEN excluded.note ELSE habits.note END,
            updated_at=excluded.updated_at
        """,
        (account, pattern, note, stamp, stamp),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM habits WHERE account=? AND pattern=?",
        (account, pattern),
    ).fetchone()
    conn.close()
    return dict(row) if row else {}


def _production_habit(pattern: str) -> bool:
    compact = "".join((pattern or "").split())
    skip = {
        "能做什么",
        "有哪些功能",
        "能力清单",
        "会什么",
        "就按这个做",
        "按这个做",
        "开始做",
        "开始生成",
        "往下做",
        "继续做完",
        "确认",
        "确认剧本",
        "确认预览",
        "确认成片",
        "确认校对",
        "停",
        "停止",
        "继续",
        "习惯",
    }
    need = ("纸面", "素面", "素净", "保持", "旁白", "字幕", "不要出字", "横屏", "竖屏", "不要加", "必须", "别出字", "空白纸", "不要出现", "不要印字")
    question = ("什么", "吗", "呢", "为什么", "怎么", "怎样", "如何", "附图", "看图", "说明画面", "画面里有", "只根据")
    if compact in skip or compact.startswith("确认") or "能做什么" in compact or "就按这个做" in compact or "按这个做" in compact:
        return False
    if any(word in compact for word in question):
        return False
    return any(word in compact for word in need)


def list_habits(account: str = ACCOUNT) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM habits WHERE account=? AND count>=2 ORDER BY updated_at DESC",
        (account,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows if _production_habit(str(row["pattern"] or ""))]


def save_habit(habit_id: int, note: str, account: str = ACCOUNT) -> dict[str, Any] | None:
    conn = connect()
    conn.execute(
        "UPDATE habits SET note=?, updated_at=? WHERE id=? AND account=?",
        (note, now(), habit_id, account),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM habits WHERE id=? AND account=?", (habit_id, account)).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_habit(habit_id: int, account: str = ACCOUNT) -> None:
    conn = connect()
    conn.execute("DELETE FROM habits WHERE id=? AND account=?", (habit_id, account))
    conn.commit()
    conn.close()


def log_vision_review(**kwargs: Any) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO vision_reviews(project_id, shot_id, stage, round_no, ok, skipped, model, summary, detail, created_at)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            kwargs.get("project_id"),
            kwargs.get("shot_id") or "",
            kwargs.get("stage") or "",
            int(kwargs.get("round_no") or 0),
            1 if kwargs.get("ok") else 0,
            1 if kwargs.get("skipped") else 0,
            kwargs.get("model") or "",
            kwargs.get("summary") or "",
            json.dumps(kwargs.get("detail") or {}, ensure_ascii=False)[:4000],
            now(),
        ),
    )
    conn.commit()
    conn.close()


def list_vision_reviews(project_id: str, limit: int = 80) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM vision_reviews WHERE project_id=? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    ).fetchall()
    conn.close()
    out = []
    for row in rows:
        item = dict(row)
        try:
            item["detail"] = json.loads(item.get("detail") or "{}")
        except json.JSONDecodeError:
            item["detail"] = {}
        out.append(item)
    return out


def add_notification(
    *,
    kind: str,
    title: str,
    body: str = "",
    target: str = "",
    project_id: str = "",
    account: str = "",
) -> dict[str, Any]:
    conn = connect()
    cur = conn.execute(
        """
        INSERT INTO notifications(account, project_id, kind, title, body, target, is_read, created_at)
        VALUES(?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (account or current_account(), project_id, kind, title[:120], body[:400], target[:80], now()),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM notifications WHERE id=?", (new_id,)).fetchone()
    conn.close()
    return dict(row) if row else {}


def list_notifications(account: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
    wanted = account or current_account()
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM notifications WHERE account=? ORDER BY id DESC LIMIT ?",
        (wanted, limit),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def mark_notification_read(notification_id: int | None = None, account: str | None = None) -> None:
    wanted = account or current_account()
    conn = connect()
    if notification_id is None:
        conn.execute("UPDATE notifications SET is_read=1 WHERE account=?", (wanted,))
    else:
        conn.execute("UPDATE notifications SET is_read=1 WHERE id=? AND account=?", (notification_id, wanted))
    conn.commit()
    conn.close()


def delete_notification(notification_id: int, account: str | None = None) -> None:
    wanted = account or current_account()
    conn = connect()
    conn.execute("DELETE FROM notifications WHERE id=? AND account=?", (notification_id, wanted))
    conn.commit()
    conn.close()


def move_project_to_trash(pid: str) -> dict[str, Any]:
    row = get_project(pid)
    if not row:
        raise KeyError(pid)
    payload = row.get("payload")
    payload_text = payload if isinstance(payload, str) else json.dumps(payload or {}, ensure_ascii=False)
    deleted_at = now()
    conn = connect()
    conn.execute(
        """
        INSERT OR REPLACE INTO trash(id, name, kind, subtype, status, step, created_at, updated_at, payload, account, deleted_at)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            pid,
            row.get("name") or pid,
            row.get("kind") or "promo",
            row.get("subtype") or "",
            row.get("status") or "",
            row.get("step") or "",
            row.get("created_at") or deleted_at,
            row.get("updated_at") or deleted_at,
            payload_text,
            row.get("account") or current_account(),
            deleted_at,
        ),
    )
    conn.execute("DELETE FROM projects WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return {"id": pid, "name": row.get("name") or pid, "deleted_at": deleted_at}


def list_trash(account: str | None = None) -> list[dict[str, Any]]:
    wanted = account if account is not None else current_account()
    conn = connect()
    rows = conn.execute(
        "SELECT id, name, kind, subtype, status, step, created_at, updated_at, account, deleted_at FROM trash WHERE account=? ORDER BY deleted_at DESC",
        (wanted,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def restore_project_from_trash(pid: str) -> dict[str, Any]:
    conn = connect()
    row = conn.execute("SELECT * FROM trash WHERE id=?", (pid,)).fetchone()
    if not row:
        conn.close()
        raise KeyError(pid)
    item = dict(row)
    conn.execute(
        """
        INSERT OR REPLACE INTO projects(id, name, kind, subtype, status, step, created_at, updated_at, payload, account)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item["id"],
            item.get("name") or item["id"],
            item.get("kind") or "promo",
            item.get("subtype") or "",
            item.get("status") or "",
            item.get("step") or "",
            item.get("created_at") or now(),
            item.get("updated_at") or now(),
            item.get("payload") or "{}",
            item.get("account") or current_account(),
        ),
    )
    conn.execute("DELETE FROM trash WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return item


def delete_trash(pid: str) -> bool:
    conn = connect()
    cur = conn.execute("DELETE FROM trash WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def log_usage(**kwargs: Any) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO usage_log(project_id, provider, model, capability, tier, stage, key_mask, elapsed_ms, ok, detail, tokens_in, tokens_out, seconds, created_at)
        VALUES(:project_id, :provider, :model, :capability, :tier, :stage, :key_mask, :elapsed_ms, :ok, :detail, :tokens_in, :tokens_out, :seconds, :created_at)
        """,
        {
            "project_id": kwargs.get("project_id"),
            "provider": kwargs.get("provider"),
            "model": kwargs.get("model"),
            "capability": kwargs.get("capability"),
            "tier": kwargs.get("tier"),
            "stage": kwargs.get("stage"),
            "key_mask": kwargs.get("key_mask"),
            "elapsed_ms": kwargs.get("elapsed_ms") or 0,
            "ok": 1 if kwargs.get("ok") else 0,
            "detail": kwargs.get("detail") or "",
            "tokens_in": int(kwargs.get("tokens_in") or 0),
            "tokens_out": int(kwargs.get("tokens_out") or 0),
            "seconds": float(kwargs.get("seconds") or 0),
            "created_at": now(),
        },
    )
    conn.commit()
    conn.close()
