"""自动配乐音效（借鉴 ReelCue 思路，千幕本机实现，无需外部音频素材）。

- 扫描分镜剪辑点，在每个转场处生成一个轻量转场音效（本机合成，不依赖版权素材）。
- 扫描字幕/分镜对白，统计人声区间；成片混音时对配乐做侧链压低（人声出现时自动让位）。
- 不覆盖已经手动添加的配乐和音效记录；不改变任何确认状态。
"""

from __future__ import annotations

import json
import math
import random
import struct
import wave
from pathlib import Path
from typing import Any

from app.db import log_op, now
from pipeline import project as proj

SAMPLE_RATE = 44100


def speech_intervals(pid: str, payload: dict[str, Any] | None = None) -> list[dict[str, float]]:
    view = proj.project_view(pid)
    payload = payload if payload is not None else (view.get("payload") or {})
    folder = proj._dir(pid)
    srt_candidates = [folder / "字幕" / "中文.srt", folder / "字幕" / "proofread.srt"]
    for path in srt_candidates:
        if path.is_file() and path.stat().st_size > 8:
            try:
                from pipeline.subtitles import parse_srt

                cues = parse_srt(path.read_text(encoding="utf-8"))
                spans = [
                    {"start": round(float(c.get("start") or 0), 3), "end": round(float(c.get("end") or 0), 3)}
                    for c in cues
                    if float(c.get("end") or 0) > float(c.get("start") or 0)
                ]
                if spans:
                    return spans
            except Exception:  # noqa: BLE001
                pass
    # 没有字幕时按分镜里有对白的镜头估算人声区间
    spans: list[dict[str, float]] = []
    cursor = 0.0
    for shot in payload.get("storyboard") or []:
        duration = max(0.0, float(shot.get("duration") or 0))
        if str(shot.get("dialogue") or "").strip():
            spans.append({"start": round(cursor + 0.2, 3), "end": round(cursor + max(0.4, duration - 0.2), 3)})
        cursor += duration
    return spans


def cut_points(payload: dict[str, Any]) -> list[float]:
    cuts: list[float] = []
    cursor = 0.0
    shots = payload.get("storyboard") or []
    for index, shot in enumerate(shots):
        duration = max(0.0, float(shot.get("duration") or 0))
        if index > 0:
            cuts.append(round(cursor, 3))
        cursor += duration
    return cuts


def _write_whoosh(path: Path, seed: int, seconds: float = 0.28) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    frames = int(SAMPLE_RATE * seconds)
    samples: list[int] = []
    prev = 0.0
    for i in range(frames):
        t = i / samples.size if hasattr(samples, "size") else i / frames
        # 白噪声经过简单低通，做先渐强再渐弱的转场气流声
        noise = rng.uniform(-1.0, 1.0)
        low = prev * 0.72 + noise * 0.28
        prev = low
        envelope = math.sin(math.pi * t) ** 2
        tone = math.sin(2 * math.pi * 180 * t) * 0.25
        value = int(max(-1.0, min(1.0, (low * 1.6 + tone) * envelope * 0.65)) * 32767)
        samples.append(value)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(b"".join(struct.pack("<h", value) for value in samples))


def analysis(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    shots = payload.get("storyboard") or []
    cuts = cut_points(payload)
    spans = speech_intervals(pid, payload)
    total = sum(max(0.0, float(item.get("duration") or 0)) for item in shots)
    speech_total = sum(max(0.0, span["end"] - span["start"]) for span in spans)
    folder = proj._dir(pid)
    bgm = sorted(path.name for pattern in ("配乐/*.wav", "配乐/*.mp3", "配乐/*.m4a", "配乐/*.ogg") for path in folder.glob(pattern))
    sfx = [item for item in (payload.get("sfx") or []) if isinstance(item, dict)]
    return {
        "shots": len(shots),
        "total_seconds": round(total, 2),
        "cuts": cuts,
        "speech": spans,
        "speech_seconds": round(speech_total, 2),
        "bgm": bgm,
        "sfx": sfx,
        "auto_duck": bool(payload.get("auto_duck")),
        "note": "已经按剪辑点准备好转场音效，并在混音时让配乐在人声处自动压低。",
    }


def auto_cue(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = proj._dir(pid)
    cuts = cut_points(payload)
    if not cuts:
        raise RuntimeError("还没有分镜剪辑点，先写出分镜再来自动配乐音效。")
    sfx_dir = folder / "音效"
    sfx_dir.mkdir(parents=True, exist_ok=True)
    # 清掉上一轮自动生成的转场音效，保留用户自己上传的音效
    previous = [item for item in (payload.get("sfx") or []) if isinstance(item, dict)]
    kept = [item for item in previous if not bool(item.get("auto"))]
    for item in previous:
        if bool(item.get("auto")):
            rel = str(item.get("file") or "")
            if rel:
                (folder / rel).unlink(missing_ok=True)
    entries = list(kept)
    for index, start in enumerate(cuts, start=1):
        name = f"自动转场-{index:02d}.wav"
        dest = sfx_dir / name
        _write_whoosh(dest, seed=1000 + index)
        entries.append({"file": f"音效/{name}", "start": round(start, 2), "note": "转场气流", "auto": True})
    payload["sfx"] = entries
    payload["auto_duck"] = True
    payload["reelcue"] = {"at": now(), "cuts": len(cuts), "sfx": len(cuts), "duck": True}
    proj._persist(view, payload, str(view.get("step") or "timeline"), str(view.get("status") or ""))
    log_op(project_id=pid, action="自动配乐音效", reason=f"按 {len(cuts)} 个剪辑点生成转场音效，混音时配乐在人声处自动压低", target="剪辑时间线台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "自动配乐音效", f"按 {len(cuts)} 个剪辑点生成转场音效并自动压低配乐", "剪辑时间线台")
    except Exception:  # noqa: BLE001
        pass
    result = analysis(pid)
    result["done"] = True
    return result
