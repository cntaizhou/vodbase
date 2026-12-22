from __future__ import annotations

import json
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from app.db import get_project, list_projects, now, save_project
from app.paths import OUTPUTS, PROJECTS
from models.store import load_settings, pick_models
from pipeline.assemble import burn_watermark, concat_clips
from pipeline.dispatch import assign_route
from pipeline.render import render_hyperframes_fallback, render_text_shot
from writer.engine import call_writer

LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}


def _dir(pid: str) -> Path:
    path = PROJECTS / "local" / pid
    path.mkdir(parents=True, exist_ok=True)
    (path / "shots").mkdir(exist_ok=True)
    (path / "versions").mkdir(exist_ok=True)
    return path


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _save_version(pid: str, name: str, text: str) -> None:
    stamp = now().replace(":", "").replace(" ", "-")
    _write(_dir(pid) / "versions" / f"{name}-{stamp}.md", text)


def _payload(pid: str) -> dict[str, Any]:
    row = get_project(pid)
    if not row:
        raise KeyError("作品不存在")
    return row


def _persist(row: dict[str, Any], payload: dict[str, Any], step: str, status: str) -> dict[str, Any]:
    row = dict(row)
    row["payload"] = json.dumps(payload, ensure_ascii=False)
    row["step"] = step
    row["status"] = status
    row["updated_at"] = now()
    save_project(row)
    payload_row = get_project(row["id"])
    assert payload_row
    return payload_row


def create_project(data: dict[str, Any]) -> dict[str, Any]:
    pid = uuid.uuid4().hex[:10]
    name = data.get("name") or f"作品-{pid}"
    payload = {
        "idea": data.get("idea") or "",
        "novel": data.get("novel") or "",
        "duration": data.get("duration") or (18 if data.get("kind") == "promo" else 60),
        "style": data.get("style") or "商业文字动效",
        "aspect": data.get("aspect") or "16:9",
        "script_confirmed": False,
        "preview_confirmed": False,
        "film_confirmed": False,
        "plan": "",
        "script": "",
        "storyboard": [],
        "shots": {},
        "notes": [],
        "tier_preview": "试看档",
        "tier_final": "成片档",
    }
    row = {
        "id": pid,
        "name": name,
        "kind": data.get("kind") or "promo",
        "subtype": data.get("subtype") or "产品广告",
        "status": "起草",
        "step": "input",
        "created_at": now(),
        "updated_at": now(),
        "payload": json.dumps(payload, ensure_ascii=False),
    }
    save_project(row)
    folder = _dir(pid)
    _write(folder / "输入.md", payload["idea"] or payload["novel"])
    return get_project(pid)  # type: ignore[return-value]


