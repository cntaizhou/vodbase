"""motion-prompt 运镜与动效术语库（MIT）。

术语数据在 `references/motion-prompt/terms.json`，来自 showheyohtaki/motion-prompt。
只做术语检索与提示词参考：写分镜和视频提示词时带上标准术语，不生成画面，
也不在界面里把上游名称当主标识。
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.paths import ROOT

TERMS_PATH = ROOT / "references" / "motion-prompt" / "terms.json"
_CACHE: list[dict[str, Any]] | None = None

# 中文常用说法 → 术语 slug，覆盖分镜里最常见的运镜写法
KEYWORDS: dict[str, tuple[str, ...]] = {
    "pan": ("摇镜", "摇镜头", "横摇", "扫过", "左右移", "环视"),
    "tilt": ("仰拍", "俯仰", "上下摇", "抬头", "低头"),
    "dolly-in": ("推镜", "推近", "推进", "前推", "向前", "慢慢推", "缓慢推"),
    "zoom-in": ("变焦", "放大", "拉近"),
    "tracking-shot": ("跟拍", "跟随", "平移", "横移", "tracking", "横摇跟随"),
    "orbit-arc-shot": ("环绕", "绕主体", "旋转", "orbit"),
    "crane-up": ("升镜", "升起", "上升", "摇臂"),
    "dolly-zoom-vertigo": ("滑动变焦", "希区柯克", "变焦眩晕", "vertigo"),
    "rack-focus": ("焦点", "虚化", "移焦", "对焦"),
    "handheld": ("手持", "晃动", "呼吸感"),
    "fpv-drone-shot": ("穿越机", "无人机", "航拍", "drone", "fpv"),
    "dutch-angle": ("斜角", "倾斜", "歪斜", "荷兰角"),
    "slow-motion": ("慢动作", "升格", "慢镜", "slow motion"),
    "speed-ramp": ("变速", "速度渐变", "快慢"),
    "time-lapse": ("延时", "timelapse", "time lapse"),
    "freeze-frame": ("定格", "画面静止", "freeze"),
    "jump-cut": ("跳切", "跳跃剪辑"),
    "match-cut": ("匹配剪辑", "动作衔接", "相似形状"),
    "whip-pan": ("甩镜", "快速横摇", "甩"),
    "cross-dissolve": ("叠化", "溶解", "交错溶解", "cross"),
    "wipe": ("划像", "擦拭转场", "划变"),
    "smash-cut": ("突切", "硬切"),
    "j-cut": ("j 型剪辑", "先声后画", "声音先入"),
    "l-cut": ("l 型剪辑", "声音延续"),
    "pedestal": ("升降", "上下平移"),
    "barrel-roll": ("横滚", "翻滚", "旋转一圈"),
    "hyperlapse": ("移动延时", "延时移动"),
    "long-take": ("长镜头", "一镜到底", "不间断"),
    "steadicam": ("斯坦尼康", "稳定器", "平稳移动"),
    "follow-shot": ("背后跟", "跟随背影", "跟着走"),
    "locked-off-shot": ("固定镜头", "固定机位", "机位固定", "不动"),
    "fly-through": ("穿越", "穿过", "穿门", "穿窗"),
    "low-angle": ("低角度", "仰视", "仰角"),
    "high-angle": ("高角度", "俯视", "俯拍", "俯角"),
    "pov-shot": ("主观镜头", "第一人称", "pov"),
    "over-the-shoulder": ("过肩", "越肩"),
    "birds-eye-view": ("鸟瞰", "上帝视角", "正上方", "航拍俯瞰"),
    "deep-focus": ("深焦", "全景深"),
    "establishing-shot": ("定场", "开场远景", "交代环境"),
    "extreme-close-up": ("大特写", "局部特写", "眼睛特写", "指尖"),
    "insert-shot": ("插入镜头", "细节特写", "特写插入"),
    "morph-cut": ("变形剪切", "morph"),
    "fade-to-black": ("淡出", "黑场", "渐黑"),
    "iris-out": ("圈出", "圆形收拢"),
    "cutaway": ("切出", "插入反应", "切换对象"),
    "cross-cutting": ("交叉剪辑", "平行剪辑"),
    "bullet-time": ("子弹时间", "时间静止"),
    "montage": ("蒙太奇", "一组短镜头"),
}


def load_catalog() -> dict[str, Any]:
    try:
        return json.loads(TERMS_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"terms": []}


def all_terms() -> list[dict[str, Any]]:
    global _CACHE
    if _CACHE is None:
        _CACHE = list(load_catalog().get("terms") or [])
    return _CACHE


def _zh(term: dict[str, Any], field: str) -> str:
    value = term.get(field) or {}
    if isinstance(value, str):
        return value
    return str(value.get("zh") or "")


def _en(term: dict[str, Any], field: str) -> str:
    value = term.get(field) or {}
    if isinstance(value, str):
        return value
    return str(value.get("en") or "")


def _haystack(term: dict[str, Any]) -> str:
    parts = [
        str(term.get("slug") or ""),
        _zh(term, "name"),
        _en(term, "name"),
        _zh(term, "meaning"),
        _en(term, "meaning"),
        _zh(term, "use"),
        _en(term, "use"),
        " ".join(str(tag) for tag in (term.get("tags") or [])),
    ]
    return " ".join(parts).lower()


def search_terms(query: str = "", limit: int = 8, packs: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    terms = all_terms()
    if packs:
        terms = [t for t in terms if any(str(t.get("pack") or "").startswith(p) for p in packs)]
    q = str(query or "").strip().lower()
    if not q:
        ordered = [t for t in terms if str(t.get("pack") or "").startswith("camera")]
        ordered += [t for t in terms if not str(t.get("pack") or "").startswith("camera")]
        return ordered[:limit]
    tokens = [tok for tok in re.split(r"[\s,，、/;；]+", q) if tok]
    scored: list[tuple[int, dict[str, Any]]] = []
    for term in terms:
        hay = _haystack(term)
        score = 0
        for token in tokens:
            if token in hay:
                score += 2 if token in str(term.get("slug") or "") else 1
        if score:
            scored.append((score, term))
    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("id"))))
    return [term for _, term in scored[:limit]]


def match_terms(text: str, limit: int = 3) -> list[dict[str, Any]]:
    """从一句运镜/画面描述里匹配术语：先按关键词表，按术语本身的中文名兜底。"""
    raw = str(text or "").strip()
    if not raw:
        return []
    lowered = raw.lower()
    by_slug = {str(t.get("slug")): t for t in all_terms()}
    matched: list[dict[str, Any]] = []
    seen: set[str] = set()
    for slug, words in KEYWORDS.items():
        if slug in by_slug and any(word in lowered for word in words):
            matched.append(by_slug[slug])
            seen.add(slug)
        if len(matched) >= limit:
            return matched[:limit]
    for term in all_terms():
        slug = str(term.get("slug"))
        if slug in seen:
            continue
        name_zh = _zh(term, "name")
        if len(name_zh) >= 2 and name_zh in raw:
            matched.append(term)
            seen.add(slug)
        if len(matched) >= limit:
            break
    return matched[:limit]


def term_line(term: dict[str, Any]) -> str:
    name_zh = _zh(term, "name")
    name_en = _en(term, "name")
    meaning = _zh(term, "meaning")
    label = f"{name_zh}（{name_en}）" if name_en and name_en != name_zh else name_zh
    return f"{label}：{meaning}" if meaning else label


def suggest_terms(text: str, limit: int = 3) -> list[str]:
    return [term_line(term) for term in match_terms(text, limit=limit)]


def storyboard_hint(script: str = "", limit: int = 4) -> str:
    """给分镜提示词用的术语参考：从确认稿匹配到就列出来，没匹配到就列常用镜头运动。"""
    terms = match_terms(script, limit=limit)
    if not terms:
        terms = [t for t in all_terms() if str(t.get("pack") or "").startswith("camera")][:limit]
    if not terms:
        return ""
    lines = "；".join(term_line(term) for term in terms)
    return f"\n写 camera 字段时可参考这些标准运镜术语（只写看得见的结果）：{lines}。"


def shot_video_hint(shot: dict[str, Any], limit: int = 2) -> str:
    text = " ".join(
        str(shot.get(key) or "")
        for key in ("camera", "visual", "video_prompt", "transition", "director_camera")
    )
    terms = match_terms(text, limit=limit)
    if not terms:
        return ""
    return "运镜术语参考：" + "；".join(term_line(term) for term in terms)
