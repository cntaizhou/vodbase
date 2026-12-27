"""Reorganize the built-in style template library.

Keeps the 132 imported templates as the base, merges the curated templates in
``templates/style/curated/*.json``, normalizes category labels, interleaves the
curated topics so the first page shows a varied mix, and rewrites
``templates.json`` and ``index.json``.
"""

from __future__ import annotations

import json
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STYLE_DIR = ROOT / "templates" / "style"
TEMPLATES_PATH = STYLE_DIR / "templates.json"
INDEX_PATH = STYLE_DIR / "index.json"
CURATED_DIR = STYLE_DIR / "curated"

TOPICS = [
    {"id": "ad-product", "titleZh": "广告产品片", "titleEn": "Product Ads", "reserved": False},
    {"id": "corporate", "titleZh": "企业宣传片", "titleEn": "Corporate Films", "reserved": False},
    {"id": "micro-drama", "titleZh": "微短剧", "titleEn": "Micro Drama", "reserved": False},
    {"id": "story", "titleZh": "剧情短片", "titleEn": "Story Shorts", "reserved": False},
    {"id": "poster", "titleZh": "海报设计", "titleEn": "Poster Design", "reserved": False},
    {"id": "anime", "titleZh": "动画动漫", "titleEn": "Anime & Animation", "reserved": False},
    {"id": "three-d", "titleZh": "立体内容", "titleEn": "3D & Spatial", "reserved": False},
    {"id": "oriental", "titleZh": "古风美学", "titleEn": "Oriental Aesthetics", "reserved": False},
    {"id": "documentary", "titleZh": "纪实风光", "titleEn": "Documentary", "reserved": False},
    {"id": "fashion", "titleZh": "时尚特写", "titleEn": "Fashion Close-Up", "reserved": False},
    {"id": "selfie-vlog", "titleZh": "自拍Vlog", "titleEn": "Selfie Vlog", "reserved": False},
    {"id": "pov", "titleZh": "POV 互动", "titleEn": "POV Interaction", "reserved": False},
    {"id": "retro", "titleZh": "怀旧复古", "titleEn": "Retro", "reserved": False},
    {"id": "transition", "titleZh": "转场变装", "titleEn": "Transitions", "reserved": False},
    {"id": "dance", "titleZh": "舞蹈动作", "titleEn": "Dance and Action", "reserved": False},
    {"id": "other", "titleZh": "其他精选", "titleEn": "Other Picks", "reserved": False},
    {"id": "custom", "titleZh": "用户自建", "titleEn": "My Templates", "reserved": False},
]
TOPIC_IDS = {entry["id"] for entry in TOPICS}
ALLOWED_CATEGORIES = {"社媒视频", "宣传广告", "剧情影像", "平面作品", "动画动漫", "立体内容", "声音与译制"}
ALLOWED_RATIOS = {"9:16", "16:9", "4:3", "1:1", "3:4"}
INTERLEAVE_ORDER = [
    "ad-product",
    "micro-drama",
    "corporate",
    "poster",
    "anime",
    "three-d",
    "story",
    "oriental",
    "documentary",
    "transition",
    "dance",
]


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_curated() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not CURATED_DIR.exists():
        return items
    for path in sorted(CURATED_DIR.glob("*.json")):
        data = _read_json(path)
        for item in data.get("templates") or []:
            item = dict(item)
            item["source"] = "curated"
            item["owner"] = item.get("owner") or ""
            item["cover"] = item.get("cover") or ""
            items.append(item)
    return items


def normalize_base_categories(items: list[dict[str, Any]]) -> None:
    for item in items:
        if item.get("kind") == "image":
            item["category"] = ["平面作品"]
        elif item.get("topic") == "story":
            item["category"] = ["剧情影像", "社媒视频"]
        else:
            item["category"] = ["社媒视频"]
        item["source"] = item.get("source") or "builtin"
        item["owner"] = item.get("owner") or ""
        item["cover"] = item.get("cover") or ""


