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
TYPE_OR_BADGE = {
    "广告",
    "宣传广告",
    "作品类型",
    "角标",
    "广告角标",
    "画面包装",
    "微短剧",
    "短剧",
    "剧情影像",
    "电影",
    "电视剧",
    "宣传片",
    "社媒视频",
    "社交短片",
}
QUOTE = re.compile(r"[“\"「『]([^”\"」』]+)[”\"」』]")
BEAT_HEAD = re.compile(
    r"镜头[一二三四五六七八九十\d]+[（(]?\s*(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+(?:\.\d+)?)\s*秒"
)
TIME_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+(?:\.\d+)?)\s*秒")
CLOCK_RANGE = re.compile(
    r"(\d+):(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+):(\d+(?:\.\d+)?)"
)
DUR_TAIL = re.compile(r"[｜|]\s*(\d+(?:\.\d+)?)\s*秒")
SCREEN_STOP = re.compile(r"^(画面|音效|旁白|对白|画外音|台词|解说|镜头)")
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


def split_screen_phrases(cell: str) -> list[str]:
    raw = cell or ""
    if "\n" in raw:
        found: list[str] = []
        for line in raw.splitlines():
            found.extend(split_screen_phrases(line))
        return found
    text = SCREEN_LABEL.sub("", _clean(raw)).strip(" ：:")
    quoted = [_clean(item).strip("“”\"「」『』") for item in QUOTE.findall(text) if _clean(item)]
    if quoted:
        return [item for item in quoted if item and not is_type_or_badge(item)]
    parts = re.split(r"[；;、/／｜|]", text)
    if len(parts) == 1:
        spaced = [item for item in re.split(r"\s+", text) if item]
        if len(spaced) >= 2 and all(len(_plain(item)) == 1 for item in spaced):
            parts = spaced
    found = []
    for part in parts:
        item = _clean(part).strip("“”\"「」『』")
        if item and item not in {"画面文字", "主文字"} and not looks_like_notes(item) and not is_type_or_badge(item):
            found.append(item)
    return found


def is_type_or_badge(text: str) -> bool:
    return _plain(text) in TYPE_OR_BADGE


def _split_screens(cell: str) -> list[str]:
    return split_screen_phrases(cell)


def _clock_seconds(minute: str, second: str) -> float:
    return int(minute) * 60 + float(second)


def _beat_span(head: str, block: str, cursor: float) -> tuple[float, float]:
    clock = CLOCK_RANGE.search(head) or CLOCK_RANGE.search(block)
    ranged = BEAT_HEAD.search(head) or TIME_RANGE.search(head) or TIME_RANGE.search(block)
    duration = 0.0
    dur_match = re.search(r"时长\s*[：:]\s*(\d+(?:\.\d+)?)\s*秒", block) or DUR_TAIL.search(head)
    if dur_match:
        duration = float(dur_match.group(1))
    if clock:
        start = _clock_seconds(clock.group(1), clock.group(2))
        end = _clock_seconds(clock.group(3), clock.group(4))
        return start, end
    if ranged:
        return float(ranged.group(1)), float(ranged.group(2))
    start = cursor
    end = cursor + (duration or 3.0)
    return start, end


def known_phrases(*texts: str, brand: str = "") -> list[str]:
    found: list[str] = []
    for text in texts:
        for match in QUOTE.finditer(text or ""):
            item = _clean(match.group(1)).strip("“”\"「」『』")
            if item and item not in found and not looks_like_notes(item):
                found.append(item)
        for beat in parse_script_beats(text or ""):
            for item in beat.get("screens") or []:
                if item and item not in found:
                    found.append(item)
    if brand and brand not in found:
        found.append(brand)
    if brand.endswith("茶") and len(brand) >= 3:
        stem = brand[:-1]
        if stem not in found:
            found.append(stem)
    return found


