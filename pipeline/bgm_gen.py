"""本机合成配乐（ACE-Step-1.5 未安装时的本机过渡做法）。

用户没有提供音乐时，用 Python 合成一段情绪匹配的纯器乐伴奏（和弦铺底 + 分解和弦 +
轻节拍），写到作品「配乐/」目录，可在剪辑时间线台直接与成片混音。
不依赖外部模型权重；有用户上传的音乐时仍优先用用户的音乐。
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path
from typing import Any

from app.db import log_op, now
from pipeline import project as proj

SAMPLE_RATE = 32000

# 情绪 → (BPM, 小调/大调和弦半音偏移, 波形亮暗, 节拍强度)
MOODS: dict[str, dict[str, Any]] = {
    "calm": {
        "label": "舒缓",
        "bpm": 72,
        "chords": [[0, 4, 7], [-3, 0, 4], [-5, -1, 2], [-7, -4, 0]],
        "bright": 0.55,
        "pulse": 0.12,
    },
    "warm": {
        "label": "温暖",
        "bpm": 84,
        "chords": [[0, 4, 7, 11], [-2, 2, 5, 9], [-4, 0, 3, 7], [-5, -1, 2, 7]],
        "bright": 0.62,
        "pulse": 0.16,
    },
    "bright": {
        "label": "明快",
        "bpm": 104,
        "chords": [[0, 5, 9], [-3, 2, 7], [-5, 0, 5], [-7, -2, 3]],
        "bright": 0.8,
        "pulse": 0.24,
    },
    "tense": {
        "label": "悬疑",
        "bpm": 76,
        "chords": [[0, 3, 7], [0, 3, 8], [-2, 1, 5], [-1, 2, 6]],
        "bright": 0.4,
        "pulse": 0.2,
    },
}


def _midi_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _mood(mood: str) -> tuple[str, dict[str, Any]]:
    key = str(mood or "calm").strip().lower()
    if key not in MOODS:
        key = "calm"
    return key, MOODS[key]


def generate_bgm(pid: str, mood: str = "calm", seconds: float | None = None) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = proj._dir(pid)
    key, spec = _mood(mood)
    total_shots = sum(max(0.0, float(item.get("duration") or 0)) for item in (payload.get("storyboard") or []))
    target = float(seconds) if seconds else (total_shots or 10.0)
    target = max(4.0, min(60.0, target))
    bpm = int(spec["bpm"])
    beat = 60.0 / bpm
    bar = beat * 4
    chords = spec["chords"]
    frames = int(SAMPLE_RATE * target)
    rng = random.Random(sum(ord(ch) for ch in str(pid)) + bpm)
    root_midi = 57  # A3
    out_dir = folder / "配乐"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"本机合成配乐-{key}.wav"

    samples: list[float] = [0.0] * frames
    # 和弦铺底：每小节一个和弦，慢起慢落
    bar_count = int(math.ceil(target / bar))
    for bar_index in range(bar_count):
        chord = chords[bar_index % len(chords)]
        start = int(bar_index * bar * SAMPLE_RATE)
        length = int(min(bar * 1.05, target - bar_index * bar) * SAMPLE_RATE)
        if length <= 0:
            continue
        attack = int(SAMPLE_RATE * 0.35)
        release = int(SAMPLE_RATE * 0.5)
        for offset in range(length):
            idx = start + offset
            if idx >= frames:
                break
            env = 1.0
            if offset < attack:
                env = offset / max(1, attack)
            elif offset > length - release:
                env = max(0.0, (length - offset) / max(1, release))
            lfo = 0.9 + 0.1 * math.sin(2 * math.pi * (offset / SAMPLE_RATE) * 0.18 + bar_index)
            value = 0.0
            for note in chord:
                freq = _midi_hz(root_midi + note)
                value += math.sin(2 * math.pi * freq * (offset / SAMPLE_RATE))
                if spec["bright"] > 0.5:
                    value += 0.25 * math.sin(2 * math.pi * freq * 2 * (offset / SAMPLE_RATE))
            samples[idx] += value / max(1, len(chord)) * 0.34 * env * lfo
    # 分解和弦：每拍一个上行音符，轻一点
    arp_step = beat / 2
    steps = int(target / arp_step)
    for step_index in range(steps):
        bar_index = int(step_index * arp_step / bar)
        chord = chords[bar_index % len(chords)]
        note = chord[step_index % len(chord)] + 12
        freq = _midi_hz(root_midi + note)
        start = int(step_index * arp_step * SAMPLE_RATE)
        length = int(arp_step * 1.6 * SAMPLE_RATE)
        for offset in range(length):
            idx = start + offset
            if idx >= frames:
                break
            t = offset / SAMPLE_RATE
            env = math.exp(-t * 4.5) * min(1.0, t * 40)
            tone = math.sin(2 * math.pi * freq * t) + 0.3 * math.sin(2 * math.pi * freq * 2 * t)
            samples[idx] += tone * 0.18 * env
    # 轻节拍与低音
    pulse = float(spec["pulse"])
    beats = int(target / beat)
    for beat_index in range(beats):
        if beat_index % 2 == 0:
            freq = _midi_hz(root_midi - 24 + chords[int(beat_index * beat / bar) % len(chords)][0])
            start = int(beat_index * beat * SAMPLE_RATE)
            length = int(beat * 0.9 * SAMPLE_RATE)
            for offset in range(length):
                idx = start + offset
                if idx >= frames:
                    break
                t = offset / SAMPLE_RATE
                env = math.exp(-t * 6.0) * min(1.0, t * 80)
                samples[idx] += math.sin(2 * math.pi * freq * t) * 0.26 * env
        if pulse > 0:
            start = int(beat_index * beat * SAMPLE_RATE)
            length = int(SAMPLE_RATE * 0.05)
            for offset in range(length):
                idx = start + offset
                if idx >= frames:
                    break
                env = math.exp(-(offset / SAMPLE_RATE) * 60.0)
                samples[idx] += rng.uniform(-1.0, 1.0) * pulse * 0.5 * env
    # 淡入淡出，防削波
    fade = int(SAMPLE_RATE * 0.6)
    peak = max(1e-6, max(abs(v) for v in samples))
    scale = min(1.0, 0.9 / peak)
    with wave.open(str(dest), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        buf = bytearray()
        for index, value in enumerate(samples):
            env = 1.0
            if index < fade:
                env = index / fade
            elif index > frames - fade:
                env = max(0.0, (frames - index) / fade)
            int_value = int(max(-1.0, min(1.0, value * scale * env)) * 32767)
            buf.extend(struct.pack("<h", int_value))
        handle.writeframes(bytes(buf))

    info = {
        "file": f"配乐/{dest.name}",
        "name": dest.stem,
        "mood": key,
        "mood_label": spec["label"],
        "seconds": round(target, 2),
        "bpm": bpm,
        "engine": "千幕本机合成（numpy/wave）",
        "at": now(),
        "note": "ACE-Step-1.5 未安装，这段配乐由千幕本机合成；用户上传的音乐仍优先使用。",
    }
    payload["bgm_generated"] = info
    proj._persist(view, payload, str(view.get("step") or "timeline"), str(view.get("status") or ""))
    log_op(project_id=pid, action="本机合成配乐", reason=f"情绪 {spec['label']}，约 {round(target, 1)} 秒", target="剪辑时间线台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "本机合成配乐", f"情绪 {spec['label']}，约 {round(target, 1)} 秒", "剪辑时间线台")
    except Exception:  # noqa: BLE001
        pass
    return info