def write_plan_and_script(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    kind = "promo" if row["kind"] == "promo" else "drama"
    source = payload.get("idea") or payload.get("novel") or ""
    if not source.strip():
        raise RuntimeError("请先填写想法或导入小说")
    plan_prompt = (
        f"作品类型：{'宣传广告' if kind=='promo' else '微短剧一集'}。输入：{source}\n"
        f"目标时长约 {payload['duration']} 秒。风格：{payload['style']}。\n"
        "请写出中文策划。宣传广告必须包含卖点、受众、时长、必须出现的文字、创意概念、时长分配（开头吸引、展示卖点、结尾行动号召）、必须出现和禁止出现的表述。"
        "微短剧必须包含分集大纲、开头钩子和结尾悬念。"
    )
    plan = call_writer(kind, "试看档", "策划草稿", plan_prompt, pid)
    payload["plan"] = plan["text"]
    payload["plan_model"] = {"provider": plan["provider"], "model": plan["model"], "tier": plan["tier"], "fallback_note": plan.get("fallback_note")}
    _write(_dir(pid) / "策划.md", payload["plan"])
    script_prompt = (
        f"根据下面策划写出确认用{'广告脚本' if kind=='promo' else '第1集剧本'}。先按方法审查并改写一轮，只交一份稿。\n"
        f"策划：\n{payload['plan']}\n输入：{source}\n"
        "宣传广告脚本按镜头写出画面文字、旁白和时长。必须出现的文字要原样保留。"
    )
    script = call_writer(kind, "成片档", "确认稿", script_prompt, pid)
    payload["script"] = script["text"]
    payload["script_model"] = {"provider": script["provider"], "model": script["model"], "tier": script["tier"], "fallback_note": script.get("fallback_note")}
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    _write(_dir(pid) / "剧本.md", payload["script"])
    return _persist(row, payload, "script", "待确认剧本")


def save_script(pid: str, text: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if payload.get("script"):
        _save_version(pid, "剧本", payload["script"])
    payload["script"] = text
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    _write(_dir(pid) / "剧本.md", text)
    return _persist(row, payload, "script", "待确认剧本")


def revert_script(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    versions = sorted((_dir(pid) / "versions").glob("剧本-*.md"))
    if not versions:
        raise RuntimeError("没有可退回的上一版")
    last = versions[-1]
    payload["script"] = last.read_text(encoding="utf-8")
    last.unlink()
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    _write(_dir(pid) / "剧本.md", payload["script"])
    return _persist(row, payload, "script", "待确认剧本")


def confirm_script(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not (payload.get("script") or "").strip():
        raise RuntimeError("还没有可确认的稿")
    payload["script_confirmed"] = True
    _write(_dir(pid) / "剧本.md", payload["script"])
    return _persist(row, payload, "storyboard", "已确认剧本")


def _default_shots(payload: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    text = payload.get("script") or payload.get("plan") or payload.get("idea") or ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    titles = []
    for ln in lines:
        clean = re.sub(r"^[#*\-\d\.、\s]+", "", ln)
        if 2 <= len(clean) <= 18:
            titles.append(clean)
        if len(titles) >= 6:
            break
    if len(titles) < 4:
        titles = ["开场吸引", "展示卖点", "再说一遍利益", "行动号召"]
    shots = []
    duration = 2.4
    for i, title in enumerate(titles[:6], start=1):
        shots.append(
            {
                "id": f"S{i:02d}",
                "duration": duration,
                "visual": title,
                "shot_type": "文字动效" if kind == "promo" else "剧情表演",
                "camera": "缓推",
                "transition": "硬切",
                "dialogue": title,
                "subtitle": title,
                "overlay": False,
            }
        )
    return shots


def build_storyboard(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    kind = "promo" if row["kind"] == "promo" else "drama"
    prompt = (
        "根据已确认稿写出分镜 JSON 数组。每项包含 id, duration, visual, shot_type, camera, transition, dialogue, subtitle。"
        "shot_type 只能是：文字动效、产品展示、信息包装、片头片尾、风格化动画、剧情表演、空镜氛围、已有素材。"
        "普通镜头尽量不超过 3 秒。宣传广告大约 6 到 8 个镜头。只输出 JSON。\n"
        f"确认稿：\n{payload['script']}"
    )
    try:
        result = call_writer(kind, "成片档", "正式分镜", prompt, pid)
        parsed = None
        text = result["text"]
        match = re.search(r"\[[\s\S]*\]", text)
        if match:
            parsed = json.loads(match.group(0))
        shots = parsed if isinstance(parsed, list) and parsed else _default_shots(payload, row["kind"])
        payload["storyboard_model"] = {"provider": result["provider"], "model": result["model"], "tier": "成片档"}
    except Exception as exc:  # noqa: BLE001
        shots = _default_shots(payload, row["kind"])
        payload["storyboard_model"] = {"fallback": "模型未写出可用分镜，已按确认稿拆出文字镜头", "reason": str(exc)[:200]}
    normalized = []
    for index, shot in enumerate(shots, start=1):
        item = dict(shot) if isinstance(shot, dict) else {"visual": str(shot)}
        item["id"] = str(item.get("id") or f"S{index:02d}")
        item["duration"] = float(item.get("duration") or 2.4)
        item["visual"] = str(item.get("visual") or item.get("subtitle") or item["id"])
        normalized.append(item)
    assigned = [assign_route(shot, {"kind": row["kind"], "style": payload.get("style"), "idea": payload.get("idea")}) for shot in normalized]
    payload["storyboard"] = assigned
    payload["shots"] = {s["id"]: {"status": "待生成", "progress": 0, "route": s["route"], "reason": s["route_reason"]} for s in assigned}
    folder = _dir(pid)
    _write(folder / "分镜.json", json.dumps(assigned, ensure_ascii=False, indent=2))
    md = ["# 分镜", ""]
    for shot in assigned:
        md.append(f"## {shot['id']} · {shot.get('visual','')}")
        md.append(f"- 时长：{shot.get('duration')} 秒")
        md.append(f"- 画面：{shot.get('visual')}")
        md.append(f"- 路线：已由系统指定")
        md.append("")
    _write(folder / "分镜.md", "\n".join(md))
    visual = "角色与场景按确认稿锁定。宣传广告以品牌文字和产品卖点为主画面。"
    _write(folder / "视觉设定.md", visual)
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    return _persist(row, payload, "preview", "待试看")


def _render_one(pid: str, shot: dict[str, Any], preview: bool) -> dict[str, Any]:
    folder = _dir(pid)
    shot_id = str(shot.get("id") or "S00")
    shot_dir = folder / "shots" / shot_id
    shot_dir.mkdir(parents=True, exist_ok=True)
    width, height, fps = (960, 540, 24) if preview else (1920, 1080, 30)
    output = shot_dir / ("preview.mp4" if preview else "final.mp4")
    title = str(shot.get("subtitle") or shot.get("visual") or shot_id)
    subtitle = str(shot.get("dialogue") or "")
    seconds = float(shot.get("duration") or 2.4)
    route = shot.get("route")
    try:
        if route == "Cinetic":
            info = render_text_shot(output, title, subtitle, seconds, width, height, fps, preview)
        elif route == "HyperFrames":
            info = render_hyperframes_fallback(output, title, subtitle, seconds, width, height, fps)
        else:
            # 第一期竖切的可播放画面走 Cinetic；其他路线失败时用同一条可播放文字画面后备，不假装调用了生视频模型。
            info = render_text_shot(output, title, subtitle, seconds, width, height, fps, preview)
            info["note"] = f"原定路线 {route} 在第一期改用可播放文字画面，未调用未接通的生视频模型"
        return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info}
    except Exception as exc:  # noqa: BLE001
        if route == "Cinetic":
            try:
                info = render_hyperframes_fallback(output, title, subtitle, seconds, width, height, fps)
                return {"id": shot_id, "ok": True, "file": str(output.relative_to(folder)).replace("\\", "/"), "info": info, "fallback": "Cinetic 失败，改用 HyperFrames"}
            except Exception as fallback_exc:  # noqa: BLE001
                return {"id": shot_id, "ok": False, "error": str(fallback_exc)}
        return {"id": shot_id, "ok": False, "error": str(exc)}


def render_shots(pid: str, preview: bool) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，后面不能正式生成")
    if not preview and not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能正式生成")
    shots = payload.get("storyboard") or []
    if not shots:
        raise RuntimeError("还没有分镜")
    for shot in shots:
        shot["id"] = str(shot.get("id") or "")
    payload["shots"] = {str(key): value for key, value in (payload.get("shots") or {}).items()}
    JOBS[pid] = {"stage": "preview" if preview else "final", "shots": payload.get("shots") or {}}
    tier = "试看档" if preview else "成片档"
    payload["current_tier"] = tier
    payload["tier_models"] = {
        "文本": [m["id"] for m in pick_models("文本推理", tier)[:3]],
        "说明": "纯代码画面路线不调用图片、视频模型。试看用试看档文字参数，正式生成用成片档文字参数。",
    }

    def mark(shot_id: str, **kwargs: Any) -> None:
        with LOCK:
            payload["shots"].setdefault(shot_id, {})
            payload["shots"][shot_id].update(kwargs)
            JOBS[pid]["shots"] = payload["shots"]
            current = get_project(pid)
            if current:
                stored = current["payload"]
                stored["shots"] = payload["shots"]
                _persist(current, stored, "preview" if preview else "generate", "正在做出试看" if preview else "正在正式生成")

    for shot in shots:
        mark(shot["id"], status="排队", progress=5, route=shot.get("route"), reason=shot.get("route_reason"))

    results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        future_map = {}
        for shot in shots:
            mark(shot["id"], status="生成中", progress=20)
            future_map[pool.submit(_render_one, pid, shot, preview)] = shot["id"]
        done = 0
        for future in as_completed(future_map):
            shot_id = future_map[future]
            result = future.result()
            done += 1
            if result.get("ok"):
                mark(shot_id, status="完成", progress=100, file=result["file"], error="", fallback=result.get("fallback") or result.get("info", {}).get("note") or "")
            else:
                mark(shot_id, status="失败", progress=100, error=result.get("error"))
            results.append(result)

    clips = []
    folder = _dir(pid)
    for shot in shots:
        item = payload["shots"].get(shot["id"]) or {}
        if item.get("file"):
            clips.append(folder / item["file"])
    try:
        if not clips:
            raise RuntimeError("没有做出可播放画面")
        assembled = folder / ("preview.mp4" if preview else "final.mp4")
        concat_clips(clips, assembled, fps=24 if preview else 30, width=960 if preview else 1920, height=540 if preview else 1080)
    except Exception as exc:  # noqa: BLE001
        payload["last_error"] = str(exc)
        _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
        _persist(row, payload, "preview" if preview else "generate", "试看失败" if preview else "正式生成失败")
        raise
    if preview:
        payload["preview_file"] = "preview.mp4"
        payload["preview_confirmed"] = False
        payload["last_error"] = ""
        status, step = "待确认预览", "preview"
    else:
        payload["film_file"] = "final.mp4"
        payload["film_confirmed"] = False
        payload["last_error"] = ""
        status, step = "待确认成片", "film"
    _write(folder / "镜头任务.json", json.dumps(payload["shots"], ensure_ascii=False, indent=2))
    _write(folder / "剪辑单.md", "按分镜顺序拼接镜头。\n")
    return _persist(row, payload, step, status)


def confirm_preview(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("preview_file"):
        raise RuntimeError("还没有预览")
    payload["preview_confirmed"] = True
    payload["generate_plan"] = {
        "shot_count": len(payload.get("storyboard") or []),
        "model_shots": 0,
        "tier": "成片档",
        "note": "确认预览后改用成片档。本条竖切画面走本机代码渲染，不调用视频模型。",
    }
    return _persist(row, payload, "generate", "已确认预览")


def confirm_film(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_file"):
        raise RuntimeError("还没有成片")
    payload["film_confirmed"] = True
    return _persist(row, payload, "export", "已确认成片")


def export_film(pid: str, sample: bool, watermark_text: str | None) -> dict[str, Any]:
    row = _payload(pid)
    payload = row["payload"]
    if not payload.get("film_confirmed"):
        raise RuntimeError("成片还没有确认，不能导出")
    folder = _dir(pid)
    src = folder / (payload.get("film_file") or "final.mp4")
    if not src.exists():
        raise RuntimeError("找不到成片文件")
    settings = load_settings()
    text = (watermark_text if watermark_text is not None else settings.get("watermark_text") or "").strip()
    out_dir = OUTPUTS / "local" / pid
    out_dir.mkdir(parents=True, exist_ok=True)
    if sample:
        dest = out_dir / "样片.mp4"
        if text:
            burn_watermark(src, dest, text)
            payload["watermark_used"] = text
            payload["watermark_reason"] = "已加上用户选定的文字水印"
        else:
            burn_watermark(src, dest, "样片")
            payload["watermark_used"] = "样片"
            payload["watermark_reason"] = "还没有选定水印，样片已标出这是样片"
        payload["sample_file"] = str(dest.relative_to(OUTPUTS.parent)).replace("\\", "/")
    else:
        dest = out_dir / "成片.mp4"
        dest.write_bytes(src.read_bytes())
        payload["export_file"] = str(dest.relative_to(OUTPUTS.parent)).replace("\\", "/")
    _write(folder / "成片" / "说明.md", json.dumps({k: payload.get(k) for k in ("export_file", "sample_file", "watermark_used", "watermark_reason")}, ensure_ascii=False, indent=2))
    return _persist(row, payload, "export", "已导出")


def project_view(pid: str) -> dict[str, Any]:
    row = _payload(pid)
    folder = _dir(pid)
    data = dict(row)
    stamp = str(row.get("updated_at") or "").replace(" ", "").replace(":", "")
    preview_ready = bool(row["payload"].get("preview_file")) and (folder / "preview.mp4").exists()
    film_ready = bool(row["payload"].get("film_file")) and (folder / "final.mp4").exists()
    data["files"] = {
        "preview": f"/media/projects/local/{pid}/preview.mp4?t={stamp}" if preview_ready else "",
        "film": f"/media/projects/local/{pid}/final.mp4?t={stamp}" if film_ready else "",
        "sample": f"/media/{row['payload'].get('sample_file')}?t={stamp}" if row["payload"].get("sample_file") else "",
        "export": f"/media/{row['payload'].get('export_file')}?t={stamp}" if row["payload"].get("export_file") else "",
    }
    data["job"] = JOBS.get(pid) or {"shots": row["payload"].get("shots") or {}}
    return data


def all_projects() -> list[dict[str, Any]]:
    return list_projects()
