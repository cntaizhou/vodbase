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
    from pipeline import fonts as font_lib

    try:
        return font_lib.font_path("body", bold=False)
    except FileNotFoundError:
        pass
    candidates = [
        FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf",
        FONTS / "SourceHanSansCN-Regular.otf",
    ]
    for item in candidates:
        if item.exists():
            return item
    raise FileNotFoundError("缺少自带中文字体 Source Han Sans")


def bold_font_path() -> Path:
    from pipeline import fonts as font_lib

    try:
        return font_lib.font_path("body", bold=True)
    except FileNotFoundError:
        pass
    bold = FONTS / "source-han-sans" / "SourceHanSansCN-Bold.otf"
    return bold if bold.exists() else font_path()


def _title_font_for(kind: str, text: str = "") -> tuple[str, Path]:
    """按用途自动选用标题字体：广告/视频/文字动效用得意黑，海报用站酷庆科黄油体，影视和动画用思源宋体，纯英文数字用 Inter。"""
    from pipeline import fonts as font_lib

    purpose = {
        "promo": "video_title",
        "social": "video_title",
        "graphic": "poster_display_title",
        "drama": "title",
        "anime": "title",
        "three": "title",
    }.get(str(kind or ""), "title")
    family_id = font_lib.family_for(purpose, text=text)
    path = font_lib.font_path(purpose, bold=True, text=text)
    return family_id, path


def _copy_title_font(shot_dir: Path, kind: str, text: str = "") -> tuple[str, str]:
    family_id, path = _title_font_for(kind, text)
    ext = path.suffix.lower() or ".ttf"
    target = shot_dir / f"TitleFont{ext}"
    if path.resolve() != target.resolve():
        shutil.copy2(path, target)
    fmt = "opentype" if ext == ".otf" else "truetype"
    return target.name, fmt


def _plain_text(text: str) -> str:
    return " ".join((text or "").split()).strip()


_BREAK_AFTER = set("，。！？；、：,.!?;:")


def _title_chunks(title: str) -> list[str]:
    chunks: list[str] = []
    for line in (title or "").splitlines():
        text = line.strip()
        if not text:
            continue
        if "，" in text and len(text) > 8:
            left, right = text.split("，", 1)
            chunks.append(left + "，")
            if right.strip():
                chunks.append(right.strip())
        else:
            chunks.append(text)
    return chunks


def _balance_wrap(text: str, per: int) -> list[str] | None:
    if not text:
        return []
    if per <= 0 or len(text) <= per:
        return [text]
    if len(text) > per * 2:
        return None
    best: tuple[int, str, str] | None = None
    for index in range(1, len(text)):
        left, right = text[:index], text[index:]
        if len(left) > per or len(right) > per:
            continue
        if len(left) == 1 or len(right) == 1:
            continue
        if right in _BREAK_AFTER or left[-1:] == "":
            continue
        score = abs(len(left) - len(right))
        if left[-1] in _BREAK_AFTER:
            score -= 4
        if best is None or score < best[0]:
            best = (score, left, right)
    if not best:
        return None
    return [best[1], best[2]]


def _layout_title(title: str, width: int, height: int, caption: str = "") -> tuple[str, int]:
    chunks = _title_chunks(title)
    if not chunks:
        return "", 0
    basis = min(width, height) if width and height else height
    usable = width * 0.78
    floor = max(28, int(basis * 0.042))
    comfort = floor
    budget = height * (0.46 if caption else 0.54)
    longest = max(len(chunk) for chunk in chunks)
    one_line = int(usable / (longest * 1.16)) if longest else int(basis * 0.11)
    size = min(int(basis * 0.11), max(floor, one_line))
    while size >= comfort:
        per = max(4, int(usable / (size * 1.16)))
        if all(len(chunk) <= per for chunk in chunks) and len(chunks) * size * 1.34 <= budget:
            return "\n".join(chunks), size
        size -= 2
    size = min(int(basis * 0.11), max(comfort, one_line))
    last_lines = chunks
    while size >= floor:
        per = max(4, int(usable / (size * 1.16)))
        lines: list[str] = []
        fits = True
        for chunk in chunks:
            wrapped = _balance_wrap(chunk, per)
            if wrapped is None:
                fits = False
                break
            lines.extend(wrapped)
        if fits:
            last_lines = lines
            if len(lines) * size * 1.34 <= budget:
                return "\n".join(lines), size
        size -= 2
    return "\n".join(last_lines), floor


