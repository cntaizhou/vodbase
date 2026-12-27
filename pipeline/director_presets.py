from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.paths import ROOT

PRESET_DIR = ROOT / "presets"
INDEX_PATH = PRESET_DIR / "index.json"
DIRECTOR_DIR = PRESET_DIR / "director"
LIGHTS_PATH = PRESET_DIR / "camera-light" / "lights.json"
CAMERA_PATH = PRESET_DIR / "camera-light" / "camera.json"
AESTHETIC_PATH = PRESET_DIR / "aesthetic" / "recipes.json"
BASELINES_PATH = PRESET_DIR / "baselines.json"
DIMS = ("构图", "光", "色", "机位", "运动", "质感")
GEAR_RE = re.compile(
    r"("
    r"\d+\s*mm|"
    r"f\s*/\s*\d+(?:\.\d+)?|"
    r"光圈\s*[fF]?\s*/?\s*\d+(?:\.\d+)?|"
    r"焦段|"
    r"ISO\s*\d+|"
    r"\b(?:ARRI|RED|Sony|Canon|Nikon|Blackmagic|Alexa|iPhone|Cooke|Zeiss)\b"
    r")",
    re.I,
)


def _read_json(path: Path) -> Any:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_index() -> dict[str, Any]:
    data = _read_json(INDEX_PATH)
    if not data.get("directors"):
        raise RuntimeError("导演预设索引还没有准备好。")
    return data


def load_director(card_id: str) -> dict[str, Any]:
    path = DIRECTOR_DIR / f"{card_id}.json"
    if not path.exists():
        raise RuntimeError("没有这张导演预设卡片。")
    return _read_json(path)


def _lights() -> list[dict[str, Any]]:
    return list((_read_json(LIGHTS_PATH) or {}).get("items") or [])


def _camera() -> dict[str, list[dict[str, Any]]]:
    data = _read_json(CAMERA_PATH)
    return data if isinstance(data, dict) else {}


def _aesthetics() -> list[dict[str, Any]]:
    return list((_read_json(AESTHETIC_PATH) or {}).get("items") or [])


def _baselines() -> dict[str, Any]:
    data = _read_json(BASELINES_PATH)
    return data if isinstance(data, dict) else {}


def _find(items: list[dict[str, Any]], item_id: str) -> dict[str, Any]:
    for item in items:
        if str(item.get("id") or "") == item_id:
            return item
    return {}


def public_index() -> dict[str, Any]:
    return load_index()


def baseline_for(kind: str) -> dict[str, Any]:
    table = _baselines()
    return dict(table.get(kind) or table.get("promo") or {})


