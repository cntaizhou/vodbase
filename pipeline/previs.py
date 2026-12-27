from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.db import log_op, now
from app.paths import FONTS, ROOT, RUNTIME
from pipeline import project as proj
from pipeline.character3d import blender_executable

BLENDER_SCRIPT = Path(__file__).resolve().parent / "blender" / "previs_blockout.py"
FONT_PATH = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
CHAR_WORDS = ("人物", "角色", "女主", "男主", "他", "她", "姑娘", "青年", "孩子", "演员", "人")


def _font(size: int) -> Any:
    try:
        if FONT_PATH.exists():
            return ImageFont.truetype(str(FONT_PATH), size)
    except Exception:  # noqa: BLE001
        pass
    return ImageFont.load_default()


def _wrap(text: str, width: int = 18) -> list[str]:
    lines: list[str] = []
    current = ""
    for char in str(text or ""):
        current += char
        if len(current) >= width:
            lines.append(current)
            current = ""
    if current:
        lines.append(current)
    return lines[:4] or ["（没有画面描述）"]


def _frame_size(aspect: str) -> tuple[int, int]:
    return {
        "9:16": (360, 640),
        "9/16": (360, 640),
        "3:4": (450, 600),
        "1:1": (540, 540),
        "4:3": (640, 480),
        "16:9": (640, 360),
    }.get(aspect, (640, 360))


