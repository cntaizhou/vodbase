from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import DATA, PROJECTS
from app.runtime_ctx import current_account
from pipeline import project as proj
from pipeline.capabilities import scan_capabilities
from pipeline.cost import cost_limit_value

LOCKED_CAPABILITIES = {
    "vision",
    "anti-crash",
    "command-api",
}

STATIONS: list[dict[str, Any]] = [
    {"id": "home", "code": "W0", "name": "主工作台", "next": "writer"},
    {"id": "writer", "code": "W1", "name": "编剧台", "next": "assets"},
    {"id": "assets", "code": "W2", "name": "数字资产台", "next": "character"},
    {"id": "character", "code": "W3", "name": "三维资产台", "next": "storyboard"},
    {"id": "storyboard", "code": "W4", "name": "分镜台", "next": "director"},
    {"id": "director", "code": "W5", "name": "导演拍摄台", "next": "generate"},
    {"id": "canvas", "code": "W6", "name": "画布台", "next": "generate"},
    {"id": "generate", "code": "W7", "name": "画面生成台", "next": "voice"},
    {"id": "voice", "code": "W8", "name": "配音字幕台", "next": "timeline"},
    {"id": "timeline", "code": "W9", "name": "剪辑时间线台", "next": "export"},
    {"id": "export", "code": "W10", "name": "导出台", "next": ""},
    {"id": "capabilities", "code": "W11", "name": "能力库与我的流程", "next": "writer"},
]

HANDOFF_FILES = [
    ("策划.md", "编剧台"),
    ("剧本.md", "编剧台"),
    ("视觉设定.md", "数字资产台 / 导演拍摄台"),
    ("分镜.md", "分镜台"),
    ("分镜.json", "分镜台"),
    ("图片提示词.md", "分镜台 / 数字资产台"),
    ("视频提示词.md", "分镜台 / 数字资产台"),
    ("镜头任务.json", "画面生成台"),
    ("画布.json", "画布台"),
    ("能力组合.json", "能力库"),
    ("剪辑单.md", "剪辑时间线台"),
]

RESERVED_ROUTES = [
    {
        "id": "cinetic",
        "name": "商业文字动效路线",
        "status": "预留",
        "note": "技能说明已在，完整套件这一期还没接通。不标成已经能出画面。",
    },
    {
        "id": "lemo",
        "name": "风格化代码渲染",
        "status": "预留",
        "note": "尚未接入本地技能目录。文档有非商用边界，不打包转卖。",
    },
    {
        "id": "reelcue",
        "name": "配乐音效",
        "status": "预留",
        "note": "尚未接入。接入不顺时可跳过。",
    },
    {
        "id": "opencreator",
        "name": "多语言译制",
        "status": "预留",
        "note": "尚未接入。声音与译制先走现有配音字幕台。",
    },
]


def station_by_id(station_id: str) -> dict[str, Any]:
    for item in STATIONS:
        if item["id"] == station_id:
            return item
    return STATIONS[0]


def _folder(pid: str) -> Path:
    return proj._dir(pid)


def _read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return fallback


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _save_previous(path: Path) -> None:
    if not path.exists():
        return
    stamp = now().replace(":", "").replace(" ", "-")
    backup = path.parent / "versions" / f"{path.stem}-{stamp}{path.suffix}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")


def _flows_path() -> Path:
    folder = DATA / "flows" / current_account()
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "我的流程.json"


def load_flows() -> list[dict[str, Any]]:
    data = _read_json(_flows_path(), {"items": []})
    items = data.get("items") if isinstance(data, dict) else data
    return items if isinstance(items, list) else []


def save_flow(body: dict[str, Any]) -> dict[str, Any]:
    items = load_flows()
    flow_id = str(body.get("id") or uuid.uuid4().hex[:10])
    enabled = _sanitize_enabled(body.get("enabled") or [])
    item = {
        "id": flow_id,
        "name": str(body.get("name") or "未命名流程").strip() or "未命名流程",
        "kind": str(body.get("kind") or ""),
        "mode": "custom",
        "enabled": enabled,
        "updated_at": now(),
        "locked": sorted(LOCKED_CAPABILITIES),
    }
    items = [row for row in items if str(row.get("id")) != flow_id]
    items.insert(0, item)
    _write_json(_flows_path(), {"items": items})
    return item