def resolve_lock(kind: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    data = data or {}
    base = baseline_for(kind)
    primary_id = str(data.get("director_preset") or data.get("primary") or "").strip()
    borrow_id = str(data.get("director_borrow") or data.get("borrow") or "").strip()
    borrow_dims = data.get("borrow_dims") or data.get("director_borrow_dims") or []
    if isinstance(borrow_dims, str):
        borrow_dims = [part.strip() for part in borrow_dims.replace("，", ",").split(",") if part.strip()]
    borrow_dims = [dim for dim in borrow_dims if dim in DIMS][:2]
    source = "作品类型基线"
    primary = None
    if primary_id:
        primary = load_director(primary_id)
        source = "用户选定"
    else:
        primary = load_director(str(base.get("director") or "restrain-frame"))
    borrowed = None
    if borrow_id and borrow_id != primary.get("id") and borrow_dims:
        borrowed = load_director(borrow_id)
    light_id = str(data.get("light_preset") or "").strip() or str(base.get("light") or "")
    aesthetic_id = str(data.get("aesthetic_preset") or "").strip() or str(base.get("aesthetic") or "")
    if data.get("light_preset") or data.get("aesthetic_preset"):
        source = "用户选定"
    light = _find(_lights(), light_id) or _find(_lights(), str(base.get("light") or ""))
    aesthetic = _find(_aesthetics(), aesthetic_id) or _find(_aesthetics(), str(base.get("aesthetic") or ""))
    camera_ids = dict(base.get("camera") or {})
    camera_lib = _camera()
    camera_visible = {}
    motion_term = "固定机位"
    for key, item_id in camera_ids.items():
        item = _find(list(camera_lib.get(key) or []), str(item_id))
        if item:
            camera_visible[key] = item.get("visible") or item.get("nameZh") or ""
            if key == "motion":
                motion_term = str(item.get("term") or item.get("nameZh") or motion_term)
    dim_source = {dim: primary.get("id") for dim in DIMS}
    dim_text: dict[str, list[str]] = {}
    primary_dims = primary.get("dims") or {}
    borrowed_dims = (borrowed or {}).get("dims") or {}
    for dim in DIMS:
        if borrowed and dim in borrow_dims:
            dim_text[dim] = list(borrowed_dims.get(dim) or [])[:2]
            dim_source[dim] = borrowed.get("id")
        else:
            dim_text[dim] = list(primary_dims.get(dim) or [])[:2]
    visible_parts = [str(base.get("visible") or "")]
    for dim in DIMS:
        visible_parts.extend(dim_text.get(dim) or [])
    if light:
        visible_parts.append(str(light.get("key") or ""))
        visible_parts.append(str(light.get("fill") or ""))
        visible_parts.append(str(light.get("rim") or ""))
        visible_parts.append(str(light.get("temp") or ""))
    if aesthetic:
        visible_parts.append(str(aesthetic.get("visible") or ""))
    visible_parts.extend(str(value) for value in camera_visible.values() if value)
    visible_parts.append(motion_term)
    visible = strip_gear("。".join(part.strip("。") for part in visible_parts if part))
    return {
        "source": source,
        "kind": kind,
        "primary": primary.get("id"),
        "primary_name": primary.get("nameZh"),
        "borrow": (borrowed or {}).get("id") or "",
        "borrow_name": (borrowed or {}).get("nameZh") or "",
        "borrow_dims": borrow_dims if borrowed else [],
        "light": light.get("id") or "",
        "light_name": light.get("nameZh") or "",
        "aesthetic": aesthetic.get("id") or "",
        "aesthetic_name": aesthetic.get("nameZh") or "",
        "camera": camera_ids,
        "dim_source": dim_source,
        "dims": dim_text,
        "visible": visible,
        "frozen": True,
        "baseline": base.get("nameZh") or "",
    }


def strip_gear(text: str) -> str:
    cleaned = GEAR_RE.sub("", text or "")
    cleaned = re.sub(r"[，。；、\s]{2,}", "，", cleaned)
    return cleaned.strip("，。； ")


def lock_visible_text(lock: dict[str, Any] | None) -> str:
    lock = lock or {}
    return strip_gear(str(lock.get("visible") or ""))


def style_prompt_extra(payload: dict[str, Any] | None) -> str:
    payload = payload or {}
    lock = payload.get("director_lock") or {}
    visible = lock_visible_text(lock)
    if not visible:
        return ""
    return "全片风格锁定，看得见的结果：" + visible + "。同一维度只来自一处，后续镜头保持这些看得见的结果。"


def bible_style_block(lock: dict[str, Any] | None) -> str:
    lock = lock or {}
    lines = [
        "## 全片风格锁定",
        f"- 来源：{lock.get('source') or '作品类型基线'}",
        f"- 主风格：{lock.get('primary_name') or lock.get('primary') or '按作品类型基线'}",
    ]
    if lock.get("borrow"):
        dims = "、".join(lock.get("borrow_dims") or [])
        lines.append(f"- 借用：{lock.get('borrow_name') or lock.get('borrow')} 的 {dims}")
    lines.append(f"- 布光：{lock.get('light_name') or '按基线'}")
    lines.append(f"- 美学：{lock.get('aesthetic_name') or '按基线'}")
    lines.append("- 冻结：选定后全片同一维度不变")
    lines.append(f"- 看得见的结果：{lock_visible_text(lock)}")
    sources = lock.get("dim_source") or {}
    if sources:
        lines.append("- 维度来源：" + "；".join(f"{dim}={sources.get(dim)}" for dim in DIMS))
    return "\n".join(lines)


def write_visual_bible(folder: Path, payload: dict[str, Any], kind: str, extra_lines: list[str] | None = None) -> str:
    from pipeline.anti_crash import bible_rules_block, lock_assets

    lock_assets(payload)
    if not payload.get("director_lock"):
        payload["director_lock"] = resolve_lock(kind, payload)
    if kind == "promo":
        visual = "角色与场景按确认稿锁定。宣传广告以品牌文字和产品卖点为主画面。出图不画品牌字，品牌名由后期叠字呈现。"
    elif kind == "graphic":
        visual = "角色与场景按确认稿锁定。海报和连环画按确认稿画出主体物件，纸面保持素面。"
    elif kind == "social":
        visual = "角色与场景按确认稿锁定。社媒视频按作品画幅构图。竖屏保持竖构图、正立。画面不出现作品类型词。画面内文字由后期叠上。"
        if payload.get("style_prompt"):
            visual += "\n风格参考已写入作品，只作画面风格，不改分镜时长规则。"
    else:
        visual = "角色与场景按确认稿锁定。画面不出现品牌字和作品类型词。"
    character = payload.get("character") or {}
    lines = ["# 视觉设定", "", visual, "", bible_style_block(payload.get("director_lock"))]
    if character.get("look_file"):
        lines.extend(
            [
                "",
                "## 连戏锁",
                f"- 角色定妆：{character.get('look_file')}",
                f"- 连戏锁：{character.get('look_note') or payload.get('continuity_lock') or '按定妆图锁定'}",
            ]
        )
        if character.get("mode") == "3d":
            lines.append("- 后续镜头参考三维多角度渲染图。")
        elif character.get("fallback_note"):
            lines.append(f"- 备用：{character.get('fallback_note')}")
    elif payload.get("continuity_lock"):
        lines.extend(["", "## 连戏锁", f"- 连戏锁：{payload.get('continuity_lock')}"])
    assets = payload.get("locked_assets") or []
    if assets:
        lines.extend(["", "## 资产描述词"])
        for item in assets:
            lines.append(f"- {item.get('id')}：{item.get('desc')}。参考用途：{item.get('use')}")
    lines.extend(["", bible_rules_block()])
    if extra_lines:
        lines.extend(["", *extra_lines])
    text = "\n".join(lines).strip() + "\n"
    (folder / "视觉设定.md").write_text(text, encoding="utf-8")
    payload["visual_bible"] = text
    return text


def apply_lock_to_payload(payload: dict[str, Any], kind: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    if payload.get("storyboard") and payload.get("director_lock"):
        payload["director_lock"]["frozen"] = True
        return payload["director_lock"]
    payload["director_lock"] = resolve_lock(kind, data or payload)
    if payload.get("storyboard"):
        payload["director_lock"]["frozen"] = True
    return payload["director_lock"]


def find_named_card(text: str) -> dict[str, Any] | None:
    spoken = text or ""
    index = load_index()
    for item in index.get("directors") or []:
        name = str(item.get("nameZh") or "")
        card_id = str(item.get("id") or "")
        if (name and name in spoken) or (card_id and card_id in spoken):
            return load_director(card_id)
    for item in _lights():
        if str(item.get("nameZh") or "") in spoken:
            return item
    for item in _aesthetics():
        if str(item.get("nameZh") or "") in spoken:
            return item
    return None


def recommend_presets(query: str, kind: str = "") -> str:
    index = load_index()
    compact = (query or "").replace(" ", "")
    named = find_named_card(query)
    if named:
        return _card_reply(named)
    hits = []
    blob_items = []
    for item in index.get("directors") or []:
        blob_items.append(("导演", item))
    for item in index.get("aesthetics") or []:
        blob_items.append(("美学", item))
    for item in index.get("lights") or []:
        blob_items.append(("布光", item))
    for label, item in blob_items:
        name = str(item.get("nameZh") or "")
        if name and name in query:
            hits.append((label, item))
        if len(hits) >= 3:
            break
    if not hits and kind:
        base = baseline_for(kind)
        card = load_director(str(base.get("director") or ""))
        return (
            f"我先读了导演预设索引。按作品类型，基线是「{base.get('nameZh')}」。"
            f"可以不选，不选就用这条基线。若要看主风格，只再读这一张：{card.get('nameZh')}。{card.get('mechanism')}"
        )
    if not hits:
        names = "、".join(str(item.get("nameZh") or "") for item in (index.get("directors") or [])[:8])
        return "我先读了导演预设索引，没有对上你点名的卡片。可以说风格名，例如：" + names + "。不选时按作品类型取基线。"
    lines = ["我先读了导演预设索引，下面几条比较接近。选定后全片同一维度不变。套用仍由你决定。"]
    for label, item in hits[:3]:
        lines.append(f"- {label}「{item.get('nameZh')}」")
        if label == "导演":
            card = load_director(str(item.get("id")))
            lines.append(f"  {card.get('mechanism')} 适合：{card.get('fit')}")
    return "\n".join(lines)


def _card_reply(card: dict[str, Any]) -> str:
    if card.get("mechanism"):
        dims = card.get("dims") or {}
        lines = [
            f"我只读了这一张导演卡片：「{card.get('nameZh')}」。",
            str(card.get("mechanism") or ""),
            f"适合：{card.get('fit') or ''}。不适合：{card.get('unfit') or ''}。",
        ]
        for dim in DIMS:
            values = dims.get(dim) or []
            if values:
                lines.append(f"{dim}：{'；'.join(values)}")
        similar = "、".join(card.get("similar") or [])
        if similar:
            lines.append("容易相混：" + similar)
        lines.append("提示词只写看得见的结果。确认点照常停下。")
        return "\n".join(lines)
    parts = [f"我只读了这一张卡片：「{card.get('nameZh')}」。"]
    for key in ("key", "fill", "rim", "temp", "visible", "fit"):
        if card.get(key):
            parts.append(str(card.get(key)))
    return "\n".join(parts)


def index_brief() -> str:
    index = load_index()
    names = "、".join(str(item.get("nameZh") or "") for item in (index.get("directors") or []))
    return "导演预设索引已就绪。风格有：" + names + "。先读索引，点名后再读单张卡片。"
