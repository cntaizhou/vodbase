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



# 流程里会用到模型的环节（默认模型设置页 + 一键生成选择模型都按这份清单）
STAGES: list[dict[str, Any]] = [
    {
        "key": "text",
        "capability": "文本推理",
        "group": "文本",
        "label": "文本推理",
        "desc": "策划稿、剧本、分镜、对话改稿与字幕 / 画面文字翻译",
        "note": "编剧、分镜和翻译都会优先用这里设的模型；不设时按档位与联通优先规则自动选。",
    },
    {
        "key": "vision",
        "capability": "看图",
        "group": "图片",
        "label": "看图校对",
        "desc": "检查静帧是否符合分镜和确认稿；排除 deepseek-v4-pro",
        "note": "看图校对不能关闭；这里只决定用哪个能看图的模型。",
    },
    {
        "key": "image",
        "capability": "图片",
        "group": "图片",
        "label": "出图",
        "desc": "分镜静帧、角色定妆参考与封面底图（当前只支持火山 Seedream 接口）",
        "note": "不设时试看档默认 Doubao-Seedream-5.0-flash，成片档默认 Doubao-Seedream-5.5。",
        "providers": ["volcengine"],
    },
    {
        "key": "video",
        "capability": "视频",
        "group": "视频",
        "label": "AI 生视频",
        "desc": "AI 生图生视频路线的镜头视频（联通元景 / 火山 Seedance / Vidu）",
        "note": "失败时会按候选顺序回落到下一个视频模型，最后回落到首帧推拉。",
        "providers": ["unicom", "volcengine", "vidu"],
    },
    {
        "key": "speech",
        "capability": "语音",
        "group": "语音",
        "label": "外部语音合成（回落备用）",
        "desc": "外部 TTS 模型（目前接入火山语音合成）；本机配音默认仍是 GPT-SoVITS",
        "note": "本机 GPT-SoVITS 仍是默认配音；只有当本机未就绪或合成失败、且这里选了火山语音模型并配置了火山密钥时，才会回落调用外部语音合成并记入用量。",
    },
    {
        "key": "translate",
        "capability": "翻译",
        "group": "翻译",
        "label": "翻译",
        "desc": "多语言字幕 / 画面文字翻译；不设时由文本推理模型兼任",
        "note": "选了翻译专属模型且可用时会优先用它，否则仍用文本推理模型。",
        "fallback_capability": "文本推理",
    },
    {
        "key": "embedding",
        "capability": "向量",
        "group": "向量",
        "label": "向量检索",
        "desc": "语义检索与相似匹配（预留预设）",
        "note": "当前流程还没有自动调用向量模型；这里先保留预设和候选清单。",
        "reserved": True,
    },
    {
        "key": "3d",
        "capability": "3D",
        "group": "3D",
        "label": "3D 生成",
        "desc": "三维模型 / 产品展示生成（预留预设；本机 3D 展示走 Blender）",
        "note": "当前三维角色与展示用 Blender / 上传 GLB；外部 3D 模型先保留预设。",
        "reserved": True,
    },
    {
        "key": "bgm",
        "capability": "配乐",
        "group": "配乐",
        "label": "配乐（BGM）",
        "desc": "本机 ACE-Step 1.5 原模型配乐与音效；不调用外部配乐模型",
        "note": "用户没提供音乐时默认用本机 ACE-Step 1.5（已安装）；本机波形合成仅作备用。",
        "fixed": "本机 ACE-Step 1.5 原模型",
        "local_fixed": True,
        "reserved": True,
    },
    {
        "key": "code_animation",
        "capability": "代码动画",
        "group": "代码动画",
        "label": "代码动画渲染",
        "desc": "Three.js / Manim / Motion Canvas / WebGPU 四套本机引擎",
        "note": "代码动画在作品里按需选择引擎并由本机渲染，不调用外部模型。",
        "fixed": "本机引擎：Three.js / Manim / Motion Canvas / WebGPU",
        "local_fixed": True,
        "reserved": True,
    },
]
STAGE_BY_CAP: dict[str, dict[str, Any]] = {str(item["capability"]): item for item in STAGES}
STAGE_BY_KEY: dict[str, dict[str, Any]] = {str(item["key"]): item for item in STAGES}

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
        "cost_action": "block",
        "cost_warn_ratio": 80,
        "stage_models": {},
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


def _tier_key(tier: str) -> str:
    return "preview" if str(tier) in {"试看档", "preview"} else "final"


def _norm_stage_entry(raw: Any) -> dict[str, str]:
    entry = {"preview": "", "final": ""}
    if isinstance(raw, dict):
        entry["preview"] = str(raw.get("preview") or "").strip()
        entry["final"] = str(raw.get("final") or "").strip()
    return entry


