from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat

from app.db import log_usage, log_vision_review
from app.paths import PROJECTS, RUNTIME
from models.client import ModelCallError, chat
from models.store import pick_vision_models, provider_keys
from pipeline.delivery import extract_frame, media_seconds, write_json
from pipeline.picture import inspect_still_for_packaging
from writer.engine import extract_json

MAX_ROUNDS = 2
BLOCKED_VISION = {"deepseek-v4-pro"}
NO_VISION_NOTE = "没有做画面内容校对。当前没有能看图的模型。"
VISION_KINDS = {"promo", "drama", "graphic", "social"}


def vision_applies(kind: str) -> bool:
    return str(kind or "") in VISION_KINDS


def judge_ok(judged_ok: bool, issues: list[Any], local: list[Any]) -> bool:
    return bool(judged_ok) and not issues and not local


def _folder(pid: str) -> Path:
    return PROJECTS / "local" / pid


def _visual_bible_text(pid: str) -> str:
    path = _folder(pid) / "视觉设定.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def _shot_dir(pid: str, shot_id: str) -> Path:
    path = _folder(pid) / "shots" / shot_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _still_path(pid: str, shot_id: str) -> Path | None:
    folder = _shot_dir(pid, shot_id)
    for name in ("still.png", "still.jpg", "still.webp"):
        path = folder / name
        if path.exists() and path.stat().st_size > 1000:
            return path
    return None


def _clip_path(pid: str, shot_id: str, preview: bool) -> Path | None:
    folder = _shot_dir(pid, shot_id)
    path = folder / ("preview.mp4" if preview else "final.mp4")
    if path.exists() and path.stat().st_size > 1000:
        return path
    return None


def _vision_copy(path: Path) -> Path:
    folder = RUNTIME / "tmp" / "vision-frames"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{path.stem}-{abs(hash(str(path.resolve()))) % 10**8}.png"
    return fit_test_frame(path, dest)


def _encode_image(path: Path) -> str:
    import base64

    prepared = _vision_copy(path)
    raw = prepared.read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def _mean_luma(path: Path) -> float:
    with Image.open(path) as image:
        gray = image.convert("L")
        stat = ImageStat.Stat(gray)
        return float(stat.mean[0])


def _shot_text(shot: dict[str, Any], payload: dict[str, Any] | None = None) -> str:
    payload = payload or {}
    return " ".join(
        [
            str(shot.get("visual") or ""),
            str(shot.get("dialogue") or ""),
            str(shot.get("subtitle") or ""),
            str(payload.get("script") or ""),
            str(payload.get("idea") or ""),
        ]
    )


def _needs_plain_paper(shot: dict[str, Any], payload: dict[str, Any] | None = None) -> bool:
    text = _shot_text(shot, payload)
    return any(word in text for word in ("纸面", "信纸", "白纸", "素面", "素净", "一张纸", "几张纸"))


def _wants_teacup(shot: dict[str, Any]) -> bool:
    visual = str(shot.get("visual") or "")
    return any(word in visual for word in ("茶杯", "杯子", "一杯茶", "热茶"))


def forbids_picture_text(payload: dict[str, Any] | None = None) -> bool:
    payload = payload or {}
    text = "\n".join(
        [
            str(payload.get("script") or ""),
            str(payload.get("idea") or ""),
            str(payload.get("plan") or ""),
        ]
    )
    return any(
        word in text
        for word in (
            "不要出字",
            "画面不要出字",
            "画面内无文字",
            "画面内不出现任何",
            "不出现任何文字",
            "不出现任何可读文字",
            "不要出现可读文字",
            "画面不要出现可读文字",
        )
    )


