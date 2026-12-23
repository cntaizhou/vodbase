from __future__ import annotations

import re
from typing import Any

NOTE_MARKERS = (
    "画面",
    "动效",
    "留白质感",
    "随水纹",
    "最后落定",
    "淡入淡出",
    "水印淡入",
    "镜头",
    "定版",
    "推入",
    "浮出",
    "入画",
    "剪影",
    "整体",
)
SILENT = {"", "无", "无。", "没有", "无旁白", "无对白", "无台词"}
QUOTE = re.compile(r"[“\"「『]([^”\"」』]+)[”\"」』]")
BEAT_HEAD = re.compile(
    r"镜头[一二三四五六七八九十\d]+[（(]?\s*(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+(?:\.\d+)?)\s*秒"
)
TIME_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+(?:\.\d+)?)\s*秒")
SPOKEN_LABEL = re.compile(r"^(旁白|对白|画外音|台词|解说)\s*[：:]")
SCREEN_LABEL = re.compile(r"^(画面文字|主文字|主标|副标|字幕|行动号召)\s*[：:]")


def _clean(text: str) -> str:
    return " ".join((text or "").split()).strip()


def _plain(text: str) -> str:
    value = _clean(text)
    value = value.strip("“”\"'‘’「」『』。．.！!？? ")
    return value


def is_silent(text: str) -> bool:
    value = _clean(text)
    if value in SILENT:
        return True
    if re.match(r"^无[（(]", value):
        return True
    if value.startswith("无") and any(token in value for token in ("旁白", "对白", "音效", "留白", "水滴")):
        return True
    return False


def looks_like_notes(text: str, visual: str = "") -> bool:
    value = _clean(text)
    if not value:
        return False
    if visual and _plain(value) == _plain(visual):
        return True
    if is_silent(value):
        return True
    if len(value) > 22 and any(mark in value for mark in NOTE_MARKERS):
        return True
    if any(mark in value for mark in ("留白质感", "随水纹", "最后落定", "淡入淡出", "画面动效")):
        return True
    if "；" in value and any(mark in value for mark in ("水印", "画面", "落定", "浮出")):
        return True
    return False


def _split_screens(cell: str) -> list[str]:
    quoted = [_plain(item) for item in QUOTE.findall(cell or "") if _plain(item)]
    if quoted:
        return quoted
    parts = re.split(r"[；;、,/｜|]", cell or "")
    found = []
    for part in parts:
        item = _plain(part)
        if item and item not in {"画面文字", "主文字"} and not looks_like_notes(item):
            found.append(item)
    return found


def parse_table_beats(script: str) -> list[dict[str, Any]]:
    beats: list[dict[str, Any]] = []
    header: list[str] = []
    cursor = 0.0
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells or all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells):
            continue
        labels = "".join(cells)
        if not header and ("旁白" in labels or "对白" in labels) and ("画面" in labels or "字幕" in labels):
            header = cells
            continue
        if not header:
            continue
        mapping = {header[i]: cells[i] if i < len(cells) else "" for i in range(len(header))}
        time_cell = mapping.get("时长") or mapping.get("时间") or ""
        screen_cell = mapping.get("画面文字") or mapping.get("字幕") or mapping.get("画面字幕") or ""
        spoken_cell = mapping.get("旁白") or mapping.get("对白") or mapping.get("台词") or mapping.get("画外音") or ""
        ranged = TIME_RANGE.search(time_cell) or TIME_RANGE.search(line)
        duration = 0.0
        dur_match = re.search(r"(\d+(?:\.\d+)?)\s*秒", time_cell)
        if dur_match and not ranged:
            duration = float(dur_match.group(1))
        if ranged:
            start = float(ranged.group(1))
            end = float(ranged.group(2))
        else:
            start = cursor
            end = cursor + (duration or 3.0)
        spoken = "" if is_silent(spoken_cell) else _clean(spoken_cell)
        beats.append(
            {
                "start": start,
                "end": end,
                "screens": _split_screens(screen_cell),
                "spoken": spoken,
            }
        )
        cursor = end
    return beats