def _wrap_title(title: str, width: int = 0, size: int = 0) -> str:
    if width and size:
        text, _ = _layout_title(title, width, max(size, 1) * 8)
        return text
    return "\n".join(_title_chunks(title))


def _title_size(title: str, width: int, height: int, caption: str = "") -> int:
    _, size = _layout_title(title, width, height, caption)
    return size or max(28, int(min(width or height, height) * 0.042))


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


def _place_still(shot_dir: Path, still_path: Path | None, width: int, height: int, preview: bool = False) -> str:
    if not still_path:
        return ""
    source = Path(still_path)
    if not source.exists() or source.stat().st_size < 1000:
        raise RuntimeError("这个镜头的出图文件不完整，没有做成画面")
    from pipeline.picture import inspect_still_for_packaging

    inspect_still_for_packaging(source, vertical=height > width, preview=preview, square=height == width)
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
    plain: bool = False,
    preview: bool = False,
    kind: str = "",
) -> Path:
    shot_dir.mkdir(parents=True, exist_ok=True)
    _copy_runtime(shot_dir)
    raw_title = "\n".join(part.strip() for part in (title or "").splitlines() if part.strip())
    title_font_file, title_font_format = _copy_title_font(shot_dir, kind, raw_title)
    still_name = _place_still(shot_dir, still_path, width, height, preview=preview)
    bg, accent, ink, soft = PALETTES[shot_index % len(PALETTES)]
    if still_name:
        ink = "#f7f3ea"
        accent = "#f0d48a"
    if plain:
        bg = "#07090c"
        ink = "#f7f3ea"
        accent = "#f0d48a"
    caption_text = ""
    _ = subtitle
    title_text, title_size = _layout_title(raw_title, width, height, caption_text) if raw_title else ("", 0)
    title_html = html.escape(title_text)
    sub_html = html.escape(caption_text)
    duration = max(0.4, float(seconds))
    sub_size = _caption_size(caption_text, height)
    layout = shot_index % 4
    caption_block = f'<p id="sub">{sub_html}</p>' if caption_text else ""
    title_block = (
        f'<h1 id="title">{title_html}</h1>'
        if title_text and plain
        else (f'<h1 id="title">{title_html}</h1><div class="bar" id="bar"></div>' if title_text else "")
    )
    copy_gap = max(28, int(height * 0.055))
    photo_block = f'<img class="photo" id="photo" src="{still_name}" alt="" />' if still_name else ""
    shade_block = '<div class="shade" id="shade"></div>' if still_name and (not plain or title_text) else ""
    wash_opacity = "0" if plain else ("0.18" if still_name else "1")
    title_shadow = "text-shadow: 0 2px 18px rgba(0,0,0,0.72);" if still_name or plain else ""
    decor_block = (
        ""
        if plain
        else """<div class="wash" id="wash"></div>
      <div class="frame" id="frame"></div>
      <div class="orb a" id="orbA"></div>
      <div class="orb b" id="orbB"></div>"""
    )
    copy_align = "center" if plain else "flex-start"
    copy_justify = "center" if plain else "flex-start"
    html_text = f"""<!doctype html>
<html lang="zh-CN" style="overflow:hidden;margin:0">
<head>
  <meta charset="UTF-8" />
  <script src="gsap.min.js"></script>
  <script src="hyperframe.runtime.iife.js"></script>
  <style>
    @font-face {{ font-family: "Han"; src: url("SourceHanSansCN-Regular.otf") format("opentype"); font-weight: 400; }}
    @font-face {{ font-family: "Han"; src: url("SourceHanSansCN-Bold.otf") format("opentype"); font-weight: 700; }}
    @font-face {{ font-family: "TitleFont"; src: url("{title_font_file}") format("{title_font_format}"); font-weight: 400 900; }}
    html, body {{ width: {width}px; height: {height}px; overflow: hidden; margin: 0; background: {bg}; color: {ink}; font-family: "Han", sans-serif; }}
    #stage {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
    .photo {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .shade {{ position: absolute; inset: 0; background: linear-gradient(90deg, rgba(8,16,12,0.62), rgba(8,16,12,0.18) 58%, rgba(8,16,12,0.38)); }}
    .wash {{ position: absolute; inset: -20%; opacity: {wash_opacity}; background: radial-gradient(circle at 20% 20%, {soft}55, transparent 42%), radial-gradient(circle at 80% 70%, {accent}33, transparent 46%); }}
    .frame {{ position: absolute; inset: {int(height * 0.06)}px; border: 3px solid {accent}; opacity: 0.7; }}
    .orb {{ position: absolute; border-radius: 50%; background: {accent}; }}
    .orb.a {{ width: {int(height * 0.22)}px; height: {int(height * 0.22)}px; left: {int(width * 0.08)}px; top: {int(height * 0.12)}px; opacity: 0.22; }}
    .orb.b {{ width: {int(height * 0.14)}px; height: {int(height * 0.14)}px; right: {int(width * 0.1)}px; bottom: {int(height * 0.16)}px; opacity: 0.28; }}
    .copy {{ position: absolute; left: {int(width * 0.1)}px; right: {int(width * 0.1)}px; top: {int(height * 0.2)}px; bottom: {int(height * 0.1)}px; display: flex; flex-direction: column; align-items: {copy_align}; justify-content: {copy_justify}; gap: {copy_gap}px; overflow: visible; }}
    .bar {{ position: relative; height: {max(16, int(height * 0.028))}px; width: {int(width * 0.26)}px; max-width: {int(width * 0.32)}px; background: {accent}; opacity: 1; transform-origin: left center; flex-shrink: 0; }}
    h1 {{ position: relative; margin: 0; padding-bottom: {max(12, int(height * 0.02))}px; max-width: 100%; font-family: "TitleFont", "Han", sans-serif; font-size: {title_size}px; font-weight: 700; letter-spacing: 0.04em; line-height: 1.32; overflow: visible; word-break: keep-all; overflow-wrap: normal; white-space: pre-line; text-align: {"center" if plain else "left"}; {title_shadow} }}
    p {{ position: relative; margin: 0; max-width: 100%; font-size: {sub_size}px; color: {ink}; opacity: 0.95; line-height: 1.45; overflow: visible; word-break: break-word; {title_shadow} }}
    .tag {{ display: none; }}
  </style>
</head>
<body>
  <div id="stage" data-composition-id="shot" data-width="{width}" data-height="{height}" data-start="0" data-duration="{duration:.2f}" data-fps="30">
    <div class="scene clip" data-start="0" data-duration="{duration:.2f}" data-track-index="0">
      {photo_block}
      {shade_block}
      {decor_block}
      <div class="tag" id="tag"></div>
      <div class="copy">
        {title_block}
        {caption_block}
      </div>
    </div>
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    var tl = gsap.timeline({{ paused: true }});
    {"tl.fromTo('#photo', { scale: 1.06 }, { scale: 1.0, duration: " + f"{duration:.2f}" + ", ease: 'none' }, 0);" if still_name else ""}
    {"" if plain else 'tl.from("#wash", { scale: 1.12, autoAlpha: 0.55, duration: 0.8, ease: "power2.out" }, 0);'}
    {"" if plain else 'tl.from("#frame", { scale: 0.98, duration: 0.28, ease: "power2.out" }, 0);'}
    tl.from("#tag", {{ autoAlpha: 0, duration: 0.01 }}, 0);
    {"tl.from('#title', { y: " + str(18 + layout * 4) + ", x: " + str(-12 + layout * 6) + ", duration: 0.22, ease: 'power3.out' }, 0);" if title_text else ""}
    {"" if plain or not title_text else 'tl.fromTo("#bar", { scaleX: 1 }, { scaleX: 1.12, duration: Math.max(0.8, ' + f"{duration:.2f}" + ' * 0.45), ease: "power1.inOut" }, 0);'}
    {"tl.from('#sub', { y: 12, duration: 0.22, ease: 'power2.out' }, 0.08);" if caption_text else ""}
    {"" if plain else 'tl.to("#orbA", { x: ' + str(int(width * 0.18)) + ', y: ' + str(int(height * 0.08)) + ', duration: ' + f"{duration:.2f}" + ', ease: "sine.inOut" }, 0);'}
    {"" if plain else 'tl.to("#orbB", { x: ' + str(-int(width * 0.03)) + ', y: ' + str(-int(height * 0.04)) + ', duration: ' + f"{duration:.2f}" + ', ease: "sine.inOut" }, 0);'}
    {"tl.to('#title', { y: -6, duration: Math.max(0.6, " + f"{duration:.2f}" + " - 0.7), ease: 'none' }, 0.5);" if title_text else ""}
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
    plain: bool = False,
    kind: str = "",
) -> dict[str, Any]:
    shot_dir = output.parent
    write_composition(shot_dir, title, subtitle, seconds, width, height, shot_index, still_path, plain=plain, preview=preview, kind=kind)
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