def _is_sample_watermark(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    return compact in {"样片请勿外传", "样片", "请勿外传"} or "样片请勿外传" in compact


def _packaged_title_issues(pid: str, shot: dict[str, Any], payload: dict[str, Any] | None, preview: bool) -> list[dict[str, str]]:
    if not forbids_picture_text(payload):
        return []
    title = str(shot.get("screen_title") or "").strip()
    html_path = _shot_dir(pid, str(shot.get("id") or "")) / "index.html"
    if html_path.exists():
        match = re.search(r'<h1 id="title">([^<]*)</h1>', html_path.read_text(encoding="utf-8"))
        if match:
            title = (match.group(1) or title).strip() or title
    if not title or _is_sample_watermark(title):
        return []
    return [
        {
            "kind": "text",
            "detail": f"包装画面出了额外标题「{title}」。确认稿要求画面不要出字，不能加上这几个字。",
            "fix": "overlay",
            "source": "包装画面",
        }
    ]


def _drop_false_issues(
    issues: list[dict[str, Any]],
    *,
    vertical: bool,
    paper_clean: bool,
) -> list[dict[str, Any]]:
    kept = []
    for item in issues:
        detail = str(item.get("detail") or "")
        if (not vertical) and "没有正立" in detail:
            continue
        if paper_clean and "纸面有字迹或浅淡痕迹" in detail and not any(
            word in detail for word in ("小山", "茶杯", "千幕", "标题", "缺")
        ):
            continue
        kept.append(item)
    return kept


def _thumb_rgb(path: Path):
    import numpy as np

    with Image.open(path) as image:
        rgb = image.convert("RGB")
        rgb.thumbnail((1280, 720))
        return np.array(rgb)


def _coarse_color_count(path: Path) -> int:
    import numpy as np

    arr = _thumb_rgb(path)
    coarse = (arr // 24).reshape(-1, 3)
    sample = coarse[::8]
    return len({(int(item[0]), int(item[1]), int(item[2])) for item in sample})


def _paper_trace_report(path: Path, graphic: bool = False) -> dict[str, Any]:
    import cv2
    import numpy as np

    rgb = _thumb_rgb(path)
    height, width = rgb.shape[:2]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    value, sat = hsv[:, :, 2], hsv[:, :, 1]
    mask = ((value > 175) & (sat < 55)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    sheets: list[dict[str, Any]] = []
    for index in range(1, count):
        area = int(stats[index, cv2.CC_STAT_AREA])
        x, y, box_w, box_h = [int(stats[index, key]) for key in range(4)]
        frac = area / float(height * width)
        touches = int(x <= 2) + int(y <= 2) + int(x + box_w >= width - 3) + int(y + box_h >= height - 3)
        if graphic:
            if frac < 0.35:
                continue
        else:
            if frac < 0.015 or frac > 0.28:
                continue
            if touches >= 3:
                continue
            if (y + box_h / 2) < height * 0.45:
                continue
        if box_w < 40 or box_h < 30:
            continue
        roi_gray = gray[y : y + box_h, x : x + box_w]
        roi_mask = labels[y : y + box_h, x : x + box_w] == index
        if not roi_mask.any():
            continue
        blur = cv2.GaussianBlur(roi_gray.astype(np.float32), (0, 0), 12)
        median = float(np.median(roi_gray[roi_mask]))
        flat = roi_gray.astype(np.float32) / (blur + 1) * median
        # 平面纸面颗粒只比纸底暗几个灰度。浅米白干净纸面不能按宣传照纸面那样把这些颗粒当成字迹。
        dark_gap = 11 if graphic else 7
        dark = (flat < median - dark_gap) & roi_mask
        if graphic:
            roi_sat = sat[y : y + box_h, x : x + box_w]
            roi_val = value[y : y + box_h, x : x + box_w]
            objects = ((roi_sat >= 40) | (roi_val < 170) | (roi_gray < median - 18)).astype(np.uint8) * 255
            objects = cv2.dilate(objects, np.ones((11, 11), np.uint8))
            dark = dark & (objects == 0)
        stroke_map = dark.astype(np.uint8) * 255
        stroke_n, _, stroke_stats, _ = cv2.connectedComponentsWithStats(stroke_map, 8)
        stroke = 0
        comps = 0
        min_stroke = 16 if graphic else 5
        for stroke_i in range(1, stroke_n):
            stroke_area = int(stroke_stats[stroke_i, cv2.CC_STAT_AREA])
            stroke_w = int(stroke_stats[stroke_i, cv2.CC_STAT_WIDTH])
            stroke_h = int(stroke_stats[stroke_i, cv2.CC_STAT_HEIGHT])
            if stroke_area < min_stroke or stroke_area > min(700, area * 0.03):
                continue
            if stroke_w > box_w * 0.5 or stroke_h > box_h * 0.5:
                continue
            if graphic:
                stroke_x = int(stroke_stats[stroke_i, cv2.CC_STAT_LEFT])
                stroke_y = int(stroke_stats[stroke_i, cv2.CC_STAT_TOP])
                if stroke_x <= 3 or stroke_y <= 3 or stroke_x + stroke_w >= box_w - 3 or stroke_y + stroke_h >= box_h - 3:
                    continue
                if min(stroke_w, stroke_h) <= 2 and max(stroke_w, stroke_h) >= 12:
                    continue
            stroke += stroke_area
            comps += 1
        sheets.append(
            {
                "area": area,
                "stroke": stroke,
                "comps": comps,
            }
        )
    traced = [item for item in sheets if item["stroke"] >= 800 or item["comps"] >= 20]
    return {"sheets": len(sheets), "traced": len(traced), "details": traced[:3]}


def _local_issues(
    path: Path,
    shot: dict[str, Any],
    vertical: bool,
    black_shot: bool,
    payload: dict[str, Any] | None = None,
    kind: str = "",
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    try:
        inspect_still_for_packaging(path, vertical=vertical, preview=False)
    except RuntimeError as exc:
        issues.append({"kind": "content", "detail": str(exc), "fix": "remake"})
    if not black_shot and _mean_luma(path) < 8:
        issues.append({"kind": "black", "detail": "画面几乎是黑帧", "fix": "remake"})
    visual = str(shot.get("visual") or "")
    if any(word in visual for word in ("信纸", "信封", "白纸")) and "字" in visual and "叠" not in visual:
        issues.append({"kind": "text", "detail": "纸面应保持素面，确认过的字只由后期叠上", "fix": "remake"})
    if _wants_teacup(shot) and _coarse_color_count(path) <= 8:
        issues.append({"kind": "content", "detail": "画面几乎只是简单图形，看不出分镜要求的茶杯", "fix": "remake", "source": "静帧"})
    if _needs_plain_paper(shot, payload):
        report = _paper_trace_report(path, graphic=str(kind or "") == "graphic")
        if report["traced"]:
            issues.append({"kind": "text", "detail": "纸面有字迹或浅淡痕迹，没有保持素面", "fix": "remake", "source": "静帧"})
        elif not report["sheets"] and str(kind or "") != "graphic":
            issues.append({"kind": "content", "detail": "这张静帧里没有看到素净纸面", "fix": "remake", "source": "静帧"})
    return issues


def pick_vision_model(preview: bool, project_id: str | None = None) -> dict[str, Any] | None:
    tier = "试看档" if preview else "成片档"
    preferred = "deepseek-flash" if preview else "Doubao-Seed-Evolving"
    from models.store import resolve_stage_override

    override, _source = resolve_stage_override("看图", tier, project_id)
    if override and str(override.get("id") or "") not in BLOCKED_VISION and str(override.get("call_id") or "") not in BLOCKED_VISION and provider_keys(str(override.get("provider") or "")):
        return override
    ranked = pick_vision_models(tier, project_id=project_id)
    usable = []
    for model in ranked:
        model_id = str(model.get("id") or "")
        call_id = str(model.get("call_id") or "")
        if model_id in BLOCKED_VISION or call_id in BLOCKED_VISION:
            continue
        if "看图" not in (model.get("capabilities") or []):
            continue
        if not provider_keys(model["provider"]):
            continue
        usable.append(model)
    if not usable:
        return None
    for model in usable:
        if model.get("provider") == "unicom":
            return model
    for model in usable:
        if model.get("id") == preferred:
            return model
    return usable[0]


def _ask_vision(model: dict[str, Any], prompt: str, images: list[Path], project_id: str, stage: str, tier: str) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for path in images:
        content.append({"type": "image_url", "image_url": {"url": _encode_image(path), "detail": "low"}})
    try:
        result = chat(
            model["provider"],
            model,
            [
                {"role": "system", "content": "你是千幕看图校对。只根据画面和给定文字判断，不要编造没看见的内容。只输出 JSON。"},
                {"role": "user", "content": content},
            ],
            timeout=180,
        )
        log_usage(
            project_id=project_id,
            provider=model["provider"],
            model=model["id"],
            capability="看图",
            tier=tier,
            stage=stage,
            key_mask=result.get("key_mask"),
            elapsed_ms=result.get("elapsed_ms"),
            tokens_in=result.get("tokens_in") or 0,
            tokens_out=result.get("tokens_out") or 0,
            ok=True,
        )
        parsed = extract_json(result.get("text") or "") or {}
        parsed["raw"] = result.get("text") or ""
        parsed["model"] = model["id"]
        parsed["provider"] = model["provider"]
        return parsed
    except ModelCallError as exc:
        log_usage(
            project_id=project_id,
            provider=model["provider"],
            model=model["id"],
            capability="看图",
            tier=tier,
            stage=stage,
            ok=False,
            detail=str(exc)[:240],
        )
        raise


def describe_images(
    model: dict[str, Any],
    prompt: str,
    images: list[Path],
    project_id: str,
    stage: str,
    tier: str,
) -> str:
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for path in images:
        content.append({"type": "image_url", "image_url": {"url": _encode_image(path), "detail": "low"}})
    result = chat(
        model["provider"],
        model,
        [
            {"role": "system", "content": "你是千幕看图助手。只根据画面和给定文字说明看见了什么，不要编造。用中文回答。"},
            {"role": "user", "content": content},
        ],
        timeout=180,
    )
    log_usage(
        project_id=project_id,
        provider=model["provider"],
        model=model["id"],
        capability="看图",
        tier=tier,
        stage=stage,
        key_mask=result.get("key_mask"),
        elapsed_ms=result.get("elapsed_ms"),
        tokens_in=result.get("tokens_in") or 0,
        tokens_out=result.get("tokens_out") or 0,
        ok=True,
    )
    return str(result.get("text") or "").strip() or "我看过附图了。"


def fit_test_frame(path: Path, dest: Path | None = None) -> Path:
    target = dest or path
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        rgb.thumbnail((1280, 720))
        rgb.save(target, "PNG")
    return target


def _packaged_frames(pid: str, shot: dict[str, Any], preview: bool) -> list[Path]:
    shot_id = str(shot.get("id") or "")
    frames: list[Path] = []
    clip = _clip_path(pid, shot_id, preview)
    if not clip:
        return frames
    seconds = max(0.2, media_seconds(clip) or float(shot.get("duration") or 1))
    stamps = [0.05, max(0.05, seconds / 2), max(0.05, seconds - 0.08)]
    out_dir = _shot_dir(pid, shot_id) / "校对帧"
    out_dir.mkdir(parents=True, exist_ok=True)
    for index, stamp in enumerate(stamps):
        dest = out_dir / f"{'preview' if preview else 'final'}-{index}.png"
        try:
            extract_frame(clip, dest, stamp)
            if dest.exists():
                frames.append(dest)
        except Exception:
            continue
    return frames


def _frames_for_shot(pid: str, shot: dict[str, Any], preview: bool) -> list[Path]:
    frames: list[Path] = []
    still = _still_path(pid, str(shot.get("id") or ""))
    if still:
        frames.append(still)
    frames.extend(_packaged_frames(pid, shot, preview))
    return frames


def _tag_issues(issues: list[dict[str, Any]], source: str) -> list[dict[str, Any]]:
    tagged = []
    for item in issues:
        row = dict(item)
        row["source"] = str(row.get("source") or source)
        detail = str(row.get("detail") or "")
        if detail and not detail.startswith(source):
            row["detail"] = f"{source}：{detail}"
        tagged.append(row)
    return tagged


def _issue_text(item: dict[str, Any]) -> str:
    return str(item.get("detail") or item)


def _crop_reframe(path: Path, vertical: bool) -> None:
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        width, height = rgb.size
        inset_x = max(2, int(width * 0.04))
        inset_y = max(2, int(height * 0.04))
        cropped = rgb.crop((inset_x, inset_y, width - inset_x, height - inset_y))
        restored = cropped.resize((width, height), Image.Resampling.LANCZOS)
        if vertical and restored.size[0] >= restored.size[1]:
            raise RuntimeError("裁切后画幅不再是竖屏，没有采用这次修正")
        if (not vertical) and restored.size[1] >= restored.size[0]:
            raise RuntimeError("裁切后画幅不再是横屏，没有采用这次修正")
        restored.save(path, "PNG")


def _save_best(pid: str, shot_id: str, still: Path, score: float) -> None:
    best = _shot_dir(pid, shot_id) / "still-校对最好.png"
    meta = _shot_dir(pid, shot_id) / "still-校对最好.json"
    previous = -1.0
    if meta.exists():
        try:
            previous = float(json.loads(meta.read_text(encoding="utf-8")).get("score") or -1)
        except Exception:
            previous = -1.0
    if score >= previous:
        shutil.copy2(still, best)
        meta.write_text(json.dumps({"score": score}, ensure_ascii=False), encoding="utf-8")


def _restore_best(pid: str, shot_id: str) -> None:
    best = _shot_dir(pid, shot_id) / "still-校对最好.png"
    still = _still_path(pid, shot_id)
    if best.exists() and still:
        shutil.copy2(best, still)


def review_shot(
    pid: str,
    shot: dict[str, Any],
    payload: dict[str, Any],
    *,
    preview: bool,
    remake,
    rerender,
    kind: str,
    vertical: bool,
    black_shot: bool,
    allow_fix: bool = True,
) -> dict[str, Any]:
    shot_id = str(shot.get("id") or "")
    stage = "preview" if preview else "generate"
    model = pick_vision_model(preview, project_id=pid)
    record: dict[str, Any] = {
        "shot_id": shot_id,
        "stage": stage,
        "rounds": [],
        "ok": True,
        "skipped": False,
        "note": "",
        "model": model["id"] if model else "",
    }
    if black_shot:
        record["note"] = "黑场镜头没有看出图内容。"
        log_vision_review(project_id=pid, shot_id=shot_id, stage=stage, round_no=0, ok=True, skipped=False, model="", summary=record["note"])
        return record
    frames = _frames_for_shot(pid, shot, preview)
    still = _still_path(pid, shot_id)
    if not frames or not still:
        record["ok"] = False
        record["note"] = "没有找到这个镜头的画面，没法校对。"
        log_vision_review(project_id=pid, shot_id=shot_id, stage=stage, round_no=0, ok=False, skipped=False, model="", summary=record["note"])
        return record

    local = _local_issues(still, shot, vertical, black_shot, payload, kind)
    if not model:
        record["skipped"] = True
        record["ok"] = not local
        record["note"] = NO_VISION_NOTE
        if local:
            record["note"] += " 本机检查仍发现：" + "；".join(item["detail"] for item in local)
            record["remaining"] = _tag_issues(local, "静帧")
        log_vision_review(
            project_id=pid,
            shot_id=shot_id,
            stage=stage,
            round_no=0,
            ok=record["ok"],
            skipped=True,
            model="",
            summary=record["note"],
            detail={"local": local},
        )
        _write_record(pid, record)
        return record

    still_prompt = (
        f"作品类型：{kind}。镜头：{shot_id}。时长：{shot.get('duration')} 秒。\n"
        f"分镜画面：{shot.get('visual') or ''}\n"
        f"分镜对白或旁白：{shot.get('dialogue') or shot.get('subtitle') or ''}\n"
        f"确认稿：{(payload.get('script') or '')[:1200]}\n"
        f"视觉设定：{(payload.get('visual_bible') or _visual_bible_text(pid) or payload.get('plan') or '')[:500]}\n"
        "这张图是未包装静帧。要同时对照确认稿和分镜判断画面内容："
        "确认稿写了必须出现的物件，即使分镜漏写，画面里没有也要记下来。"
        "人物和物体位置大小构图、是否和角色设定一致、场景时间和动作是否符合剧本、"
        "有没有多余肢体、文字乱码、黑帧。竖屏必须正立。横屏正立图不要写成没有正立。信纸和白纸保持素面。"
        "纸上浅淡字迹、铅笔线、印章、圆环痕迹或印刷底纹，都算纸面不素。"
        "浅米白纸面上看不到字迹时，不要写成纸面有字迹或浅淡痕迹。"
        "分镜要茶杯时，画面必须能看出茶杯，不能只是圆环或色块。\n"
        "不要把别的图里才有的物件写进这张静帧的问题。没看见的不要写。\n"
        "静帧做不到的热气写字动画，不要当成必须重出图的理由。\n"
        "输出 JSON：ok(true/false), score(0到100), issues([{kind, detail, fix}]). "
        "kind 只能是 composition、content、text、limbs、garbled、black、continuity。"
        "fix 只能是 crop、overlay、remake、none。"
        "位置构图不对但内容正确用 crop。内容本身不对用 remake。"
    )
    pack_prompt = (
        f"作品类型：{kind}。镜头：{shot_id}。\n"
        f"分镜画面：{shot.get('visual') or ''}\n"
        f"确认稿：{(payload.get('script') or '')[:1200]}\n"
        "下面这些图是包装后的镜头画面，不是未包装静帧。"
        "要同时对照确认稿和分镜。"
        "后期叠上的确认字、字幕、宣传边框和装饰，不算画面内容错误。"
        "规定的样片水印不算画面出字。"
        "确认稿要求画面不要出字时，额外标题不能加上；如果包装画面上有这样的字，要写进剩下问题。"
        "如果包装画面里多出分镜没有的物件，或纸面不素，要写明这是包装画面里看到的。"
        "不要把未包装静帧里没有的问题写成静帧问题。没看见的不要写。\n"
        "输出 JSON：ok(true/false), score(0到100), issues([{kind, detail, fix}]). "
        "kind 只能是 composition、content、text、limbs、garbled、black、continuity。"
        "fix 只能是 crop、overlay、remake、none。"
        "确认字的位置错误用 overlay。内容本身不对用 remake。"
    )
    last_ok = False
    remaining: list[dict[str, Any]] = list(local)
    fixes_done = 0
    for round_no in range(0, MAX_ROUNDS + 1):
        still = _still_path(pid, shot_id)
        if not still:
            break
        local = _local_issues(still, shot, vertical, black_shot, payload, kind)
        judged = None
        last_error = ""
        for _attempt in range(2):
            try:
                judged = _ask_vision(model, still_prompt, [still], pid, f"看图校对-{stage}", "试看档" if preview else "成片档")
                break
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
        if judged is None:
            record["ok"] = False
            record["note"] = f"看图校对没有完成：{last_error}"
            log_vision_review(project_id=pid, shot_id=shot_id, stage=stage, round_no=round_no, ok=False, skipped=False, model=model["id"], summary=record["note"])
            _write_record(pid, record)
            return record
        paper_clean = True
        if _needs_plain_paper(shot, payload):
            paper_clean = not _paper_trace_report(still, graphic=str(kind or "") == "graphic")["traced"]
        still_issues = _drop_false_issues(
            _tag_issues(_keep_real_issues(list(local) + list(judged.get("issues") or [])), "静帧"),
            vertical=vertical,
            paper_clean=paper_clean,
        )
        pack_issues: list[dict[str, Any]] = []
        pack_frames = _existing_pack_frames(pid, shot, preview) if not allow_fix else _packaged_frames(pid, shot, preview)
        pack_ok = True
        local_pack = _packaged_title_issues(pid, shot, payload, preview)
        if pack_frames:
            packed = None
            for _attempt in range(2):
                try:
                    packed = _ask_vision(model, pack_prompt, pack_frames[:3], pid, f"看图校对包装-{stage}", "试看档" if preview else "成片档")
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = str(exc)
            if packed is None:
                pack_issues = [{"kind": "content", "detail": f"包装画面：看图校对没有完成：{last_error}", "fix": "none", "source": "包装画面"}]
                pack_ok = False
            else:
                pack_issues = _drop_false_issues(
                    _tag_issues(_keep_real_issues(list(packed.get("issues") or [])), "包装画面"),
                    vertical=vertical,
                    paper_clean=paper_clean,
                )
                pack_ok = judge_ok(bool(packed.get("ok")), pack_issues, [])
        if local_pack:
            pack_issues = _tag_issues(local_pack, "包装画面") + [
                item for item in pack_issues if "额外标题" not in str(item.get("detail") or "")
            ]
            pack_ok = False
        issues = still_issues + pack_issues
        score = float(judged.get("score") or (90 if judged.get("ok") else 40))
        ok = judge_ok(bool(judged.get("ok")), still_issues, local) and pack_ok and not pack_issues
        last_ok = ok
        remaining = issues
        _save_best(pid, shot_id, still, score if ok else score - 5)
        round_info = {
            "round": round_no,
            "ok": ok,
            "score": score,
            "issues": issues,
            "still_issues": still_issues,
            "pack_issues": pack_issues,
            "fixes_done": fixes_done,
            "model": model["id"],
        }
        record["rounds"].append(round_info)
        log_vision_review(
            project_id=pid,
            shot_id=shot_id,
            stage=stage,
            round_no=round_no,
            ok=ok,
            skipped=False,
            model=model["id"],
            summary="画面内容校对通过" if ok else "画面和分镜或剧本不一致",
            detail=round_info,
        )
        if ok:
            record["ok"] = True
            record["note"] = "看图校对通过。"
            _write_record(pid, record)
            return record
        if (not allow_fix) or round_no >= MAX_ROUNDS:
            break
        fix = "remake"
        kinds = {str(item.get("kind") or "") for item in issues}
        fixes = {str(item.get("fix") or "") for item in issues}
        sources = {str(item.get("source") or "") for item in issues}
        if "crop" in fixes or kinds <= {"composition"}:
            fix = "crop"
        elif sources <= {"包装画面"} and ("overlay" in fixes or kinds <= {"text"}):
            fix = "overlay"
        try:
            if fix == "crop":
                backup = still.with_name(f"still-校对前-{round_no + 1}.png")
                shutil.copy2(still, backup)
                _crop_reframe(still, vertical)
                inspect_still_for_packaging(still, vertical=vertical, preview=False)
                rerender(pid, shot, preview)
            elif fix == "overlay":
                rerender(pid, shot, preview)
            else:
                from pipeline.anti_crash import rewrite_shot_from_issues

                shot = rewrite_shot_from_issues(shot, issues, payload)
                shot["review_issues"] = issues
                remake(pid, shot, preview)
            fixes_done += 1
        except Exception as exc:  # noqa: BLE001
            remaining.append({"kind": "content", "detail": f"自动修正没有完成：{exc}", "fix": "none", "source": "静帧"})
            break

    if allow_fix:
        _restore_best(pid, shot_id)
        try:
            rerender(pid, shot, preview)
        except Exception:
            pass
    record["ok"] = last_ok
    record["fixes_done"] = fixes_done
    if not allow_fix:
        record["note"] = "按现有画面重写校对，没有重出图。仍有问题，已保留较好的一版。"
    elif fixes_done >= MAX_ROUNDS:
        record["note"] = "同一镜头已经自动修正和复核 2 轮，仍有问题，已保留较好的一版。"
    elif fixes_done == 0:
        record["note"] = "自动修正还没有做成，仍有问题，已保留较好的一版。"
    else:
        record["note"] = f"自动修正做了 {fixes_done} 轮后停下，仍有问题，已保留较好的一版。"
    if remaining:
        record["note"] += " 剩下的问题：" + "；".join(_issue_text(item) for item in remaining[:6])
    record["remaining"] = remaining
    _write_record(pid, record)
    return record


def _keep_real_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    skip_words = (
        "后期",
        "叠字",
        "叠上",
        "包装框",
        "装饰",
        "金色横条",
        "全屏边框",
        "宣传边框",
        "黄色矩形边框",
        "宣传边框",
        "文字下方横条",
        "半透明圆形",
    )
    kept = []
    for item in issues:
        detail = str(item.get("detail") or "")
        kind = str(item.get("kind") or "")
        overlay_only = any(word in detail for word in skip_words) and not any(
            word in detail for word in ("包装盒", "茶罐", "吊牌", "多余", "乱码", "黑帧", "肢体", "额外标题", "不要出字", "千幕")
        )
        if overlay_only and kind in {"text", "continuity", "composition", "content"}:
            continue
        kept.append(item)
    return kept


def _write_record(pid: str, record: dict[str, Any]) -> None:
    folder = _folder(pid)
    path = folder / "校对记录.json"
    data = []
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = []
    data.append(record)
    write_json(path, data)


def _existing_pack_frames(pid: str, shot: dict[str, Any], preview: bool) -> list[Path]:
    folder = _shot_dir(pid, str(shot.get("id") or "")) / "校对帧"
    prefix = "preview" if preview else "final"
    frames = [folder / f"{prefix}-{index}.png" for index in range(3)]
    existing = [path for path in frames if path.exists() and path.stat().st_size > 1000]
    return existing or _packaged_frames(pid, shot, preview)


def review_project(
    pid: str,
    payload: dict[str, Any],
    *,
    preview: bool,
    remake,
    rerender,
    kind: str,
    vertical: bool,
    is_black,
    allow_fix: bool = True,
) -> dict[str, Any]:
    shots = payload.get("storyboard") or []
    results = []
    skipped_note = ""
    model = pick_vision_model(preview, project_id=pid)
    if not model:
        skipped_note = NO_VISION_NOTE
    previous_ok = True
    for shot in shots:
        result = review_shot(
            pid,
            shot,
            payload,
            preview=preview,
            remake=remake,
            rerender=rerender,
            kind=kind,
            vertical=vertical,
            black_shot=is_black(shot, kind),
            allow_fix=allow_fix,
        )
        if not previous_ok and result.get("ok") is False:
            result["note"] = (result.get("note") or "") + " 相邻镜头前后可能不一致。"
        previous_ok = bool(result.get("ok") or result.get("skipped"))
        results.append(result)
    summary = {
        "stage": "preview" if preview else "generate",
        "skipped": bool(skipped_note),
        "note": skipped_note or "看图校对已留下记录。",
        "model": model["id"] if model else "",
        "shots": results,
        "ok": all(item.get("ok") or item.get("skipped") for item in results) if results else False,
    }
    write_json(_folder(pid) / ("校对记录-试看.json" if preview else "校对记录-正式.json"), summary)
    return summary
