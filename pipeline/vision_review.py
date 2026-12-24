from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat

from app.db import log_usage, log_vision_review
from app.paths import PROJECTS
from models.client import ModelCallError, chat
from models.store import pick_vision_models, provider_keys
from pipeline.delivery import extract_frame, media_seconds, write_json
from pipeline.picture import inspect_still_for_packaging
from writer.engine import extract_json

MAX_ROUNDS = 2
BLOCKED_VISION = {"deepseek-v4-pro"}
NO_VISION_NOTE = "没有做画面内容校对。当前没有能看图的模型。"
VISION_KINDS = {"promo", "drama", "graphic"}


def vision_applies(kind: str) -> bool:
    return str(kind or "") in VISION_KINDS


def judge_ok(judged_ok: bool, issues: list[Any], local: list[Any]) -> bool:
    return bool(judged_ok) and not issues and not local


def _folder(pid: str) -> Path:
    return PROJECTS / "local" / pid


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


def _encode_image(path: Path) -> str:
    import base64

    raw = path.read_bytes()
    suffix = path.suffix.lower()
    mime = "image/jpeg" if suffix in {".jpg", ".jpeg"} else "image/png"
    if suffix == ".webp":
        mime = "image/webp"
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def _mean_luma(path: Path) -> float:
    with Image.open(path) as image:
        gray = image.convert("L")
        stat = ImageStat.Stat(gray)
        return float(stat.mean[0])


def _local_issues(path: Path, shot: dict[str, Any], vertical: bool, black_shot: bool) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    try:
        inspect_still_for_packaging(path, vertical=vertical)
    except RuntimeError as exc:
        issues.append({"kind": "content", "detail": str(exc), "fix": "remake"})
    if not black_shot and _mean_luma(path) < 8:
        issues.append({"kind": "black", "detail": "画面几乎是黑帧", "fix": "remake"})
    visual = str(shot.get("visual") or "")
    if any(word in visual for word in ("信纸", "信封", "白纸")) and "字" in visual and "叠" not in visual:
        issues.append({"kind": "text", "detail": "纸面应保持素面，确认过的字只由后期叠上", "fix": "remake"})
    return issues


def pick_vision_model(preview: bool) -> dict[str, Any] | None:
    tier = "试看档" if preview else "成片档"
    preferred = "deepseek-flash" if preview else "Doubao-Seed-Evolving"
    ranked = pick_vision_models(tier)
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