def validate(items: list[dict[str, Any]]) -> None:
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()
    problems: list[str] = []
    for item in items:
        template_id = str(item.get("id") or "")
        if not template_id:
            problems.append("有一条模板缺少 id")
            continue
        if template_id in seen_ids:
            problems.append(f"id 重复：{template_id}")
        seen_ids.add(template_id)
        title = str(item.get("titleZh") or "").strip()
        if not title:
            problems.append(f"{template_id} 缺少中文标题")
        elif title in seen_titles:
            problems.append(f"中文标题重复：{title}")
        seen_titles.add(title)
        if item.get("kind") not in {"video", "image"}:
            problems.append(f"{template_id} 类型不是 video / image")
        if str(item.get("topic") or "") not in TOPIC_IDS:
            problems.append(f"{template_id} 主题未登记：{item.get('topic')}")
        if str(item.get("ratio") or "") not in ALLOWED_RATIOS:
            problems.append(f"{template_id} 画幅不支持：{item.get('ratio')}")
        cats = item.get("category") or []
        if not cats or any(str(name) not in ALLOWED_CATEGORIES for name in cats):
            problems.append(f"{template_id} 分类不支持：{cats}")
        if not item.get("tagsZh") or len(item.get("tagsZh") or []) != len(item.get("tagsEn") or []):
            problems.append(f"{template_id} 中英文标签数量不一致或为空")
        if not str(item.get("promptZh") or "").strip():
            problems.append(f"{template_id} 缺少中文提示词")
        if not str(item.get("promptEn") or "").strip():
            problems.append(f"{template_id} 缺少英文提示词")
    if problems:
        raise SystemExit("模板校验失败，已停止写入：\n- " + "\n- ".join(problems))


def interleave(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: "OrderedDict[str, list[dict[str, Any]]]" = OrderedDict()
    for topic in INTERLEAVE_ORDER:
        groups[topic] = []
    others: list[list[dict[str, Any]]] = []
    for item in items:
        topic = str(item.get("topic") or "")
        if topic in groups:
            groups[topic].append(item)
        else:
            others.append([item])
    ordered: list[dict[str, Any]] = []
    while any(groups.values()):
        for topic in list(groups.keys()):
            bucket = groups[topic]
            if bucket:
                ordered.append(bucket.pop(0))
    for chunk in others:
        ordered.extend(chunk)
    return ordered


def build_index(topics: list[dict[str, Any]], items: list[dict[str, Any]]) -> dict[str, Any]:
    topic_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    for item in items:
        topic_counts[item["topic"]] = topic_counts.get(item["topic"], 0) + 1
        for name in item.get("category") or []:
            category_counts[name] = category_counts.get(name, 0) + 1
    videos = sum(1 for item in items if item.get("kind") == "video")
    images = sum(1 for item in items if item.get("kind") == "image")
    return {
        "topics": topics,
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
            for item in items
        ],
        "counts": {
            "total": len(items),
            "video": videos,
            "image": images,
            "topics": topic_counts,
            "categories": category_counts,
        },
    }


def write_library(base_items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    normalize_base_categories(base_items)
    curated = load_curated()
    curated_ids = {str(item.get("id") or "") for item in curated}
    base = [
        item
        for item in base_items
        if str(item.get("id") or "") not in curated_ids and item.get("source") != "curated"
    ]
    all_items = interleave(curated) + base
    validate(all_items)
    TEMPLATES_PATH.write_text(
        json.dumps({"topics": TOPICS, "templates": all_items}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    index = build_index(TOPICS, all_items)
    INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return all_items, index["counts"]


def main() -> None:
    if not TEMPLATES_PATH.exists():
        raise SystemExit("找不到 templates/style/templates.json，请先运行导入脚本。")
    existing = _read_json(TEMPLATES_PATH)
    base = [item for item in existing.get("templates") or [] if item.get("source") != "curated"]
    items, counts = write_library(base)
    print(
        f"模板库已整理：共 {counts['total']} 条（视频 {counts['video']}、图片 {counts['image']}），"
        f"分类 {json.dumps(counts['categories'], ensure_ascii=False)}，"
        f"主题 {json.dumps(counts['topics'], ensure_ascii=False)}。"
    )
    print(f"已写入 {TEMPLATES_PATH.relative_to(ROOT)} 与 {INDEX_PATH.relative_to(ROOT)}（{len(items)} 条）。")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"整理没有完成：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
