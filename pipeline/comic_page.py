"""连环画整页分页与嵌字（借鉴 TT_AutoManga 的分页和嵌字思路，千幕自写实现）。

把已确认分格剧本对应的镜头静帧，按每页 1 到 2 格拼成竖版/横版整页，
在每格下方画出对白气泡和旁白框，保存为 PNG 整页图。只处理已确认的分格图与文字，
不生成新的格图，也不接入外部生图流水线。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.db import log_op, now
from pipeline import project as proj


def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    from pipeline import fonts as font_lib

    try:
        path = font_lib.font_path("body", bold=bold, text="字幕")
        return ImageFont.truetype(str(path), size=size)
    except Exception:  # noqa: BLE001
        from app.paths import FONTS

        fallback = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
        if fallback.is_file():
            return ImageFont.truetype(str(fallback), size=size)
        return ImageFont.load_default()


def _wrap(draw: Any, text: str, font: Any, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in str(text or "").splitlines() or [""]:
        current = ""
        for ch in paragraph:
            trial = current + ch
            try:
                width = draw.textlength(trial, font=font)
            except Exception:  # noqa: BLE001
                width = len(trial) * 20
            if width > max_width and current:
                lines.append(current)
                current = ch
            else:
                current = trial
        if current or not paragraph:
            lines.append(current)
    return lines or [""]


def _bubble(draw: Any, text: str, box: tuple[int, int, int, int], font: Any, tail_up: bool = True) -> None:
    x0, y0, x1, y1 = box
    lines = _wrap(draw, text, font, x1 - x0 - 48)
    line_h = int(font.size * 1.45) if hasattr(font, "size") else 32
    needed = len(lines) * line_h + 28
    if needed > (y1 - y0):
        y1 = y0 + needed
    draw.rounded_rectangle((x0, y0, x1, y1), radius=22, fill=(255, 255, 255), outline=(40, 48, 42), width=3)
    # 气泡小尾巴
    cx = (x0 + x1) // 2
    if tail_up:
        draw.polygon([(cx - 14, y0 + 1), (cx + 14, y0 + 1), (cx + 2, y0 - 20)], fill=(255, 255, 255), outline=(40, 48, 42))
    else:
        draw.polygon([(cx - 14, y1 - 1), (cx + 14, y1 - 1), (cx - 2, y1 + 20)], fill=(255, 255, 255), outline=(40, 48, 42))
    y = y0 + 14
    for line in lines:
        draw.text((x0 + 24, y), line, font=font, fill=(32, 38, 34))
        y += line_h


def compose_comic_pages(pid: str) -> dict[str, Any]:
    from PIL import Image

    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if str(view.get("kind") or "") != "graphic":
        raise RuntimeError("只有平面作品（海报/连环画）可以拼整页")
    shots = [item for item in (payload.get("storyboard") or []) if isinstance(item, dict)]
    if not shots:
        raise RuntimeError("还没有分镜或分格稿，先写出分镜再拼整页")
    folder = proj._dir(pid)
    panels: list[dict[str, Any]] = []
    for index, shot in enumerate(shots, start=1):
        shot_id = str(shot.get("id") or f"S{index:02d}")
        still = None
        for name in ("still.png", "still.jpg", "still.jpeg", "still.webp"):
            candidate = folder / "shots" / shot_id / name
            if candidate.is_file() and candidate.stat().st_size > 800:
                still = candidate
                break
        panels.append(
            {
                "shot_id": shot_id,
                "still": still,
                "text": str(shot.get("dialogue") or shot.get("subtitle") or shot.get("screen_title") or "").strip(),
                "visual": str(shot.get("visual") or "").strip(),
            }
        )
    if not any(item["still"] for item in panels):
        raise RuntimeError("还没有已确认的分格静帧图，先做出试看或成片画面")
    aspect = str(payload.get("aspect") or "9:16")
    vertical = aspect in {"9:16", "3:4"}
    page_w, page_h = (1080, 1560) if vertical else (1440, 1024)
    per_page = 2 if len(panels) > 1 else 1
    if vertical and per_page == 2:
        per_page = 2
    out_dir = folder / "成片" / "整页"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("第*页.png"):
        old.unlink(missing_ok=True)
    pages: list[dict[str, Any]] = []
    margin = 56
    gap = 36
    bubble_font = _font(int(page_w * 0.026))
    caption_font = _font(int(page_w * 0.020))
    page_count = (len(panels) + per_page - 1) // per_page
    for page_index in range(page_count):
        chunk = panels[page_index * per_page : (page_index + 1) * per_page]
        page = Image.new("RGB", (page_w, page_h), (244, 241, 234))
        draw = __import__("PIL.ImageDraw", fromlist=["Draw"]).Draw(page)
        inner_w = page_w - margin * 2
        inner_h = page_h - margin * 2
        slot_count = max(1, len(chunk))
        slot_h = (inner_h - gap * (slot_count - 1)) // slot_count
        for slot_index, panel in enumerate(chunk):
            top = margin + slot_index * (slot_h + gap)
            # 外框
            draw.rounded_rectangle((margin, top, margin + inner_w, top + slot_h), radius=14, fill=(255, 255, 255), outline=(40, 48, 42), width=4)
            text = panel["text"] or panel["visual"][:24]
            bubble_h = int(slot_h * (0.30 if panel["text"] else 0.20))
            image_top = top + bubble_h + 20
            image_bottom = top + slot_h - 14
            image_h = max(80, image_bottom - image_top)
            if panel["still"] is not None:
                with Image.open(panel["still"]) as raw:
                    pic = raw.convert("RGB")
                    ratio = min(inner_w / pic.width, image_h / pic.height)
                    new_size = (max(1, int(pic.width * ratio)), max(1, int(pic.height * ratio)))
                    pic = pic.resize(new_size, Image.LANCZOS)
                    x = margin + (inner_w - pic.width) // 2
                    y = image_top + (image_h - pic.height) // 2
                    page.paste(pic, (x, y))
            else:
                draw.rectangle((margin + 20, image_top, margin + inner_w - 20, image_bottom), fill=(236, 232, 222))
                draw.text((margin + 32, image_top + 24), "（这一格还没有静帧图）", font=caption_font, fill=(110, 116, 110))
            if panel["text"]:
                _bubble(draw, panel["text"], (margin + 30, top + 18, margin + inner_w - 30, top + bubble_h), bubble_font, tail_up=False)
            else:
                draw.text((margin + 34, top + 18), f"{panel['shot_id']} · {panel['visual'][:30]}", font=caption_font, fill=(90, 98, 92))
        draw.text((page_w // 2 - 40, page_h - margin + 14), f"{page_index + 1} / {page_count}", font=caption_font, fill=(110, 116, 110))
        dest = out_dir / f"第{page_index + 1}页.png"
        page.save(dest, "PNG")
        rel = str(dest.relative_to(folder)).replace("\\", "/")
        account = proj.project_account(pid)
        pages.append(
            {
                "page": page_index + 1,
                "file": rel,
                "url": f"/media/projects/{account}/{pid}/{rel}",
                "panels": [item["shot_id"] for item in chunk],
            }
        )
    info = {
        "pages": pages,
        "page_count": len(pages),
        "per_page": per_page,
        "engine": "千幕分页嵌字（Pillow）",
        "at": now(),
        "note": "按已确认分格图与对白拼整页；TT_AutoManga 原项目未安装，这里用千幕自带分页嵌字。",
    }
    payload["comic_pages"] = info
    proj._persist(view, payload, str(view.get("step") or "export"), str(view.get("status") or ""))
    log_op(project_id=pid, action="连环画拼整页", reason=f"共 {len(pages)} 页，每页 {per_page} 格", target="导出台")
    return info
