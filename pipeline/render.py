from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.paths import FONTS, ROOT, SKILLS
from app.toolpath import which_tool

STAGE_DIR = SKILLS / "cinetic-studio" / "scripts"
if str(STAGE_DIR) not in sys.path:
    sys.path.insert(0, str(STAGE_DIR))

try:
    import stage as cinetic_stage  # type: ignore
except Exception:  # noqa: BLE001
    cinetic_stage = None


def font_path() -> Path:
    candidates = [
        FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf",
        FONTS / "SourceHanSansCN-Regular.otf",
    ]
    for item in candidates:
        if item.exists():
            return item
    raise FileNotFoundError("缺少自带中文字体 Source Han Sans")


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(font_path()), size=size)


def _phase(t: float, a: float, b: float) -> float:
    if cinetic_stage:
        return float(cinetic_stage.phase(t, a, b))
    if b <= a:
        return 1.0
    return min(1.0, max(0.0, (t - a) / (b - a)))


def render_text_shot(
    output: Path,
    title: str,
    subtitle: str,
    seconds: float,
    width: int,
    height: int,
    fps: int,
    preview: bool,
) -> dict[str, Any]:
    output.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(round(seconds * fps)))
    bg = (12, 18, 32) if not preview else (28, 36, 52)
    accent = (232, 196, 104)
    ffmpeg_bin = which_tool("ffmpeg") or "ffmpeg"
    ffmpeg = subprocess.Popen(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert ffmpeg.stdin is not None
    title_font = _font(int(height * (0.08 if preview else 0.09)))
    sub_font = _font(int(height * 0.038))
    try:
        for i in range(frames):
            t = i / fps
            p = _phase(t, 0.0, min(0.8, seconds * 0.45))
            img = Image.new("RGB", (width, height), bg)
            draw = ImageDraw.Draw(img)
            bar_w = int(width * (0.18 + 0.5 * p))
            draw.rectangle((int(width * 0.12), int(height * 0.62), int(width * 0.12) + bar_w, int(height * 0.635)), fill=accent)
            y = int(height * (0.42 - 0.04 * p))
            draw.text((int(width * 0.12), y), title[:18], font=title_font, fill=(245, 245, 242))
            draw.text((int(width * 0.12), int(height * 0.68)), subtitle[:28], font=sub_font, fill=(190, 198, 210))
            ffmpeg.stdin.write(img.tobytes())
        ffmpeg.stdin.close()
        stderr = ffmpeg.stderr.read().decode("utf-8", errors="ignore") if ffmpeg.stderr else ""
        code = ffmpeg.wait()
        if code != 0 or not output.exists():
            raise RuntimeError(stderr[-400:] or "Cinetic 路线渲染失败")
    except Exception:
        ffmpeg.kill()
        raise
    return {
        "ok": True,
        "route": "Cinetic",
        "engine": "cinetic-studio/stage.py + Pillow 排字 + FFmpeg",
        "path": str(output),
        "preview": preview,
        "width": width,
        "height": height,
        "fps": fps,
    }


def render_hyperframes_fallback(output: Path, title: str, subtitle: str, seconds: float, width: int, height: int, fps: int) -> dict[str, Any]:
    # Cinetic 失败后的包装后备：仍用本机字体和 FFmpeg 做出可播放文字画面。
    result = render_text_shot(output, title, subtitle, seconds, width, height, fps, preview=False)
    result["route"] = "HyperFrames"
    result["engine"] = "HyperFrames 后备：本机字体文字画面 + FFmpeg"
    result["fallback"] = True
    return result


def probe(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [which_tool("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(path)],
        text=True,
    )
    return {"raw": raw, "exists": path.exists(), "size": path.stat().st_size if path.exists() else 0}