def parse_script_beats(script: str) -> list[dict[str, Any]]:
    table = parse_table_beats(script)
    if table:
        return table
    text = script or ""
    heads = list(re.finditer(r"\*\*?镜头[^\n]*", text))
    if not heads:
        heads = list(re.finditer(r"^镜头[^\n]*", text, flags=re.M))
    beats: list[dict[str, Any]] = []
    cursor = 0.0
    for index, match in enumerate(heads):
        start_at = match.start()
        end_at = heads[index + 1].start() if index + 1 < len(heads) else len(text)
        block = text[start_at:end_at]
        head = match.group(0)
        ranged = BEAT_HEAD.search(head) or TIME_RANGE.search(head)
        duration = 0.0
        dur_match = re.search(r"时长\s*[：:]\s*(\d+(?:\.\d+)?)\s*秒", block)
        if dur_match:
            duration = float(dur_match.group(1))
        if ranged:
            start = float(ranged.group(1))
            end = float(ranged.group(2))
        else:
            start = cursor
            end = cursor + (duration or 3.0)
        if duration <= 0:
            duration = max(0.5, end - start)
        screens: list[str] = []
        spoken = ""
        for raw in block.splitlines():
            line = re.sub(r"^[#*\-\s]+", "", raw).strip()
            if not line:
                continue
            if SCREEN_LABEL.match(line) or "画面文字" in line[:8]:
                screens.extend(_split_screens(line))
            if SPOKEN_LABEL.match(line):
                spoken = SPOKEN_LABEL.sub("", line).strip()
        spoken = "" if is_silent(spoken) else _clean(spoken)
        beats.append(
            {
                "start": start,
                "end": end,
                "screens": [item for item in screens if item],
                "spoken": spoken,
            }
        )
        cursor = end
    return beats


def spoken_catalog(script: str) -> set[str]:
    lines = set()
    for beat in parse_script_beats(script):
        if beat["spoken"]:
            lines.add(_plain(beat["spoken"]))
    for match in re.finditer(r"(旁白|对白|画外音|台词|解说)\s*[：:]\s*(.+)", script or ""):
        spoken = _clean(match.group(2))
        if not is_silent(spoken):
            lines.add(_plain(spoken))
    return {item for item in lines if item}


def screen_catalog(script: str) -> list[str]:
    found: list[str] = []
    for beat in parse_script_beats(script):
        for item in beat["screens"]:
            if item not in found:
                found.append(item)
    if not found:
        for match in QUOTE.finditer(script or ""):
            item = _plain(match.group(1))
            if item and item not in found and not looks_like_notes(item):
                found.append(item)
    return found


def beat_at(beats: list[dict[str, Any]], moment: float) -> dict[str, Any] | None:
    if not beats:
        return None
    for beat in beats:
        if beat["start"] <= moment < beat["end"] or (moment == beat["end"] and beat is beats[-1]):
            return beat
    if moment < beats[0]["start"]:
        return beats[0]
    return beats[-1]


def _title_from_screens(screens: list[str], subtitle: str) -> str:
    value = _plain(subtitle)
    if value and not looks_like_notes(subtitle):
        return _clean(subtitle).strip("“”\"「」")
    if screens:
        return screens[0]
    return ""


def align_shot_text(
    shot: dict[str, Any],
    script: str,
    start: float,
    brand: str,
    used_spoken: set[str],
) -> tuple[str, str]:
    beats = parse_script_beats(script)
    screens = screen_catalog(script)
    spoken = spoken_catalog(script)
    duration = float(shot.get("duration") or 2.4)
    beat = beat_at(beats, start + duration / 2.0)
    visual = str(shot.get("visual") or "")
    subtitle = str(shot.get("subtitle") or "")
    dialogue = str(shot.get("dialogue") or "")

    title = ""
    if subtitle and not looks_like_notes(subtitle, visual):
        title = _clean(subtitle).strip("“”\"「」")
    elif beat:
        title = _title_from_screens(beat.get("screens") or [], subtitle)
    if not title and screens:
        for item in screens:
            if item in subtitle or item in visual:
                title = item
                break
    if not title:
        title = _plain(brand) or "千幕"

    caption = ""
    dialogue_plain = _plain(dialogue)
    if dialogue_plain and not looks_like_notes(dialogue, visual) and (not spoken or dialogue_plain in spoken):
        caption = _clean(dialogue)
    elif beat and beat.get("spoken") and _plain(beat["spoken"]) not in used_spoken:
        caption = beat["spoken"]
    if caption:
        used_spoken.add(_plain(caption))
        if title and _plain(caption) == _plain(title):
            caption = ""
    return title, caption


def brand_from_payload(payload: dict[str, Any], name: str = "") -> str:
    idea = str(payload.get("idea") or "")
    for token in ("湖畔茶",):
        if token in idea or token in (payload.get("script") or "") or token in name:
            return token
    screens = screen_catalog(str(payload.get("script") or ""))
    if screens:
        return screens[-1] if len(screens[-1]) <= 8 else screens[0]
    first = next((line.strip() for line in idea.splitlines() if line.strip()), "")
    if first:
        return first[:8]
    return _plain(name) or "千幕"
