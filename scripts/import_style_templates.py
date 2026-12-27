"""Import and clean style prompt templates. Repeatable. Does not keep source URLs or brand names."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_CANDIDATES = (
    ROOT / "runtime" / "muse-prompts-src.json",
    ROOT / "templates" / "style" / "source" / "prompts.json",
)
OUT_DIR = ROOT / "templates" / "style"
TEMPLATES_PATH = OUT_DIR / "templates.json"
INDEX_PATH = OUT_DIR / "index.json"

TOPIC_MAP = {
    "fashion-closeup-video": "fashion",
    "selfie-vlog-video": "selfie-vlog",
    "boyfriend-pov-video": "pov",
    "80s-90s-retro-video": "retro",
    "transitions-outfit-change": "transition",
    "cinematic-story-drama": "story",
    "dance-choreography": "dance",
    "documentary-landscapes": "documentary",
    "ancient-chinese-aesthetics": "oriental",
}

TOPICS = [
    {"id": "fashion", "titleZh": "时尚特写", "titleEn": "Fashion Close-Up", "reserved": False},
    {"id": "selfie-vlog", "titleZh": "自拍Vlog", "titleEn": "Selfie Vlog", "reserved": False},
    {"id": "pov", "titleZh": "POV 互动", "titleEn": "POV Interaction", "reserved": False},
    {"id": "retro", "titleZh": "怀旧复古", "titleEn": "Retro", "reserved": False},
    {"id": "transition", "titleZh": "转场变装", "titleEn": "Transitions", "reserved": False},
    {"id": "story", "titleZh": "剧情短片", "titleEn": "Story Shorts", "reserved": False},
    {"id": "dance", "titleZh": "舞蹈动作", "titleEn": "Dance and Action", "reserved": False},
    {"id": "documentary", "titleZh": "纪实风光", "titleEn": "Documentary", "reserved": False},
    {"id": "oriental", "titleZh": "古风美学", "titleEn": "Oriental Aesthetics", "reserved": False},
    {"id": "other", "titleZh": "其他精选", "titleEn": "Other Picks", "reserved": False},
    {"id": "ad-product", "titleZh": "广告产品片", "titleEn": "Product Ads", "reserved": True},
    {"id": "corporate", "titleZh": "企业宣传片", "titleEn": "Corporate Films", "reserved": True},
    {"id": "custom", "titleZh": "用户自建", "titleEn": "My Templates", "reserved": False},
]

EXPECTED_TOPIC_COUNTS = {
    "fashion": 14,
    "selfie-vlog": 44,
    "pov": 18,
    "retro": 14,
    "story": 8,
    "transition": 5,
    "documentary": 5,
    "dance": 3,
    "oriental": 2,
    "other": 19,
}

DURATION_PATTERNS = (
    re.compile(r"(\d+(?:\.\d+)?)\s*(?:seconds?|secs?)\b", re.I),
    re.compile(r"(\d+(?:\.\d+)?)\s*秒"),
    re.compile(r"时长(?:为|约)?\s*(\d+(?:\.\d+)?)\s*秒"),
)
CN_SECONDS = {
    "九秒": 9,
    "十秒": 10,
    "八秒": 8,
    "七秒": 7,
    "六秒": 6,
    "五秒": 5,
    "十二秒": 12,
    "十五秒": 15,
}
SINGLE_TAKE_MARKS = (
    "一镜到底",
    "一个连续镜头",
    "全程一个连续镜头",
    "one continuous shot",
    "single continuous shot",
    "one-take",
    "single take",
    "no cuts",
)
URL_RE = re.compile(r"https?://\S+", re.I)
BRAND_RE = re.compile(r"museaigen", re.I)


def _load_source() -> dict[str, Any]:
    for path in SOURCE_CANDIDATES:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    dest = ROOT / "runtime" / "muse-prompts-src.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        import urllib.request

        urllib.request.urlretrieve(
            "https://raw.githubusercontent.com/museaigen/awesome-muse-prompts/cbd4c44/data/prompts.json",
            dest,
        )
    except Exception as exc:  # noqa: BLE001
        raise SystemExit("找不到 data/prompts.json 的本地副本，也没有下载成功。") from exc
    return json.loads(dest.read_text(encoding="utf-8"))


def _clean_text(value: Any) -> str:
    text = str(value or "")
    text = URL_RE.sub("", text)
    text = BRAND_RE.sub("", text)
    return text.strip()


def _duration_hint(prompt_zh: str, prompt_en: str) -> float | None:
    blob = f"{prompt_zh}\n{prompt_en}"
    for mark, seconds in CN_SECONDS.items():
        if mark in blob:
            return float(seconds)
    for pattern in DURATION_PATTERNS:
        match = pattern.search(blob)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


def _single_take(prompt_zh: str, prompt_en: str) -> bool:
    blob = f"{prompt_zh}\n{prompt_en}".lower()
    return any(mark.lower() in blob for mark in SINGLE_TAKE_MARKS)


def _categories(kind: str, topic: str) -> list[str]:
    if kind == "image":
        return ["平面作品", "社媒视频"]
    cats = ["社媒视频"]
    if topic == "story":
        cats.append("剧情影像")
    if topic in {"fashion", "transition"}:
        cats.append("宣传广告")
    return cats


def _cover_path(template_id: str) -> str:
    cover = OUT_DIR / "covers" / f"{template_id}.png"
    if cover.exists():
        return str(cover.relative_to(ROOT)).replace("\\", "/")
    return ""


def import_templates() -> dict[str, Any]:
    raw = _load_source()
    prompts = list(raw.get("prompts") or [])
    items: list[dict[str, Any]] = []
    for row in prompts:
        slug = str(row.get("slug") or "").strip()
        if not slug:
            raise SystemExit("有一条模板没有内部编号，已停止导入。")
        kind = str(row.get("kind") or "").strip()
        if kind not in {"video", "image"}:
            raise SystemExit(f"模板 {slug} 的类型不是视频或图片，已停止导入。")
        source_topic = row.get("topicSlug")
        topic = TOPIC_MAP.get(str(source_topic or "").strip(), "other")
        prompt_zh = _clean_text(row.get("promptZh"))
        prompt_en = _clean_text(row.get("promptEn"))
        item = {
            "id": slug,
            "kind": kind,
            "category": _categories(kind, topic),
            "topic": topic,
            "ratio": str(row.get("ratio") or "").replace("：", ":").strip(),
            "titleZh": _clean_text(row.get("titleZh")),
            "titleEn": _clean_text(row.get("titleEn")),
            "tagsZh": [_clean_text(tag) for tag in (row.get("tagsZh") or []) if _clean_text(tag)],
            "tagsEn": [_clean_text(tag) for tag in (row.get("tagsEn") or []) if _clean_text(tag)],
            "promptZh": prompt_zh,
            "promptEn": prompt_en,
            "durationHint": _duration_hint(prompt_zh, prompt_en),
            "singleTake": _single_take(prompt_zh, prompt_en),
            "source": "builtin",
            "owner": "",
            "cover": _cover_path(slug),
        }
        items.append(item)

    videos = sum(1 for item in items if item["kind"] == "video")
    images = sum(1 for item in items if item["kind"] == "image")
    counts: dict[str, int] = {}
    for item in items:
        counts[item["topic"]] = counts.get(item["topic"], 0) + 1

    reasons = []
    if len(items) != 132:
        reasons.append(f"总数是 {len(items)}，不是 132")
    if videos != 120 or images != 12:
        reasons.append(f"视频 {videos}、图片 {images}，不是视频 120、图片 12")
    for topic, expected in EXPECTED_TOPIC_COUNTS.items():
        got = counts.get(topic, 0)
        if got != expected:
            reasons.append(f"主题 {topic} 是 {got} 条，不是 {expected} 条")
    if reasons:
        raise SystemExit("数量不符，已停止导入：" + "；".join(reasons))

    blob = json.dumps({"topics": TOPICS, "templates": items}, ensure_ascii=False)
    if "museaigen" in blob.lower() or "http://" in blob.lower() or "https://" in blob.lower():
        raise SystemExit("清洗后仍能检索到来源品牌或外链，已停止导入。")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "covers").mkdir(parents=True, exist_ok=True)
    TEMPLATES_PATH.write_text(json.dumps({"topics": TOPICS, "templates": items}, ensure_ascii=False, indent=2), encoding="utf-8")
    index = {
        "topics": TOPICS,
        "items": [
            {
                "id": item["id"],
                "kind": item["kind"],
                "category": item["category"],
                "topic": item["topic"],
                "ratio": item["ratio"],
                "titleZh": item["titleZh"],
                "titleEn": item["titleEn"],
                "tagsZh": item["tagsZh"],
                "tagsEn": item["tagsEn"],
                "durationHint": item["durationHint"],
                "singleTake": item["singleTake"],
                "source": item["source"],
            }
            for item in items
        ],
        "counts": {
            "total": len(items),
            "video": videos,
            "image": images,
            "topics": counts,
        },
    }
    INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return index["counts"]


def main() -> None:
    counts = import_templates()
    curated_dir = OUT_DIR / "curated"
    if curated_dir.exists() and any(curated_dir.glob("*.json")):
        import subprocess

        subprocess.run(
            [sys.executable, str(Path(__file__).with_name("reorganize_style_templates.py"))],
            check=True,
        )
        return
    print(
        f"已导入 {counts['total']} 条（视频 {counts['video']}、图片 {counts['image']}）。"
        f"其他精选 {counts['topics'].get('other', 0)} 条。"
    )


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"导入没有完成：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
