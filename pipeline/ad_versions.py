from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import FONTS, OUTPUTS, ROOT
from pipeline import project as proj
from pipeline.assemble import _has_audio, media_duration, probe_media
from pipeline.delivery import _ffmpeg
from pipeline.studio_extra import PLATFORM_SIZES

DEFAULT_DURATIONS = [15, 30]
DEFAULT_ASPECTS = ["16:9", "9:16", "1:1"]
SAFE_RATIO = 0.8  # 竖屏安全区按画面中央 80%×80% 比例检查，不写具体平台像素


def brand_kit_info(pid: str) -> dict[str, Any]:
    payload = proj.project_view(pid).get("payload") or {}
    kit = dict(payload.get("ad_brand") or {})
    kit.setdefault("confirmed", False)
    kit.setdefault("logo_asset_id", "")
    kit.setdefault("endcard_asset_id", "")
    kit.setdefault("cta_text", "")
    kit.setdefault("footer_text", "")
    return {"brand_kit": kit, "kind": proj.project_view(pid).get("kind") or ""}


def save_brand_kit(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    view = proj.project_view(pid)
    if str(view.get("kind") or "") != "promo":
        raise RuntimeError("品牌片尾、标识和行动号召复用只用于宣传广告")
    row = proj._payload(pid)
    payload = row["payload"]
    kit = dict(payload.get("ad_brand") or {})
    for key in ("logo_asset_id", "endcard_asset_id", "cta_text", "footer_text"):
        if key in body:
            kit[key] = str(body.get(key) or "").strip()
    if "confirmed" in body:
        kit["confirmed"] = bool(body.get("confirmed"))
    kit["updated_at"] = now()
    payload["ad_brand"] = kit
    proj._persist(row, payload, row.get("step") or "export", row.get("status") or "已保存品牌复用设置")
    log_op(project_id=pid, action="保存广告品牌复用", reason="片尾/标识/行动号召" + ("已确认" if kit.get("confirmed") else "未确认"), target="导出台")
    return {"brand_kit": kit}


def _asset_file(asset_id: str) -> Path | None:
    if not asset_id:
        return None
    from pipeline import asset_library as lib
    from app.runtime_ctx import current_account

    for item in lib.list_assets(account=current_account()):
        if str(item.get("id")) == asset_id and item.get("file"):
            path = (lib.LIB_ROOT / current_account() / "files" / str(item["file"])).resolve()
            if path.is_file():
                return path
    return None


def safe_zone_note() -> str:
    return f"竖屏安全区按画面中央 {int(SAFE_RATIO * 100)}%×{int(SAFE_RATIO * 100)}% 比例检查，不写具体平台像素。"


def check_vertical_safe_zone(path: Path, ratio: float = SAFE_RATIO) -> dict[str, Any]:
    """导出前检查竖屏安全区：按比例算出中央安全区，确认画面正立且比例正确，不编造具体平台像素。"""
    if not path.is_file() or path.stat().st_size < 1000:
        raise RuntimeError("竖屏成片文件不存在，无法检查安全区")
    from app.toolpath import which_tool

    ffprobe = which_tool("ffprobe") or "ffprobe"
    try:
        raw = subprocess.check_output(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(path)],
            text=True,
            timeout=30,
        )
        stream = (json.loads(raw).get("streams") or [{}])[0]
        width = int(stream.get("width") or 0)
        height = int(stream.get("height") or 0)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("读不出竖屏画面尺寸") from exc
    if width <= 0 or height <= 0:
        raise RuntimeError("读不出竖屏画面尺寸")
    if width >= height:
        raise RuntimeError("竖屏版本不是竖画面，没有进入安全区检查")
    left = round(width * (1 - ratio) / 2)
    top = round(height * (1 - ratio) / 2)
    return {
        "ratio": ratio,
        "safe_box_ratio": f"中央 {int(ratio * 100)}%×{int(ratio * 100)}%",
        "safe_box": {"left": left, "top": top, "right": width - left, "bottom": height - top},
        "width": width,
        "height": height,
        "note": safe_zone_note(),
        "ok": True,
    }


