from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from app.db import connect, now
from app.paths import ROOT
from app.runtime_ctx import current_account
from models.store import load_settings
from pipeline.cost import cost_limit_value
from pipeline.picture import image_model

STYLE_DIR = ROOT / "templates" / "style"
TEMPLATES_PATH = STYLE_DIR / "templates.json"
INDEX_PATH = STYLE_DIR / "index.json"
COVERS_DIR = STYLE_DIR / "covers"
PAGE_SIZE = 24
KIND_CATEGORY = {
    "social": "社媒视频",
    "promo": "宣传广告",
    "drama": "剧情影像",
    "graphic": "平面作品",
    "anime": "动画动漫",
    "three": "立体内容",
    "audio": "声音与译制",
}
CATEGORY_ORDER = ("社媒视频", "宣传广告", "剧情影像", "平面作品", "动画动漫", "立体内容", "声音与译制")
RATIO_ORDER = ("9:16", "16:9", "4:3", "1:1", "3:4")
CATEGORY_KIND = {name: kind for kind, name in KIND_CATEGORY.items()}


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_library() -> dict[str, Any]:
    data = _read_json(TEMPLATES_PATH)
    if not data.get("templates"):
        raise RuntimeError("风格模板库还没有导入。")
    return data


def load_index() -> dict[str, Any]:
    data = _read_json(INDEX_PATH)
    if not data.get("items"):
        library = load_library()
        data = {
            "topics": library.get("topics") or [],
            "items": [
                {
                    "id": item["id"],
                    "kind": item["kind"],
                    "category": item.get("category") or [],
                    "topic": item.get("topic") or "",
                    "ratio": item.get("ratio") or "",
                    "titleZh": item.get("titleZh") or "",
                    "titleEn": item.get("titleEn") or "",
                    "tagsZh": item.get("tagsZh") or [],
                    "tagsEn": item.get("tagsEn") or [],
                    "durationHint": item.get("durationHint"),
                    "singleTake": bool(item.get("singleTake")),
                    "source": item.get("source") or "builtin",
                }
                for item in library.get("templates") or []
            ],
        }
    return data


def _custom_rows(account: str | None = None) -> list[dict[str, Any]]:
    wanted = account if account is not None else current_account()
    conn = connect()
    rows = conn.execute(
        "SELECT id, account, payload, created_at, updated_at FROM style_templates WHERE account=? ORDER BY updated_at DESC",
        (wanted,),
    ).fetchall()
    conn.close()
    items = []
    for row in rows:
        payload = json.loads(row["payload"])
        payload["id"] = row["id"]
        payload["owner"] = row["account"]
        payload["source"] = "custom"
        items.append(payload)
    return items


def _cover_url(item: dict[str, Any]) -> str:
    cover = str(item.get("cover") or "").strip()
    if not cover:
        cached = COVERS_DIR / f"{item.get('id')}.png"
        if cached.exists():
            cover = str(cached.relative_to(ROOT)).replace("\\", "/")
    if not cover:
        return ""
    return "/media/" + cover.replace("\\", "/")


def _public_item(item: dict[str, Any], full: bool = False) -> dict[str, Any]:
    data = {
        "id": item.get("id"),
        "kind": item.get("kind"),
        "category": item.get("category") or [],
        "topic": item.get("topic") or "",
        "ratio": item.get("ratio") or "",
        "titleZh": item.get("titleZh") or "",
        "titleEn": item.get("titleEn") or "",
        "tagsZh": item.get("tagsZh") or [],
        "tagsEn": item.get("tagsEn") or [],
        "durationHint": item.get("durationHint"),
        "singleTake": bool(item.get("singleTake")),
        "source": item.get("source") or "builtin",
        "owner": item.get("owner") or "",
        "cover": _cover_url(item),
    }
    if full:
        data["promptZh"] = item.get("promptZh") or ""
        data["promptEn"] = item.get("promptEn") or ""
    return data


def all_visible(account: str | None = None) -> list[dict[str, Any]]:
    library = load_library()
    items = [dict(item) for item in library.get("templates") or []]
    items.extend(_custom_rows(account))
    return items


def find_template(template_id: str, account: str | None = None) -> dict[str, Any]:
    wanted = str(template_id or "").strip()
    for item in all_visible(account):
        if str(item.get("id") or "") == wanted:
            return item
    raise RuntimeError("找不到这条模板")


def _split_values(value: Any) -> list[str]:
    """把逗号分隔（或数组）的多选值拆成去重后的列表。"""
    if value in (None, ""):
        return []
    if isinstance(value, (list, tuple, set)):
        raw = list(value)
    else:
        raw = str(value).replace("，", ",").split(",")
    seen: list[str] = []
    for entry in raw:
        text = str(entry or "").strip()
        if text and text not in seen:
            seen.append(text)
    return seen