def settings_stage_models() -> dict[str, dict[str, str]]:
    """全局默认模型（按环节 × 试看/成片）；兼容旧的 preferred_text_models。"""
    settings = load_settings()
    raw = settings.get("stage_models") if isinstance(settings.get("stage_models"), dict) else {}
    out: dict[str, dict[str, str]] = {}
    for cap in STAGE_BY_CAP:
        out[cap] = _norm_stage_entry(raw.get(cap))
    pref = settings.get("preferred_text_models") if isinstance(settings.get("preferred_text_models"), dict) else {}
    if not out["文本推理"]["preview"]:
        out["文本推理"]["preview"] = str(pref.get("preview") or "").strip()
    if not out["文本推理"]["final"]:
        out["文本推理"]["final"] = str(pref.get("final") or "").strip()
    return out


def sanitize_model_overrides(raw: Any) -> dict[str, dict[str, str]]:
    """把项目 / 一键生成传入的模型覆盖整理成 {能力: {preview, final}}，只保留流程环节和有效模型 ID。"""
    if not isinstance(raw, dict):
        return {}
    known = {str(m.get("id")): m for m in effective_models()}
    out: dict[str, dict[str, str]] = {}
    for cap, value in raw.items():
        if str(cap) not in STAGE_BY_CAP or not isinstance(value, dict):
            continue
        entry = {"preview": "", "final": ""}
        for key in ("preview", "final"):
            mid = str(value.get(key) or "").strip()
            if mid and mid in known and str(cap) in (known[mid].get("capabilities") or []):
                entry[key] = mid
        if entry["preview"] or entry["final"]:
            out[str(cap)] = entry
    return out


def project_model_overrides(project_id: str = "") -> dict[str, dict[str, str]]:
    pid = str(project_id or "").strip()
    if not pid:
        try:
            from app.runtime_ctx import current_project

            pid = current_project()
        except Exception:  # noqa: BLE001
            pid = ""
    if not pid:
        return {}
    try:
        from app.db import get_project

        row = get_project(pid)
        if not row:
            return {}
        payload = row.get("payload") or {}
        if isinstance(payload, str):
            payload = json.loads(payload)
        return sanitize_model_overrides(payload.get("model_overrides") or {})
    except Exception:  # noqa: BLE001
        return {}