def _render_version(
    src: Path,
    dest: Path,
    seconds: float,
    width: int,
    height: int,
    logo: Path | None,
    endcard: Path | None,
    cta: str,
    footer: str,
    fps: int = 30,
) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    from pipeline import fonts as font_lib

    try:
        font_path = font_lib.font_path("ad_title", bold=True, text=cta)
    except FileNotFoundError:
        font_path = FONTS / "source-han-sans" / "SourceHanSansCN-Bold.otf"
        if not font_path.exists():
            font_path = FONTS / "source-han-sans" / "SourceHanSansCN-Regular.otf"
    margin = max(8, int(round(min(width, height) * 0.05)))
    safe_pad = max(margin, int(round(width * (1 - SAFE_RATIO) / 2)), int(round(height * (1 - SAFE_RATIO) / 2)))
    has_audio = _has_audio(src)
    cmd = [_ffmpeg(), "-y", "-i", str(src)]
    next_input = 1
    logo_idx = endcard_idx = None
    if logo and logo.is_file():
        cmd.extend(["-i", str(logo)])
        logo_idx = next_input
        next_input += 1
    if endcard and endcard.is_file():
        cmd.extend(["-loop", "1", "-t", "2.5", "-i", str(endcard)])
        endcard_idx = next_input
        next_input += 1
    filters: list[str] = []
    v0 = f"[0:v]trim=0:{seconds:.3f},setpts=PTS-STARTPTS,scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0xf4f1ea,setsar=1,fps={fps},format=yuv420p"
    if has_audio:
        filters.append(f"{v0}[v0]")
        filters.append(f"[0:a]atrim=0:{seconds:.3f},asetpts=PTS-STARTPTS[a0]")
    else:
        filters.append(f"{v0}[v0]")
        filters.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{seconds:.3f}[a0]")
    vcur = "v0"
    acur = "a0"
    index = 1
    if logo_idx is not None:
        filters.append(f"[{logo_idx}:v]scale={max(24, int(width * 0.12))}:-1[lg]")
        filters.append(f"[{vcur}][lg]overlay=W-w-{margin}:{margin}[v1]")
        vcur = "v1"
        index += 1
    if cta:
        safe = cta.replace("\\", "\\\\").replace(":", "\\:").replace("'", "").replace("%", "\\%")
        font_arg = str(font_path.resolve()).replace("\\", "/").replace(":", "\\:")
        fontsize = max(12, int(min(width, height) * 0.055))
        filters.append(
            f"[{vcur}]drawtext=fontfile='{font_arg}':text='{safe}':x=(w-text_w)/2:y=h*0.82:fontsize={fontsize}:fontcolor=white:box=1:boxcolor=0x1f4d3a@0.72:boxborderw={max(6, fontsize // 4)}[v{index}]"
        )
        vcur = f"v{index}"
        index += 1
    if footer:
        safe = footer.replace("\\", "\\\\").replace(":", "\\:").replace("'", "").replace("%", "\\%")
        font_arg = str(font_path.resolve()).replace("\\", "/").replace(":", "\\:")
        fontsize = max(10, int(min(width, height) * 0.03))
        filters.append(
            f"[{vcur}]drawtext=fontfile='{font_arg}':text='{safe}':x={safe_pad}:y=h-{safe_pad}-{fontsize}:fontsize={fontsize}:fontcolor=white@0.86[v{index}]"
        )
        vcur = f"v{index}"
        index += 1
    if endcard_idx is not None:
        filters.append(
            f"[{endcard_idx}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0xf4f1ea,setsar=1,fps={fps},trim=2.5,setpts=PTS-STARTPTS,format=yuv420p[ve]"
        )
        filters.append("anullsrc=r=48000:cl=stereo,atrim=0:2.5[ae]")
        filters.append(f"[{vcur}][{acur}][ve][ae]concat=n=2:v=1:a=1[vout][aout]")
    else:
        filters.append(f"[{vcur}]null[vout]")
        filters.append(f"[{acur}]anull[aout]")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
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
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=600)
    if proc.returncode != 0 or not dest.is_file() or dest.stat().st_size < 1000:
        raise RuntimeError("广告版本没有导出成功：" + (proc.stderr or "")[-600:])


