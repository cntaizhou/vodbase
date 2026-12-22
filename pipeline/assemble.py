from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from app.paths import FONTS
from app.toolpath import which_tool


def _ffmpeg() -> str:
    return which_tool("ffmpeg") or "ffmpeg"


def concat_clips(clips: list[Path], output: Path, fps: int = 30, width: int = 1920, height: int = 1080) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    skill_join = Path(__file__).resolve().parents[1] / "vendor" / "ffmpeg-skill" / "scripts" / "join.py"
    if skill_join.exists():
        cmd = [sys.executable, str(skill_join), *[str(c) for c in clips], "-o", str(output), "--width", str(width), "--height", str(height), "--fps", str(fps)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0 and output.exists():
            return
    lst = output.with_suffix(".txt")
    lines = []
    normalized = []
    for index, clip in enumerate(clips):
        dest = output.parent / f"norm-{index:02d}.mp4"
        subprocess.run(
            [
                _ffmpeg(), "-y", "-i", str(clip),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(dest),
            ],
            check=True,
            capture_output=True,
        )
        normalized.append(dest)
        lines.append(f"file '{dest.resolve().as_posix()}'")
    lst.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        [_ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(output)],
        check=True,
        capture_output=True,
    )


def burn_watermark(src: Path, dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    font = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    skill_overlay = Path(__file__).resolve().parents[1] / "vendor" / "ffmpeg-skill" / "scripts" / "overlay.py"
    if text and skill_overlay.exists() and font.exists():
        proc = subprocess.run(
            [sys.executable, str(skill_overlay), str(src), "-o", str(dest), "--text", text, "--font-file", str(font), "--position", "bottom-right", "--box"],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and dest.exists():
            return
    safe = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "")
    font_arg = font.resolve().as_posix().replace(":", "\\:")
    vf = f"drawtext=fontfile='{font_arg}':text='{safe}':x=w-tw-36:y=h-th-36:fontsize=36:fontcolor=white@0.75:box=1:boxcolor=black@0.35"
    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(dest)],
        check=True,
        capture_output=True,
    )
