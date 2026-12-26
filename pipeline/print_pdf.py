from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import OUTPUTS
from pipeline import project as proj

MM_TO_PT = 72.0 / 25.4


def _source_image(pid: str, folder: Path, payload: dict[str, Any], row: dict[str, Any]) -> Path:
    cover = folder / str(payload.get("cover_file") or "")
    if str(payload.get("cover_file") or "") and cover.is_file():
        return cover
    shots = payload.get("storyboard") or []
    order = [str(shot.get("id") or "") for shot in shots] or ["1", "S01"]
    for shot_id in order:
        for name in ("still.png", "still.jpg"):
            candidate = folder / "shots" / shot_id / name
            if candidate.is_file():
                return candidate
    final = folder / str(payload.get("film_file") or "final.mp4")
    if final.is_file():
        from pipeline.delivery import extract_frame

        frame = folder / "成片" / "印刷底图.png"
        extract_frame(final, frame, 0)
        if frame.is_file():
            return frame
    raise RuntimeError("还没有可用的成片图，先确认成片再导出印刷 PDF")


def _pdf_from_jpeg(jpeg_bytes: bytes, img_w: int, img_h: int, page_w_pt: float, page_h_pt: float, pad_pt: float) -> bytes:
    """用最小 PDF 结构把一张 JPEG 放到带出血的页面上，不依赖第三方 PDF 库。"""
    draw_w = page_w_pt - 2 * pad_pt
    draw_h = page_h_pt - 2 * pad_pt
    scale = min(draw_w / img_w, draw_h / img_h)
    w = img_w * scale
    h = img_h * scale
    x = (page_w_pt - w) / 2.0
    y = (page_h_pt - h) / 2.0
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w_pt:.2f} {page_h_pt:.2f}] "
        f"/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>".encode("ascii")
    )
    objects.append(
        f"<< /Type /XObject /Subtype /Image /Width {img_w} /Height {img_h} /ColorSpace /DeviceRGB "
        f"/BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpeg_bytes)} >>\nstream\n".encode("ascii")
        + jpeg_bytes
        + b"\nendstream"
    )
    content = f"q {w:.2f} 0 0 {h:.2f} {x:.2f} {y:.2f} cm /Im0 Do Q\n".encode("ascii")
    objects.append(f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def export_print_pdf(pid: str) -> dict[str, Any]:
    from PIL import Image

    row = proj._payload(pid)
    payload = row["payload"]
    if str(row.get("kind") or "") != "graphic":
        raise RuntimeError("只有海报和连环画可以导出印刷 PDF")
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出印刷 PDF")
    spec = payload.get("print_spec") or {}
    width_mm = spec.get("width_mm")
    height_mm = spec.get("height_mm")
    if width_mm in (None, "") or height_mm in (None, ""):
        raise RuntimeError("还没有填写印刷尺寸（宽和高，毫米），不导出印刷 PDF")
    bleed_mm = spec.get("bleed_mm")
    if bleed_mm in (None, ""):
        bleed_mm = 0.0
    try:
        width = float(width_mm)
        height = float(height_mm)
        bleed = float(bleed_mm)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("印刷尺寸和出血要填数字（毫米）") from exc
    if width <= 0 or height <= 0:
        raise RuntimeError("印刷尺寸要大于 0 毫米")
    if bleed < 0:
        raise RuntimeError("出血不能是负数")
    folder = proj._dir(pid)
    src = _source_image(pid, folder, payload, row)
    with Image.open(src) as raw:
        image = raw.convert("RGB")
        image.thumbnail((3000, 3000))
        img_w, img_h = image.size
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=92)
        jpeg = buf.getvalue()
    page_w_mm = width + 2 * bleed
    page_h_mm = height + 2 * bleed
    page_w_pt = page_w_mm * MM_TO_PT
    page_h_pt = page_h_mm * MM_TO_PT
    bleed_pt = bleed * MM_TO_PT
    pdf = _pdf_from_jpeg(jpeg, img_w, img_h, page_w_pt, page_h_pt, bleed_pt)
    from models.store import output_rel, output_root

    out_dir = output_root() / "local" / pid
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "印刷稿.pdf"
    dest.write_bytes(pdf)
    rel = output_rel(dest)
    info = {
        "file": rel,
        "width_mm": width,
        "height_mm": height,
        "bleed_mm": bleed,
        "page_mm": [round(page_w_mm, 2), round(page_h_mm, 2)],
        "note": "按填写的印刷尺寸和出血导出，页面四周各留出血；没有填写尺寸时不导出，也不编造毫米数。",
        "updated_at": now(),
    }
    payload["print_pdf"] = info
    proj._persist(row, payload, "export", "已导出印刷 PDF")
    log_op(project_id=pid, action="导出印刷 PDF", reason=f"{width}×{height} mm，出血 {bleed} mm", target="导出台")
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, "导出印刷 PDF", f"{width}×{height} mm，出血 {bleed} mm", "导出台")
    return info
