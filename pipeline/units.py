from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import OUTPUTS
from pipeline import project as proj

STATE_KEYS = [
    "plan",
    "script",
    "script_confirmed",
    "imported_script",
    "imported_confirmed",
    "preview_confirmed",
    "film_confirmed",
    "storyboard",
    "shots",
    "risk_notes",
    "character",
    "preview_file",
    "picture_file",
    "film_file",
    "voice_preview_done",
    "voice_locked",
    "voice_done",
    "subtitles_ready",
    "subtitles_burned",
    "proofread_done",
    "needs_recut",
    "needs_reproofread",
    "subtitles",
    "subtitles_original",
    "generate_plan",
    "existing_media",
    "last_error",
    "spoken_seconds",
    "review_notes",
    "client_notes",
    "preview_voice_file",
    "deliverables",
    "sample_file",
    "export_file",
    "character_renders",
]
ARTEFACTS = ["preview.mp4", "final.mp4", "画面.mp4", "画面配音.mp4", "画面字幕.mp4", "字幕", "配音", "shots", "剪辑", "成片", "角色"]


def unit_config(work_kind: str, subtype: str) -> dict[str, Any]:
    if work_kind == "drama":
        if subtype == "电影":
            return {"unit_type": "场", "mode": "compose", "count_key": "scenes", "default": 1}
        if subtype == "电视剧":
            return {"unit_type": "集", "mode": "episode", "count_key": "episodes", "default": 1}
        return {"unit_type": "集", "mode": "episode", "count_key": "episodes", "default": 1}
    if work_kind == "anime":
        return {"unit_type": "集", "mode": "episode", "count_key": "episodes", "default": 1}
    if work_kind == "graphic":
        if subtype == "连环画":
            return {"unit_type": "页", "mode": "compose", "count_key": "pages", "default": 1}
        return {"unit_type": "张", "mode": "compose", "count_key": "pages", "default": 1}
    return {"unit_type": "", "mode": "single", "count_key": "", "default": 0}


def unit_label(work_kind: str, subtype: str, index: int) -> str:
    kind = unit_config(work_kind, subtype).get("unit_type") or "段"
    return f"第 {index + 1} {kind}"


def _state_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: json.loads(json.dumps(payload.get(key), ensure_ascii=False)) for key in STATE_KEYS if key in payload}


def _unit_status(unit: dict[str, Any]) -> str:
    state = unit.get("state") or {}
    if not str(state.get("script") or unit.get("script") or "").strip():
        return "未写"
    if not state.get("script_confirmed"):
        return "待确认"
    if state.get("film_confirmed"):
        return "已交付"
    if state.get("preview_file") or state.get("film_file") or state.get("preview_confirmed") or state.get("voice_done"):
        return "制作中"
    return "已确认"