def join_split_word(parts: list[str], known: list[str], brand: str = "") -> str:
    cleaned = [_plain(item) for item in parts if _plain(item)]
    if len(cleaned) < 2 or any(len(item) != 1 for item in cleaned):
        return ""
    joined = "".join(cleaned)
    pool = list(known)
    if brand:
        pool.append(brand)
        if brand.endswith("茶") and len(brand) >= 3:
            pool.append(brand[:-1])
    if joined in pool or joined == brand or (brand and brand.startswith(joined) and len(joined) >= 2):
        return joined
    if any(item == joined or item.startswith(joined) for item in pool if item):
        return joined
    return ""


def restore_phrase(text: str, corpus: str, brand: str = "") -> str:
    value = _clean(text).strip("“”\"「」『』")
    if not value:
        return ""
    core = value.rstrip("。．.！!？?")
    punct = value[len(core) :]
    if brand.endswith("茶") and core.endswith("一杯清"):
        return core + "茶" + (punct or "。")
    return value


def display_title(raw: str, corpus: str, brand: str = "") -> str:
    phrases = split_screen_phrases(raw)
    if not phrases and _clean(raw) and not looks_like_notes(raw) and not is_type_or_badge(raw):
        phrases = [_clean(raw).strip("“”\"「」")]
    if not phrases:
        return ""
    known = known_phrases(corpus, brand=brand)
    joined = join_split_word(phrases, known, brand)
    if joined:
        return restore_phrase(joined, corpus, brand)
    restored = [restore_phrase(item, corpus, brand) for item in phrases if not is_type_or_badge(item)]
    return "\n".join(item for item in restored if item and not is_type_or_badge(item))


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
                "screen_raw": screen_cell,
                "spoken": spoken,
            }
        )
        cursor = end
    return beats


VO_LINE = re.compile(r"^\[(?:VO|画外音|旁白|对白)\]\s*(?:[^：:]{0,16}[：:])?\s*(.+)$", re.I)
SCREEN_TAG = re.compile(r"^\[画面文字\]\s*(?:[^：:]{0,16}[：:])?\s*(.+)$")
TIMED_LINE = re.compile(r"^[（(]\s*(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+(?:\.\d+)?)\s*s?\s*[）)]\s*(.*)$")
SHOT_BLOCK_HEAD = re.compile(r"^【\s*镜头\s*[一二三四五六七八九十\d]+\s*】\s*$")
SHOT_DURATION_LINE = re.compile(
    r"^时长\s*[：:]\s*(\d+(?:\.\d+)?)\s*[—\-–~至到]\s*(\d+(?:\.\d+)?)\s*秒?\s*$"
)
VISUAL_LABEL = re.compile(r"^画面\s*[：:]\s*(.+)$")


def _empty_timed_beat(start: float | None = None, end: float | None = None, visual: str = "") -> dict[str, Any]:
    return {
        "start": start,
        "end": end,
        "screens": [],
        "screen_raw": "",
        "spoken": "",
        "visual": visual,
    }


