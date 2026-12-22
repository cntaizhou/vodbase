from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from app.paths import DB_PATH, ensure_dirs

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
            payload TEXT NOT NULL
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
            created_at TEXT
        );
        """
    )
    conn.commit()
    conn.close()


def save_project(row: dict[str, Any]) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO projects(id, name, kind, subtype, status, step, created_at, updated_at, payload)
        VALUES(:id, :name, :kind, :subtype, :status, :step, :created_at, :updated_at, :payload)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            status=excluded.status,
            step=excluded.step,
            updated_at=excluded.updated_at,
            payload=excluded.payload
        """,
        row,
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


def list_projects() -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute("SELECT id, name, kind, subtype, status, step, created_at, updated_at FROM projects ORDER BY updated_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def log_usage(**kwargs: Any) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO usage_log(project_id, provider, model, capability, tier, stage, key_mask, elapsed_ms, ok, detail, created_at)
        VALUES(:project_id, :provider, :model, :capability, :tier, :stage, :key_mask, :elapsed_ms, :ok, :detail, :created_at)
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
            "created_at": now(),
        },
    )
    conn.commit()
    conn.close()