def list_templates(
    *,
    category: str = "",
    topic: str = "",
    kind: str = "",
    ratio: str = "",
    tag: str = "",
    q: str = "",
    page: int = 1,
    page_size: int = PAGE_SIZE,
    account: str | None = None,
) -> dict[str, Any]:
    library = load_library()
    items = all_visible(account)
    query = (q or "").strip().lower()
    tag_values = [text.lower() for text in _split_values(tag)]
    category_values = [KIND_CATEGORY.get(name, name) for name in _split_values(category)]
    topic_values = _split_values(topic)
    kind_values = _split_values(kind)
    ratio_values = _split_values(ratio)
    filtered = []
    for item in items:
        item_categories = [str(name) for name in (item.get("category") or [])]
        if category_values and not any(name in item_categories for name in category_values):
            continue
        if topic_values and str(item.get("topic") or "") not in topic_values:
            continue
        if kind_values and str(item.get("kind") or "") not in kind_values:
            continue
        if ratio_values and str(item.get("ratio") or "") not in ratio_values:
            continue
        tags = [str(x).lower() for x in (item.get("tagsZh") or []) + (item.get("tagsEn") or [])]
        if tag_values and not any(
            wanted == value or wanted in value for wanted in tag_values for value in tags
        ):
            continue
        if query:
            blob = " ".join(
                [
                    str(item.get("titleZh") or ""),
                    str(item.get("titleEn") or ""),
                    str(item.get("promptZh") or ""),
                    str(item.get("promptEn") or ""),
                    " ".join(item.get("tagsZh") or []),
                    " ".join(item.get("tagsEn") or []),
                ]
            ).lower()
            if query not in blob:
                continue
        filtered.append(item)
    page = max(1, int(page or 1))
    page_size = max(1, min(48, int(page_size or PAGE_SIZE)))
    start = (page - 1) * page_size
    chunk = filtered[start : start + page_size]
    topics = library.get("topics") or load_index().get("topics") or []

    topic_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    ratio_counts: dict[str, int] = {}
    tag_counts: dict[str, int] = {}
    video_count = 0
    image_count = 0
    for item in items:
        topic_id = str(item.get("topic") or "")
        topic_counts[topic_id] = topic_counts.get(topic_id, 0) + 1
        for name in item.get("category") or []:
            category_counts[str(name)] = category_counts.get(str(name), 0) + 1
        ratio_name = str(item.get("ratio") or "")
        ratio_counts[ratio_name] = ratio_counts.get(ratio_name, 0) + 1
        if str(item.get("kind") or "") == "image":
            image_count += 1
        else:
            video_count += 1
        for name in item.get("tagsZh") or []:
            key = str(name or "").strip()
            if key:
                tag_counts[key] = tag_counts.get(key, 0) + 1

    categories = [
        {
            "id": CATEGORY_KIND.get(name, ""),
            "name": name,
            "count": category_counts.get(name, 0),
        }
        for name in CATEGORY_ORDER
        if category_counts.get(name, 0) > 0
    ]
    topic_options = []
    for entry in topics:
        entry_data = dict(entry)
        entry_data["count"] = topic_counts.get(str(entry.get("id") or ""), 0)
        topic_options.append(entry_data)
    for topic_id, count in topic_counts.items():
        if not any(str(entry.get("id") or "") == topic_id for entry in topic_options):
            topic_options.append({"id": topic_id, "titleZh": topic_id, "titleEn": topic_id, "reserved": False, "count": count})
    ratio_options = [
        {"name": name, "count": ratio_counts.get(name, 0)}
        for name in RATIO_ORDER
        if ratio_counts.get(name, 0) > 0
    ]
    for ratio_name, count in ratio_counts.items():
        if ratio_name and not any(entry["name"] == ratio_name for entry in ratio_options):
            ratio_options.append({"name": ratio_name, "count": count})
    tag_options = [
        {"name": name, "count": count}
        for name, count in sorted(tag_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:40]
    ]
    return {
        "topics": topic_options,
        "categories": categories,
        "tags": tag_options,
        "ratios": ratio_options,
        "stats": {
            "total": len(items),
            "video": video_count,
            "image": image_count,
        },
        "items": [_public_item(item) for item in chunk],
        "total": len(filtered),
        "page": page,
        "page_size": page_size,
        "pages": max(1, (len(filtered) + page_size - 1) // page_size),
        "admin": is_admin(),
    }


def get_template(template_id: str) -> dict[str, Any]:
    return _public_item(find_template(template_id), full=True)


def search_index(query: str, limit: int = 5) -> list[dict[str, Any]]:
    text = (query or "").strip().lower()
    hits = []
    for item in list(load_index().get("items") or []) + [
        {
            "id": row["id"],
            "kind": row.get("kind"),
            "topic": row.get("topic"),
            "ratio": row.get("ratio"),
            "titleZh": row.get("titleZh"),
            "titleEn": row.get("titleEn"),
            "tagsZh": row.get("tagsZh") or [],
            "tagsEn": row.get("tagsEn") or [],
        }
        for row in _custom_rows()
    ]:
        blob = " ".join(
            [
                str(item.get("titleZh") or ""),
                str(item.get("titleEn") or ""),
                str(item.get("topic") or ""),
                str(item.get("ratio") or ""),
                " ".join(item.get("tagsZh") or []),
                " ".join(item.get("tagsEn") or []),
            ]
        ).lower()
        if not text or text in blob or any(part and part in blob for part in text.replace("，", " ").split()):
            hits.append(item)
        if len(hits) >= max(1, limit) * 3:
            break
    ranked = hits[:limit]
    return ranked


def recommend_templates(query: str, limit: int = 3) -> str:
    hits = search_index(query, limit=limit)
    if not hits:
        return "模板库索引里没有对上的条目。你可以换个主题、画幅或标签再说一次。"
    lines = ["我先查了风格模板索引，下面几条比较接近。套用要你决定，确认点照常停下。"]
    for item in hits:
        full = find_template(str(item.get("id")))
        reason = f"主题 {full.get('topic')}，画幅 {full.get('ratio')}，类型 {'视频' if full.get('kind') == 'video' else '图片'}"
        lines.append(f"- {full.get('titleZh')}（{full.get('id')}）：{reason}。")
        prompt = str(full.get("promptZh") or "")[:180]
        if prompt:
            lines.append(f"  提示词摘要：{prompt}")
    lines.append("图片模板只作平面、封面或首帧的风格参考，不当成视频成片。")
    return "\n".join(lines)


def save_custom(data: dict[str, Any]) -> dict[str, Any]:
    account = current_account()
    template_id = str(data.get("id") or "").strip() or ("custom-" + uuid.uuid4().hex[:10])
    if not template_id.startswith("custom-"):
        template_id = "custom-" + uuid.uuid4().hex[:10]
    payload = {
        "id": template_id,
        "kind": data.get("kind") if data.get("kind") in {"video", "image"} else "video",
        "category": data.get("category") or ["社媒视频"],
        "topic": "custom",
        "ratio": str(data.get("ratio") or "9:16"),
        "titleZh": str(data.get("titleZh") or data.get("title") or "我的模板")[:80],
        "titleEn": str(data.get("titleEn") or data.get("titleZh") or "My template")[:80],
        "tagsZh": data.get("tagsZh") or [],
        "tagsEn": data.get("tagsEn") or [],
        "promptZh": str(data.get("promptZh") or data.get("prompt") or "").strip(),
        "promptEn": str(data.get("promptEn") or data.get("promptZh") or "").strip(),
        "durationHint": data.get("durationHint"),
        "singleTake": bool(data.get("singleTake")),
        "source": "custom",
        "owner": account,
        "cover": "",
    }
    if not payload["promptZh"] and not payload["promptEn"]:
        raise RuntimeError("请先写下模板提示词")
    stamp = now()
    conn = connect()
    conn.execute(
        """
        INSERT INTO style_templates(id, account, payload, created_at, updated_at)
        VALUES(?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            payload=excluded.payload,
            updated_at=excluded.updated_at
        """,
        (template_id, account, json.dumps(payload, ensure_ascii=False), stamp, stamp),
    )
    conn.commit()
    conn.close()
    return _public_item(payload, full=True)


def save_from_builtin(template_id: str, edits: dict[str, Any] | None = None) -> dict[str, Any]:
    item = find_template(template_id)
    data = dict(item)
    data.update(edits or {})
    data["id"] = ""
    data["source"] = "custom"
    return save_custom(data)


def save_from_project(pid: str, title: str = "") -> dict[str, Any]:
    from pipeline.project import project_view

    view = project_view(pid)
    payload = view.get("payload") or {}
    prompt = str(payload.get("style_prompt") or payload.get("idea") or payload.get("script") or "").strip()
    return save_custom(
        {
            "kind": "image" if view.get("kind") == "graphic" else "video",
            "category": [KIND_CATEGORY.get(str(view.get("kind") or ""), "社媒视频")],
            "ratio": payload.get("aspect") or "9:16",
            "titleZh": title or view.get("name") or "我的模板",
            "titleEn": title or view.get("name") or "My template",
            "promptZh": prompt,
            "promptEn": prompt,
        }
    )


def is_admin() -> bool:
    return current_account() in {"local", "admin"}


def cover_estimate() -> dict[str, Any]:
    library = load_library()
    missing = []
    for item in library.get("templates") or []:
        cached = COVERS_DIR / f"{item.get('id')}.png"
        if not cached.exists():
            missing.append(item["id"])
    model = None
    try:
        model = image_model(True)
    except Exception:
        model = None
    limit = cost_limit_value()
    estimate_yuan: float | None = None
    price_text = ""
    if model:
        from models.store import effective_models
        from pipeline.cost import estimate_charge

        for item in effective_models():
            if item.get("id") == model.get("id") or item.get("call_id") == model.get("call_id"):
                price_text = str(item.get("price") or "")
                break
        estimate_yuan, _mode = estimate_charge(price_text, calls=len(missing))
    return {
        "missing": len(missing),
        "calls": len(missing),
        "model": (model or {}).get("id") or "",
        "tier": "试看档",
        "cost_limit": limit,
        "known_yuan": round(estimate_yuan, 4) if estimate_yuan is not None else 0,
        "price": price_text,
        "note": "默认不自动批量生成封面。生成前会按缺少封面的条数和默认图片模型单价计算预计费用。",
    }


COVER_SIZES = {
    "9:16": "864x1536",
    "3:4": "960x1280",
    "1:1": "1024x1024",
    "4:3": "1280x960",
    "16:9": "1536x864",
}


def _save_cover(source: Path, target: Path, ratio: str) -> None:
    from PIL import Image

    if not source.exists() or source.stat().st_size < 1000:
        raise RuntimeError("出图文件不完整，没有做成封面")
    with Image.open(source) as image:
        width, height = image.size
        if ratio in {"9:16", "3:4"}:
            if width >= height:
                raise RuntimeError("出图是横画面，竖版封面没有做成")
        elif ratio == "1:1":
            if abs(width - height) > max(width, height) * 0.08:
                raise RuntimeError("出图不是方构图，方版封面没有做成")
        elif height >= width:
            raise RuntimeError("出图是竖画面，横版封面没有做成")
        converted = image.convert("RGB")
    converted.thumbnail((720, 720))
    converted.save(target, "PNG")
    if source.resolve() != target.resolve() and source.exists():
        source.unlink(missing_ok=True)


def generate_covers(confirm: bool = False, limit: int = 0) -> dict[str, Any]:
    if not is_admin():
        raise RuntimeError("只有管理员可以生成预览封面")
    info = cover_estimate()
    if not confirm:
        return {**info, "started": False, "note": "请先确认预计调用次数，再开始生成。"}
    cap = cost_limit_value()
    library = load_library()
    wanted = [item for item in library.get("templates") or [] if not (COVERS_DIR / f"{item['id']}.png").exists()]
    if limit and limit > 0:
        wanted = wanted[:limit]
    missing = int(info.get("missing") or 0)
    unit_yuan = (float(info.get("known_yuan") or 0) / missing) if missing else 0.0
    if cap is not None and unit_yuan * len(wanted) >= cap:
        raise RuntimeError("已经达到费用上限，没有生成封面。")
    from pipeline.picture import _generate_with_size

    model = image_model(True)
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    done = 0
    failed = 0
    failures: list[dict[str, str]] = []
    for item in wanted:
        if cap is not None and unit_yuan * (done + failed) >= cap:
            break
        prompt = str(item.get("promptZh") or item.get("promptEn") or item.get("titleZh") or "")
        prompt = (
            f"{prompt[:400]}。只画看得见的画面，不要出现文字、字幕、水印或标志。"
            "这是风格模板的预览封面。"
        )
        ratio = str(item.get("ratio") or "9:16")
        size = COVER_SIZES.get(ratio, "1280x720")
        target = COVERS_DIR / f"{item['id']}.png"
        try:
            result = _generate_with_size(model, prompt, target, size)
            _save_cover(Path(result["path"]), target, ratio)
            done += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            if len(failures) < 5:
                failures.append({"id": str(item.get("id") or ""), "error": str(exc)[:160]})
            continue
    result_payload: dict[str, Any] = {
        "started": True,
        "generated": done,
        "failed": failed,
        "remaining": cover_estimate()["missing"],
        "note": "失败的条目继续显示文字卡片。封面缓存在开发目录内。",
    }
    if failures:
        result_payload["failures"] = failures
    return result_payload


def adapt_prompt(item: dict[str, Any], aspect: str, language: str = "zh") -> str:
    prompt = str(item.get("promptZh") if language != "en" else item.get("promptEn") or item.get("promptZh") or "")
    work_aspect = str(aspect or "9:16").replace("：", ":")
    template_ratio = str(item.get("ratio") or "").replace("：", ":")
    extra = []
    if template_ratio and work_aspect and template_ratio != work_aspect:
        extra.append(f"作品画幅是 {work_aspect}，按这个画幅改写构图。")
    if work_aspect in {"9:16", "3:4"}:
        extra.append("竖构图，画面正立，不要横图或横躺画面。")
    extra.append("模板里的秒数和一镜到底只作风格参考。普通镜头仍尽量不超过 3 秒。")
    extra.append("画面内文字由后期叠上，不要让画面直接出字。")
    if item.get("kind") == "image":
        extra.append("这是图片模板，只作平面、封面或首帧的风格参考，不当成视频成片。")
    return (prompt + "\n" + "\n".join(extra)).strip()


def apply_to_new_project(template_id: str, extras: dict[str, Any] | None = None) -> dict[str, Any]:
    from pipeline import project as proj

    extras = extras or {}
    item = find_template(template_id)
    image = item.get("kind") == "image"
    kind = "graphic" if image else "social"
    if extras.get("kind") in {"social", "promo", "drama", "graphic"}:
        kind = str(extras.get("kind"))
        if image:
            kind = "graphic"
    if extras.get("aspect"):
        aspect = str(extras.get("aspect"))
    elif extras.get("keep_template_ratio") and item.get("ratio"):
        aspect = str(item.get("ratio"))
    elif kind == "social":
        aspect = "9:16"
    elif kind == "graphic":
        aspect = str(item.get("ratio") or "16:9")
    else:
        aspect = str(item.get("ratio") or "16:9")
    prompt = adapt_prompt(item, aspect, str(extras.get("language") or load_settings().get("language") or "zh"))
    created = proj.create_project(
        {
            "name": extras.get("name") or item.get("titleZh") or "",
            "kind": kind,
            "subtype": extras.get("subtype")
            or ("海报" if kind == "graphic" else "自定义"),
            "idea": prompt,
            "duration": extras.get("duration"),
            "style": extras.get("style") or item.get("titleZh") or "",
            "aspect": aspect,
            "style_template_id": item.get("id"),
            "style_prompt": prompt,
            "style_single_take": bool(item.get("singleTake")),
            "keep_single_take": bool(extras.get("keep_single_take")),
            "duration_hint": item.get("durationHint"),
        }
    )
    return created


def apply_to_shot(pid: str, shot_id: str, template_id: str, language: str = "zh") -> dict[str, Any]:
    from pipeline import project as proj

    row = proj.project_view(pid)
    payload = row.get("payload") or {}
    if payload.get("preview_confirmed"):
        raise RuntimeError("预览已经确认。套用到镜头要按原来的确认门禁，请先回改或按时间码写修改意见。")
    item = find_template(template_id)
    shots = list(payload.get("storyboard") or [])
    shot = next((entry for entry in shots if str(entry.get("id")) == str(shot_id)), None)
    if not shot:
        raise RuntimeError("找不到这个镜头")
    previous = str(shot.get("visual") or "")
    history = list(shot.get("visual_history") or [])
    if previous:
        history.append(previous)
    shot["visual_history"] = history
    shot["visual_prev"] = previous
    shot["visual"] = adapt_prompt(item, str(payload.get("aspect") or "9:16"), language)
    shot["style_template_id"] = item.get("id")
    payload["storyboard"] = [shot if str(entry.get("id")) == str(shot_id) else entry for entry in shots]
    return proj.replace_storyboard(pid, payload["storyboard"])


def restore_shot_visual(pid: str, shot_id: str) -> dict[str, Any]:
    from pipeline import project as proj

    row = proj.project_view(pid)
    payload = row.get("payload") or {}
    shots = list(payload.get("storyboard") or [])
    shot = next((entry for entry in shots if str(entry.get("id")) == str(shot_id)), None)
    if not shot:
        raise RuntimeError("找不到这个镜头")
    history = list(shot.get("visual_history") or [])
    previous = history.pop() if history else str(shot.get("visual_prev") or "")
    if not previous:
        raise RuntimeError("这一镜没有可找回的上一版")
    shot["visual"] = previous
    shot["visual_history"] = history
    shot["visual_prev"] = history[-1] if history else ""
    payload["storyboard"] = [shot if str(entry.get("id")) == str(shot_id) else entry for entry in shots]
    return proj.replace_storyboard(pid, payload["storyboard"])