def _draw_flat_frame(shot: dict[str, Any], aspect: str, index: int) -> Image.Image:
    width, height = _frame_size(aspect)
    image = Image.new("RGB", (width, height), "#f4f1ea")
    draw = ImageDraw.Draw(image)
    title = _font(max(14, width // 32))
    small = _font(max(11, width // 46))
    line_color = "#8c8578"
    # 背景网格和白模地面
    for x in range(0, width, max(24, width // 14)):
        draw.line([(x, 0), (x, height)], fill="#e4dfd4", width=1)
    for y in range(0, height, max(24, width // 14)):
        draw.line([(0, y), (width, y)], fill="#e4dfd4", width=1)
    horizon = int(height * 0.62)
    draw.rectangle([0, horizon, width, height], fill="#e7e2d6")
    draw.line([(0, horizon), (width, horizon)], fill=line_color, width=2)
    # 白模人物和道具
    visual = str(shot.get("visual") or "")
    has_char = any(word in visual for word in CHAR_WORDS)
    if has_char:
        cx = int(width * (0.32 if index % 2 == 0 else 0.64))
        top = int(horizon - height * 0.24)
        draw.rectangle([cx - width // 18, top, cx + width // 18, horizon - height // 10], fill="#c9c2b4", outline="#6b6458")
        draw.ellipse([cx - width // 26, top - width // 13, cx + width // 26, top + width // 22], fill="#d8d1c2", outline="#6b6458")
        draw.line([(cx, horizon - height // 10), (cx - width // 20, horizon)], fill="#6b6458", width=4)
        draw.line([(cx, horizon - height // 10), (cx + width // 20, horizon)], fill="#6b6458", width=4)
    prop_x = int(width * (0.68 if index % 2 == 0 else 0.3))
    draw.rectangle([prop_x - width // 16, horizon - height // 12, prop_x + width // 16, horizon], fill="#b9b2a3", outline="#6b6458")
    # 机位标记
    cam_x, cam_y = int(width * 0.5), int(height * 0.2)
    draw.polygon([(cam_x, cam_y), (cam_x - width // 14, cam_y - height // 22), (cam_x - width // 14, cam_y + height // 22)], outline="#1f4d3a")
    draw.line([(cam_x, cam_y), (int(width * 0.5), horizon)], fill="#1f4d3a", width=1)
    # 标题和说明
    draw.rectangle([10, 10, width - 10, 42], fill="#1f4d3a")
    draw.text((18, 15), f"{shot.get('id')} · {shot.get('duration')} 秒 · 白模预演", fill="#ffffff", font=title)
    y = 52
    for line in _wrap(visual):
        draw.text((18, y), line, fill="#1a1a1a", font=small)
        y += max(16, width // 32)
    camera = str(shot.get("camera") or "机位按分镜")
    draw.text((18, height - 30), f"机位/运镜：{camera[:28]}", fill="#1f4d3a", font=small)
    return image


def _run_blender(shots: list[dict[str, Any]], folder: Path, aspect: str) -> list[str]:
    exe = blender_executable()
    if not exe or not BLENDER_SCRIPT.exists() or not shots:
        return []
    out_dir = folder / "预演"
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = out_dir / "预演参数.json"
    cfg = {"shots": [{"id": s.get("id"), "camera": s.get("camera") or "", "visual": s.get("visual") or "", "duration": s.get("duration") or 2.4} for s in shots], "out": str(out_dir)}
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        subprocess.run([str(exe), "-b", "--python", str(BLENDER_SCRIPT), "--", str(cfg_path)], cwd=str(ROOT), capture_output=True, timeout=180)
    except Exception:  # noqa: BLE001
        return []
    return [str(path.relative_to(folder)).replace("\\", "/") for path in sorted(out_dir.glob("S*-三维预演.png"))]


def build_previs(pid: str) -> dict[str, Any]:
    from pipeline.workspace import _append_schedule, _folder, _save_previous, _write_json, write_handoff_index

    row = proj._payload(pid)
    payload = row.get("payload") or {}
    kind = str(row.get("kind") or "promo")
    folder = _folder(pid)
    aspect = str(payload.get("aspect") or "16:9").replace("：", ":")
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    previs_dir = folder / "预演"
    previs_dir.mkdir(parents=True, exist_ok=True)
    frames: dict[str, str] = {}
    for index, shot in enumerate(shots):
        image = _draw_flat_frame(shot, aspect, index)
        shot_id = str(shot.get("id") or f"S{index + 1:02d}")
        dest = previs_dir / f"{shot_id}-白模.png"
        image.save(dest)
        frames[shot_id] = str(dest.relative_to(folder)).replace("\\", "/")
        shot["previs_frame"] = frames[shot_id]
    blender_frames = _run_blender(shots, folder, aspect)
    exe = blender_executable()
    note = "" if exe else "没有检测到 Blender，预演用平面白模帧展示搭景、走位和机位；实际制作改用二维定妆、连戏锁和分镜试看。"
    fallback = "没有 Blender 或三维失败时，改用二维定妆、连戏锁和分镜试看，不中断作品。"
    record = {
        "updated_at": now(),
        "available": bool(exe),
        "blender": str(exe) if exe else "",
        "note": note,
        "fallback": fallback,
        "aspect": aspect,
        "shots": [
            {
                "id": s.get("id"),
                "duration": s.get("duration") or 0,
                "visual": s.get("visual") or "",
                "camera": s.get("camera") or "",
                "blocking": s.get("blocking") or s.get("director_note") or "站位与走位沿用分镜描述。",
                "frame": frames.get(str(s.get("id") or ""), ""),
            }
            for s in shots
        ],
        "blender_frames": blender_frames,
    }
    json_path = folder / "预演.json"
    _save_previous(json_path)
    _write_json(json_path, record)
    lines = ["# 预演", "", f"更新时间：{record['updated_at']}", ""]
    lines.append(f"- 画幅：{aspect}")
    lines.append(f"- 本机 Blender：{'可用' if record['available'] else '未检测到'}")
    if note:
        lines.append(f"- 说明：{note}")
    if blender_frames:
        lines.append(f"- 三维白模帧：{len(blender_frames)} 张")
    lines.append(f"- 备用做法：{fallback}")
    lines.append("")
    for shot in record["shots"]:
        lines.append(f"## {shot['id']} · {shot['duration']} 秒")
        lines.append(f"- 画面：{shot['visual']}")
        if shot["camera"]:
            lines.append(f"- 运镜：{shot['camera']}")
        lines.append(f"- 走位：{shot['blocking']}")
        if shot.get("frame"):
            lines.append(f"- 白模帧：{shot['frame']}")
        lines.append("")
    (folder / "预演.md").write_text("\n".join(lines), encoding="utf-8")
    if shots:
        payload["storyboard"] = shots
        payload["previs_updated_at"] = record["updated_at"]
        payload["previs_frames"] = frames
        proj._persist(row, payload, row.get("step") or "storyboard", row.get("status") or "待试看")
    log_op(project_id=pid, action="生成白模预演", reason=f"预演 {len(shots)} 个镜头，白模帧 {len(frames)} 张", target="预演台")
    _append_schedule(pid, "生成白模预演", f"预演 {len(shots)} 个镜头", "预演台")
    write_handoff_index(pid)
    return record
