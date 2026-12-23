from __future__ import annotations

import html
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.errors import user_message
from app.paths import FONTS, ROOT
from app.toolpath import ensure_tool_path, which_tool

HF_ASSETS = ROOT / "assets" / "hyperframes"
PALETTES = (
    ("#102018", "#e8c468", "#f4efe4", "#7dba8a"),
    ("#1b2433", "#f0b35a", "#f7f1e6", "#8eb4d4"),
    ("#241810", "#e7c27a", "#f6efe4", "#c9845a"),
    ("#14261f", "#d9e7a8", "#f3f6ea", "#6aa37a"),
)


def font_path() -> Path:
    candidates = [
        FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf",
        FONTS / "SourceHanSansCN-Regular.otf",
    ]
    for item in candidates:
        if item.exists():
            return item
    raise FileNotFoundError("缺少自带中文字体 Source Han Sans")


def bold_font_path() -> Path:
    bold = FONTS / "source-han-sans" / "SourceHanSansCN-Bold.otf"
    return bold if bold.exists() else font_path()


def _plain_text(text: str) -> str:
    return " ".join((text or "").split()).strip()


def _wrap_title(title: str) -> str:
    parts: list[str] = []
    for line in (title or "").splitlines() or [title or "千幕"]:
        text = line.strip()
        if not text:
            continue
        if "，" in text and len(text) > 10:
            left, right = text.split("，", 1)
            parts.append(left + "，")
            if right.strip():
                parts.append(right.strip())
        else:
            parts.append(text)
    return "\n".join(parts) or "千幕"


