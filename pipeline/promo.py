"""宣发预告片与切片：只从已确认成片里按镜头或时间范围裁剪，写入作品「宣发」文件夹。

门禁：成片未确认或没有可播放成片时，不做预告片和切片。
成片或剧本改动导致成片确认作废时，`project._persist` 会同步把宣发授权改回未确认，
并清掉旧的宣发片段记录。
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.db import log_op, now
from pipeline import project as proj


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("本机没有找到 ffmpeg，无法裁剪宣发片段")


def clip_plan(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """按分镜时长算出每个镜头在成片里的起止秒数。"""
    rows: list[dict[str, Any]] = []
    cursor = 0.0
    for shot in payload.get("storyboard") or []:
        try:
            duration = max(0.0, float(shot.get("duration") or 0))
        except (TypeError, ValueError):
            duration = 0.0
        rows.append(
            {
                "id": str(shot.get("id")),
                "visual": str(shot.get("visual") or "")[:60],
                "start": round(cursor, 3),
                "duration": round(duration, 3),
                "end": round(cursor + duration, 3),
            }
        )
        cursor += duration
    return rows


def _film_path(folder: Path, payload: dict[str, Any]) -> Path:
    return folder / str(payload.get("film_file") or "final.mp4")


def promo_view(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = proj._dir(pid)
    promo_dir = folder / "宣发"
    account = proj.project_account(pid)
    clips = []
    if promo_dir.is_dir():
        for path in sorted(promo_dir.glob("*.mp4")):
            clips.append(
                {
                    "name": path.name,
                    "bytes": path.stat().st_size,
                    "url": f"/media/projects/{account}/{pid}/宣发/{path.name}",
                }
            )
    film = _film_path(folder, payload)
    return {
        "film_confirmed": bool(payload.get("film_confirmed")),
        "film_exists": film.is_file(),
        "shots": clip_plan(payload),
        "clips": clips,
        "records": payload.get("promo_clips") or [],
        "promo_authorized": bool((payload.get("job") or {}).get("promo_authorized")),
    }


def make_clip(
    pid: str,
    label: str = "预告片",
    start: float | None = None,
    duration: float | None = None,
    shot_ids: list[str] | None = None,
) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能做正式宣发。先看成片并确认成片。")
    folder = proj._dir(pid)
    film = _film_path(folder, payload)
    if not film.is_file():
        raise RuntimeError("还没有可播放的成片，不能做预告片或切片。")

    plan = clip_plan(payload)
    if shot_ids:
        wanted = [str(item) for item in shot_ids]
        picked = [row for row in plan if row["id"] in wanted]
        if not picked:
            raise RuntimeError("没有找到选中的镜头")
        first = min(plan.index(row) for row in picked)
        last = max(plan.index(row) for row in picked)
        begin = float(plan[first]["start"])
        length = float(plan[last]["end"]) - begin
    else:
        begin = max(0.0, float(start or 0))
        length = float(duration or 0)
        if length <= 0:
            raise RuntimeError("请填写片段开始时间和时长")
    total = float(plan[-1]["end"]) if plan else 0.0
    if total > 0:
        if begin >= total:
            raise RuntimeError("开始时间超过成片时长")
        length = min(length, total - begin)
    if length <= 0:
        raise RuntimeError("宣发片段时长要大于 0 秒")

    safe = re.sub(r'[\\/:*?"<>|\s]+', "-", str(label or "切片")).strip("-") or "切片"
    promo_dir = folder / "宣发"
    promo_dir.mkdir(parents=True, exist_ok=True)
    dest = promo_dir / f"{safe}.mp4"
    cmd = [
        _ffmpeg(),
        "-y",
        "-ss",
        f"{begin:.3f}",
        "-t",
        f"{length:.3f}",
        "-i",
        str(film),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if proc.returncode != 0 or not dest.is_file():
        raise RuntimeError((proc.stderr or "ffmpeg 裁剪宣发片段失败")[-240:])

    record = {
        "label": safe,
        "file": f"宣发/{dest.name}",
        "start": round(begin, 3),
        "duration": round(length, 3),
        "at": now(),
    }
    records = [item for item in (payload.get("promo_clips") or []) if item.get("file") != record["file"]]
    records.append(record)
    payload["promo_clips"] = records
    proj._persist(view, payload, str(view.get("step") or "export"), str(view.get("status") or ""))
    log_op(project_id=pid, action="制作宣发片段", reason=f"{safe}（从 {begin:.1f} 秒起，{length:.1f} 秒）", target="导出台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "制作宣发片段", f"{safe}（从 {begin:.1f} 秒起，{length:.1f} 秒）", "导出台")
    except Exception:  # noqa: BLE001
        pass
    return promo_view(pid)


def export_promo_specs(pid: str, source: str = "", aspects: list[str] | None = None) -> dict[str, Any]:
    """把已确认的宣发片段（或成片）一次导出横、竖、方等多种平台画幅，写入作品「宣发/规格」。"""
    from pipeline.studio_extra import PLATFORM_SIZES

    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能做正式宣发。先看成片并确认成片。")
    folder = proj._dir(pid)
    raw_source = str(source or "").strip().replace("\\", "/")
    if raw_source:
        candidate = (folder / raw_source).resolve()
        if folder.resolve() not in candidate.parents and candidate != folder.resolve():
            raise RuntimeError("宣发文件必须在作品目录内")
        if not candidate.is_file():
            raise RuntimeError("找不到要导出的宣发文件")
        src = candidate
    else:
        promo_dir = folder / "宣发"
        clips = sorted(promo_dir.glob("*.mp4")) if promo_dir.is_dir() else []
        film = _film_path(folder, payload)
        if clips:
            src = clips[0]
        elif film.is_file():
            src = film
        else:
            raise RuntimeError("还没有可导出的宣发片段或成片")
    wanted = [str(item).strip() for item in (aspects or ["16:9", "9:16", "1:1"]) if str(item).strip()]
    if not wanted:
        raise RuntimeError("请至少选择一个画幅")
    bad = [item for item in wanted if item not in PLATFORM_SIZES]
    if bad:
        raise RuntimeError("不支持的画幅：" + "、".join(bad))
    out_dir = folder / "宣发" / "规格"
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg()
    items: list[dict[str, Any]] = []
    total = 0.0
    try:
        from pipeline.assemble import media_duration

        total = float(media_duration(src) or 0)
    except Exception:  # noqa: BLE001
        total = 0.0
    for aspect in wanted:
        width, height = PLATFORM_SIZES[aspect]
        dest = out_dir / f"{src.stem}-{aspect.replace(':', 'x')}.mp4"
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(src),
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0xf4f1ea,setsar=1,fps=30,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(dest),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=600)
        if proc.returncode != 0 or not dest.is_file() or dest.stat().st_size < 1000:
            raise RuntimeError("宣发规格没有导出成功：" + (proc.stderr or "")[-300:])
        items.append(
            {
                "aspect": aspect,
                "width": width,
                "height": height,
                "file": str(dest.relative_to(folder)).replace("\\", "/"),
                "bytes": dest.stat().st_size,
            }
        )
    result = {
        "source": str(src.relative_to(folder)).replace("\\", "/"),
        "seconds": round(total, 2),
        "items": items,
        "note": "按已有平台规格一次导出横、竖、方和其他已选画幅；成片未确认前不能导出宣发文件。",
        "updated_at": now(),
    }
    payload["promo_specs"] = result
    proj._persist(view, payload, str(view.get("step") or "export"), str(view.get("status") or ""))
    log_op(project_id=pid, action="导出宣发多规格", reason=f"{src.name}：{len(items)} 个画幅", target="导出台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "导出宣发多规格", f"{src.name}：{len(items)} 个画幅", "导出台")
    except Exception:  # noqa: BLE001
        pass
    return result