def _frames_for_shot(pid: str, shot: dict[str, Any], preview: bool) -> list[Path]:
    shot_id = str(shot.get("id") or "")
    frames: list[Path] = []
    still = _still_path(pid, shot_id)
    if still:
        frames.append(still)
    clip = _clip_path(pid, shot_id, preview)
    if clip:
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
) -> dict[str, Any]:
    shot_id = str(shot.get("id") or "")
    stage = "preview" if preview else "generate"
    model = pick_vision_model(preview)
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

    local = _local_issues(still, shot, vertical, black_shot)
    if not model:
        record["skipped"] = True
        record["ok"] = not local
        record["note"] = NO_VISION_NOTE
        if local:
            record["note"] += " 本机检查仍发现：" + "；".join(item["detail"] for item in local)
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

    prompt = (
        f"作品类型：{kind}。镜头：{shot_id}。时长：{shot.get('duration')} 秒。\n"
        f"分镜画面：{shot.get('visual') or ''}\n"
        f"分镜对白或旁白：{shot.get('dialogue') or shot.get('subtitle') or ''}\n"
        f"剧本摘录：{(payload.get('script') or '')[:800]}\n"
        f"视觉设定：{(payload.get('visual_bible') or payload.get('plan') or '')[:500]}\n"
        "第一张图是未包装静帧，后面是镜头片段抽帧。请主要检查静帧里的画面内容："
        "人物和物体位置大小构图、是否和角色设定一致、场景时间和动作是否符合剧本、"
        "有没有多余肢体、文字乱码、黑帧。竖屏必须正立。信纸和白纸保持素面。\n"
        "后期包装叠上的确认字、字幕、宣传边框和装饰，不算画面内容错误，也不要因此要求重出图。"
        "只有静帧上模型自己画出的字、乱码或纸面不素，才算内容错误。"
        "静帧做不到的热气写字动画，不要当成必须重出图的理由。\n"
        "输出 JSON：ok(true/false), score(0到100), issues([{kind, detail, fix}]). "
        "kind 只能是 composition、content、text、limbs、garbled、black、continuity。"
        "fix 只能是 crop、overlay、remake、none。"
        "位置构图不对但内容正确用 crop。确认字的位置错误用 overlay。内容本身不对用 remake。"
    )
    last_ok = False
    last_score = 0.0
    remaining: list[dict[str, Any]] = list(local)
    for round_no in range(0, MAX_ROUNDS + 1):
        frames = _frames_for_shot(pid, shot, preview)
        still = _still_path(pid, shot_id)
        if not still:
            break
        judged = None
        last_error = ""
        for _attempt in range(2):
            try:
                judged = _ask_vision(model, prompt, frames[:4], pid, f"看图校对-{stage}", "试看档" if preview else "成片档")
                break
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
        if judged is None:
            record["ok"] = False
            record["note"] = f"看图校对没有完成：{last_error}"
            log_vision_review(project_id=pid, shot_id=shot_id, stage=stage, round_no=round_no, ok=False, skipped=False, model=model["id"], summary=record["note"])
            _write_record(pid, record)
            return record
        issues = _keep_real_issues(list(local) + list(judged.get("issues") or []))
        score = float(judged.get("score") or (90 if judged.get("ok") else 40))
        ok = judge_ok(bool(judged.get("ok")), issues, local)
        last_ok = ok
        last_score = score
        remaining = issues
        _save_best(pid, shot_id, still, score if ok else score - 5)
        round_info = {"round": round_no, "ok": ok, "score": score, "issues": issues, "model": model["id"]}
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
        if round_no >= MAX_ROUNDS:
            break
        fix = "remake"
        kinds = {str(item.get("kind") or "") for item in issues}
        fixes = {str(item.get("fix") or "") for item in issues}
        if "crop" in fixes or kinds <= {"composition"}:
            fix = "crop"
        elif "overlay" in fixes or kinds <= {"text"}:
            fix = "overlay"
        try:
            if fix == "crop":
                backup = still.with_name(f"still-校对前-{round_no + 1}.png")
                shutil.copy2(still, backup)
                _crop_reframe(still, vertical)
                inspect_still_for_packaging(still, vertical=vertical)
                rerender(pid, shot, preview)
            elif fix == "overlay":
                rerender(pid, shot, preview)
            else:
                remake(pid, shot, preview)
        except Exception as exc:  # noqa: BLE001
            remaining.append({"kind": "content", "detail": f"自动修正没有完成：{exc}", "fix": "none"})
            break
        local = _local_issues(_still_path(pid, shot_id) or still, shot, vertical, black_shot)

    _restore_best(pid, shot_id)
    try:
        rerender(pid, shot, preview)
    except Exception:
        pass
    record["ok"] = last_ok
    record["note"] = "同一镜头已经自动修正和复核 2 轮，仍有问题，已保留较好的一版。"
    if remaining:
        record["note"] += " 剩下的问题：" + "；".join(str(item.get("detail") or item) for item in remaining[:4])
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
            word in detail for word in ("包装盒", "茶罐", "吊牌", "多余", "乱码", "黑帧", "肢体")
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


def review_project(pid: str, payload: dict[str, Any], *, preview: bool, remake, rerender, kind: str, vertical: bool, is_black) -> dict[str, Any]:
    shots = payload.get("storyboard") or []
    results = []
    skipped_note = ""
    model = pick_vision_model(preview)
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
