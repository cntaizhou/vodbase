from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from app.paths import FONTS, ROOT
from app.toolpath import which_tool
from pipeline.skill import run_skill, skill_ready, skill_script

LAST_EDIT_ENGINE = "本机 FFmpeg"


def edit_engine() -> str:
    return LAST_EDIT_ENGINE


def _ffmpeg() -> str:
    return which_tool("ffmpeg") or "ffmpeg"


def _ffprobe() -> str:
    return which_tool("ffprobe") or "ffprobe"


def _set_engine(name: str) -> None:
    global LAST_EDIT_ENGINE
    LAST_EDIT_ENGINE = name


def probe_media(path: Path) -> dict[str, Any]:
    if skill_script("probe.py"):
        try:
            data = run_skill("probe.py", [str(path)])
            data["engine"] = "ffmpeg-skill"
            return data
        except Exception:
            pass
    raw = subprocess.check_output(
        [
            _ffprobe(),
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    return {"engine": "ffprobe", "probe": json.loads(raw)}


def media_duration(path: Path) -> float:
    raw = subprocess.check_output(
        [_ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    try:
        return float(raw)
    except ValueError:
        return 0.0


def concat_clips(clips: list[Path], output: Path, fps: int = 30, width: int = 1920, height: int = 1080) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if skill_script("join.py"):
        try:
            run_skill(
                "join.py",
                [
                    *[str(item) for item in clips],
                    "-o",
                    str(output),
                    "--width",
                    str(width),
                    "--height",
                    str(height),
                    "--fps",
                    str(fps),
                    "--fit",
                    "pad",
                    "--transition",
                    "none",
                    "--on-silent",
                    "warn",
                    "--overwrite",
                ],
            )
            if output.exists() and output.stat().st_size > 1000:
                _set_engine("ffmpeg-skill")
                return
        except Exception:
            pass
    lst = output.with_suffix(".txt")
    lines = []
    for index, clip in enumerate(clips):
        dest = output.parent / f"norm-{index:02d}.mp4"
        subprocess.run(
            [
                _ffmpeg(),
                "-y",
                "-i",
                str(clip),
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(dest),
            ],
            check=True,
            capture_output=True,
        )
        lines.append(f"file '{dest.resolve().as_posix()}'")
    lst.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(lst),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-an",
            str(output),
        ],
        check=True,
        capture_output=True,
    )
    _set_engine("本机 FFmpeg")


def fit_clip_duration(src: Path, dest: Path, seconds: float, fps: int = 30) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    current = media_duration(src) or seconds
    target = max(0.4, float(seconds))
    if abs(current - target) < 0.08:
        dest.write_bytes(src.read_bytes())
        return
    if current < target:
        pad = target - current
        subprocess.run(
            [
                _ffmpeg(),
                "-y",
                "-i",
                str(src),
                "-vf",
                f"tpad=stop_mode=clone:stop_duration={pad:.3f},fps={fps}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(dest),
            ],
            check=True,
            capture_output=True,
        )
        return
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(src),
            "-t",
            f"{target:.3f}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def silence_wav(dest: Path, seconds: float, sample_rate: int = 32000) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={sample_rate}:cl=mono",
            "-t",
            f"{max(0.2, seconds):.3f}",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def concat_wavs(parts: list[Path], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    lst = dest.with_suffix(".txt")
    lst.write_text("\n".join(f"file '{item.resolve().as_posix()}'" for item in parts), encoding="utf-8")
    subprocess.run(
        [_ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "pcm_s16le", str(dest)],
        check=True,
        capture_output=True,
    )


def pad_audio_to(src: Path, dest: Path, seconds: float, sample_rate: int = 32000) -> None:
    """把旁白音频用静音补到指定时长（给附加的代码动画片段留出尾部），不截断原有人声。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    target = max(0.2, float(seconds))
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(src),
            "-af",
            f"apad=whole_dur={target:.3f}",
            "-t",
            f"{target:.3f}",
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def mux_voice(video: Path, audio: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if skill_script("audio.py"):
        try:
            run_skill("audio.py", [str(video), "--replace", str(audio), "-o", str(dest), "--overwrite"])
            if dest.exists() and dest.stat().st_size > 1000:
                _set_engine("ffmpeg-skill")
                return
        except Exception:
            pass
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )
    _set_engine("本机 FFmpeg")


def _video_wh(path: Path) -> tuple[int, int]:
    try:
        raw = subprocess.check_output(
            [
                _ffprobe(),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0:s=x",
                str(path),
            ],
            text=True,
        ).strip()
        width_text, height_text = raw.split("x")[:2]
        return int(width_text), int(height_text)
    except Exception:
        return 1920, 1080


def _caption_size_for(width: int, height: int) -> int:
    if height > width:
        rendered = max(48, int(min(width, height) * 0.058))
        return max(10, int(round(rendered * 288 / max(height, 1))))
    return 36


CAPTION_STYLES = {
    "默认": {"scale": 1.0, "position": "bottom"},
    "大号": {"scale": 1.18, "position": "bottom"},
    "小号": {"scale": 0.88, "position": "bottom"},
    "顶部": {"scale": 1.0, "position": "top"},
    "文艺": {"scale": 0.95, "position": "bottom"},
    "旁白": {"scale": 0.95, "position": "bottom"},
}


def burn_captions(src: Path, dest: Path, srt: Path, style_name: str = "") -> None:
    from pipeline import fonts as font_lib

    dest.parent.mkdir(parents=True, exist_ok=True)
    caption_purpose = "literary_subtitle" if style_name in {"文艺", "旁白"} else "caption"
    try:
        font = font_lib.font_path(caption_purpose, bold=False, kind="drama" if caption_purpose == "literary_subtitle" else "")
    except FileNotFoundError:
        font = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    font_family_name = font_lib.local_css_family_for(font) or font_lib.BY_ID[font_lib.family_for(caption_purpose)].get("css_family") or "Source Han Sans CN"
    if "Source Han Sans" in font_family_name:
        font_family_name = "Source Han Sans CN"
    width, height = _video_wh(src)
    style_spec = CAPTION_STYLES.get(style_name or "默认", CAPTION_STYLES["默认"])
    size = max(12, int(_caption_size_for(width, height) * float(style_spec["scale"])))
    caption_position = str(style_spec["position"])
    if skill_script("caption.py") and srt.exists():
        try:
            args = [
                str(src),
                "--srt",
                str(srt),
                "-o",
                str(dest),
                "--overwrite",
                "--lang",
                "zh",
                "--font-size",
                str(size),
                "--position",
                caption_position,
                "--max-lines",
                "2",
                "--wrap",
                "phrase",
            ]
            if height > width:
                args.extend(["--fit-size", "on"])
            if font.exists():
                args.extend(["--fonts-dir", str(font.parent), "--font", font_family_name])
            run_skill("caption.py", args)
            if dest.exists() and dest.stat().st_size > 1000:
                _set_engine("ffmpeg-skill")
                return
        except Exception:
            pass
    srt_arg = srt.resolve().as_posix().replace(":", "\\:")
    font_arg = font.resolve().as_posix().replace(":", "\\:") if font.exists() else ""
    fallback_size = max(12, int((18 if height > width else 28) * float(style_spec["scale"])))
    margin_v = 48 if caption_position == "bottom" else 60
    alignment = 2 if caption_position == "bottom" else 8
    style = f"Fontsize={fallback_size},PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=1,Outline=2,Shadow=0,MarginV={margin_v},Alignment={alignment}"
    if font_arg:
        vf = f"subtitles='{srt_arg}':force_style='FontName={font_family_name},{style}':fontsdir='{font.parent.resolve().as_posix().replace(':', '\\\\:')}'"
    else:
        vf = f"subtitles='{srt_arg}':force_style='{style}'"
    subprocess.run(
        [_ffmpeg(), "-y", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy", str(dest)],
        check=True,
        capture_output=True,
    )
    _set_engine("本机 FFmpeg")


def normalize_loudness(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if skill_script("loudness.py"):
        try:
            run_skill("loudness.py", [str(src), "-o", str(dest), "-I", "-14", "--tp", "-1", "--overwrite"])
            if dest.exists() and dest.stat().st_size > 1000:
                _set_engine("ffmpeg-skill")
                return
        except Exception:
            pass
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(src),
            "-c:v",
            "copy",
            "-af",
            "loudnorm=I=-14:TP=-1:LRA=11",
            "-c:a",
            "aac",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )


def burn_watermark(src: Path, dest: Path, text: str) -> None:
    from pipeline import fonts as font_lib

    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        font = font_lib.font_path("watermark", bold=False, text=text)
    except FileNotFoundError:
        font = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    skill_overlay = skill_script("overlay.py") or (ROOT / "vendor" / "ffmpeg-skill" / "scripts" / "overlay.py")
    if text and skill_overlay.exists() and font.exists():
        try:
            run_skill(
                "overlay.py",
                [
                    str(src),
                    "-o",
                    str(dest),
                    "--text",
                    text,
                    "--font-file",
                    str(font),
                    "--position",
                    "bottom-right",
                    "--box",
                    "--overwrite",
                ],
            )
            if dest.exists() and dest.stat().st_size > 1000:
                _set_engine("ffmpeg-skill")
                return
        except Exception:
            pass
    safe = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "")
    font_arg = font.resolve().as_posix().replace(":", "\\:")
    vf = f"drawtext=fontfile='{font_arg}':text='{safe}':x=w-tw-36:y=h-th-36:fontsize=36:fontcolor=white@0.75:box=1:boxcolor=black@0.35"
    has_audio = _has_audio(src)
    cmd = [_ffmpeg(), "-y", "-i", str(src), "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if has_audio:
        cmd.extend(["-c:a", "copy"])
    else:
        cmd.append("-an")
    cmd.append(str(dest))
    subprocess.run(cmd, check=True, capture_output=True)
    _set_engine("本机 FFmpeg")


def burn_image_watermark(src: Path, dest: Path, image: Path) -> None:
    """把用户上传的图片水印叠加到样片或成片的右下角，按成片宽度缩放，保持图片比例。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    from PIL import Image

    width, height = _video_wh(src)
    with Image.open(image) as raw:
        img_w, img_h = raw.size
    if img_w <= 0 or img_h <= 0:
        raise RuntimeError("水印图片尺寸不对")
    target_w = max(48, int(width * 0.16))
    target_h = max(1, int(img_h * target_w / img_w))
    target_h = min(target_h, max(1, int(height * 0.3)))
    target_w = max(1, int(img_w * target_h / img_h))
    filter_complex = (
        f"[1:v]scale={target_w}:{target_h}[wm];"
        f"[0:v][wm]overlay=W-w-28:H-h-28:format=auto[v]"
    )
    cmd = [
        _ffmpeg(),
        "-y",
        "-i",
        str(src),
        "-i",
        str(image),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "0:a?",
        "-c:a",
        "copy",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(dest),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    _set_engine("本机 FFmpeg")


def _has_audio(path: Path) -> bool:
    raw = subprocess.check_output(
        [_ffprobe(), "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return bool(raw)


def ffmpeg_skill_connected() -> bool:
    return skill_ready()
