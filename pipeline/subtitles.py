from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from app.paths import ROOT, RUNTIME
from pipeline.onscreen import is_silent, parse_script_beats

FUNASR_SCRIPT = ROOT / "pipeline" / "funasr_worker.py"


def funasr_python() -> Path | None:
    path = RUNTIME / "funasr-venv" / "Scripts" / "python.exe"
    return path if path.exists() else None


def _srt_time(seconds: float) -> str:
    total = max(0.0, float(seconds))
    hours = int(total // 3600)
    minutes = int((total % 3600) // 60)
    secs = int(total % 60)
    millis = int(round((total - int(total)) * 1000))
    if millis == 1000:
        secs += 1
        millis = 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def script_cues(script: str, shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    beats = parse_script_beats(script)
    cursor = 0.0
    used = set()
    for shot in shots:
        duration = float(shot.get("duration") or 2.4)
        spoken = str(shot.get("dialogue") or "").strip()
        if not spoken or is_silent(spoken):
            cursor += duration
            continue
        key = spoken.strip("。．. ")
        if key in used:
            cursor += duration
            continue
        used.add(key)
        cues.append({"start": cursor, "end": cursor + duration, "text": spoken})
        cursor += duration
    if cues:
        return cues
    for beat in beats:
        spoken = str(beat.get("spoken") or "").strip()
        if spoken and not is_silent(spoken):
            cues.append({"start": float(beat["start"]), "end": float(beat["end"]), "text": spoken})
    return cues


def parse_srt_time(value: str) -> float:
    text = (value or "").strip()
    found = re.fullmatch(r"(\d{1,2}):(\d{1,2}):(\d{1,2})[,.](\d{1,3})", text)
    if found:
        hours, minutes, seconds, millis = (int(found.group(1)), int(found.group(2)), int(found.group(3)), int(found.group(4).ljust(3, "0")[:3]))
        return hours * 3600 + minutes * 60 + seconds + millis / 1000.0
    found = re.fullmatch(r"(\d{1,2}):(\d{1,2})[,.](\d{1,3})", text)
    if found:
        minutes, seconds, millis = (int(found.group(1)), int(found.group(2)), int(found.group(3).ljust(3, "0")[:3]))
        return minutes * 60 + seconds + millis / 1000.0
    try:
        return max(0.0, float(text.replace(",", ".")))
    except ValueError:
        return 0.0


def parse_srt(text: str) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    blocks = [block.strip() for block in (text or "").replace("\r\n", "\n").split("\n\n") if block.strip()]
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip() != ""]
        if len(lines) < 2:
            continue
        stamp = lines[0] if "-->" in lines[0] else (lines[1] if len(lines) > 1 else "")
        body_start = 1 if "-->" in lines[0] else 2
        if "-->" not in stamp:
            continue
        left, right = [part.strip() for part in stamp.split("-->", 1)]
        body = "\n".join(lines[body_start:]).strip()
        if not body:
            continue
        start = parse_srt_time(left)
        end = parse_srt_time(right.split()[0])
        if end <= start:
            end = start + 0.4
        cues.append({"start": round(start, 3), "end": round(end, 3), "text": body})
    return cues


def normalize_cues(raw: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").replace("\r\n", "\n").strip()
        if not text:
            continue
        try:
            start = float(item.get("start") or 0)
            end = float(item.get("end") or 0)
        except (TypeError, ValueError):
            continue
        if end <= start:
            end = start + 0.4
        cues.append({"start": round(max(0.0, start), 3), "end": round(end, 3), "text": text})
    cues.sort(key=lambda cue: (cue["start"], cue["end"]))
    return cues


def cues_signature(cues: list[dict[str, Any]] | None) -> list[tuple[float, float, str]]:
    return [(float(cue["start"]), float(cue["end"]), str(cue.get("text") or "")) for cue in normalize_cues(cues)]


def write_srt(cues: list[dict[str, Any]], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for index, cue in enumerate(cues, start=1):
        text = str(cue.get("text") or "").replace("\r\n", "\n").strip()
        if not text:
            continue
        lines.append(str(index))
        lines.append(f"{_srt_time(float(cue['start']))} --> {_srt_time(float(cue['end']))}")
        lines.extend(text.split("\n"))
        lines.append("")
    dest.write_text("\n".join(lines), encoding="utf-8")


def run_funasr(audio: Path) -> dict[str, Any]:
    python = funasr_python()
    if not python or not FUNASR_SCRIPT.exists():
        raise RuntimeError("本机字幕识别还没有准备好")
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["MODELSCOPE_CACHE"] = str(RUNTIME / "modelscope")
    env["HF_HOME"] = str(RUNTIME / "huggingface")
    proc = subprocess.run(
        [str(python), str(FUNASR_SCRIPT), str(audio)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=600,
        env=env,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "字幕时间轴没有做出来")[-240:])
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _plain_cue(text: str) -> str:
    return "".join(ch for ch in str(text or "") if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")


def align_script_to_funasr(script_lines: list[dict[str, Any]], asr: dict[str, Any]) -> list[dict[str, Any]]:
    sentences = asr.get("sentences") or []
    if not script_lines:
        return []
    if not sentences:
        return script_lines
    aligned = []
    cursor = 0
    for cue in script_lines:
        target = _plain_cue(str(cue.get("text") or ""))
        if cursor >= len(sentences):
            aligned.append(cue)
            continue
        start = float(sentences[cursor].get("start") or cue["start"])
        end = float(sentences[cursor].get("end") or cue["end"])
        got = _plain_cue(str(sentences[cursor].get("text") or ""))
        cursor += 1
        while cursor < len(sentences) and target and got != target and not got.endswith(target) and target not in got:
            if len(got) >= len(target) and got:
                break
            end = float(sentences[cursor].get("end") or end)
            got += _plain_cue(str(sentences[cursor].get("text") or ""))
            cursor += 1
        if end <= start:
            end = start + 0.8
        aligned.append({"start": start, "end": end, "text": cue["text"]})
    return aligned


def build_timeline(folder: Path, script: str, shots: list[dict[str, Any]], audio: Path | None) -> dict[str, Any]:
    subtitle_dir = folder / "字幕"
    subtitle_dir.mkdir(parents=True, exist_ok=True)
    planned = script_cues(script, shots)
    source = "确认稿旁白或对白"
    engine = "分镜时间"
    asr_info: dict[str, Any] = {}
    if audio and audio.exists():
        try:
            asr_info = run_funasr(audio)
            planned = align_script_to_funasr(planned, asr_info)
            engine = "FunASR"
        except Exception as exc:  # noqa: BLE001
            asr_info = {"fallback": "FunASR 没有出时间轴，已按分镜旁白排时间", "reason": str(exc)[:180]}
            engine = "分镜时间"
    srt = subtitle_dir / "中文.srt"
    write_srt(planned, srt)
    payload = {
        "engine": engine,
        "text_source": source,
        "cues": planned,
        "file": "字幕/中文.srt",
        "asr": {k: asr_info.get(k) for k in ("text", "fallback", "reason") if k in asr_info},
        "proofread_done": False,
        "original_cues": [dict(cue) for cue in planned],
        "proofread_note": "时间轴出来后，先校对字幕的字、时间和断句。确认校对前，不把字幕烧进画面。",
    }
    (subtitle_dir / "时间轴.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (subtitle_dir / "校对前.srt").write_text(srt.read_text(encoding="utf-8"), encoding="utf-8")
    (subtitle_dir / "校对前.json").write_text(json.dumps(planned, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def save_proofread(folder: Path, cues: list[dict[str, Any]], confirmed: bool) -> dict[str, Any]:
    subtitle_dir = folder / "字幕"
    subtitle_dir.mkdir(parents=True, exist_ok=True)
    planned = normalize_cues(cues)
    if not planned:
        raise RuntimeError("校对后的字幕是空的，请至少保留一条字幕")
    srt = subtitle_dir / "中文.srt"
    write_srt(planned, srt)
    timeline_path = subtitle_dir / "时间轴.json"
    payload: dict[str, Any] = {}
    if timeline_path.exists():
        payload = json.loads(timeline_path.read_text(encoding="utf-8"))
    original = payload.get("original_cues") or payload.get("cues") or []
    payload["cues"] = planned
    payload["file"] = "字幕/中文.srt"
    payload["proofread_done"] = confirmed
    payload["proofread_changed"] = cues_signature(original) != cues_signature(planned)
    payload["proofread_note"] = "已确认校对，可以烧进画面。" if confirmed else "字幕已改过，确认校对前不烧进画面。"
    timeline_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (subtitle_dir / "校对后.json").write_text(json.dumps(planned, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload
