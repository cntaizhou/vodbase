"""Cinetic 文字动效单镜渲染（使用 skills/cinetic-studio 的 lettering/kinetic + Skia）。

skills/cinetic-studio 里的完整 stage/sound 模块未随技能副本提供，这里用其中已验证可用的
文字塑形（lettering.shape）与标题排版（kinetic.title），配合 Skia 逐帧绘制文字入场动效，
再用 ffmpeg 编码成与镜头规格一致的 MP4。仅用于文字动效/标题镜头，不生成写实画面。
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.paths import FONTS, ROOT

SCRIPTS = ROOT / "skills" / "cinetic-studio" / "scripts"

PALETTES = [
    ((31, 77, 58), (244, 241, 234), (240, 212, 138)),
    ((20, 24, 22), (247, 243, 234), (240, 212, 138)),
    ((244, 241, 234), (31, 77, 58), (176, 137, 0)),
    ((22, 48, 38), (238, 246, 240), (196, 219, 203)),
]


def _font_file(kind: str = "promo") -> Path:
    """Cinetic 的 lettering.check_face 只接受 regular/medium 字重；优先用自带思源黑体 Regular。"""
    fallback = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    if fallback.is_file():
        return fallback
    for item in FONTS.rglob("*Regular*.otf"):
        return item
    for item in FONTS.rglob("*Regular*.ttf"):
        return item
    raise FileNotFoundError("缺少 Cinetic 文字排版可用的正文字体")


def render_text_motion_clip(
    text: str,
    output: Path,
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    seconds: float = 2.4,
    kind: str = "promo",
    palette_index: int = 0,
) -> dict[str, Any]:
    if not SCRIPTS.is_dir():
        raise RuntimeError("缺少 skills/cinetic-studio/scripts")
    title = " ".join(str(text or "").split()).strip()
    if not title:
        raise RuntimeError("这一镜没有可排版的标题文字")
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import skia as sk
    import kinetic as kn

    font = _font_file(kind)
    frame_w, frame_h = int(width), int(height)
    short = min(frame_w, frame_h)
    size = 92.0
    run = None
    while size >= 24:
        try:
            run = kn.title(str(font), title, size=size, frame=(frame_w, frame_h), center=(0.5, 0.5), margin=0.09)
            break
        except ValueError:
            size -= 6
    if run is None:
        raise RuntimeError("标题文字太长，排不进安全区，请缩短这一镜的标题")
    bg, ink, accent = PALETTES[palette_index % len(PALETTES)]
    total_frames = max(1, int(round(float(seconds) * int(fps))))
    cx, cy = run.anchor()
    left, top, right, bottom = run.ink
    bar_y = bottom + short * 0.035
    bar_h = max(3.0, short * 0.006)
    tmp = Path(tempfile.mkdtemp(prefix="qianmu-cinetic-"))
    try:
        surface = sk.Surface(frame_w, frame_h)
        canvas = surface.getCanvas()
        fill = sk.Paint(AntiAlias=True)
        fill.setColor(sk.Color(*ink))
        bar_paint = sk.Paint(AntiAlias=True)
        bar_paint.setColor(sk.Color(*accent))
        an = 30
        for index in range(total_frames):
            t = index / max(1, total_frames - 1) if total_frames > 1 else 1.0
            canvas.clear(sk.Color(*bg))
            # 入场 0.55 秒：透明度 + 轻微上移 + 放大回弹；后半段保持并轻微推近
            enter = min(1.0, t / 0.32) if t < 0.92 else 1.0
            alpha = max(0.0, min(1.0, enter))
            ease = 1.0 - (1.0 - enter) ** 3
            scale = 0.94 + 0.06 * ease + 0.015 * t
            shift_y = (1.0 - ease) * short * 0.035
            canvas.save()
            canvas.translate(cx, cy - shift_y)
            canvas.scale(scale, scale)
            canvas.translate(-cx, -cy)
            fill.setAlpha(int(alpha * 255))
            canvas.drawPath(run.path, fill)
            bar_paint.setAlpha(int(min(1.0, max(0.0, (t - 0.18) / 0.35)) * 255))
            if bar_paint.getAlpha() > 0:
                bar_y_now = bottom + (bar_y - bottom) * ease
                canvas.drawRect(sk.Rect.MakeXYWH(cx - (right - left) / 2 * 0.62, bar_y_now, (right - left) * 0.62, bar_h), bar_paint)
            canvas.restore()
            surface.makeImageSnapshot().save(str(tmp / f"frame-{index:05d}.png"), sk.kPNG)
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        output.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-framerate",
                str(int(fps)),
                "-i",
                str(tmp / "frame-%05d.png"),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        if proc.returncode != 0 or not output.is_file():
            raise RuntimeError((proc.stderr or "Cinetic 文字动效编码失败")[-240:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {
        "engine": "Cinetic（lettering + kinetic + Skia）",
        "font": str(font.name),
        "text": title,
        "frames": total_frames,
        "size": [frame_w, frame_h],
        "fps": int(fps),
    }