def ensure_units(pid: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    work_kind = str(row.get("kind") or "promo")
    subtype = str(row.get("subtype") or "")
    cfg = unit_config(work_kind, subtype)
    if cfg["mode"] == "single":
        return payload
    units = payload.get("units")
    if isinstance(units, list) and units:
        return payload
    count = int(payload.get(cfg["count_key"]) or cfg["default"] or 1)
    count = max(1, min(60, count))
    units = []
    for index in range(count):
        units.append(
            {
                "id": f"U{index + 1:02d}",
                "index": index,
                "label": unit_label(work_kind, subtype, index),
                "status": "未写",
                "script": "",
                "state": {},
            }
        )
    index = int(payload.get("unit_index") or 0)
    index = max(0, min(len(units) - 1, index))
    payload["units"] = units
    payload["unit_index"] = index
    payload["unit_type"] = cfg["unit_type"]
    payload["unit_mode"] = cfg["mode"]
    payload["whole_composed"] = bool(payload.get("whole_composed"))
    row["payload"] = payload
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    return payload


def sync_current(pid: str) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    units = payload.get("units")
    if not isinstance(units, list) or not units:
        return row
    if payload.get("whole_composed") and str(payload.get("unit_mode") or "") == "compose":
        return row
    index = int(payload.get("unit_index") or 0)
    if index < 0 or index >= len(units):
        return row
    unit = units[index]
    unit["state"] = _state_snapshot(payload)
    unit["script"] = str(payload.get("script") or "")
    unit["plan"] = str(payload.get("plan") or "")
    unit["status"] = _unit_status(unit)
    return row


def _archive(pid: str, folder: Path, unit_id: str) -> None:
    target = folder / "units" / unit_id
    target.mkdir(parents=True, exist_ok=True)
    for name in ARTEFACTS:
        src = folder / name
        dest = target / name
        if src.is_dir():
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(src, dest)
        elif src.is_file():
            shutil.copy2(src, dest)


def _restore(pid: str, folder: Path, unit_id: str) -> None:
    source = folder / "units" / unit_id
    for name in ARTEFACTS:
        current = folder / name
        stored = source / name
        if current.is_dir():
            shutil.rmtree(current, ignore_errors=True)
        elif current.is_file():
            current.unlink()
        if stored.is_dir():
            shutil.copytree(stored, current)
        elif stored.is_file():
            shutil.copy2(stored, current)


def _load_state(payload: dict[str, Any], state: dict[str, Any]) -> None:
    for key in STATE_KEYS:
        if key in state:
            payload[key] = json.loads(json.dumps(state[key], ensure_ascii=False))
        else:
            payload.pop(key, None)
    payload["script"] = str(state.get("script") or "")
    payload["plan"] = str(state.get("plan") or "")


def switch_unit(pid: str, index: int) -> dict[str, Any]:
    row = sync_current(pid)
    payload = row["payload"]
    units = payload.get("units") or []
    if not units:
        raise RuntimeError("这部作品没有按场次、按集或按页推进的分段")
    if index < 0 or index >= len(units):
        raise RuntimeError("没有这一段")
    current = int(payload.get("unit_index") or 0)
    folder = proj._dir(pid)
    mode = str(payload.get("unit_mode") or "")
    if index != current:
        current_unit = units[current]
        if mode == "episode":
            _archive(pid, folder, str(current_unit.get("id")))
        target_unit = units[index]
        state = target_unit.get("state") or {}
        _load_state(payload, state)
        if mode == "episode":
            _restore(pid, folder, str(target_unit.get("id")))
        payload["unit_index"] = index
        payload["whole_composed"] = bool(payload.get("whole_composed"))
    step = "script" if payload.get("script") else "input"
    status = str(units[index].get("status") or "未写")
    proj._persist(row, payload, step, status)
    log_op(project_id=pid, action="切换分段", reason=f"进入{units[index].get('label')}", target="编剧台")
    return proj.project_view(pid)


def next_unit(pid: str) -> dict[str, Any]:
    payload = proj.project_view(pid).get("payload") or {}
    units = payload.get("units") or []
    current = int(payload.get("unit_index") or 0)
    if current + 1 >= len(units):
        raise RuntimeError("已经是最后一段")
    return switch_unit(pid, current + 1)


def prev_unit(pid: str) -> dict[str, Any]:
    payload = proj.project_view(pid).get("payload") or {}
    current = int(payload.get("unit_index") or 0)
    if current <= 0:
        raise RuntimeError("已经是第一段")
    return switch_unit(pid, current - 1)


def after_script_confirmed(pid: str) -> dict[str, Any]:
    """确认当前场/集/页后更新分段状态；合成型（电影、平面）在全部确认后合成整稿。"""
    row = sync_current(pid)
    payload = row["payload"]
    units = payload.get("units") or []
    if not units:
        return row
    index = int(payload.get("unit_index") or 0)
    unit = units[index]
    unit["status"] = _unit_status(unit)
    mode = str(payload.get("unit_mode") or "")
    all_confirmed = all(bool((item.get("state") or {}).get("script_confirmed")) for item in units)
    if mode == "compose" and all_confirmed and not payload.get("whole_composed"):
        return _compose_all(row, payload, units)
    row["payload"] = payload
    from pipeline import flows

    proj._persist(
        row,
        payload,
        row.get("step") or "script",
        row.get("status") or flows.confirmed_status(str(row.get("kind") or "promo"), str(row.get("subtype") or "")),
    )
    return row


def _compose_all(row: dict[str, Any], payload: dict[str, Any], units: list[dict[str, Any]]) -> dict[str, Any]:
    pid = str(row["id"])
    kind = str(payload.get("unit_type") or "")
    if len(units) == 1:
        # 只有一段时，确认这一段的稿就是确认整稿，不重复确认也不改写正文。
        payload["whole_composed"] = True
        payload["whole_source"] = f"这一段已确认，可以直接写分镜、看成片；成片确认后才能导出。"
        (proj._dir(pid) / "整片.md").write_text(str(payload.get("script") or ""), encoding="utf-8")
        row["payload"] = payload
        from pipeline import flows

        proj._persist(
            row,
            payload,
            "storyboard",
            flows.confirmed_status(str(row.get("kind") or "promo"), str(row.get("subtype") or "")),
        )
        return row
    parts = []
    for item in units:
        title = str(item.get("label") or item.get("id"))
        body = str((item.get("state") or {}).get("script") or item.get("script") or "").strip()
        parts.append(f"【{title}】\n{body}")
    combined = "\n\n".join(parts).strip()
    payload["script"] = combined
    payload["script_confirmed"] = False
    payload["preview_confirmed"] = False
    payload["film_confirmed"] = False
    payload["preview_file"] = ""
    payload["film_file"] = ""
    payload["whole_composed"] = True
    payload["whole_source"] = f"各{kind or '段'}已确认后先合成整稿，再看整片。全部{kind or '段'}确认不代替整片的成片确认。"
    (proj._dir(pid) / "整片.md").write_text(combined, encoding="utf-8")
    log_op(project_id=pid, action="合成整稿", reason=f"全部 {len(units)} {kind or '段'}已确认，先合成整稿再看整片", target="编剧台")
    _append(pid, "合成整稿", f"全部 {len(units)} {kind or '段'}已确认", "编剧台")
    # 合成后把整稿作为当前顶层稿；分段状态保持已确认
    for item in units:
        item["status"] = _unit_status(item)
    row["payload"] = payload
    proj._persist(row, payload, "script", "各分段已确认，待确认整片稿")
    return row


def _append(pid: str, action: str, reason: str, station: str = "") -> None:
    from pipeline.workspace import _append_schedule

    _append_schedule(pid, action, reason, station)


def plan_unit_routes(pid: str) -> dict[str, Any]:
    """按方案第六部分第 5 节：每一场、每一集也按镜头自动选择画面路线。"""
    from pipeline.dispatch import assign_route

    row = proj.project_view(pid)
    payload = row.get("payload") or {}
    work_kind = str(row.get("kind") or "promo")
    units = payload.get("units") or []
    if not units:
        ensure_units(pid)
        row = proj.project_view(pid)
        payload = row.get("payload") or {}
        units = payload.get("units") or []
    route_project = {
        "kind": work_kind,
        "style": payload.get("style"),
        "idea": payload.get("idea"),
        "combo_options": payload.get("combo_options") or {},
    }
    result: list[dict[str, Any]] = []
    current_index = int(payload.get("unit_index") or 0)
    for item in units:
        state = item.get("state") or {}
        script = str(state.get("script") or item.get("script") or "")
        if not script.strip() and int(item.get("index") or 0) == current_index:
            script = str(payload.get("script") or "")
        shots = [dict(shot) for shot in (state.get("storyboard") or [])]
        if not shots and script.strip():
            shots = proj._default_shots({"script": script, "idea": payload.get("idea") or ""}, work_kind)
        planned = []
        for index, shot in enumerate(shots, start=1):
            shot_id = str(shot.get("id") or f"S{index:02d}")
            decided = assign_route({**shot, "id": shot_id}, route_project)
            planned.append(
                {
                    "shot_id": shot_id,
                    "visual": str(decided.get("visual") or ""),
                    "shot_type": str(decided.get("shot_type") or ""),
                    "route": decided.get("route") or "",
                    "route_reason": decided.get("route_reason") or "",
                    "backup_route": decided.get("backup_route") or "",
                }
            )
        result.append({"unit_id": item.get("id"), "label": item.get("label"), "status": item.get("status") or "未写", "shots": planned})
    payload = dict(proj.project_view(pid).get("payload") or {})
    payload["unit_routes"] = result
    current_row = proj._payload(pid)
    proj._persist(current_row, payload, current_row.get("step") or "preview", current_row.get("status") or "已排镜头路线")
    log_op(project_id=pid, action="按分段排镜头路线", reason=f"{len(result)} 段，共 {sum(len(x['shots']) for x in result)} 个镜头", target="画面生成台")
    return {"units": result}


def unit_routes(pid: str) -> list[dict[str, Any]]:
    payload = proj.project_view(pid).get("payload") or {}
    return payload.get("unit_routes") or []


def units_view(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    work_kind = str(view.get("kind") or "")
    subtype = str(view.get("subtype") or "")
    cfg = unit_config(work_kind, subtype)
    units = payload.get("units") or []
    current_index = int(payload.get("unit_index") or 0)
    rows = []
    for item in units:
        state = item.get("state") or {}
        live_status = str(item.get("status") or "未写")
        if int(item.get("index") or 0) == current_index and not (payload.get("whole_composed") and cfg.get("mode") == "compose"):
            live = {
                "script": payload.get("script") or "",
                "script_confirmed": payload.get("script_confirmed"),
                "preview_file": payload.get("preview_file"),
                "film_file": payload.get("film_file"),
                "film_confirmed": payload.get("film_confirmed"),
                "preview_confirmed": payload.get("preview_confirmed"),
                "voice_done": payload.get("voice_done"),
            }
            live_status = _unit_status({"state": live, "script": live["script"]})
        rows.append(
            {
                "id": item.get("id"),
                "index": item.get("index"),
                "label": item.get("label"),
                "status": live_status,
                "confirmed": bool(state.get("script_confirmed")),
                "preview_confirmed": bool(state.get("preview_confirmed")),
                "film_confirmed": bool(state.get("film_confirmed")),
                "has_preview": bool(state.get("preview_file")),
                "has_film": bool(state.get("film_file")),
                "chars": len(str(state.get("script") or "")),
                "error": str(state.get("last_error") or ""),
            }
        )
    return {
        "unit_type": cfg.get("unit_type"),
        "mode": cfg.get("mode"),
        "enabled": cfg.get("mode") != "single",
        "index": int(payload.get("unit_index") or 0),
        "count": len(rows),
        "whole_composed": bool(payload.get("whole_composed")),
        "whole_source": str(payload.get("whole_source") or ""),
        "items": rows,
        "routes": payload.get("unit_routes") or [],
    }


def update_unit_count(pid: str, count: int) -> dict[str, Any]:
    row = proj._payload(pid)
    payload = row["payload"]
    work_kind = str(row.get("kind") or "")
    subtype = str(row.get("subtype") or "")
    cfg = unit_config(work_kind, subtype)
    if cfg["mode"] == "single":
        raise RuntimeError("这部作品不按场次、按集或按页推进")
    units = payload.get("units") or []
    count = max(1, min(60, int(count)))
    if units and payload.get("script_confirmed"):
        raise RuntimeError("已经有确认过的分段，不能直接改段数")
    payload[cfg["count_key"]] = count
    fresh = []
    for index in range(count):
        old = units[index] if index < len(units) else {}
        fresh.append(
            {
                "id": f"U{index + 1:02d}",
                "index": index,
                "label": unit_label(work_kind, subtype, index),
                "status": old.get("status") or "未写",
                "script": old.get("script") or "",
                "state": old.get("state") or {},
                "plan": old.get("plan") or "",
            }
        )
    payload["units"] = fresh
    payload["unit_index"] = min(int(payload.get("unit_index") or 0), count - 1)
    payload["unit_type"] = cfg["unit_type"]
    payload["unit_mode"] = cfg["mode"]
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "起草")
    return proj.project_view(pid)


# ---------- 影视公司表格导出 ----------


def _parse_scenes(script: str) -> list[dict[str, Any]]:
    lines = [line.strip() for line in script.splitlines()]
    scenes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    scene_re = re.compile(r"^(第?\s*[0-9零一二三四五六七八九十百]+\s*场|场景\s*[0-9一二三四五六七八九十]+|场次\s*[0-9一二三四五六七八九十]+)")
    for raw in lines:
        line = raw.strip("#* \t")
        if not line:
            continue
        is_section_marker = line.startswith("【第") and "场" in line[:10] or line.startswith("【第") and "集" in line[:10] or line.startswith("【第") and "页" in line[:10]
        if is_section_marker:
            # 合成稿里的分段标题，不单独算一场；如果紧跟着的是新内容，等下一行处理
            if current is None:
                current = {"title": line.strip("【】"), "lines": []}
                scenes.append(current)
            continue
        if scene_re.match(line):
            title = line
            rest = ""
            if "：" in line:
                head, tail = line.split("：", 1)
                if len(head) <= 14:
                    title, rest = head, tail.strip()
            if scenes and not scenes[-1]["lines"] and scenes[-1]["title"] in {"【第" + title + "】", title}:
                current = scenes[-1]
                current["title"] = title
            else:
                current = {"title": title, "lines": []}
                scenes.append(current)
            if rest:
                current["lines"].append(rest)
            continue
        if current is None:
            current = {"title": "开场", "lines": []}
            scenes.append(current)
        current["lines"].append(line)
    return scenes or [{"title": "全稿", "lines": [line for line in lines if line]}]


DIALOGUE_RE = re.compile(r"^([\u4e00-\u9fffA-Za-z0-9·]{1,10})\s*[：:]\s*(.+)$")
SKIP_NAMES = {"画面", "场景", "时间", "地点", "音效", "旁白", "镜头", "字幕", "动作", "运镜", "说明", "备注", "目标", "总时长", "风格", "画幅", "开场", "背景"}


def _dialogue(line: str) -> tuple[str, str] | None:
    line = line.lstrip("-•* ")
    match = DIALOGUE_RE.match(line)
    if not match:
        return None
    name = match.group(1).strip()
    text = match.group(2).strip()
    if name in SKIP_NAMES or not text:
        return None
    return name, text


def export_tables(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    row = proj._payload(pid)
    folder = proj._dir(pid)
    units = payload.get("units") or []
    kind = str(view.get("kind") or "")
    subtype = str(view.get("subtype") or "")
    unit_type = unit_config(kind, subtype).get("unit_type") or "段"

    def unit_scripts() -> list[tuple[str, str]]:
        if units and str(payload.get("unit_mode")) == "episode":
            result = []
            for item in units:
                state = item.get("state") or {}
                result.append((str(item.get("label") or item.get("id")), str(state.get("script") or item.get("script") or "")))
            return result
        return [(unit_type, str(payload.get("script") or ""))]

    scene_rows: list[str] = []
    dialogue_rows: list[str] = []
    characters: dict[str, dict[str, Any]] = {}
    sources = unit_scripts()
    if not any(text.strip() for _, text in sources):
        sources = [(unit_type, str(payload.get("imported_script") or payload.get("idea") or ""))]
    for label, script in sources:
        scenes = _parse_scenes(script)
        for number, scene in enumerate(scenes, start=1):
            title = scene["title"]
            lines = scene["lines"]
            place = ""
            time_text = ""
            for line in lines[:8]:
                if line.startswith(("地点", "场景", "内景", "外景")):
                    place = re.sub(r"^[地点场景内景外景：:\s]+", "", line)
                if line.startswith("时间"):
                    time_text = re.sub(r"^时间[：:\s]+", "", line)
            names = []
            for line in lines:
                pair = _dialogue(line)
                if pair:
                    who, text = pair
                    if who not in names:
                        names.append(who)
                    characters.setdefault(who, {"scenes": [], "lines": 0})
                    if label not in characters[who]["scenes"]:
                        characters[who]["scenes"].append(label)
                    characters[who]["lines"] += 1
                    dialogue_rows.append(f"| {label} · {title} | {who} | {text.replace('|', '｜')} |")
                elif line.startswith(("动作", "描述")):
                    text = re.sub(r"^(动作|描述)[：:\s]+", "", line)
                    desc = text[:40]
            desc = "；".join(line[:30] for line in lines[:2])
            scene_rows.append(
                f"| {label} | {title.replace('|', '｜')} | {place or '未写'} | {time_text or '未写'} | {'、'.join(names) or '未写'} | {desc.replace('|', '｜')} | {len(lines)} 行 |"
            )
    # 分镜补充人物和对白
    for shot in payload.get("storyboard") or []:
        who = str(shot.get("dialogue") or "").strip()
        if who:
            dialogue_rows.append(f"| 分镜 {shot.get('id')} | 画外音/对白 | {who.replace('|', '｜')} |")
    from models.store import output_rel, output_root

    out_dir = output_root() / "local" / pid / "表格"
    out_dir.mkdir(parents=True, exist_ok=True)
    scene_md = "\n".join(
        [
            "# 分场表",
            "",
            f"作品：{view.get('name') or pid}　导出时间：{now()}",
            "",
            f"| {unit_type} | 标题 | 地点 | 时间 | 人物 | 内容摘要 | 行数 |",
            "| --- | --- | --- | --- | --- | --- | --- |",
            *scene_rows,
        ]
    ) + "\n"
    dialogue_md = "\n".join(
        [
            "# 对白表",
            "",
            f"作品：{view.get('name') or pid}　导出时间：{now()}",
            "",
            "| 出处 | 角色 | 对白 |",
            "| --- | --- | --- |",
            *dialogue_rows,
        ]
    ) + "\n"
    char_rows = []
    for name, info in characters.items():
        char_rows.append(f"| {name} | {'、'.join(info['scenes']) or unit_type} | {info['lines']} 句 | 以确认稿为准 |")
    char_md = "\n".join(
        [
            "# 角色表",
            "",
            f"作品：{view.get('name') or pid}　导出时间：{now()}",
            "",
            "| 角色 | 出现范围 | 对白数 | 说明 |",
            "| --- | --- | --- | --- |",
            *(char_rows or ["| 未识别到角色 | - | 0 | - |"]),
        ]
    ) + "\n"
    files = {}
    for name, text in (("分场表.md", scene_md), ("对白表.md", dialogue_md), ("角色表.md", char_md)):
        dest = out_dir / name
        dest.write_text(text, encoding="utf-8")
        rel = output_rel(dest)
        files[name] = rel
    payload["tables_export"] = {"files": files, "updated_at": now()}
    proj._persist(row, payload, row.get("step") or "export", row.get("status") or "已导出表格")
    log_op(project_id=pid, action="导出分场表、对白表、角色表", reason="影视公司补充表格", target="导出台")
    _append(pid, "导出表格", "分场表、对白表、角色表", "导出台")
    return {"files": files}
