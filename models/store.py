from __future__ import annotations

import json
import os
from copy import deepcopy
from typing import Any

from app.paths import EXAMPLE_MODELS, LOCAL_MODELS, SETTINGS, ensure_dirs
from models.catalog import PROVIDERS, catalog_models


ENV_KEYS = {
    "unicom": ["UNI_ROUTER_API_KEY", "UNICOM_API_KEY"],
    "volcengine": ["ARK_API_KEY", "VOLCENGINE_API_KEY"],
    "deepseek": ["DEEPSEEK_API_KEY"],
    "vidu": ["VIDU_API_KEY"],
    "openai": ["OPENAI_API_KEY"],
    "anthropic": ["ANTHROPIC_API_KEY"],
    "google": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
}


def _empty_local() -> dict[str, Any]:
    return {
        "providers": {
            p["id"]: {"keys": [], "enabled": True, "base_url": p["base_url"]}
            for p in PROVIDERS
        }
    }


def load_local() -> dict[str, Any]:
    ensure_dirs()
    data = _empty_local()
    if LOCAL_MODELS.exists():
        raw = json.loads(LOCAL_MODELS.read_text(encoding="utf-8"))
        for pid, cfg in (raw.get("providers") or {}).items():
            data["providers"].setdefault(pid, {"keys": [], "enabled": True, "base_url": ""})
            data["providers"][pid].update(cfg)
    for pid, names in ENV_KEYS.items():
        keys = data["providers"].setdefault(pid, {"keys": [], "enabled": True}).setdefault("keys", [])
        for name in names:
            value = os.environ.get(name, "").strip()
            if value and value not in keys:
                keys.append(value)
    return data


def save_local(data: dict[str, Any]) -> None:
    ensure_dirs()
    LOCAL_MODELS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_example() -> None:
    ensure_dirs()
    example = {
        "providers": {
            p["id"]: {"name": p["name"], "base_url": p["base_url"], "keys": [], "enabled": True}
            for p in PROVIDERS
        },
        "models": [{"id": m["id"], "provider": m["provider"], "call_id": m["call_id"]} for m in catalog_models()],
    }
    EXAMPLE_MODELS.write_text(json.dumps(example, ensure_ascii=False, indent=2), encoding="utf-8")


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:3] + "*" * (len(key) - 6) + key[-3:]


def public_config() -> dict[str, Any]:
    local = load_local()
    providers = []
    for spec in PROVIDERS:
        cfg = local["providers"].get(spec["id"], {})
        keys = cfg.get("keys") or []
        providers.append(
            {
                **spec,
                "enabled": cfg.get("enabled", True),
                "base_url": cfg.get("base_url") or spec["base_url"],
                "key_count": len(keys),
                "keys_masked": [mask_key(k) for k in keys],
                "has_key": bool(keys),
            }
        )
    return {"providers": providers, "models": catalog_models()}


def provider_keys(provider_id: str) -> list[str]:
    local = load_local()
    cfg = local["providers"].get(provider_id) or {}
    if not cfg.get("enabled", True):
        return []
    return list(cfg.get("keys") or [])


def provider_base(provider_id: str) -> str:
    local = load_local()
    cfg = local["providers"].get(provider_id) or {}
    spec = next(p for p in PROVIDERS if p["id"] == provider_id)
    return cfg.get("base_url") or spec["base_url"]


def load_settings() -> dict[str, Any]:
    ensure_dirs()
    default = {
        "language": "zh-CN",
        "watermark_text": "",
        "watermark_image": "",
        "output_dir": "outputs",
        "cost_limit": None,
    }
    if SETTINGS.exists():
        default.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    return default


def save_settings(data: dict[str, Any]) -> dict[str, Any]:
    current = load_settings()
    current.update(data)
    SETTINGS.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


VISION_BLOCKED = {"deepseek-v4-pro"}


def pick_vision_models(tier: str) -> list[dict[str, Any]]:
    ranked = pick_models("看图", tier)
    return [m for m in ranked if m.get("id") not in VISION_BLOCKED and m.get("call_id") not in VISION_BLOCKED]


def pick_models(capability: str, tier: str) -> list[dict[str, Any]]:
    models = [m for m in catalog_models() if capability in m["capabilities"] and m.get("enabled", True)]
    local = load_local()

    def enabled(m: dict[str, Any]) -> bool:
        cfg = local["providers"].get(m["provider"]) or {}
        return cfg.get("enabled", True) and m.get("enabled", True)

    models = [m for m in models if enabled(m)]
    preferred_tier = [m for m in models if tier in (m.get("tiers") or []) or "待核对" in (m.get("tiers") or [])]
    pool = preferred_tier or models

    def rank(m: dict[str, Any]) -> tuple[int, int, int]:
        provider_rank = 0 if m["provider"] == "unicom" else (1 if m["provider"] in {"volcengine", "deepseek", "vidu"} else 2)
        pending = 1 if "待核对" in (m.get("tiers") or []) else 0
        has_key = 0 if provider_keys(m["provider"]) else 1
        return (has_key, provider_rank, pending)

    return sorted(pool, key=rank)
