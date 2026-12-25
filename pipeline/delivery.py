from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.paths import FONTS, OUTPUTS
from app.toolpath import which_tool
from pipeline.assemble import media_duration
from pipeline.onscreen import spoken_catalog

ABSOLUTE_WORDS = (
    "国家级",
    "世界级",
    "最高级",
    "最佳",
    "第一品牌",
    "独一无二",
    "绝无仅有",
    "顶级",
    "极品",
    "万能",
    "100%",
    "百分之百",
    "永久",
    "绝对",
)
CLAIM_WORDS = (
    "治疗",
    "治愈",
    "根治",
    "药效",
    "疗效",
    "抗癌",
    "防癌",
    "减肥",
    "增高",
    "壮阳",
    "包治",
    "药到病除",
    "无副作用",
)


def _ffmpeg() -> str:
    return which_tool("ffmpeg") or "ffmpeg"


def spoken_lines(script: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for item in spoken_catalog(script):
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            found.append(text)
    return found


def spoken_text(script: str) -> str:
    return "。".join(spoken_lines(script))


def content_risks(script: str, extra: str = "") -> list[str]:
    text = f"{script or ''}\n{extra or ''}"
    confirmed = script or ""
    notes: list[str] = []
    for word in ABSOLUTE_WORDS:
        if word in text:
            notes.append(f"出现绝对化用语「{word}」。只提示，不自动删故事。")
    for word in CLAIM_WORDS:
        if word in text and word not in confirmed:
            notes.append(f"出现没有写进确认稿的功效承诺「{word}」。只提示，不自动删故事。")
        elif word in confirmed:
            notes.append(f"确认稿里有功效表述「{word}」。只提示，不自动删故事。")
    seen: set[str] = set()
    unique: list[str] = []
    for item in notes:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def shot_at_time(shots: list[dict[str, Any]], seconds: float) -> dict[str, Any] | None:
    cursor = 0.0
    target = max(0.0, float(seconds))
    for shot in shots:
        duration = float(shot.get("duration") or 0)
        if cursor <= target < cursor + duration or (duration > 0 and abs(target - (cursor + duration)) < 0.001 and shot is shots[-1]):
            return shot
        cursor += duration
    return shots[-1] if shots else None


def extract_frame(src: Path, dest: Path, seconds: float) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    stamp = max(0.0, float(seconds))
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-ss",
            f"{stamp:.3f}",
            "-i",
            str(src),
            "-frames:v",
            "1",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )
    if not dest.exists() or dest.stat().st_size < 200:
        raise RuntimeError("没有从成片里取出封面画面")


def overlay_cover_text(image: Path, dest: Path, text: str, purpose: str = "", kind: str = "") -> None:
    from PIL import Image, ImageDraw, ImageFont

    from pipeline import fonts as font_lib

    dest.parent.mkdir(parents=True, exist_ok=True)
    cover_purpose = purpose or font_lib.purpose_for(kind, "cover_title")
    try:
        font_path = font_lib.font_path(cover_purpose, bold=True, text=text, kind=kind)
    except FileNotFoundError:
        font_path = FONTS / "source-han-sans" / "SourceHanSansCN-Bold.otf"
        if not font_path.exists():
            font_path = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    with Image.open(image) as raw:
        picture = raw.convert("RGB")
    draw = ImageDraw.Draw(picture)
    width, height = picture.size
    size = max(28, int(min(width, height) * 0.07))
    font = ImageFont.truetype(str(font_path), size) if font_path.exists() else ImageFont.load_default()
    label = (text or "").strip()
    if label:
        bbox = draw.textbbox((0, 0), label, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        x = max(16, (width - text_w) // 2)
        y = max(16, int(height * 0.12))
        draw.rectangle((x - 12, y - 8, x + text_w + 12, y + text_h + 12), fill=(16, 20, 18))
        draw.text((x, y), label, font=font, fill=(244, 239, 228))
    picture.save(dest, "PNG")


def copy_export(src: Path, dest: Path) -> str:
    from models.store import output_rel

    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return output_rel(dest)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def fit_existing_clip(src: Path, dest: Path, width: int, height: int, fps: int) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(src),
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def media_seconds(path: Path) -> float:
    return float(media_duration(path) or 0)


def safe_note(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())[:400]