def _title_size(title: str, width: int, height: int, caption: str = "") -> int:
    lines = [part for part in (title or "").splitlines() if part.strip()] or [title or "千幕"]
    size = int(height * 0.12)
    usable = width * 0.78
    floor = max(28, int(height * 0.042))
    budget = height * (0.46 if caption else 0.54)
    while size > floor:
        per_line = max(4, int(usable / (size * 1.12)))
        wrap_lines = sum(max(1, (len(part) + per_line - 1) // per_line) for part in lines)
        block = wrap_lines * size * 1.34
        if block <= budget:
            return size
        size -= 2
    return floor


def _caption_size(caption: str, height: int) -> int:
    size = int(height * 0.042)
    if len(caption) > 18:
        size = int(height * 0.034)
    if len(caption) > 28:
        size = int(height * 0.03)
    return max(18, size)


def _copy_runtime(shot_dir: Path) -> None:
    gsap = HF_ASSETS / "gsap.min.js"
    runtime = HF_ASSETS / "hyperframe.runtime.iife.js"
    if not gsap.exists() or not runtime.exists():
        raise RuntimeError("缺少 HyperFrames 本机运行文件")
    shutil.copy2(gsap, shot_dir / "gsap.min.js")
    shutil.copy2(runtime, shot_dir / "hyperframe.runtime.iife.js")
    shutil.copy2(font_path(), shot_dir / "SourceHanSansCN-Regular.otf")
    shutil.copy2(bold_font_path(), shot_dir / "SourceHanSansCN-Bold.otf")


def _place_still(shot_dir: Path, still_path: Path | None) -> str:
    if not still_path:
        return ""
    source = Path(still_path)
    if not source.exists() or source.stat().st_size < 1000:
        raise RuntimeError("这个镜头的出图文件不完整，没有做成画面")
    suffix = source.suffix.lower() if source.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} else ".png"
    name = f"still{suffix}"
    dest = shot_dir / name
    if source.resolve() != dest.resolve():
        shutil.copy2(source, dest)
    return name


def write_composition(
    shot_dir: Path,
    title: str,
    subtitle: str,
    seconds: float,
    width: int,
    height: int,
    shot_index: int,
    still_path: Path | None = None,
) -> Path:
    shot_dir.mkdir(parents=True, exist_ok=True)
    _copy_runtime(shot_dir)
    still_name = _place_still(shot_dir, still_path)
    bg, accent, ink, soft = PALETTES[shot_index % len(PALETTES)]
    if still_name:
        ink = "#f7f3ea"
        accent = "#f0d48a"
    title_text = _wrap_title("\n".join(part.strip() for part in (title or "").splitlines() if part.strip()) or "千幕")
    caption_text = _plain_text(subtitle)
    title_html = html.escape(title_text)
    sub_html = html.escape(caption_text)
    duration = max(1.5, float(seconds))
    title_size = _title_size(title_text, width, height, caption_text)
    sub_size = _caption_size(caption_text, height)
    layout = shot_index % 4
    caption_block = f'<p id="sub">{sub_html}</p>' if caption_text else ""
    copy_gap = max(28, int(height * 0.055))
    photo_block = f'<img class="photo" id="photo" src="{still_name}" alt="" />' if still_name else ""
    shade_block = '<div class="shade" id="shade"></div>' if still_name else ""
    wash_opacity = "0.18" if still_name else "1"
    title_shadow = "text-shadow: 0 2px 18px rgba(0,0,0,0.72);" if still_name else ""
    html_text = f"""<!doctype html>
<html lang="zh-CN" style="overflow:hidden;margin:0">
<head>
  <meta charset="UTF-8" />
  <script src="gsap.min.js"></script>
  <script src="hyperframe.runtime.iife.js"></script>
  <style>
    @font-face {{ font-family: "Han"; src: url("SourceHanSansCN-Regular.otf") format("opentype"); font-weight: 400; }}
    @font-face {{ font-family: "Han"; src: url("SourceHanSansCN-Bold.otf") format("opentype"); font-weight: 700; }}
    html, body {{ width: {width}px; height: {height}px; overflow: hidden; margin: 0; background: {bg}; color: {ink}; font-family: "Han", sans-serif; }}
    #stage {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
    .photo {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .shade {{ position: absolute; inset: 0; background: linear-gradient(90deg, rgba(8,16,12,0.62), rgba(8,16,12,0.18) 58%, rgba(8,16,12,0.38)); }}
    .wash {{ position: absolute; inset: -20%; opacity: {wash_opacity}; background: radial-gradient(circle at 20% 20%, {soft}55, transparent 42%), radial-gradient(circle at 80% 70%, {accent}33, transparent 46%); }}
    .frame {{ position: absolute; inset: {int(height * 0.06)}px; border: 3px solid {accent}; opacity: 0.7; }}
    .orb {{ position: absolute; border-radius: 50%; background: {accent}; }}
    .orb.a {{ width: {int(height * 0.22)}px; height: {int(height * 0.22)}px; left: {int(width * 0.08)}px; top: {int(height * 0.12)}px; opacity: 0.22; }}
    .orb.b {{ width: {int(height * 0.14)}px; height: {int(height * 0.14)}px; right: {int(width * 0.1)}px; bottom: {int(height * 0.16)}px; opacity: 0.28; }}
    .copy {{ position: absolute; left: {int(width * 0.1)}px; right: {int(width * 0.1)}px; top: {int(height * 0.2)}px; bottom: {int(height * 0.1)}px; display: flex; flex-direction: column; align-items: flex-start; justify-content: flex-start; gap: {copy_gap}px; overflow: visible; }}
    .bar {{ position: relative; height: {max(16, int(height * 0.028))}px; width: {int(width * 0.26)}px; max-width: {int(width * 0.32)}px; background: {accent}; opacity: 1; transform-origin: left center; flex-shrink: 0; }}
    h1 {{ position: relative; margin: 0; padding-bottom: {max(12, int(height * 0.02))}px; max-width: 100%; font-size: {title_size}px; font-weight: 700; letter-spacing: 0.04em; line-height: 1.32; overflow: visible; word-break: normal; overflow-wrap: break-word; white-space: pre-line; {title_shadow} }}
    p {{ position: relative; margin: 0; max-width: 100%; font-size: {sub_size}px; color: {ink}; opacity: 0.95; line-height: 1.45; overflow: visible; word-break: break-word; {title_shadow} }}
    .tag {{ position: absolute; right: {int(width * 0.08)}px; top: {int(height * 0.1)}px; padding: 8px 16px; border: 2px solid {accent}; color: {accent}; font-size: {int(height * 0.028)}px; }}
  </style>
</head>
<body>
  <div id="stage" data-composition-id="shot" data-width="{width}" data-height="{height}" data-start="0" data-duration="{duration:.2f}" data-fps="30">
    <div class="scene clip" data-start="0" data-duration="{duration:.2f}" data-track-index="0">
      {photo_block}
      {shade_block}
      <div class="wash" id="wash"></div>
      <div class="frame" id="frame"></div>
      <div class="orb a" id="orbA"></div>
      <div class="orb b" id="orbB"></div>
      <div class="tag" id="tag">画面包装</div>
      <div class="copy">
        <h1 id="title">{title_html}</h1>
        <div class="bar" id="bar"></div>
        {caption_block}
      </div>
    </div>
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    var tl = gsap.timeline({{ paused: true }});
    {"tl.fromTo('#photo', { scale: 1.06 }, { scale: 1.0, duration: " + f"{duration:.2f}" + ", ease: 'none' }, 0);" if still_name else ""}
    tl.from("#wash", {{ scale: 1.12, autoAlpha: 0.55, duration: 0.8, ease: "power2.out" }}, 0);
    tl.from("#frame", {{ scale: 0.98, duration: 0.28, ease: "power2.out" }}, 0);
    tl.from("#tag", {{ y: -12, duration: 0.22, ease: "power3.out" }}, 0);
    tl.from("#title", {{ y: {18 + layout * 4}, x: {-12 + layout * 6}, duration: 0.22, ease: "power3.out" }}, 0);
    tl.fromTo("#bar", {{ scaleX: 1 }}, {{ scaleX: 1.12, duration: Math.max(0.8, {duration:.2f} * 0.45), ease: "power1.inOut" }}, 0);
    {"tl.from('#sub', { y: 12, duration: 0.22, ease: 'power2.out' }, 0.08);" if caption_text else ""}
    tl.to("#orbA", {{ x: {int(width * 0.18)}, y: {int(height * 0.08)}, duration: {duration:.2f}, ease: "sine.inOut" }}, 0);
    tl.to("#orbB", {{ x: {-int(width * 0.03)}, y: {-int(height * 0.04)}, duration: {duration:.2f}, ease: "sine.inOut" }}, 0);
    tl.to("#title", {{ y: -6, duration: Math.max(0.6, {duration:.2f} - 0.7), ease: "none" }}, 0.5);
    window.__timelines["shot"] = tl;
  </script>
</body>
</html>
"""
    index = shot_dir / "index.html"
    index.write_text(html_text, encoding="utf-8")
    return index


def _hyperframes_env() -> dict[str, str]:
    ensure_tool_path()
    env = os.environ.copy()
    ffmpeg = which_tool("ffmpeg")
    ffprobe = which_tool("ffprobe")
    if ffmpeg:
        env["HYPERFRAMES_FFMPEG_PATH"] = ffmpeg
    if ffprobe:
        env["HYPERFRAMES_FFPROBE_PATH"] = ffprobe
    env["PYTHONUTF8"] = "1"
    return env


def render_hyperframes_shot(
    output: Path,
    title: str,
    subtitle: str,
    seconds: float,
    width: int,
    height: int,
    fps: int,
    preview: bool,
    shot_index: int = 0,
    still_path: Path | None = None,
) -> dict[str, Any]:
    shot_dir = output.parent
    write_composition(shot_dir, title, subtitle, seconds, width, height, shot_index, still_path)
    npx = which_tool("npx") or which_tool("npx.cmd") or "npx"
    quality = "draft" if preview else "standard"
    cmd = [
        npx,
        "--yes",
        "hyperframes",
        "render",
        str(shot_dir),
        "-o",
        str(output),
        "--fps",
        str(fps),
        "--quality",
        quality,
        "--workers",
        "1",
    ]
    log_path = shot_dir / ("preview-render.log" if preview else "final-render.log")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            env=_hyperframes_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=300,
        )
    except subprocess.TimeoutExpired as exc:
        log_path.write_text(str(exc), encoding="utf-8")
        raise RuntimeError("HyperFrames 渲染超时，这个镜头没有做完") from exc
    log_path.write_text((proc.stdout or "") + "\n" + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0 or not output.exists() or output.stat().st_size < 1000:
        raise RuntimeError(user_message(proc.stderr or proc.stdout or "", "HyperFrames 没能做出这个镜头的画面"))
    return {
        "ok": True,
        "route": "HyperFrames",
        "engine": "HyperFrames 命令行",
        "path": str(output),
        "preview": preview,
        "width": width,
        "height": height,
        "fps": fps,
    }


def probe(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [which_tool("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(path)],
        text=True,
    )
    return {"raw": raw, "exists": path.exists(), "size": path.stat().st_size if path.exists() else 0}