def _finish_timed_beats(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    finished: list[dict[str, Any]] = []
    for beat in beats:
        if beat.get("start") is None or beat.get("end") is None:
            continue
        if float(beat["end"]) > float(beat["start"]):
            beat["start"] = float(beat["start"])
            beat["end"] = float(beat["end"])
            finished.append(beat)
    return finished


def _parse_parenthetical_timed_beats(script: str) -> list[dict[str, Any]]:
    beats: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        timed = TIMED_LINE.match(line)
        if timed:
            if current:
                beats.append(current)
            visual = _clean(timed.group(3))
            current = _empty_timed_beat(float(timed.group(1)), float(timed.group(2)), visual)
            continue
        if current is None:
            continue
        vo = VO_LINE.match(line)
        if vo:
            spoken = _clean(vo.group(1))
            current["spoken"] = "" if is_silent(spoken) else spoken
            continue
        screen = SCREEN_TAG.match(line)
        if screen:
            body = _clean(screen.group(1))
            if body and not is_type_or_badge(body):
                current["screens"].append(body)
                current["screen_raw"] = "／".join(current["screens"])
    if current:
        beats.append(current)
    return _finish_timed_beats(beats)


def _parse_shot_block_timed_beats(script: str) -> list[dict[str, Any]]:
    """确认稿里【镜头1】下一行写时长：0—4秒。"""
    beats: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if SHOT_BLOCK_HEAD.match(line):
            if current:
                beats.append(current)
            current = _empty_timed_beat()
            continue
        if current is None:
            continue
        duration = SHOT_DURATION_LINE.match(line)
        if duration:
            current["start"] = float(duration.group(1))
            current["end"] = float(duration.group(2))
            continue
        visual = VISUAL_LABEL.match(line)
        if visual:
            current["visual"] = _clean(visual.group(1))
            continue
        if SCREEN_LABEL.match(line) or line.startswith("画面文字"):
            body = SCREEN_LABEL.sub("", line).strip(" ：:")
            while body.startswith("画面文字"):
                body = SCREEN_LABEL.sub("", body).strip(" ：:")
            if body and not is_type_or_badge(body):
                current["screens"].extend(_split_screens(body) or [body])
                current["screen_raw"] = "／".join(current["screens"])
            continue
        if SPOKEN_LABEL.match(line):
            spoken = SPOKEN_LABEL.sub("", line).strip()
            current["spoken"] = "" if is_silent(spoken) else _clean(spoken)
            continue
        vo = VO_LINE.match(line)
        if vo:
            spoken = _clean(vo.group(1))
            current["spoken"] = "" if is_silent(spoken) else spoken
            continue
        screen = SCREEN_TAG.match(line)
        if screen:
            body = _clean(screen.group(1))
            if body and not is_type_or_badge(body):
                current["screens"].append(body)
                current["screen_raw"] = "／".join(current["screens"])
    if current:
        beats.append(current)
    return _finish_timed_beats(beats)


def parse_timed_beats(script: str) -> list[dict[str, Any]]:
    beats = _parse_parenthetical_timed_beats(script)
    if beats:
        return beats
    return _parse_shot_block_timed_beats(script)


def parse_script_beats(script: str) -> list[dict[str, Any]]:
    table = parse_table_beats(script)
    if table:
        return table
    timed = parse_timed_beats(script)
    if timed:
        return timed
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
        start, end = _beat_span(head, block, cursor)
        duration = max(0.5, end - start)
        screens: list[str] = []
        spoken = ""
        screen_raw = ""
        collecting = False
        raw_parts: list[str] = []
        for raw in block.splitlines():
            line = re.sub(r"^[#*\-\s]+", "", raw).strip()
            if not line:
                continue
            if SCREEN_LABEL.match(line) or line.startswith("画面文字"):
                collecting = True
                body = SCREEN_LABEL.sub("", line).strip(" ：:")
                while body.startswith("画面文字"):
                    body = SCREEN_LABEL.sub("", body).strip(" ：:")
                    if body.startswith("画面文字"):
                        body = body[4:].strip(" ：:")
                if body and body not in {"画面文字"}:
                    raw_parts.append(body)
                    screens.extend(_split_screens(body))
                continue
            if collecting:
                if SPOKEN_LABEL.match(line) or SCREEN_STOP.match(line):
                    collecting = False
                elif not looks_like_notes(line) and not is_type_or_badge(line) and len(_plain(line)) <= 24:
                    raw_parts.append(line)
                    screens.extend(_split_screens(line) or [_clean(line)])
                    continue
                else:
                    collecting = False
            if SPOKEN_LABEL.match(line):
                spoken = SPOKEN_LABEL.sub("", line).strip()
        screen_raw = "／".join(raw_parts)
        spoken = "" if is_silent(spoken) else _clean(spoken)
        beats.append(
            {
                "start": start,
                "end": end,
                "screens": [item for item in screens if item],
                "screen_raw": screen_raw,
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
    for match in re.finditer(r"^\[(?:VO|画外音|旁白|对白)\]\s*(?:[^：:]{0,16}[：:])?\s*(.+)$", script or "", flags=re.M | re.I):
        spoken = _clean(match.group(1))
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


BADGE_CLAUSE = re.compile(
    r"[；;，,\s]*(?:右上角)?(?:常驻)?角标[：:\s]*[“\"「『]?广告[”\"」』]?(?:常驻)?"
)
BADGE_LINE = re.compile(r"^(?:右上角)?(?:常驻)?角标[：:\s]*[“\"「『]?广告[”\"」』]?$")


def strip_type_badge_text(script: str) -> str:
    lines = []
    for raw in (script or "").splitlines():
        plain = re.sub(r"^[#*\-\s]+", "", raw.strip())
        if BADGE_LINE.match(plain) or is_type_or_badge(plain):
            continue
        line = BADGE_CLAUSE.sub("", raw).rstrip(" ；;，,")
        lines.append(line)
    return "\n".join(lines)


def repair_script_titles(script: str, plan: str = "", idea: str = "", brand: str = "") -> str:
    script = strip_type_badge_text(script)
    corpus = "\n".join(part for part in (script, plan, idea, brand) if part)
    lines = []
    header: list[str] = []
    collecting = False
    for raw in (script or "").splitlines():
        line = raw
        stripped = raw.strip()
        plain = re.sub(r"^[#*\-\s]+", "", stripped)
        if stripped.startswith("|"):
            collecting = False
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            labels = "".join(cells)
            if not header and ("旁白" in labels or "对白" in labels) and ("画面" in labels or "字幕" in labels):
                header = cells
            elif header and not all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells):
                mapping = {header[i]: i for i in range(len(header))}
                key = "画面文字" if "画面文字" in mapping else ("字幕" if "字幕" in mapping else "")
                if key:
                    index = mapping[key]
                    if index < len(cells):
                        cells[index] = display_title(cells[index], corpus, brand).replace("\n", "／")
                        line = "| " + " | ".join(cells) + " |"
        elif SCREEN_LABEL.match(plain) or plain.startswith("画面文字"):
            collecting = True
            body = SCREEN_LABEL.sub("", plain).strip(" ：:")
            while body.startswith("画面文字"):
                body = body[4:].strip(" ：:")
            repaired = display_title(body, corpus, brand).replace("\n", "／") if body else ""
            line = f"画面文字：{repaired}" if repaired else "画面文字："
        elif collecting:
            if SPOKEN_LABEL.match(plain) or SCREEN_STOP.match(plain) or plain.startswith("镜头"):
                collecting = False
            elif is_type_or_badge(plain):
                line = ""
            elif plain and not looks_like_notes(plain) and len(_plain(plain)) <= 24:
                line = display_title(plain, corpus, brand).replace("\n", "／") or plain
            else:
                collecting = False
        lines.append(line)
    return "\n".join(lines)


def align_shot_text(
    shot: dict[str, Any],
    script: str,
    start: float,
    brand: str,
    used_spoken: set[str],
    plan: str = "",
    idea: str = "",
    beat_index: int = 0,
    beat_count: int = 1,
) -> tuple[str, str]:
    beats = parse_script_beats(script)
    screens = screen_catalog(script)
    spoken = spoken_catalog(script)
    duration = float(shot.get("duration") or 2.4)
    beat = beat_at(beats, start + duration / 2.0)
    visual = str(shot.get("visual") or "")
    subtitle = str(shot.get("subtitle") or "")
    dialogue = str(shot.get("dialogue") or "")
    corpus = "\n".join(part for part in (script, plan, idea, brand) if part)

    source = ""
    if beat:
        source = str(beat.get("screen_raw") or "／".join(beat.get("screens") or []))
    if not source and subtitle and not looks_like_notes(subtitle, visual):
        source = subtitle
    title = display_title(source, corpus, brand)
    phrases = [item for item in title.split("\n") if item]
    if len(phrases) > 1 and beat_count > 1:
        title = phrases[min(beat_index, len(phrases) - 1)]
    if not title and screens:
        for item in screens:
            if item in subtitle or item in visual:
                title = restore_phrase(item, corpus, brand)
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
