from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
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
        },
        "models": {},
        "custom_models": [],
        "deleted_models": [],
        "deleted_providers": [],
    }


def _load_raw_local() -> dict[str, Any]:
    """只读本机 models.local.json，不合并环境变量里的密钥，避免把环境密钥写回文件。"""
    ensure_dirs()
    data = _empty_local()
    if LOCAL_MODELS.exists():
        try:
            raw = json.loads(LOCAL_MODELS.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            raw = {}
        if isinstance(raw, dict):
            for pid, cfg in (raw.get("providers") or {}).items():
                if pid not in data["providers"]:
                    data["providers"][pid] = {"keys": [], "enabled": True, "base_url": ""}
                if isinstance(cfg, dict):
                    clean = {key: value for key, value in cfg.items() if key in {"keys", "enabled", "base_url", "name", "deleted"}}
                    if not isinstance(clean.get("keys"), list):
                        clean["keys"] = []
                    data["providers"][pid].update(clean)
            if isinstance(raw.get("models"), dict):
                data["models"].update(raw["models"])
            if isinstance(raw.get("custom_models"), list):
                data["custom_models"] = [item for item in raw["custom_models"] if isinstance(item, dict)]
            if isinstance(raw.get("deleted_models"), list):
                data["deleted_models"] = [str(item) for item in raw["deleted_models"]]
            if isinstance(raw.get("deleted_providers"), list):
                data["deleted_providers"] = [str(item) for item in raw["deleted_providers"]]
    return data


def _write_raw_local(data: dict[str, Any]) -> None:
    ensure_dirs()
    payload = {
        "providers": data.get("providers") or {},
        "models": data.get("models") if isinstance(data.get("models"), dict) else {},
        "custom_models": data.get("custom_models") or [],
        "deleted_models": data.get("deleted_models") or [],
        "deleted_providers": data.get("deleted_providers") or [],
    }
    LOCAL_MODELS.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_local() -> dict[str, Any]:
    data = _load_raw_local()
    for pid, names in ENV_KEYS.items():
        keys = data["providers"].setdefault(pid, {"keys": [], "enabled": True}).setdefault("keys", [])
        for name in names:
            value = os.environ.get(name, "").strip()
            if value and value not in keys:
                keys.append(value)
    return data


def save_local(data: dict[str, Any]) -> None:
    _write_raw_local(data)


def effective_models() -> list[dict[str, Any]]:
    """预置模型加上本机配置覆盖、自定义模型，去掉已删除模型。"""
    local = load_local()
    overrides = local.get("models") or {}
    deleted = set(local.get("deleted_models") or [])
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in catalog_models():
        if item["id"] in deleted:
            continue
        row = dict(item)
        patch = overrides.get(item["id"]) or {}
        if isinstance(patch, dict):
            row.update({key: value for key, value in patch.items() if key != "id"})
        out.append(row)
        seen.add(str(row["id"]))
    for item in local.get("custom_models") or []:
        mid = str(item.get("id") or "").strip()
        if not mid or mid in deleted or mid in seen:
            continue
        row = dict(item)
        row.setdefault("price", "待核对")
        row.setdefault("price_source", "")
        row.setdefault("checked", "")
        row.setdefault("enabled", True)
        row.setdefault("capabilities", [])
        row.setdefault("tiers", ["试看档", "成片档"])
        row["custom"] = True
        out.append(row)
        seen.add(mid)
    return out


CAPABILITY_GROUPS = ("文本", "图片", "视频", "语音", "向量", "3D", "翻译")


def capability_group(capabilities: list[str]) -> str:
    joined = " ".join(str(item) for item in (capabilities or []))
    if "翻译" in joined:
        return "翻译"
    if "3D" in joined:
        return "3D"
    if "向量" in joined:
        return "向量"
    if "视频" in joined:
        return "视频"
    if "语音" in joined:
        return "语音"
    if "图片" in joined or "看图" in joined:
        return "图片"
    return "文本"


MODEL_FIELDS = (
    "name",
    "provider",
    "call_id",
    "capabilities",
    "tiers",
    "summary",
    "strengths",
    "price",
    "price_source",
    "checked",
    "enabled",
    "official",
)


def _clean_model_fields(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in MODEL_FIELDS:
        if key not in data:
            continue
        value = data[key]
        if key == "enabled":
            out[key] = bool(value)
        elif key in {"capabilities", "tiers"}:
            if isinstance(value, str):
                items = [part.strip() for part in value.replace("，", ",").split(",")]
            elif isinstance(value, list):
                items = [str(part).strip() for part in value]
            else:
                items = []
            out[key] = [item for item in items if item]
        else:
            out[key] = str(value or "").strip()
    return out


def save_provider(provider_id: str, data: dict[str, Any]) -> dict[str, Any]:
    local = _load_raw_local()
    known = {p["id"]: p for p in PROVIDERS}
    if provider_id not in known:
        raise ValueError("没有这个服务商")
    cfg = local["providers"].setdefault(provider_id, {"keys": [], "enabled": True, "base_url": ""})
    if "base_url" in data:
        base = str(data.get("base_url") or "").strip()
        if base and not (base.startswith("http://") or base.startswith("https://")):
            raise ValueError("服务商地址要以 http:// 或 https:// 开头")
        cfg["base_url"] = base or known[provider_id]["base_url"]
    if "name" in data:
        cfg["name"] = str(data.get("name") or "").strip()
    if "enabled" in data:
        cfg["enabled"] = bool(data.get("enabled"))
    if provider_id in local.get("deleted_providers", []):
        local["deleted_providers"] = [item for item in local["deleted_providers"] if item != provider_id]
    cfg.pop("deleted", None)
    payload = {"providers": local["providers"]}
    for key in ("models", "custom_models", "deleted_models", "deleted_providers"):
        if key in local and not (key == "models" and not isinstance(local.get(key), dict)):
            payload[key] = local[key]
    _write_raw_local(payload)
    return public_config()


def delete_provider(provider_id: str) -> dict[str, Any]:
    local = _load_raw_local()
    known = {p["id"]: p for p in PROVIDERS}
    if provider_id not in known:
        raise ValueError("没有这个服务商")
    cfg = local["providers"].setdefault(provider_id, {"keys": [], "enabled": False, "base_url": known[provider_id]["base_url"]})
    cfg["keys"] = []
    cfg["enabled"] = False
    cfg["deleted"] = True
    deleted = list(local.get("deleted_providers") or [])
    if provider_id not in deleted:
        deleted.append(provider_id)
    local["deleted_providers"] = deleted
    payload = {"providers": local["providers"], "models": local.get("models") or {}, "custom_models": local.get("custom_models") or [], "deleted_models": local.get("deleted_models") or [], "deleted_providers": deleted}
    _write_raw_local(payload)
    return public_config()


def add_provider_key(provider_id: str, key: str) -> dict[str, Any]:
    local = _load_raw_local()
    known = {p["id"]: p for p in PROVIDERS}
    if provider_id not in known:
        raise ValueError("没有这个服务商")
    value = str(key or "").strip()
    if not value:
        raise ValueError("密钥不能为空")
    cfg = local["providers"].setdefault(provider_id, {"keys": [], "enabled": True, "base_url": known[provider_id]["base_url"]})
    keys = cfg.setdefault("keys", [])
    if value not in keys:
        keys.append(value)
    if provider_id in (local.get("deleted_providers") or []):
        local["deleted_providers"] = [item for item in local["deleted_providers"] if item != provider_id]
        cfg.pop("deleted", None)
    payload = {"providers": local["providers"], "models": local.get("models") or {}, "custom_models": local.get("custom_models") or [], "deleted_models": local.get("deleted_models") or [], "deleted_providers": local.get("deleted_providers") or []}
    _write_raw_local(payload)
    return public_config()


def remove_provider_key(provider_id: str, index: int) -> dict[str, Any]:
    local = _load_raw_local()
    cfg = local["providers"].get(provider_id)
    if not isinstance(cfg, dict):
        raise ValueError("没有这个服务商")
    keys = list(cfg.get("keys") or [])
    if index < 0 or index >= len(keys):
        raise ValueError("没有这个密钥")
    keys.pop(index)
    cfg["keys"] = keys
    payload = {"providers": local["providers"], "models": local.get("models") or {}, "custom_models": local.get("custom_models") or [], "deleted_models": local.get("deleted_models") or [], "deleted_providers": local.get("deleted_providers") or []}
    _write_raw_local(payload)
    return public_config()


def save_model(model_id: str, data: dict[str, Any]) -> dict[str, Any]:
    local = _load_raw_local()
    clean = _clean_model_fields(data)
    if not clean and "enabled" not in data:
        raise ValueError("没有要保存的内容")
    custom = list(local.get("custom_models") or [])
    target = next((item for item in custom if str(item.get("id")) == model_id), None)
    known_ids = {item["id"] for item in catalog_models()}
    if target is None and model_id not in known_ids:
        raise ValueError("没有这个模型")
    if target is not None:
        target.update(clean)
        local["custom_models"] = custom
    else:
        overrides = dict(local.get("models") or {})
        row = dict(overrides.get(model_id) or {})
        row.update(clean)
        overrides[model_id] = row
        local["models"] = overrides
    payload = {"providers": local["providers"], "models": local.get("models") or {}, "custom_models": local.get("custom_models") or [], "deleted_models": local.get("deleted_models") or [], "deleted_providers": local.get("deleted_providers") or []}
    _write_raw_local(payload)
    return public_config()


def add_model(data: dict[str, Any]) -> dict[str, Any]:
    local = _load_raw_local()
    clean = _clean_model_fields(data)
    mid = str(data.get("id") or "").strip()
    if not mid:
        raise ValueError("模型 ID 不能为空")
    if not clean.get("name"):
        clean["name"] = mid
    if not clean.get("provider"):
        clean["provider"] = PROVIDERS[0]["id"]
    known_ids = {item["id"] for item in catalog_models()} | {str(item.get("id")) for item in (local.get("custom_models") or [])}
    if mid in known_ids:
        raise ValueError("这个模型 ID 已经存在")
    row = {"id": mid, **clean}
    row.setdefault("call_id", mid)
    row.setdefault("capabilities", [])
    row.setdefault("tiers", ["试看档", "成片档"])
    row.setdefault("enabled", True)
    row.setdefault("price", "待核对")
    row.setdefault("price_source", "")
    row.setdefault("checked", "")
    custom = list(local.get("custom_models") or [])
    custom.append(row)
    local["custom_models"] = custom
    payload = {"providers": local["providers"], "models": local.get("models") or {}, "custom_models": custom, "deleted_models": local.get("deleted_models") or [], "deleted_providers": local.get("deleted_providers") or []}
    _write_raw_local(payload)
    return public_config()


def delete_model(model_id: str) -> dict[str, Any]:
    local = _load_raw_local()
    custom = list(local.get("custom_models") or [])
    remaining = [item for item in custom if str(item.get("id")) != model_id]
    known_ids = {item["id"] for item in catalog_models()}
    deleted = list(local.get("deleted_models") or [])
    if len(remaining) != len(custom):
        local["custom_models"] = remaining
    elif model_id in known_ids:
        if model_id not in deleted:
            deleted.append(model_id)
        local["deleted_models"] = deleted
    else:
        raise ValueError("没有这个模型")
    payload = {"providers": local["providers"], "models": local.get("models") or {}, "custom_models": local.get("custom_models") or [], "deleted_models": local.get("deleted_models") or [], "deleted_providers": local.get("deleted_providers") or []}
    _write_raw_local(payload)
    return public_config()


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
    deleted_providers = set(local.get("deleted_providers") or [])
    for spec in PROVIDERS:
        cfg = local["providers"].get(spec["id"], {})
        keys = cfg.get("keys") or []
        provider_id = spec["id"]
        providers.append(
            {
                **spec,
                "name": str(cfg.get("name") or spec["name"]),
                "enabled": bool(cfg.get("enabled", True)) and provider_id not in deleted_providers,
                "base_url": cfg.get("base_url") or spec["base_url"],
                "key_count": len(keys),
                "keys_masked": [mask_key(k) for k in keys],
                "has_key": bool(keys),
                "deleted": provider_id in deleted_providers,
            }
        )
    models = effective_models()
    for item in models:
        item["group"] = capability_group(item.get("capabilities") or [])
    usable_providers = {p["id"] for p in providers if p.get("enabled") and p.get("has_key") and not p.get("deleted")}
    usable_models = [
        item
        for item in models
        if item.get("enabled", True) and item.get("provider") in usable_providers
    ]
    usable_text = [item for item in usable_models if "文本推理" in (item.get("capabilities") or [])]
    return {
        "providers": providers,
        "models": models,
        "capability_groups": list(CAPABILITY_GROUPS),
        "usable_providers": sorted(usable_providers),
        "usable_models": len(usable_models),
        "usable_text_models": len(usable_text),
        "tier_defaults": tier_defaults(),
        "note": "模型和服务商的修改只保存在本机 config/models.local.json。界面只显示密钥掩码。",
    }


def tier_defaults() -> list[dict[str, Any]]:
    """按能力分组给出试看档/成片档当前默认选用的模型。"""
    groups = [
        ("文本", "文本推理"),
        ("图片", "图片"),
        ("视频", "视频"),
        ("语音", "语音"),
        ("向量", "向量"),
        ("3D", "3D"),
        ("翻译", "翻译"),
    ]
    rows = []
    for group, cap in groups:
        row: dict[str, Any] = {"group": group, "capability": cap, "preview": None, "final": None}
        for tier, key in (("试看档", "preview"), ("成片档", "final")):
            try:
                ranked = pick_models(cap, tier)
            except Exception:  # noqa: BLE001
                ranked = []
            if ranked:
                item = ranked[0]
                row[key] = {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "provider": item.get("provider"),
                    "call_id": item.get("call_id"),
                    "price": item.get("price"),
                }
        rows.append(row)
    return rows


def usable_stats() -> dict[str, int]:
    cfg = public_config()
    return {
        "usable_providers": len(cfg.get("usable_providers") or []),
        "usable_models": int(cfg.get("usable_models") or 0),
        "usable_text_models": int(cfg.get("usable_text_models") or 0),
    }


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


DEFAULT_PLATFORMS = ["16:9", "9:16", "1:1", "4:3", "3:4"]


def load_settings() -> dict[str, Any]:
    ensure_dirs()
    default = {
        "language": "zh-CN",
        "watermark_text": "",
        "watermark_image": "",
        "output_dir": "outputs",
        "default_aspect": "16:9",
        "default_platforms": list(DEFAULT_PLATFORMS),
        "trash_retention_days": 30,
        "cost_limit": None,
        "preferred_text_models": {"preview": "", "final": ""},
        "onboarding_done": False,
        "listen_host": "127.0.0.1",
    }
    if SETTINGS.exists():
        default.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    return default


def output_root() -> Any:
    """输出目录。默认开发目录下的 outputs/；自定义目录必须在开发目录内，避免写到开发目录以外。"""
    from app.paths import OUTPUTS, ROOT

    raw = str(load_settings().get("output_dir") or "outputs").strip().replace("\\", "/")
    if not raw:
        raw = "outputs"
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    try:
        resolved = candidate.resolve()
        root_resolved = ROOT.resolve()
        if resolved != root_resolved and root_resolved not in resolved.parents:
            resolved = OUTPUTS
    except Exception:  # noqa: BLE001
        resolved = OUTPUTS
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def output_rel(path: Path) -> str:
    """把输出文件路径写成相对开发目录的路径，供 /media 读取。"""
    from app.paths import ROOT

    try:
        return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except Exception:  # noqa: BLE001
        return str(path).replace("\\", "/")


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
    models = [m for m in effective_models() if capability in m["capabilities"] and m.get("enabled", True)]
    local = load_local()

    def enabled(m: dict[str, Any]) -> bool:
        cfg = local["providers"].get(m["provider"]) or {}
        return cfg.get("enabled", True) and m.get("enabled", True)

    models = [m for m in models if enabled(m)]
    preferred_tier = [m for m in models if tier in (m.get("tiers") or []) or "待核对" in (m.get("tiers") or [])]
    pool = preferred_tier or models

    # 首次设置引导里选定的文本模型优先用于对应档位；仍须启用、有密钥且能力匹配。
    if capability == "文本推理":
        try:
            pref = load_settings().get("preferred_text_models") or {}
        except Exception:  # noqa: BLE001
            pref = {}
        wanted = str(pref.get("preview" if tier == "试看档" else "final") or "").strip()
        if wanted:
            preferred = [m for m in models if m.get("id") == wanted]
            if preferred:
                rest = [m for m in pool if m.get("id") != wanted]
                pool = preferred + rest

    def rank(m: dict[str, Any]) -> tuple[int, int, int]:
        provider_rank = 0 if m["provider"] == "unicom" else (1 if m["provider"] in {"volcengine", "deepseek", "vidu"} else 2)
        pending = 1 if "待核对" in (m.get("tiers") or []) else 0
        has_key = 0 if provider_keys(m["provider"]) else 1
        return (has_key, provider_rank, pending)

    return sorted(pool, key=rank)
