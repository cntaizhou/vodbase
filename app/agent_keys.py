from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from app.paths import CONFIG, ensure_dirs

KEY_FILE = CONFIG / "agent.local.json"
SHANGHAI = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")


def _empty() -> dict[str, Any]:
    return {"keys": []}


def load_store() -> dict[str, Any]:
    ensure_dirs()
    if not KEY_FILE.exists():
        return _empty()
    try:
        data = json.loads(KEY_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    keys = data.get("keys")
    if not isinstance(keys, list):
        data["keys"] = []
    return data


def save_store(data: dict[str, Any]) -> None:
    ensure_dirs()
    KEY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _new_key() -> str:
    return secrets.token_urlsafe(32)


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:3] + "*" * (len(key) - 6) + key[-3:]


def ensure_account_key(account: str = "local") -> dict[str, Any]:
    data = load_store()
    for item in data.get("keys") or []:
        if str(item.get("account") or "") == account and str(item.get("key") or "").strip():
            return item
    item = {"account": account, "key": _new_key(), "created_at": _now()}
    data.setdefault("keys", []).append(item)
    save_store(data)
    return item


def regenerate_account_key(account: str = "local") -> dict[str, Any]:
    data = load_store()
    kept = [item for item in (data.get("keys") or []) if str(item.get("account") or "") != account]
    item = {"account": account, "key": _new_key(), "created_at": _now()}
    kept.append(item)
    data["keys"] = kept
    save_store(data)
    return item


def lookup_account(raw_key: str) -> str | None:
    value = (raw_key or "").strip()
    if not value:
        return None
    for item in load_store().get("keys") or []:
        stored = str(item.get("key") or "")
        if stored and len(stored) == len(value) and secrets.compare_digest(stored, value):
            account = str(item.get("account") or "").strip()
            return account or None
    return None


def public_key_info(account: str = "local") -> dict[str, Any]:
    item = ensure_account_key(account)
    return {
        "account": account,
        "has_key": True,
        "key_masked": mask_key(str(item.get("key") or "")),
        "key_file": "config/agent.local.json",
        "created_at": item.get("created_at") or "",
    }
