"""Lemo-Opuscar 风格化代码渲染（千幕自写实现，只用其风格分类与配色做法）。

风格元数据在 `references/lemo-opuscar/catalog.json`（99 种风格，仅名称/分类/用途，
不含上游风格文档与演示素材）。这里按风格分类选择配色与几何动效，用 Skia 逐帧绘制
出风格化标题/氛围片段并编码 MP4。上游完整 stage 渲染器（Node + Playwright）未接入，
画面由千幕自己的代码生成。
"""

from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.paths import FONTS, ROOT

CATALOG = ROOT / "references" / "lemo-opuscar" / "catalog.json"
_CACHE: dict[str, Any] | None = None

# 分类 → 配色（背景, 主色, 强调色, 线条色）
CATEGORY_PALETTES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    "平面排版": ((18, 20, 26), (240, 232, 214), (212, 175, 55), (90, 80, 60)),
    "绘画插画": ((246, 240, 228), (60, 48, 40), (196, 120, 84), (150, 130, 110)),
    "速写板书": ((28, 34, 32), (240, 240, 232), (150, 210, 170), (110, 120, 115)),
    "线稿图解": ((248, 246, 240), (32, 40, 48), (52, 120, 200), (140, 150, 160)),
    "印刷版画": ((232, 222, 200), (40, 32, 28), (170, 60, 40), (90, 80, 70)),
    "传统工艺": ((58, 36, 28), (236, 214, 180), (204, 140, 72), (140, 100, 70)),
    "仪器实证": ((14, 22, 30), (200, 230, 240), (80, 200, 220), (60, 100, 120)),
    "数据地图": ((16, 26, 32), (220, 236, 230), (120, 200, 140), (70, 110, 100)),
    "立体微缩": ((236, 230, 220), (56, 48, 44), (220, 120, 70), (150, 140, 130)),
    "卡通动画": ((250, 238, 200), (44, 40, 60), (230, 90, 80), (120, 110, 140)),
    "屏幕界面": ((22, 24, 32), (236, 240, 248), (96, 140, 255), (70, 80, 110)),
    "胶片录像": ((26, 24, 22), (232, 220, 200), (200, 150, 90), (120, 110, 100)),
    "发光线条": ((8, 10, 18), (220, 240, 255), (120, 190, 255), (50, 80, 140)),
    "电子游戏": ((20, 16, 34), (240, 240, 250), (255, 90, 160), (90, 70, 140)),
    "剪辑纪实": ((20, 22, 24), (236, 236, 232), (220, 180, 90), (100, 104, 104)),
}

DEFAULT_PALETTE = ((24, 28, 26), (240, 238, 228), (214, 180, 100), (110, 116, 110))