def _override_candidates(capability: str, tier_key: str, project_id: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    proj_map = project_model_overrides(project_id)
    item = proj_map.get(capability)
    if isinstance(item, dict) and str(item.get(tier_key) or "").strip():
        found.append((str(item[tier_key]).strip(), "project"))
    stage = settings_stage_models().get(capability) or {}
    if str(stage.get(tier_key) or "").strip():
        found.append((str(stage[tier_key]).strip(), "global"))
    return found


def resolve_stage_override(
    capability: str,
    tier: str,
    project_id: str | None = None,
    providers: tuple[str, ...] = (),
) -> tuple[dict[str, Any] | None, str]:
    """按 项目覆盖 → 全局默认 的顺序找指定模型；不可用（停用 / 没密钥 / 能力不符 / 服务商不支持）时忽略。"""
    pid = str(project_id or "").strip()
    tier_key = _tier_key(tier)
    found = _override_candidates(capability, tier_key, pid)
    if not found:
        return None, ""
    local = load_local()
    by_id = {str(m.get("id")): m for m in effective_models()}
    for wanted, source in found:
        model = by_id.get(wanted)
        if not model:
            continue
        if capability not in (model.get("capabilities") or []):
            continue
        if not model.get("enabled", True):
            continue
        cfg = local["providers"].get(str(model.get("provider"))) or {}
        if not cfg.get("enabled", True):
            continue
        if not provider_keys(str(model.get("provider"))):
            continue
        if providers and str(model.get("provider")) not in providers:
            continue
        return model, source
    return None, ""


def _auto_rank(models: list[dict[str, Any]], tier: str) -> list[dict[str, Any]]:
    preferred_tier = [m for m in models if tier in (m.get("tiers") or []) or "待核对" in (m.get("tiers") or [])]
    pool = preferred_tier or models

    def rank(m: dict[str, Any]) -> tuple[int, int, int]:
        provider_rank = 0 if m["provider"] == "unicom" else (1 if m["provider"] in {"volcengine", "deepseek", "vidu"} else 2)
        pending = 1 if "待核对" in (m.get("tiers") or []) else 0
        has_key = 0 if provider_keys(m["provider"]) else 1
        return (has_key, provider_rank, pending)

    return sorted(pool, key=rank)


def _capability_models(capability: str) -> list[dict[str, Any]]:
    local = load_local()
    out: list[dict[str, Any]] = []
    for model in effective_models():
        if capability not in (model.get("capabilities") or []):
            continue
        cfg = local["providers"].get(str(model.get("provider"))) or {}
        if not cfg.get("enabled", True) or not model.get("enabled", True):
            continue
        out.append(model)
    return out


def pick_vision_models(tier: str, project_id: str | None = None) -> list[dict[str, Any]]:
    ranked = pick_models("看图", tier, project_id=project_id)
    return [m for m in ranked if m.get("id") not in VISION_BLOCKED and m.get("call_id") not in VISION_BLOCKED]


def pick_models(
    capability: str,
    tier: str = "试看档",
    project_id: str | None = None,
    fallback_capability: str = "",
    allow_fallback: bool = True,
) -> list[dict[str, Any]]:
    """按 项目覆盖 → 全局默认（环节与档位） → 现有档位与排序规则 返回候选模型。

    指定了覆盖模型但本机不可用（停用 / 服务商停用 / 没密钥 / 能力不符）时忽略覆盖，按默认规则回落。
    capability 没有可用候选且给了 fallback_capability 时（如翻译回落到文本推理），用回落能力再选一次。
    """
    pid = str(project_id or "").strip()
    tier_key = _tier_key(tier)
    models = _capability_models(capability)
    found = _override_candidates(capability, tier_key, pid)
    picked_cap = capability
    if not models and fallback_capability and allow_fallback:
        fb_models = _capability_models(fallback_capability)
        if fb_models:
            models = fb_models
            picked_cap = fallback_capability
            if not found:
                found = _override_candidates(fallback_capability, tier_key, pid)
    ranked = _auto_rank(models, tier)
    if fallback_capability and picked_cap == capability:
        fb_models = _capability_models(fallback_capability)
        if fb_models:
            seen_ids = {str(m.get("id")) for m in ranked}
            ranked = ranked + [m for m in _auto_rank(fb_models, tier) if str(m.get("id")) not in seen_ids]
    for wanted, _source in found:
        chosen = next((m for m in ranked if m.get("id") == wanted), None) or next((m for m in models if m.get("id") == wanted), None)
        if chosen and provider_keys(str(chosen.get("provider"))):
            rest = [m for m in ranked if m.get("id") != wanted]
            return [chosen] + rest
    return ranked


def stage_model_matrix(project_id: str = "") -> dict[str, Any]:
    """默认模型设置页的数据：每个环节的候选模型、全局默认、项目覆盖、当前生效与来源。"""
    pid = str(project_id or "").strip()
    settings_map = settings_stage_models()
    proj_map = project_model_overrides(pid)
    local = load_local()
    all_models = effective_models()
    rows: list[dict[str, Any]] = []
    for stage in STAGES:
        cap = str(stage["capability"])
        providers = tuple(stage.get("providers") or ())
        options: list[dict[str, Any]] = []
        for model in all_models:
            if cap not in (model.get("capabilities") or []):
                continue
            provider = str(model.get("provider") or "")
            cfg = local["providers"].get(provider) or {}
            provider_enabled = bool(cfg.get("enabled", True))
            has_key = bool(provider_keys(provider))
            enabled = bool(model.get("enabled", True))
            reason = ""
            if not provider_enabled:
                reason = "服务商已停用"
            elif not has_key:
                reason = "服务商未配置密钥"
            elif not enabled:
                reason = "模型已停用"
            elif providers and provider not in providers:
                reason = "当前接口只支持 " + " / ".join(providers)
            options.append(
                {
                    "id": model.get("id"),
                    "name": model.get("name") or model.get("id"),
                    "provider": provider,
                    "provider_name": str(cfg.get("name") or provider),
                    "call_id": model.get("call_id") or model.get("id"),
                    "tiers": list(model.get("tiers") or []),
                    "price": model.get("price") or "",
                    "enabled": enabled,
                    "provider_enabled": provider_enabled,
                    "has_key": has_key,
                    "usable": not reason,
                    "reason": reason,
                }
            )
        options.sort(key=lambda x: (not x["usable"], str(x["name"] or "").lower()))

        def effective(tier_key: str) -> tuple[dict[str, Any] | None, str]:
            found = _override_candidates(cap, tier_key, pid)
            by_id = {str(m.get("id")): m for m in all_models}
            for wanted, source in found:
                m = by_id.get(wanted)
                if not m or cap not in (m.get("capabilities") or []):
                    continue
                cfg = local["providers"].get(str(m.get("provider"))) or {}
                if not m.get("enabled", True) or not cfg.get("enabled", True) or not provider_keys(str(m.get("provider"))):
                    continue
                if providers and str(m.get("provider")) not in providers:
                    continue
                return (
                    {"id": m.get("id"), "name": m.get("name") or m.get("id"), "provider": m.get("provider"), "price": m.get("price") or ""},
                    source,
                )
            auto = pick_models(cap, "试看档" if tier_key == "preview" else "成片档", fallback_capability=str(stage.get("fallback_capability") or ""))
            for m in auto:
                provider = str(m.get("provider") or "")
                if not m.get("enabled", True):
                    continue
                if providers and provider not in providers:
                    continue
                if not provider_keys(provider):
                    continue
                return (
                    {"id": m.get("id"), "name": m.get("name") or m.get("id"), "provider": m.get("provider"), "price": m.get("price") or ""},
                    "auto",
                )
            return None, "none"

        eff_preview, src_preview = effective("preview")
        eff_final, src_final = effective("final")
        rows.append(
            {
                "key": stage["key"],
                "capability": cap,
                "group": stage["group"],
                "label": stage["label"],
                "desc": stage["desc"],
                "note": stage.get("note") or "",
                "reserved": bool(stage.get("reserved")),
                "not_connected": bool(stage.get("not_connected")),
                "local_fixed": bool(stage.get("local_fixed")),
                "fixed": "本机 GPT-SoVITS（默认配音）" if stage["key"] == "speech" else str(stage.get("fixed") or ""),
                "global": settings_map.get(cap) or {"preview": "", "final": ""},
                "project": proj_map.get(cap) or {"preview": "", "final": ""},
                "effective": {"preview": eff_preview, "final": eff_final},
                "source": {"preview": src_preview, "final": src_final},
                "options": options,
            }
        )
    return {"stages": rows, "project_id": pid, "project_active": bool(pid), "note": "不设时按档位与现有规则自动选；项目覆盖优先于全局默认；覆盖模型不可用时自动回落到默认。"}


def save_stage_models(data: dict[str, Any]) -> dict[str, Any]:
    """保存全局默认模型（按环节 × 试看/成片）。空字符串表示改回自动。"""
    if not isinstance(data, dict):
        raise ValueError("默认模型数据格式不对")
    current = dict(settings_stage_models())
    by_id = {str(m.get("id")): m for m in effective_models()}
    local = load_local()
    cleaned: dict[str, dict[str, str]] = {}
    for stage in STAGES:
        cap = str(stage["capability"])
        raw = data.get(cap) if isinstance(data.get(cap), dict) else (data.get(str(stage["key"])) if isinstance(data.get(str(stage["key"])), dict) else None)
        if raw is None:
            # 未提交的环节保持原值，不因另一环节缺密钥 / 被停用而连坐失败
            cleaned[cap] = _norm_stage_entry(current.get(cap))
            continue
        entry = _norm_stage_entry(raw)
        providers = tuple(stage.get("providers") or ())
        for key in ("preview", "final"):
            mid = str(entry.get(key) or "").strip()
            if not mid:
                entry[key] = ""
                continue
            model = by_id.get(mid)
            if not model:
                raise ValueError(f"{stage['label']}选的模型 {mid} 不存在")
            if cap not in (model.get("capabilities") or []):
                raise ValueError(f"{stage['label']}选的 {model.get('name') or mid} 不具备「{cap}」能力")
            if not model.get("enabled", True):
                raise ValueError(f"{stage['label']}选的 {model.get('name') or mid} 已停用")
            provider = str(model.get("provider") or "")
            cfg = local["providers"].get(provider) or {}
            if not cfg.get("enabled", True):
                raise ValueError(f"{stage['label']}选的 {model.get('name') or mid} 所属服务商已停用")
            if not provider_keys(provider):
                raise ValueError(f"{stage['label']}选的 {model.get('name') or mid} 所属服务商还没有配置密钥")
            if providers and provider not in providers:
                raise ValueError(f"{stage['label']}当前只支持 {' / '.join(providers)} 的模型")
            if cap == "看图" and (mid in VISION_BLOCKED or str(model.get("call_id") or "") in VISION_BLOCKED):
                raise ValueError("看图校对不能用 deepseek-v4-pro")
            entry[key] = mid
        cleaned[cap] = entry
    settings = load_settings()
    settings["stage_models"] = cleaned
    settings["preferred_text_models"] = {
        "preview": cleaned.get("文本推理", {}).get("preview", ""),
        "final": cleaned.get("文本推理", {}).get("final", ""),
    }
    saved = save_settings(settings)
    return {"ok": True, "detail": stage_model_matrix(), "saved": saved.get("stage_models") or {}}