def delete_flow(flow_id: str) -> None:
    items = [row for row in load_flows() if str(row.get("id")) != flow_id]
    _write_json(_flows_path(), {"items": items})


def _sanitize_enabled(raw: Any) -> list[str]:
    values = []
    if isinstance(raw, list):
        values = [str(item) for item in raw if str(item).strip()]
    elif isinstance(raw, str) and raw.strip():
        values = [raw.strip()]
    enabled = []
    for item in values:
        if item not in enabled:
            enabled.append(item)
    for locked in LOCKED_CAPABILITIES:
        if locked not in enabled:
            enabled.append(locked)
    return enabled


def load_combo(pid: str) -> dict[str, Any]:
    path = _folder(pid) / "能力组合.json"
    data = _read_json(
        path,
        {
            "mode": "oneclick",
            "enabled": [],
            "flow_id": "",
            "flow_name": "",
            "locked": sorted(LOCKED_CAPABILITIES),
            "qc_locked": True,
            "confirm_locked": True,
        },
    )
    data["enabled"] = _sanitize_enabled(data.get("enabled") or [])
    data["locked"] = sorted(LOCKED_CAPABILITIES)
    data["qc_locked"] = True
    data["confirm_locked"] = True
    return data


def save_combo(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    path = _folder(pid) / "能力组合.json"
    _save_previous(path)
    current = load_combo(pid)
    mode = str(body.get("mode") or current.get("mode") or "oneclick")
    if mode not in {"oneclick", "custom"}:
        mode = "oneclick"
    combo = {
        "mode": mode,
        "enabled": _sanitize_enabled(body.get("enabled") if "enabled" in body else current.get("enabled")),
        "flow_id": str(body.get("flow_id") or current.get("flow_id") or ""),
        "flow_name": str(body.get("flow_name") or current.get("flow_name") or ""),
        "updated_at": now(),
        "locked": sorted(LOCKED_CAPABILITIES),
        "qc_locked": True,
        "confirm_locked": True,
        "note": "确认点、看图校对和防翻车纪律不能关闭。未勾选的环节由系统按默认规则补齐。",
    }
    _write_json(path, combo)
    log_op(project_id=pid, action="保存能力组合", reason=f"模式 {mode}", target="能力库")
    write_handoff_index(pid)
    return combo


def load_canvas(pid: str) -> dict[str, Any]:
    path = _folder(pid) / "画布.json"
    data = _read_json(path, {"nodes": [], "edges": [], "updated_at": ""})
    if not isinstance(data, dict):
        data = {"nodes": [], "edges": []}
    data.setdefault("nodes", [])
    data.setdefault("edges", [])
    return data


def save_canvas(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    path = _folder(pid) / "画布.json"
    _save_previous(path)
    canvas = {
        "nodes": body.get("nodes") if isinstance(body.get("nodes"), list) else [],
        "edges": body.get("edges") if isinstance(body.get("edges"), list) else [],
        "updated_at": now(),
        "note": "节点绑定本作品能力和资产。连线表示引用关系。与分镜同源。",
    }
    _write_json(path, canvas)
    write_handoff_index(pid)
    return canvas


def seed_canvas_from_storyboard(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    canvas = load_canvas(pid)
    if canvas.get("nodes"):
        return canvas
    nodes = [
        {
            "id": "cap-writer",
            "type": "default",
            "position": {"x": 40, "y": 40},
            "data": {"label": "编剧", "kind": "capability", "capability": "writer"},
        },
        {
            "id": "cap-assets",
            "type": "default",
            "position": {"x": 40, "y": 140},
            "data": {"label": "数字资产", "kind": "capability", "capability": "style-templates"},
        },
        {
            "id": "cap-storyboard",
            "type": "default",
            "position": {"x": 280, "y": 90},
            "data": {"label": "分镜", "kind": "capability", "capability": "storyboard"},
        },
        {
            "id": "cap-generate",
            "type": "default",
            "position": {"x": 520, "y": 90},
            "data": {"label": "画面生成", "kind": "capability", "capability": "dispatch"},
        },
    ]
    edges = [
        {"id": "e-writer-sb", "source": "cap-writer", "target": "cap-storyboard"},
        {"id": "e-assets-sb", "source": "cap-assets", "target": "cap-storyboard"},
        {"id": "e-sb-gen", "source": "cap-storyboard", "target": "cap-generate"},
    ]
    y = 220
    for shot in payload.get("storyboard") or []:
        shot_id = str(shot.get("id") or "")
        if not shot_id:
            continue
        nodes.append(
            {
                "id": f"shot-{shot_id}",
                "type": "default",
                "position": {"x": 280, "y": y},
                "data": {
                    "label": f"{shot_id} · {(shot.get('visual') or '')[:24]}",
                    "kind": "shot",
                    "shot_id": shot_id,
                },
            }
        )
        edges.append({"id": f"e-sb-{shot_id}", "source": "cap-storyboard", "target": f"shot-{shot_id}"})
        y += 80
    return save_canvas(pid, {"nodes": nodes, "edges": edges})


def _shot_thumbs(pid: str, view: dict[str, Any]) -> dict[str, str]:
    folder = _folder(pid)
    account = str(view.get("account") or current_account())
    media = f"/media/projects/{account}/{pid}"
    stamp = str(view.get("updated_at") or "").replace(" ", "").replace(":", "")
    thumbs: dict[str, str] = {}
    payload = view.get("payload") or {}
    for shot in payload.get("storyboard") or []:
        shot_id = str(shot.get("id") or "")
        shot_dir = folder / "shots" / shot_id
        for name in ("still.png", "still.jpg", "preview.png"):
            target = shot_dir / name
            if target.exists():
                thumbs[shot_id] = f"{media}/shots/{shot_id}/{name}?t={stamp}"
                break
        if shot_id not in thumbs:
            info = (payload.get("shots") or {}).get(shot_id) or {}
            rel = str(info.get("still") or info.get("file") or "")
            if rel and (folder / rel).exists():
                thumbs[shot_id] = f"{media}/{rel.replace(chr(92), '/')}?t={stamp}"
    return thumbs


def _assets_list(pid: str, view: dict[str, Any]) -> list[dict[str, Any]]:
    payload = view.get("payload") or {}
    files = view.get("files") or {}
    items: list[dict[str, Any]] = []
    character = payload.get("character") or {}
    if character.get("look_file") or files.get("character_look"):
        items.append(
            {
                "id": "character-look",
                "kind": "角色",
                "name": "角色定妆",
                "url": files.get("character_look") or "",
                "station": "character",
            }
        )
    for index, render in enumerate(view.get("character_renders") or []):
        items.append(
            {
                "id": f"render-{index}",
                "kind": "角色",
                "name": render.get("name") or "三维参考",
                "url": render.get("url") or "",
                "station": "character",
            }
        )
    bible = payload.get("visual_bible") or payload.get("assets") or {}
    if isinstance(bible, dict):
        for key, kind in (("characters", "角色"), ("scenes", "场景"), ("props", "道具")):
            for index, row in enumerate(bible.get(key) or []):
                name = row.get("name") if isinstance(row, dict) else str(row)
                items.append({"id": f"{key}-{index}", "kind": kind, "name": name, "url": "", "station": "assets"})
    kind_map = {"character": "角色", "scene": "场景", "prop": "道具"}
    lock_assets = payload.get("locked_assets") or payload.get("continuity") or []
    if isinstance(lock_assets, list):
        for index, row in enumerate(lock_assets):
            if isinstance(row, dict):
                name = str(row.get("id") or row.get("name") or row.get("desc") or "连戏锁")
                kind = kind_map.get(str(row.get("kind") or ""), "连戏锁")
            else:
                name = str(row)
                kind = "连戏锁"
            items.append({"id": f"lock-{index}", "kind": kind, "name": name, "url": "", "station": "assets"})
    voice = payload.get("locked_voice") or payload.get("voice_preview") or {}
    if voice:
        items.append(
            {
                "id": "voice",
                "kind": "音色",
                "name": str(voice.get("name") or voice.get("voice") or "配音音色"),
                "url": files.get("voice") or files.get("voice_preview") or "",
                "station": "voice",
            }
        )
    return items


def _steps(view: dict[str, Any]) -> list[dict[str, Any]]:
    payload = view.get("payload") or {}
    files = view.get("files") or {}
    character = payload.get("character") or {}
    needed = bool(character.get("needed")) or str(view.get("kind") or "") in {"drama", "animation"}
    ready_3d = (not needed) or character.get("mode") in {"2d", "skip"} or (
        character.get("head_confirmed") and character.get("body_confirmed")
    )

    def state(done: bool, current: bool, waiting: bool = False) -> str:
        if waiting:
            return "waiting"
        if done:
            return "done"
        if current:
            return "current"
        return "todo"

    script_done = bool(payload.get("script_confirmed"))
    preview_done = bool(payload.get("preview_confirmed"))
    film_done = bool(payload.get("film_confirmed"))
    current_step = str(view.get("step") or "")
    items = [
        {"id": "start", "name": "开始与策划", "station": "writer", "status": state(bool(payload.get("plan") or payload.get("script")), current_step == "input")},
        {"id": "script", "name": "确认剧本", "station": "writer", "status": state(script_done, not script_done and bool(payload.get("script")), bool(payload.get("script")) and not script_done)},
        {"id": "character", "name": "角色定妆", "station": "character", "status": state(bool(ready_3d and script_done), script_done and not ready_3d, bool(character.get("head_ready") and not character.get("head_confirmed")) or bool(character.get("body_ready") and not character.get("body_confirmed")))},
        {"id": "storyboard", "name": "分镜和试看", "station": "storyboard", "status": state(preview_done, script_done and bool(ready_3d) and not preview_done)},
        {"id": "preview", "name": "确认预览", "station": "storyboard", "status": state(preview_done, bool(files.get("preview")) and not preview_done, bool(files.get("preview")) and not preview_done)},
        {"id": "generate", "name": "正式生成", "station": "generate", "status": state(bool(files.get("picture") or payload.get("existing_media")), preview_done and not files.get("picture"))},
        {"id": "voice", "name": "音色锁定", "station": "voice", "status": state(bool(payload.get("voice_locked")), bool(files.get("picture")) and not payload.get("voice_locked"), bool(payload.get("voice_preview_done")) and not payload.get("voice_locked"))},
        {"id": "proofread", "name": "字幕校对", "station": "voice", "status": state(bool(payload.get("proofread_done")), bool(payload.get("voice_done")) and not payload.get("proofread_done"), bool(payload.get("subtitles_ready")) and not payload.get("proofread_done"))},
        {"id": "film", "name": "看成片", "station": "timeline", "status": state(film_done, bool(files.get("film")) and not film_done, bool(files.get("film")) and not film_done)},
        {"id": "export", "name": "导出", "station": "export", "status": state(bool(files.get("export") or files.get("sample")), film_done and not files.get("export"))},
    ]
    return items


def write_shot_prompts(pid: str) -> None:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = _folder(pid)
    image_lines = ["# 图片提示词", ""]
    video_lines = ["# 视频提示词", ""]
    for shot in payload.get("storyboard") or []:
        shot_id = shot.get("id")
        visual = shot.get("visual") or ""
        image_lines.append(f"## {shot_id}")
        image_lines.append(str(shot.get("image_prompt") or visual))
        image_lines.append("")
        video_lines.append(f"## {shot_id}")
        video_lines.append(str(shot.get("video_prompt") or shot.get("camera") or visual))
        video_lines.append("")
    if payload.get("storyboard"):
        (folder / "图片提示词.md").write_text("\n".join(image_lines), encoding="utf-8")
        (folder / "视频提示词.md").write_text("\n".join(video_lines), encoding="utf-8")


def write_handoff_index(pid: str) -> dict[str, Any]:
    folder = _folder(pid)
    files = []
    for name, writer in HANDOFF_FILES:
        path = folder / name
        files.append(
            {
                "name": name,
                "writer": writer,
                "exists": path.exists(),
                "updated_at": path.stat().st_mtime if path.exists() else 0,
            }
        )
    index = {"project_id": pid, "updated_at": now(), "files": files, "stations": STATIONS}
    _write_json(folder / "交接.json", index)
    lines = ["# 交接", "", f"更新时间：{index['updated_at']}", ""]
    for item in files:
        mark = "已有" if item["exists"] else "未写"
        lines.append(f"- {item['name']} · {item['writer']} · {mark}")
    (folder / "交接.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return index


def send_next(pid: str, station_id: str) -> dict[str, Any]:
    station = station_by_id(station_id)
    if station_id in {"storyboard", "assets", "generate"}:
        write_shot_prompts(pid)
    write_handoff_index(pid)
    log_op(project_id=pid, action="送入下一步", reason=f"从{station['name']}送出", target=station.get("next") or "主工作台")
    return workspace_view(pid, station_id)


def workspace_view(pid: str, station_id: str = "home") -> dict[str, Any]:
    view = proj.project_view(pid)
    write_handoff_index(pid)
    payload = view.get("payload") or {}
    combo = load_combo(pid)
    canvas = load_canvas(pid)
    from app.disk import disk_status

    return {
        "project": view,
        "station": station_by_id(station_id),
        "stations": STATIONS,
        "steps": _steps(view),
        "handoff": write_handoff_index(pid),
        "assets": _assets_list(pid, view),
        "thumbs": _shot_thumbs(pid, view),
        "canvas": canvas,
        "combo": combo,
        "flows": load_flows(),
        "capabilities": scan_capabilities(),
        "reserved": RESERVED_ROUTES,
        "disk": disk_status(),
        "cost_limit": cost_limit_value(),
        "confirm": {
            "script": bool(payload.get("script_confirmed")),
            "preview": bool(payload.get("preview_confirmed")),
            "film": bool(payload.get("film_confirmed")),
            "head": bool((payload.get("character") or {}).get("head_confirmed")),
            "body": bool((payload.get("character") or {}).get("body_confirmed")),
            "voice_locked": bool(payload.get("voice_locked")),
            "proofread": bool(payload.get("proofread_done")),
        },
        "qc_locked": True,
        "confirm_locked": True,
    }


def start_oneclick(pid: str) -> dict[str, Any]:
    save_combo(pid, {"mode": "oneclick"})
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("script"):
        proj.write_plan_and_script(pid)
        log_op(project_id=pid, action="一键生成", reason="还没有剧本，先写出策划和稿，停在确认剧本", target="编剧台")
    else:
        log_op(project_id=pid, action="一键生成", reason="已接到现有调度。确认点不停。", target="主工作台")
    write_handoff_index(pid)
    return workspace_view(pid)


def start_custom(pid: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    body = body or {}
    if body.get("flow_id"):
        flow = next((item for item in load_flows() if str(item.get("id")) == str(body.get("flow_id"))), None)
        if flow:
            body = {**flow, **body, "enabled": body.get("enabled") or flow.get("enabled")}
    save_combo(pid, {**body, "mode": "custom"})
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("script"):
        proj.write_plan_and_script(pid)
    log_op(project_id=pid, action="自定义组合", reason="勾选结果已交给调度器。确认点和质检不能关。", target="能力库")
    write_handoff_index(pid)
    return workspace_view(pid)


def capability_library() -> dict[str, Any]:
    data = scan_capabilities()
    items = list(data.get("items") or [])
    grouped: dict[str, list[dict[str, Any]]] = {}
    station_map = {
        "writer": "编剧台",
        "character-3d": "三维资产台",
        "storyboard": "分镜台",
        "dispatch": "画面生成台",
        "voice": "配音字幕台",
        "vision": "画面生成台",
        "director-presets": "导演拍摄台",
        "anti-crash": "导演拍摄台",
        "style-templates": "数字资产台",
        "hyperframes": "画面生成台",
        "jianying-draft": "导出台",
        "command-api": "主工作台",
    }
    for item in items:
        item = dict(item)
        item["station"] = station_map.get(str(item.get("id")), "能力库")
        item["locked"] = str(item.get("id")) in LOCKED_CAPABILITIES
        grouped.setdefault(item["station"], []).append(item)
    return {
        "items": items,
        "grouped": grouped,
        "reserved": RESERVED_ROUTES,
        "locked": sorted(LOCKED_CAPABILITIES),
        "flows": load_flows(),
        "qc_locked": True,
        "confirm_locked": True,
    }