def load_catalog() -> dict[str, Any]:
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.loads(CATALOG.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _CACHE = {"styles": [], "count": 0}
    return _CACHE


def all_styles() -> list[dict[str, Any]]:
    return list(load_catalog().get("styles") or [])


def categories() -> list[dict[str, Any]]:
    counts: dict[str, dict[str, Any]] = {}
    for item in all_styles():
        cn = str(item.get("category_cn") or "")
        if not cn:
            continue
        if cn not in counts:
            counts[cn] = {"category_cn": cn, "category_en": str(item.get("category_en") or ""), "count": 0}
        counts[cn]["count"] += 1
    return sorted(counts.values(), key=lambda row: (-int(row["count"]), row["category_cn"]))


def find_style(query: str = "") -> dict[str, Any] | None:
    q = str(query or "").strip().lower()
    styles = all_styles()
    if not styles:
        return None
    if not q:
        return styles[0]
    for item in styles:
        if q in {str(item.get("slug") or "").lower(), str(item.get("en") or "").lower(), str(item.get("cn") or "").lower()}:
            return item
    for item in styles:
        hay = f"{item.get('slug')} {item.get('en')} {item.get('cn')} {item.get('category_cn')} {item.get('category_en')}".lower()
        if q in hay:
            return item
    return styles[0]


def _font_file(kind: str = "promo") -> Path:
    fallback = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    if fallback.is_file():
        return fallback
    for item in FONTS.rglob("*Regular*.otf"):
        return item
    for item in FONTS.rglob("*Regular*.ttf"):
        return item
    raise FileNotFoundError("缺少风格化渲染可用的字体")


def _motif(index: int, t: float, w: int, h: int, rng: random.Random) -> list[dict[str, Any]]:
    """按时间给出几何图形元素（归一化坐标），让不同分类呈现不同动势。"""
    shapes: list[dict[str, Any]] = []
    prog = min(1.0, max(0.0, t * 1.15))
    if index % 5 == 0:  # 同心圆 / 仪表盘
        for ring in range(5):
            r = (0.12 + 0.09 * ring) * min(w, h) * (0.5 + 0.5 * prog)
            shapes.append({"type": "circle", "x": w * 0.5, "y": h * 0.5, "r": r, "alpha": 0.5 - ring * 0.07, "width": 2.0})
    elif index % 5 == 1:  # 斜向条纹
        step = int(h * 0.12)
        for i in range(-2, int(w / step) + 6):
            x = i * step - (prog * step * 2.2) % step
            shapes.append({"type": "line", "x1": x, "y1": 0, "x2": x + h * 0.55, "y2": h, "alpha": 0.14, "width": 2.0})
    elif index % 5 == 2:  # 网格与圆点
        for gx in range(1, 7):
            shapes.append({"type": "line", "x1": w * gx / 7, "y1": 0, "x2": w * gx / 7, "y2": h, "alpha": 0.1, "width": 1.0})
        for gy in range(1, 5):
            shapes.append({"type": "line", "x1": 0, "y1": h * gy / 5, "x2": w, "y2": h * gy / 5, "alpha": 0.1, "width": 1.0})
        for k in range(18):
            px = rng.random()
            py = rng.random()
            shapes.append({"type": "dot", "x": w * px, "y": h * py, "r": 2.5 + 2.5 * rng.random(), "alpha": 0.35, "phase": rng.random()})
    elif index % 5 == 3:  # 矩形色块叠层
        for k in range(4):
            bw = w * (0.26 + 0.07 * k)
            bh = h * (0.10 + 0.025 * k)
            bx = w * (0.5 - 0.13 * k) - bw * 0.5
            by = h * (0.5 + 0.36 * (k - 1.5) * (1 - 0.35 * prog))
            shapes.append({"type": "rect", "x": bx, "y": by, "w": bw, "h": bh, "alpha": 0.16 - k * 0.025})
    else:  # 放射线
        cx, cy = w * 0.5, h * 0.55
        for k in range(18):
            angle = (k / 18) * math.tau + t * 0.25
            length = min(w, h) * (0.38 + 0.12 * prog)
            shapes.append({"type": "line", "x1": cx, "y1": cy, "x2": cx + math.cos(angle) * length, "y2": cy + math.sin(angle) * length, "alpha": 0.08, "width": 1.5})
    return shapes


def render_style_clip(
    text: str,
    output: Path,
    *,
    style_slug: str = "",
    width: int = 1280,
    height: int = 720,
    fps: int = 30,
    seconds: float = 2.4,
    kind: str = "promo",
) -> dict[str, Any]:
    style = find_style(style_slug)
    if not style:
        raise RuntimeError("Lemo-Opuscar 风格目录为空，请先运行 scripts/import_lemo_styles.py")
    title = " ".join(str(text or "").split()).strip() or str(style.get("cn") or style.get("en") or style_slug)
    category = str(style.get("category_cn") or "")
    index = sum(ord(ch) for ch in str(style.get("slug"))) % 5
    bg, ink, accent, line_color = CATEGORY_PALETTES.get(category, DEFAULT_PALETTE)
    if not CATALOG.exists():
        raise RuntimeError("缺少 references/lemo-opuscar/catalog.json")
    # 复用 Cinetic 的字体排版函数（lettering + kinetic），只做文字塑形
    if str(ROOT / "skills" / "cinetic-studio" / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "skills" / "cinetic-studio" / "scripts"))
    import skia as sk
    import kinetic as kn

    font = _font_file(kind)
    size = 90.0
    run = None
    while size >= 24:
        try:
            run = kn.title(str(font), title, size=size, frame=(width, height), center=(0.5, 0.52), margin=0.1)
            break
        except ValueError:
            size -= 6
    if run is None:
        raise RuntimeError("标题文字太长，排不进安全区，请缩短这一镜的标题")
    cx, cy = run.anchor()
    total_frames = max(1, int(round(float(seconds) * int(fps))))
    rng = random.Random(sum(ord(ch) for ch in str(style.get("slug"))) + 7)
    tmp = Path(tempfile.mkdtemp(prefix="qianmu-lemo-"))
    try:
        surface = sk.Surface(width, height)
        canvas = surface.getCanvas()
        fill = sk.Paint(AntiAlias=True)
        line_paint = sk.Paint(AntiAlias=True)
        line_paint.setStyle(sk.Paint.kStroke_Style)
        accent_fill = sk.Paint(AntiAlias=True)
        title_fill = sk.Paint(AntiAlias=True)
        for frame_index in range(total_frames):
            t = frame_index / max(1, total_frames - 1) if total_frames > 1 else 1.0
            canvas.clear(sk.Color(*bg))
            for shape in _motif(index, t, width, height, rng):
                alpha = float(shape.get("alpha") or 0.1)
                if shape.get("phase") is not None:
                    alpha *= 0.55 + 0.45 * math.sin((t * 2.2 + float(shape["phase"])) * math.tau)
                if shape["type"] == "circle":
                    line_paint.setColor(sk.Color(*line_color))
                    line_paint.setAlpha(int(max(0.0, min(1.0, alpha)) * 255))
                    line_paint.setStrokeWidth(float(shape.get("width") or 2.0))
                    canvas.drawCircle(shape["x"], shape["y"], shape["r"], line_paint)
                elif shape["type"] == "line":
                    line_paint.setColor(sk.Color(*accent))
                    line_paint.setAlpha(int(max(0.0, min(1.0, alpha)) * 255))
                    line_paint.setStrokeWidth(float(shape.get("width") or 1.5))
                    canvas.drawLine(shape["x1"], shape["y1"], shape["x2"], shape["y2"], line_paint)
                elif shape["type"] == "dot":
                    accent_fill.setColor(sk.Color(*accent))
                    accent_fill.setAlpha(int(max(0.0, min(1.0, alpha)) * 255))
                    canvas.drawCircle(shape["x"], shape["y"], shape["r"], accent_fill)
                elif shape["type"] == "rect":
                    accent_fill.setColor(sk.Color(*accent))
                    accent_fill.setAlpha(int(max(0.0, min(1.0, alpha)) * 255))
                    canvas.drawRect(sk.Rect.MakeXYWH(shape["x"], shape["y"], shape["w"], shape["h"]), accent_fill)
            # 标题入场：淡入 + 上移 + 轻微缩放
            enter = min(1.0, t / 0.34)
            ease = 1.0 - (1.0 - enter) ** 3
            alpha_t = ease
            scale = 0.95 + 0.05 * ease + 0.02 * t
            shift = (1.0 - ease) * height * 0.03
            canvas.save()
            canvas.translate(cx, cy - shift)
            canvas.scale(scale, scale)
            canvas.translate(-cx, -cy)
            # 标题底衬线
            left, top, right, bottom = run.ink
            line_paint.setColor(sk.Color(*accent))
            line_paint.setAlpha(int(alpha_t * 220))
            line_paint.setStrokeWidth(max(2.0, min(width, height) * 0.004))
            bar_w = (right - left) * 0.5 * ease
            canvas.drawLine(cx - bar_w, bottom + min(width, height) * 0.03, cx + bar_w, bottom + min(width, height) * 0.03, line_paint)
            title_fill.setColor(sk.Color(*ink))
            title_fill.setAlpha(int(alpha_t * 255))
            canvas.drawPath(run.path, title_fill)
            canvas.restore()
            surface.makeImageSnapshot().save(str(tmp / f"frame-{frame_index:05d}.png"), sk.kPNG)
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
            raise RuntimeError((proc.stderr or "Lemo-Opuscar 风格化渲染编码失败")[-240:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {
        "engine": "Lemo-Opuscar 风格化（千幕 Skia 渲染）",
        "style": {"slug": style.get("slug"), "cn": style.get("cn"), "en": style.get("en"), "category": category},
        "frames": total_frames,
        "size": [width, height],
        "fps": int(fps),
    }