def export_ad_versions(
    pid: str,
    durations: list[int] | None = None,
    aspects: list[str] | None = None,
    use_brand: bool = True,
) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if str(view.get("kind") or "") != "promo":
        raise RuntimeError("一次导出时长和画幅版本只用于宣传广告")
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出广告版本")
    folder = proj._dir(pid)
    src = folder / str(payload.get("film_file") or "final.mp4")
    if not src.is_file():
        raise RuntimeError("找不到成片文件")
    source_seconds = media_duration(src)
    wanted_durations = [int(item) for item in (durations or DEFAULT_DURATIONS) if int(item) > 0]
    wanted_aspects = [str(item).strip() for item in (aspects or DEFAULT_ASPECTS) if str(item).strip()]
    if not wanted_durations:
        raise RuntimeError("请至少选择一个时长版本")
    if not wanted_aspects:
        raise RuntimeError("请至少选择一个画幅")
    bad_aspect = [item for item in wanted_aspects if item not in PLATFORM_SIZES]
    if bad_aspect:
        raise RuntimeError("不支持的画幅：" + "、".join(bad_aspect))
    kit = dict(payload.get("ad_brand") or {})
    can_brand = bool(use_brand and kit.get("confirmed"))
    logo = _asset_file(str(kit.get("logo_asset_id") or "")) if can_brand else None
    endcard = _asset_file(str(kit.get("endcard_asset_id") or "")) if can_brand else None
    cta = str(kit.get("cta_text") or "") if can_brand else ""
    footer = str(kit.get("footer_text") or "") if can_brand else ""
    from models.store import output_root

    out_dir = output_root() / "local" / pid / "ad"
    out_dir.mkdir(parents=True, exist_ok=True)
    exported: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for duration in wanted_durations:
        if source_seconds + 0.05 < duration:
            skipped.append({"duration": duration, "reason": f"成片时长 {source_seconds:.1f} 秒，不够 {duration} 秒，没有编造或循环填充"})
            continue
        for aspect in wanted_aspects:
            width, height = PLATFORM_SIZES[aspect]
            dest = out_dir / f"成片-{duration}s-{aspect.replace(':', 'x')}.mp4"
            _render_version(src, dest, float(duration), width, height, logo, endcard, cta, footer)
            item: dict[str, Any] = {
                "duration": duration,
                "aspect": aspect,
                "width": width,
                "height": height,
                "file": str(dest.relative_to(ROOT)).replace("\\", "/"),
                "brand_applied": bool(logo or endcard or cta or footer),
            }
            if aspect == "9:16":
                item["safe_zone"] = check_vertical_safe_zone(dest)
            exported.append(item)
    if not exported:
        raise RuntimeError("没有导出任何广告版本：" + "；".join(item["reason"] for item in skipped))
    info = {
        "items": exported,
        "skipped": skipped,
        "source_seconds": round(source_seconds, 2),
        "safe_zone_note": safe_zone_note(),
        "brand_applied": bool(logo or endcard or cta or footer),
        "updated_at": now(),
    }
    payload["ad_versions"] = info
    proj._persist(view_row(pid), payload, "export", "已导出广告多时长多画幅版本")
    log_op(project_id=pid, action="导出广告版本", reason=f"{len(exported)} 个版本" + ("，用了已确认品牌元素" if info["brand_applied"] else ""), target="导出台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "导出广告版本", f"{len(exported)} 个版本", "导出台")
    return info


def view_row(pid: str) -> dict[str, Any]:
    return proj._payload(pid)
