from __future__ import annotations

import base64
import json
import uuid
from pathlib import Path
from typing import Any

from app.db import delete_trash, list_trash, log_op, move_project_to_trash, now, restore_project_from_trash
from app.paths import DATA, OUTPUTS, PROJECTS
from app.runtime_ctx import current_account
from pipeline import flows
from pipeline import project as proj
from pipeline.capabilities import scan_capabilities
from pipeline.cost import cost_limit_value, cost_warning_reached

LOCKED_CAPABILITIES = {
    "vision",
    "anti-crash",
    "command-api",
}

STATIONS: list[dict[str, Any]] = flows.STATIONS

HANDOFF_FILES = [
    ("策划.md", "编剧台"),
    ("剧本.md", "编剧台"),
    ("视觉设定.md", "数字资产台 / 导演拍摄台"),
    ("分镜.md", "分镜台"),
    ("分镜.json", "分镜台"),
    ("图片提示词.md", "分镜台 / 数字资产台"),
    ("视频提示词.md", "分镜台 / 数字资产台"),
    ("镜头任务.json", "画面生成台"),
    ("预演.md", "预演台"),
    ("预演.json", "预演台"),
    ("画布.json", "画布台"),
    ("能力组合.json", "能力库"),
    ("调度记录.json", "主工作台"),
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
        "note": "ReelCue 原项目未接入；配乐音效已由千幕自带的上传混音替代，可在剪辑时间线台使用。",
    },
    {
        "id": "opencreator",
        "name": "多语言译制",
        "status": "预留",
        "note": "OpenCreator 原项目未接入；多语言字幕翻译和英文配音已由千幕自带功能替代，在配音字幕台使用。",
    },
    {
        "id": "musetalk",
        "name": "卡通对口型",
        "status": "预留",
        "note": "后补再试项，未接入本机运行时；没有测过动漫脸之前不写成已经适合。",
    },
    {
        "id": "manga-image-translator",
        "name": "已有漫画页换语言",
        "status": "预留",
        "note": "原项目未接入；海报/连环画/分镜画面文字换语言已由配音字幕台的本机 Pillow 重排替代，只做页面文字替换预览，不做完整 OCR 漫画重绘。",
    },
]


def station_by_id(station_id: str, kind: str = "promo", subtype: str = "") -> dict[str, Any]:
    return flows.station_for(kind, station_id, subtype)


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


DEFAULT_OPTIONS: dict[str, Any] = {
    "writer_skills": [],
    "writer_templates": [],
    "character_mode": "auto",
    "style_template_id": "",
    "director_preset": "",
    "director_borrow": "",
    "director_borrow_dims": [],
    "light_preset": "",
    "aesthetic_preset": "",
    "picture_route": "auto",
    "voice_name": "",
    "subtitle_style": "默认",
    "jianying": False,
    "previs": False,
    "platform_exports": [],
    "languages": [],
}


def _sanitize_options(raw: Any) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    options: dict[str, Any] = {}
    for key, default in DEFAULT_OPTIONS.items():
        value = source.get(key, default)
        if isinstance(default, list):
            if isinstance(value, str):
                value = [item.strip() for item in value.replace("，", ",").split(",") if item.strip()]
            options[key] = [str(item) for item in (value or []) if str(item).strip()] if isinstance(value, list) else []
        elif isinstance(default, bool):
            options[key] = bool(value)
        elif key == "character_mode":
            options[key] = str(value) if str(value) in {"auto", "3d", "2d", "skip"} else "auto"
        else:
            options[key] = str(value or "")
    if options["character_mode"] == "auto":
        options["character_mode"] = ""
    return options


def load_flows() -> list[dict[str, Any]]:
    from models.store import sanitize_model_overrides

    data = _read_json(_flows_path(), {"items": []})
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    result = []
    for item in items:
        row = dict(item)
        row["options"] = _sanitize_options(row.get("options"))
        row["model_overrides"] = sanitize_model_overrides(row.get("model_overrides") or {})
        row["disabled"] = [str(x) for x in (row.get("disabled") or []) if str(x).strip()]
        result.append(row)
    return result


def save_flow(body: dict[str, Any]) -> dict[str, Any]:
    from models.store import sanitize_model_overrides

    items = load_flows()
    flow_id = str(body.get("id") or uuid.uuid4().hex[:10])
    enabled = _sanitize_enabled(body.get("enabled") or [])
    item = {
        "id": flow_id,
        "name": str(body.get("name") or "未命名流程").strip() or "未命名流程",
        "kind": str(body.get("kind") or ""),
        "aspect": str(body.get("aspect") or ""),
        "mode": "custom",
        "enabled": enabled,
        "options": _sanitize_options(body.get("options")),
        "model_overrides": sanitize_model_overrides(body.get("model_overrides") or {}),
        "disabled": [str(x) for x in (body.get("disabled") or []) if str(x).strip()],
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


def _append_schedule(pid: str, action: str, reason: str, station: str = "") -> None:
    path = _folder(pid) / "调度记录.json"
    data = _read_json(path, {"items": []})
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        items = []
    items.insert(0, {"time": now(), "action": action, "reason": reason, "station": station})
    items = items[:200]
    _write_json(path, {"updated_at": now(), "items": items})


def load_combo(pid: str) -> dict[str, Any]:
    path = _folder(pid) / "能力组合.json"
    data = _read_json(
        path,
        {
            "mode": "oneclick",
            "enabled": [],
            "user_selected": [],
            "system_added": [],
            "flow_id": "",
            "flow_name": "",
            "locked": sorted(LOCKED_CAPABILITIES),
            "qc_locked": True,
            "confirm_locked": True,
        },
    )
    raw_enabled = data.get("enabled") or []
    data["enabled"] = _sanitize_enabled(raw_enabled)
    data.setdefault("user_selected", [item for item in raw_enabled if item not in LOCKED_CAPABILITIES])
    data.setdefault("system_added", [item for item in data["enabled"] if item not in raw_enabled])
    data["options"] = _sanitize_options(data.get("options"))
    data.setdefault("disabled", [])
    data.setdefault("unavailable", [])
    data["locked"] = sorted(LOCKED_CAPABILITIES)
    data["qc_locked"] = True
    data["confirm_locked"] = True
    return data


def _available_capability_ids() -> dict[str, dict[str, Any]]:
    data = scan_capabilities()
    return {str(item.get("id")): item for item in (data.get("items") or [])}


def save_combo(pid: str, body: dict[str, Any]) -> dict[str, Any]:
    path = _folder(pid) / "能力组合.json"
    _save_previous(path)
    current = load_combo(pid)
    mode = str(body.get("mode") or current.get("mode") or "oneclick")
    if mode not in {"oneclick", "custom"}:
        mode = "oneclick"
    raw_enabled = body.get("enabled") if "enabled" in body else current.get("enabled")
    raw_list = [str(item) for item in (raw_enabled or []) if str(item).strip()]
    user_selected = []
    for item in raw_list:
        if item not in user_selected:
            user_selected.append(item)
    enabled = _sanitize_enabled(raw_list)
    system_added = [item for item in LOCKED_CAPABILITIES if item not in user_selected]
    known = _available_capability_ids()
    disabled = [str(x) for x in (body.get("disabled") or current.get("disabled") or []) if str(x).strip()]
    unavailable = [item for item in enabled if item not in known]
    explicit_options = body.get("options") is not None
    options = _sanitize_options(body.get("options") if explicit_options else current.get("options"))
    if mode == "oneclick" and not explicit_options:
        options = _sanitize_options({})
    combo = {
        "mode": mode,
        "enabled": enabled,
        "user_selected": user_selected,
        "system_added": sorted(system_added),
        "disabled": disabled,
        "unavailable": unavailable,
        "options": options,
        "flow_id": str(body.get("flow_id") or current.get("flow_id") or ""),
        "flow_name": str(body.get("flow_name") or current.get("flow_name") or ""),
        "updated_at": now(),
        "locked": sorted(LOCKED_CAPABILITIES),
        "qc_locked": True,
        "confirm_locked": True,
        "note": "确认点、看图校对和防翻车纪律不能关闭。未勾选的环节由系统按默认规则补齐。",
    }
    _write_json(path, combo)
    reason = f"模式 {mode}；用户勾选 {', '.join(user_selected) or '无'}；系统补齐 {', '.join(combo['system_added']) or '无'}"
    log_op(project_id=pid, action="保存能力组合", reason=reason, target="能力库")
    _append_schedule(pid, "保存能力组合", reason, "能力库")
    write_handoff_index(pid)
    return combo


def combo_brief(pid: str) -> str:
    combo = load_combo(pid)
    data = scan_capabilities()
    names = {str(item.get("id")): str(item.get("name") or item.get("id")) for item in data.get("items") or []}

    def show(items: list[str]) -> str:
        return "、".join(names.get(item, item) for item in items)

    must_on = "、".join(names.get(item, item) for item in sorted(LOCKED_CAPABILITIES))
    options = combo.get("options") or {}
    option_bits = []
    if options.get("writer_skills"):
        from pipeline.capabilities import skill_display_name

        option_bits.append("编剧技能 " + "、".join(skill_display_name(str(item)) for item in options["writer_skills"]))
    if options.get("writer_templates"):
        option_bits.append("参考模板 " + "、".join(options["writer_templates"]))
    if options.get("character_mode"):
        mode_text = {"3d": "角色三维", "2d": "二维定妆", "skip": "跳过定妆"}.get(options["character_mode"], options["character_mode"])
        option_bits.append(f"定妆 {mode_text}")
    if options.get("style_template_id"):
        option_bits.append("风格模板 " + options["style_template_id"])
    if options.get("director_preset"):
        option_bits.append("导演预设 " + options["director_preset"])
    if options.get("light_preset"):
        option_bits.append("布光 " + options["light_preset"])
    if options.get("aesthetic_preset"):
        option_bits.append("美学 " + options["aesthetic_preset"])
    if options.get("subtitle_style"):
        option_bits.append("字幕样式 " + options["subtitle_style"])
    if options.get("jianying"):
        option_bits.append("同时导出剪映草稿")
    if options.get("previs"):
        option_bits.append("先写预演")
    if options.get("languages"):
        option_bits.append("多语言 " + "、".join(options["languages"]))
    if options.get("platform_exports"):
        option_bits.append("平台规格 " + "、".join(options["platform_exports"]))
    extra = f"细项：{'；'.join(option_bits)}。" if option_bits else ""
    if str(combo.get("mode")) == "custom":
        chosen = [item for item in combo.get("user_selected") or [] if item not in LOCKED_CAPABILITIES]
        added = [
            item
            for item in combo.get("enabled") or []
            if item not in LOCKED_CAPABILITIES and item not in chosen
        ]
        flow = f"「{combo.get('flow_name')}」" if combo.get("flow_name") else ""
        return (
            f"按自定义组合{flow}执行：你选了 {show(chosen) or '系统默认'}；"
            f"系统补齐 {show(added) or '无'}；{extra}必开且不能关：{must_on}、各确认点。"
        )
    return f"按一键生成默认组合执行：由系统按调度规则选择能力；必开且不能关：{must_on}、各确认点。"


def combo_options(pid: str) -> dict[str, Any]:
    return _sanitize_options(load_combo(pid).get("options"))


def apply_combo_to_payload(pid: str) -> dict[str, Any]:
    """把自定义组合里的细项写进作品，不跳过任何确认点。"""
    row = proj._payload(pid)
    payload = dict(row.get("payload") or {})
    kind = str(row.get("kind") or "promo")
    options = combo_options(pid)
    payload["combo_options"] = options
    changed = False
    for key in ("director_preset", "director_borrow", "light_preset", "aesthetic_preset"):
        value = str(options.get(key) or "")
        if value and not payload.get(key) and not payload.get("storyboard"):
            payload[key] = value
            changed = True
    dims = options.get("director_borrow_dims") or []
    if dims and not payload.get("director_borrow_dims") and not payload.get("storyboard"):
        payload["director_borrow_dims"] = list(dims)[:2]
        changed = True
    template_id = str(options.get("style_template_id") or "")
    if template_id and not payload.get("storyboard"):
        try:
            from pipeline.style_templates import get_template

            item = get_template(template_id)
            payload["style_template_id"] = template_id
            payload["style_template_title"] = item.get("titleZh") or item.get("title") or template_id
            prompt = item.get("promptZh") or item.get("prompt") or ""
            if prompt:
                payload["style_prompt"] = prompt
                changed = True
        except Exception:  # noqa: BLE001
            payload["style_template_note"] = f"风格模板 {template_id} 没有找到，沿用原有风格。"
    if options.get("subtitle_style"):
        payload["subtitle_style"] = str(options["subtitle_style"])
    if options.get("voice_name"):
        payload["voice_name"] = str(options["voice_name"])
    if options.get("platform_exports"):
        payload["platform_wanted"] = list(options["platform_exports"])
    if options.get("languages"):
        payload["languages_wanted"] = list(options["languages"])
    if changed and not payload.get("storyboard"):
        from pipeline.director_presets import apply_lock_to_payload, write_visual_bible

        apply_lock_to_payload(payload, kind, payload)
        write_visual_bible(_folder(pid), payload, kind)
    updated = proj._persist(row, payload, str(row.get("step") or "input"), str(row.get("status") or "起草"))
    if options and any(options.values()):
        reason = f"组合细项：{json.dumps(options, ensure_ascii=False)}"
        log_op(project_id=pid, action="按组合写入细项", reason=reason[:400], target="能力库")
        _append_schedule(pid, "按组合写入细项", reason[:200], "能力库")
    return updated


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
    assets = payload.get("locked_assets") or payload.get("assets") or []
    asset_kinds = {"character": "角色", "scene": "场景", "prop": "道具"}
    asset_index = 0
    for row in assets if isinstance(assets, list) else []:
        if not isinstance(row, dict):
            continue
        asset_id = str(row.get("id") or row.get("name") or f"asset-{asset_index}")
        kind = asset_kinds.get(str(row.get("kind") or ""), str(row.get("kind") or "资产"))
        node_id = f"asset-{asset_index}"
        nodes.append(
            {
                "id": node_id,
                "type": "default",
                "position": {"x": 40, "y": 240 + asset_index * 80},
                "data": {
                    "label": f"{kind} · {row.get('name') or row.get('desc') or asset_id}",
                    "kind": str(row.get("kind") or "asset"),
                    "kindLabel": kind,
                    "asset_id": asset_id,
                },
            }
        )
        edges.append({"id": f"e-{node_id}-sb", "source": node_id, "target": "cap-storyboard"})
        asset_index += 1
    if asset_index == 0 and (payload.get("character") or {}).get("look_file"):
        nodes.append(
            {
                "id": "asset-character-look",
                "type": "default",
                "position": {"x": 40, "y": 240},
                "data": {"label": "角色定妆", "kind": "character", "kindLabel": "角色", "asset_id": "character-look"},
            }
        )
        edges.append({"id": "e-asset-character-sb", "source": "asset-character-look", "target": "cap-storyboard"})
        asset_index = 1
    if payload.get("voice_locked") or payload.get("voice_preview_done"):
        nodes.append(
            {
                "id": "node-voice",
                "type": "default",
                "position": {"x": 520, "y": 220},
                "data": {"label": "配音", "kind": "voice", "kindLabel": "配音"},
            }
        )
        edges.append({"id": "e-gen-voice", "source": "cap-generate", "target": "node-voice"})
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


def canvas_rerun(pid: str, shot_ids: list[str] | None = None, text: str = "") -> dict[str, Any]:
    ids = []
    for item in shot_ids or []:
        value = str(item).strip()
        if value and value not in ids:
            ids.append(value)
    if not ids:
        raise RuntimeError("先在画布上选中要重跑的镜头节点")
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("preview_confirmed"):
        raise RuntimeError("预览还没有确认，不能整组重跑镜头。确认预览后再重跑。")
    note = str(text or "").strip() or "按当前镜头提示词重跑"
    done: list[str] = []
    errors: list[str] = []
    for shot_id in ids:
        try:
            proj.redraw_shot(pid, shot_id, note)
            done.append(shot_id)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{shot_id}：{exc}")
    log_op(project_id=pid, action="画布整组重跑", reason=f"重跑 {', '.join(done) or '无'}；{note[:60]}", target="画布台")
    _append_schedule(pid, "画布整组重跑", f"镜头 {', '.join(ids)}；{note[:60]}", "画布台")
    return {"ok": not errors, "done": done, "errors": errors, "shot_ids": ids}


def previs_info(pid: str) -> dict[str, Any]:
    from pipeline.character3d import blender_executable

    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    exe = blender_executable()
    saved = _read_json(_folder(pid) / "预演.json", {})
    saved_shots = saved.get("shots") if isinstance(saved, dict) else []
    saved_map = {str(item.get("id")): item for item in saved_shots or [] if isinstance(item, dict)}
    shots = []
    for shot in payload.get("storyboard") or []:
        shot_id = str(shot.get("id") or "")
        saved_shot = saved_map.get(shot_id) or {}
        shots.append(
            {
                "id": shot_id,
                "duration": shot.get("duration") or 0,
                "visual": str(shot.get("visual") or ""),
                "camera": str(shot.get("camera") or ""),
                "blocking": str(shot.get("blocking") or shot.get("director_note") or "站位与走位沿用分镜描述。"),
                "frame": saved_shot.get("frame") or shot.get("previs_frame") or "",
            }
        )
    stamp = str(view.get("updated_at") or "").replace(" ", "").replace(":", "")
    account = str(view.get("account") or current_account())
    media = f"/media/projects/{account}/{pid}"
    for shot in shots:
        if shot.get("frame"):
            shot["frame_url"] = f"{media}/{shot['frame']}?t={stamp}"
    blender_frames = saved.get("blender_frames") if isinstance(saved, dict) else []
    frames_urls = [f"{media}/{rel}?t={stamp}" for rel in (blender_frames or [])]
    return {
        "available": bool(exe),
        "blender": str(exe) if exe else "",
        "note": "" if exe else "没有检测到 Blender，预演台用平面白模帧展示分镜、走位和机位；实际制作改用二维定妆、连戏锁和分镜试看。",
        "fallback": "没有 Blender 或三维失败时，改用二维定妆、连戏锁和分镜试看，不中断作品。",
        "shots": shots,
        "saved": bool(isinstance(saved, dict) and saved.get("shots")),
        "file": "预演.json",
        "blender_frames": frames_urls,
    }


def write_previs(pid: str) -> dict[str, Any]:
    from pipeline.previs import build_previs

    build_previs(pid)
    return workspace_view(pid, "previs")


def save_assets(pid: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    from pipeline.studio_extra import save_assets as _save

    result = _save(pid, items)
    write_handoff_index(pid)
    return result


def update_timeline(pid: str, shots: list[dict[str, Any]], cues: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    from pipeline.studio_extra import update_timeline as _update

    _update(pid, shots, cues)
    write_handoff_index(pid)
    return workspace_view(pid, "timeline")


def canvas_assist_apply(pid: str, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    canvas = load_canvas(pid)
    merged_nodes = list(canvas.get("nodes") or [])
    existing_ids = {str(node.get("id")) for node in merged_nodes if isinstance(node, dict)}
    for node in nodes or []:
        if isinstance(node, dict) and str(node.get("id")) not in existing_ids:
            merged_nodes.append(node)
    merged_edges = list(canvas.get("edges") or [])
    for edge in edges or []:
        if isinstance(edge, dict):
            merged_edges.append(edge)
    return save_canvas(pid, {"nodes": merged_nodes, "edges": merged_edges})


def canvas_assist(pid: str, text: str) -> dict[str, Any]:
    from pipeline.studio_extra import canvas_assist as _assist

    return _assist(pid, text)


def export_platforms(pid: str, platforms: list[str] | None = None) -> dict[str, Any]:
    from pipeline.studio_extra import export_platforms as _export

    result = _export(pid, platforms)
    write_handoff_index(pid)
    return result


def voices_payload() -> dict[str, Any]:
    from pipeline.voice import list_voices

    return {
        "items": [
            {
                "name": item.get("name"),
                "prompt_text": item.get("prompt_text"),
                "language": item.get("language") or "zh",
                "file": Path(str(item.get("wav") or "")).name,
            }
            for item in list_voices()
        ],
        "languages": ["zh", "en", "ja", "ko", "yue"],
    }


def add_voice(name: str, prompt_text: str, data: str, language: str = "") -> dict[str, Any]:
    from pipeline.voice import add_voice as _add

    _add(name, prompt_text, data, language=language)
    return voices_payload()


def delete_voice(name: str) -> dict[str, Any]:
    from pipeline.voice import delete_voice as _delete

    _delete(name)
    return voices_payload()


def audio_assets(pid: str) -> dict[str, Any]:
    from pipeline.studio_extra import list_audio_assets

    proj.project_view(pid)
    sfx = (proj.project_view(pid).get("payload") or {}).get("sfx") or []
    return {"items": list_audio_assets(pid), "sfx": sfx}


def save_audio_asset(pid: str, kind: str, name: str, data: str) -> dict[str, Any]:
    from pipeline.studio_extra import save_audio_asset as _save

    return _save(pid, kind, name, data)


def delete_audio_asset(pid: str, kind: str, name: str) -> dict[str, Any]:
    from pipeline.studio_extra import delete_audio_asset as _delete

    return _delete(pid, kind, name)


def save_sfx_cues(pid: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    from pipeline.studio_extra import save_sfx_cues as _save

    return _save(pid, items)


def dub_multilang(pid: str, languages: list[str]) -> dict[str, Any]:
    from pipeline.studio_extra import dub_multilang as _dub

    result = _dub(pid, languages)
    write_handoff_index(pid)
    return result


def build_three_showcase(pid: str) -> dict[str, Any]:
    from pipeline.studio_extra import build_three_showcase as _build

    result = _build(pid)
    write_handoff_index(pid)
    return result


def translate_subtitles(pid: str, languages: list[str]) -> dict[str, Any]:
    from pipeline.studio_extra import translate_subtitles as _translate

    saved = _translate(pid, languages)
    write_handoff_index(pid)
    return workspace_view(pid, "voice")


def translate_onscreen_texts(pid: str, languages: list[str]) -> dict[str, Any]:
    from pipeline.studio_extra import translate_onscreen_texts as _translate_onscreen

    saved = _translate_onscreen(pid, languages)
    write_handoff_index(pid)
    return workspace_view(pid, "voice")


def preview_multilang_voice(pid: str, languages: list[str]) -> dict[str, Any]:
    from pipeline.studio_extra import preview_multilang_voice as _preview

    result = _preview(pid, languages)
    write_handoff_index(pid)
    return {"previews": result.get("previews") or {}, "errors": result.get("errors") or {}, "workspace": workspace_view(pid, "voice")}


def lock_multilang_voice(pid: str, languages: list[str]) -> dict[str, Any]:
    from pipeline.studio_extra import lock_multilang_voice as _lock

    result = _lock(pid, languages)
    write_handoff_index(pid)
    return {"locked": result.get("locked") or {}, "workspace": workspace_view(pid, "voice")}


def _run_line_task(pid: str, task: str, languages: list[str] | None = None, progress: Any = None) -> str:
    note = progress or (lambda value, message="": None)
    if task == "previs":
        note(10, "按分镜生成白模预演帧")
        from pipeline.previs import build_previs

        record = build_previs(pid)
        return f"白模预演已完成，共 {len(record.get('shots') or [])} 个镜头"
    if task == "three-showcase":
        note(10, "生成 3D 展示视图")
        result = build_three_showcase(pid)
        return f"3D 展示视图已生成 {len((result.get('three_showcase') or {}).get('frames') or [])} 张"
    if task == "character-looks":
        note(15, "角色定妆与三维渲染")
        proj.prepare_character_looks(pid)
        return "角色定妆步骤已完成，请查看头部或全身渲染图"
    if task == "multilang":
        note(10, "翻译字幕")
        translate_subtitles(pid, languages or [])
        return f"多语言字幕已翻译 {len(languages or [])} 种"
    if task == "multilang-dub":
        note(10, "生成外语配音版")
        result = dub_multilang(pid, languages or [])
        errors = result.get("errors") or {}
        if errors:
            raise RuntimeError("；".join(f"{k}：{v}" for k, v in errors.items()))
        return f"外语配音版已生成 {len(languages or [])} 种"
    raise RuntimeError("未知的线路任务")


def submit_line(pid: str, task: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    from pipeline import lines

    proj.project_view(pid)
    body = body or {}
    languages = [str(item).strip() for item in (body.get("languages") or []) if str(item).strip()]
    if task in {"multilang", "multilang-dub"} and not languages:
        raise RuntimeError("请先选择语言")
    if task == "multilang-dub":
        payload = proj.project_view(pid).get("payload") or {}
        locked = payload.get("multilang_voice_locked") or {}
        missing = [lang for lang in languages if lang not in locked]
        if missing:
            raise RuntimeError("这些语言还没有试听并锁定外语配音：" + "、".join(missing))
    if task == "three-showcase":
        payload = proj.project_view(pid).get("payload") or {}
        if not payload.get("script_confirmed"):
            raise RuntimeError("请先确认剧本，再做 3D 生成。确认点不能跳过。")

    def runner(progress: Any) -> str:
        return _run_line_task(pid, task, languages, progress)

    line = lines.submit(pid, task, runner)
    log_op(project_id=pid, action="提交后台线路", reason=f"{line.get('label')}：{line.get('status')}", target="主工作台")
    return {"line": line, "lines": lines.project_lines(pid)}


def cancel_line(line_id: str) -> dict[str, Any]:
    from pipeline import lines

    line = lines.cancel(line_id)
    return {"line": line, "lines": lines.project_lines(str(line.get("project_id") or ""))}


def apply_combo_to_project(pid: str) -> dict[str, Any]:
    apply_combo_to_payload(pid)
    return workspace_view(pid)


def upload_character_look(pid: str, image: str) -> dict[str, Any]:
    raw = str(image or "").strip()
    if not raw:
        raise RuntimeError("请先选择定妆图")
    if "," in raw and raw.lower().startswith("data:"):
        header, raw = raw.split(",", 1)
        suffix = ".png" if "png" in header.lower() else ".jpg"
    else:
        suffix = ".png"
    try:
        data = base64.b64decode(raw, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("定妆图数据读不出来") from exc
    if len(data) < 64:
        raise RuntimeError("定妆图内容不完整")
    folder = _folder(pid)
    target_dir = folder / "角色"
    target_dir.mkdir(parents=True, exist_ok=True)
    uploaded = target_dir / f"上传定妆{suffix}"
    uploaded.write_bytes(data)
    row = proj.project_view(pid)
    payload = row.get("payload") or {}
    if not payload.get("script_confirmed"):
        raise RuntimeError("剧本还没有确认，还不能做角色定妆")
    proj.prepare_character_looks(pid, look_path=str(uploaded))
    log_op(project_id=pid, action="上传定妆图", reason="用户在三维资产台手动上传定妆图", target="角色")
    return proj.project_view(pid)


def apply_director_to_shot(pid: str, shot_id: str) -> dict[str, Any]:
    from pipeline.director_presets import baseline_for, lock_visible_text

    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    shots = [dict(item) for item in (payload.get("storyboard") or [])]
    shot = next((item for item in shots if str(item.get("id")) == str(shot_id)), None)
    if not shot:
        raise RuntimeError("找不到这个镜头")
    lock = payload.get("director_lock") or {}
    visible = lock_visible_text(lock)
    source = str(lock.get("primary_name") or lock.get("source") or "")
    if not visible:
        base = baseline_for(str(view.get("kind") or "promo"))
        visible = str(base.get("visible") or "").strip()
        source = str(base.get("nameZh") or "作品类型基线")
    shot["director_note"] = visible or "按当前作品类型基线"
    shot["director_source"] = source or "作品类型基线"
    shot["director_primary"] = str(lock.get("primary_name") or lock.get("primary") or source or "作品类型基线")
    shot["director_lighting"] = str(lock.get("light_name") or "按基线")
    shot["director_aesthetic"] = str(lock.get("aesthetic_name") or "按基线")
    shot["director_camera"] = str((lock.get("camera") or {}).get("motion") or shot.get("camera") or "按分镜运镜")
    shot["director_updated_at"] = now()
    proj.replace_storyboard(pid, shots)
    log_op(project_id=pid, action="用导演预设润色本镜", reason=f"镜头 {shot_id} 写入导演预设、布光 {shot['director_lighting']}、美学 {shot['director_aesthetic']}", target="导演拍摄台")
    _append_schedule(pid, "用导演预设润色本镜", f"镜头 {shot_id}：{shot['director_primary']} / {shot['director_lighting']} / {shot['director_aesthetic']}", "导演拍摄台")
    return proj.project_view(pid)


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
    """按作品类型返回各自的步骤条与完成状态。"""
    kind = str(view.get("kind") or "promo")
    subtype = str(view.get("subtype") or "")
    key = flows.normalize_kind(kind, subtype)
    payload = view.get("payload") or {}
    files = view.get("files") or {}
    character = payload.get("character") or {}
    current_step = str(view.get("step") or "")
    script_done = bool(payload.get("script_confirmed"))
    preview_done = bool(payload.get("preview_confirmed"))
    film_done = bool(payload.get("film_confirmed"))

    def state(done: bool, current: bool, waiting: bool = False) -> str:
        if waiting:
            return "waiting"
        if done:
            return "done"
        if current:
            return "current"
        return "todo"

    statuses: dict[str, str] = {}
    if key == "graphic":
        script = str(payload.get("script") or "")
        preview_ready = bool(payload.get("preview_file") or files.get("preview") or payload.get("preview_confirmed"))
        picture_ready = bool(files.get("picture") or payload.get("picture_file") or payload.get("poster_files") or payload.get("existing_media"))
        film_ready = bool(
            payload.get("film_file")
            or payload.get("poster_files")
            or (payload.get("comic_pages") or {}).get("pages")
            or files.get("film")
        )
        export_ready = bool(files.get("export") or files.get("sample") or payload.get("export_file") or payload.get("sample_file"))
        script_id = "scriptComic" if subtype == "连环画" else "scriptCopy"
        statuses.update(
            {
                "start": state(bool(payload.get("plan") or script), current_step == "input"),
                script_id: state(script_done, not script_done and bool(script), bool(script) and not script_done),
                "previewImage": state(preview_ready, script_done and not preview_ready, bool(payload.get("preview_file")) and not preview_done),
                "confirmPreviewImage": state(preview_done, preview_ready and not preview_done, bool(payload.get("preview_file")) and not preview_done),
                "generateImage": state(picture_ready, preview_done and not picture_ready),
                "confirmImage": state(film_done, film_ready and not film_done, film_ready and not film_done),
                "export": state(export_ready, film_done and not export_ready),
            }
        )
    elif key == "three":
        info = payload.get("character") or {}
        model_ready = bool(
            info.get("model_file")
            or info.get("head_confirmed") and info.get("body_confirmed")
            or payload.get("three_showcase")
            or payload.get("model_showcase")
            or payload.get("existing_media")
        )
        preview_ready = bool(payload.get("three_showcase") or payload.get("preview_file") or preview_done)
        statuses.update(
            {
                "start": state(bool(payload.get("plan") or payload.get("script")), current_step == "input"),
                "scriptAsset": state(script_done, not script_done and bool(payload.get("script")), bool(payload.get("script")) and not script_done),
                "assetBuild": state(model_ready, script_done and not model_ready, bool(info.get("head_ready") and not info.get("head_confirmed")) or bool(info.get("body_ready") and not info.get("body_confirmed"))),
                "preview3d": state(preview_ready, script_done and not preview_ready),
                "confirmPreview3d": state(preview_done, preview_ready and not preview_done, preview_ready and not preview_done),
                "confirmAsset": state(film_done, model_ready and not film_done, model_ready and not film_done),
                "export": state(bool(files.get("export") or files.get("sample") or payload.get("export_file") or payload.get("sample_file")), film_done and not (files.get("export") or files.get("sample"))),
            }
        )
    else:
        needed = bool(character.get("needed")) or key in {"drama", "anime"}
        ready_3d = (not needed) or character.get("mode") in {"2d", "skip"} or (
            character.get("head_confirmed") and character.get("body_confirmed")
        )
        statuses.update(
            {
                "start": state(bool(payload.get("plan") or payload.get("script")), current_step == "input"),
                "script": state(script_done, not script_done and bool(payload.get("script")), bool(payload.get("script")) and not script_done),
                "character": state(bool(ready_3d and script_done), script_done and not ready_3d, bool(character.get("head_ready") and not character.get("head_confirmed")) or bool(character.get("body_ready") and not character.get("body_confirmed"))),
                "storyboard": state(preview_done, script_done and bool(ready_3d) and not preview_done),
                "preview": state(preview_done, bool(files.get("preview")) and not preview_done, bool(files.get("preview")) and not preview_done),
                "generate": state(bool(files.get("picture") or payload.get("existing_media")), preview_done and not files.get("picture")),
                "voice": state(bool(payload.get("voice_locked") or payload.get("subtitles_burned")), bool(files.get("picture")) and not payload.get("voice_locked") and not payload.get("subtitles_burned"), bool(payload.get("voice_preview_done")) and not payload.get("voice_locked")),
                "proofread": state(bool(payload.get("proofread_done")), bool(payload.get("subtitles_ready")) and not payload.get("proofread_done"), bool(payload.get("subtitles_ready")) and not payload.get("proofread_done")),
                "film": state(film_done, bool(files.get("film")) and not film_done, bool(files.get("film")) and not film_done),
                "export": state(bool(files.get("export") or files.get("sample")), film_done and not files.get("export")),
            }
        )
    items: list[dict[str, Any]] = []
    for step in flows.steps_for(kind, subtype):
        items.append(
            {
                "id": step["id"],
                "name": step["name"],
                "station": step["station"],
                "status": statuses.get(step["id"], "todo"),
            }
        )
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
        try:
            from pipeline.motion_prompt import shot_video_hint

            hint = shot_video_hint(shot)
            if hint:
                video_lines.append(hint)
        except Exception:  # noqa: BLE001
            pass
        video_lines.append("")
    if payload.get("storyboard"):
        (folder / "图片提示词.md").write_text("\n".join(image_lines), encoding="utf-8")
        (folder / "视频提示词.md").write_text("\n".join(video_lines), encoding="utf-8")


def write_handoff_index(pid: str) -> dict[str, Any]:
    from urllib.parse import quote

    folder = _folder(pid)
    account = proj.project_account(pid)
    files = []
    for name, writer in HANDOFF_FILES:
        path = folder / name
        exists = path.exists()
        files.append(
            {
                "name": name,
                "writer": writer,
                "exists": exists,
                "updated_at": path.stat().st_mtime if exists else 0,
                "url": f"/media/projects/{account}/{pid}/{quote(name)}" if exists else "",
            }
        )
    view_kind = str(proj.get_project(pid).get("kind") or "promo") if proj.get_project(pid) else "promo"
    view_subtype = str((proj.get_project(pid) or {}).get("subtype") or "") if proj.get_project(pid) else ""
    index = {"project_id": pid, "updated_at": now(), "files": files, "stations": flows.stations_for(view_kind, view_subtype)}
    _write_json(folder / "交接.json", index)
    lines = ["# 交接", "", f"更新时间：{index['updated_at']}", ""]
    for item in files:
        mark = "已有" if item["exists"] else "未写"
        lines.append(f"- {item['name']} · {item['writer']} · {mark}")
    (folder / "交接.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return index


def _audio_assets_view(pid: str) -> dict[str, Any]:
    from pipeline.studio_extra import list_audio_assets

    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    stamp = str(view.get("updated_at") or "").replace(" ", "").replace(":", "")
    account = str(view.get("account") or current_account())
    media = f"/media/projects/{account}/{pid}"
    items = []
    for item in list_audio_assets(pid):
        row = dict(item)
        row["url"] = f"{media}/{row['file']}?t={stamp}"
        items.append(row)
    return {"items": items, "sfx": payload.get("sfx") or []}


def send_next(pid: str, station_id: str) -> dict[str, Any]:
    row = proj.get_project(pid) or {}
    kind = str(row.get("kind") or "promo")
    subtype = str(row.get("subtype") or "")
    station = station_by_id(station_id, kind, subtype)
    if station_id in {"storyboard", "assets", "generate"}:
        write_shot_prompts(pid)
    write_handoff_index(pid)
    log_op(project_id=pid, action="送入下一步", reason=f"从{station['name']}送出", target=station.get("next") or "主工作台")
    _append_schedule(pid, "送入下一步", f"从{station['name']}送出", station.get("next") or "home")
    return workspace_view(pid, station_id)


def _units_view(pid: str) -> dict[str, Any]:
    from pipeline.units import ensure_units, units_view

    try:
        existing = proj.project_view(pid).get("payload") or {}
        if not existing.get("units"):
            payload = ensure_units(pid)
            if payload.get("units"):
                project_view = proj.project_view(pid)
        return units_view(pid)
    except Exception:  # noqa: BLE001
        return {"enabled": False, "items": []}


def _lines_view(pid: str) -> list[dict[str, Any]]:
    from pipeline import lines

    return lines.project_lines(pid)


def lines_for(pid: str) -> list[dict[str, Any]]:
    proj.project_view(pid)
    return _lines_view(pid)


def workspace_view(pid: str, station_id: str = "home") -> dict[str, Any]:
    view = proj.project_view(pid)
    write_handoff_index(pid)
    payload = view.get("payload") or {}
    combo = load_combo(pid)
    canvas = load_canvas(pid)
    from app.disk import disk_status

    kind = str(view.get("kind") or "promo")
    subtype = str(view.get("subtype") or "")
    stations = flows.stations_for(kind, subtype)
    station = station_by_id(station_id, kind, subtype)
    return {
        "project": view,
        "station": station,
        "stations": stations,
        "steps": _steps(view),
        "handoff": write_handoff_index(pid),
        "assets": _assets_list(pid, view),
        "thumbs": _shot_thumbs(pid, view),
        "canvas": canvas,
        "combo": combo,
        "flows": load_flows(),
        "capabilities": scan_capabilities(),
        "reserved": RESERVED_ROUTES,
        "previs": previs_info(pid),
        "three_showcase": payload.get("three_showcase") or {},
        "model_showcase": payload.get("model_showcase") or {},
        "model_overrides": payload.get("model_overrides") or {},
        "audio_assets": _audio_assets_view(pid),
        "schedule": (_read_json(_folder(pid) / "调度记录.json", {"items": []}).get("items") or [])[:20],
        "lines": _lines_view(pid),
        "units": _units_view(pid),
        "disk": disk_status(),
        "cost_limit": cost_limit_value(),
        "cost_warning": str(payload.get("cost_warning") or (cost_warning_reached(pid)[1] if pid else "")),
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


def save_model_overrides(pid: str, overrides: dict[str, Any] | None = None, save_as_default: bool = False) -> dict[str, Any]:
    """保存本作品的模型覆盖（一键生成 / 自定义时选的模型）；不影响全局默认，除非明确要求写回全局默认。"""
    from models.store import sanitize_model_overrides, save_stage_models

    row = proj._payload(pid)
    payload = row["payload"]
    clean = sanitize_model_overrides(overrides or {})
    if save_as_default and clean:
        selected = {
            cap: {"preview": v.get("preview") or "", "final": v.get("final") or ""}
            for cap, v in clean.items()
            if v.get("preview") or v.get("final")
        }
        if selected:
            save_stage_models(selected)
    payload["model_overrides"] = clean
    proj._persist(row, payload, row.get("step") or "input", row.get("status") or "")
    reason = "、".join(f"{cap}({v.get('preview') or '-'}/{v.get('final') or '-'})" for cap, v in clean.items()) or "清空（全部使用全局默认）"
    log_op(project_id=pid, action="设置本次模型", reason=reason[:300], target="模型选择")
    _append_schedule(pid, "设置本次模型", reason[:200], "模型选择")
    if save_as_default and clean:
        log_op(project_id=pid, action="保存为全局默认模型", reason=reason[:300], target="默认模型设置")
    return workspace_view(pid, "home")


def start_oneclick(pid: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    if overrides is not None:
        from models.store import sanitize_model_overrides

        row_now = proj._payload(pid)
        payload_now = row_now["payload"]
        payload_now["model_overrides"] = sanitize_model_overrides(overrides)
        proj._persist(row_now, payload_now, row_now.get("step") or "input", row_now.get("status") or "")
    save_combo(pid, {"mode": "oneclick"})
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("script"):
        proj.write_plan_and_script(pid)
        log_op(project_id=pid, action="一键生成", reason="还没有剧本，先写出策划和稿，停在确认剧本", target="编剧台")
        _append_schedule(pid, "一键生成", "先写出策划和稿，停在确认剧本", "编剧台")
        write_handoff_index(pid)
        return workspace_view(pid)
    if not payload.get("script_confirmed"):
        log_op(project_id=pid, action="一键生成", reason="剧本还没有确认，停在确认剧本。确认点不停。", target="编剧台")
        _append_schedule(pid, "一键生成", "剧本还没有确认，停在确认剧本", "编剧台")
        write_handoff_index(pid)
        return workspace_view(pid)
    from pipeline.agent import handle_message

    handle_message("就按这个做", pid, source="一键生成")
    _append_schedule(pid, "一键生成", "已交给现有调度自动往下做，确认点停下", "主工作台")
    write_handoff_index(pid)
    return workspace_view(pid)


def start_custom(pid: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    body = body or {}
    flow: dict[str, Any] | None = None
    if body.get("flow_id"):
        flow = next((item for item in load_flows() if str(item.get("id")) == str(body.get("flow_id"))), None)
        if flow:
            merged = dict(flow)
            merged.update({k: v for k, v in body.items() if v not in (None, "", [])})
            merged["enabled"] = body.get("enabled") or flow.get("enabled")
            if not body.get("options"):
                merged["options"] = flow.get("options") or {}
            merged["flow_name"] = body.get("flow_name") or flow.get("name") or ""
            body = merged
    combo = save_combo(pid, {**body, "mode": "custom"})
    # 不可用的能力不假装启用，写进记录并说明系统会改用备用做法。
    unavailable = list(combo.get("unavailable") or [])
    if unavailable:
        log_op(project_id=pid, action="组合里有不可用能力", reason=f"{', '.join(unavailable)} 改用备用做法", target="能力库")
    row = proj._payload(pid)
    if isinstance(body.get("model_overrides"), dict):
        from models.store import sanitize_model_overrides

        payload_now = row.get("payload") or {}
        payload_now["model_overrides"] = sanitize_model_overrides(body.get("model_overrides"))
        row = proj._persist(row, payload_now, row.get("step") or "script", row.get("status") or "待确认剧本")
    if combo.get("options") and combo.get("options", {}).get("character_mode") == "skip":
        payload_now = row.get("payload") or {}
        payload_now["character"] = {"needed": False, "mode": "skip", "ready_for_shots": True, "skip_note": "按自定义组合跳过角色定妆。"}
        row = proj._persist(row, payload_now, row.get("step") or "script", row.get("status") or "待确认剧本")
    if flow:
        kind = str(body.get("kind") or "").strip()
        if kind and kind != str(row.get("kind") or ""):
            payload_now = row.get("payload") or {}
            payload_now["kind"] = kind
            row = proj._persist(row, payload_now, row.get("step") or "script", row.get("status") or "待确认剧本")
        aspect = str(body.get("aspect") or "").strip()
        if aspect and aspect != str((row.get("payload") or {}).get("aspect") or ""):
            payload_now = row.get("payload") or {}
            payload_now["aspect"] = aspect
            row = proj._persist(row, payload_now, row.get("step") or "script", row.get("status") or "待确认剧本")
    if combo.get("options"):
        apply_combo_to_payload(pid)
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    if not payload.get("script"):
        proj.write_plan_and_script(pid)
    log_op(project_id=pid, action="自定义组合", reason="勾选结果已交给调度器。确认点和质检不能关。", target="能力库")
    _append_schedule(pid, "自定义组合", f"用户勾选 {', '.join(combo.get('user_selected') or []) or '无'}", "能力库")
    write_handoff_index(pid)
    return workspace_view(pid)


def purge_expired_trash() -> list[str]:
    """按设置里的回收站保留时长清理过期作品。0 表示不自动清理。"""
    from datetime import datetime, timedelta

    from models.store import load_settings

    try:
        days = int(load_settings().get("trash_retention_days") or 0)
    except (TypeError, ValueError):
        days = 30
    if days <= 0:
        return []
    cutoff = datetime.now() - timedelta(days=days)
    purged: list[str] = []
    for row in list_trash():
        raw = str(row.get("deleted_at") or "").strip()
        try:
            deleted = datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        if deleted < cutoff:
            try:
                trash_purge(str(row.get("id")))
                purged.append(str(row.get("id")))
            except Exception:  # noqa: BLE001
                continue
    return purged


def trash_list() -> list[dict[str, Any]]:
    purge_expired_trash()
    return list_trash()


def trash_move(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    account = str(view.get("account") or current_account())
    result = move_project_to_trash(pid)
    log_op(project_id=pid, account=account, action="移到回收站", reason="用户把作品移到回收站", target=str(view.get("name") or pid))
    return result


def _trash_owned(pid: str) -> bool:
    rows = list_trash()
    return any(str(row.get("id")) == str(pid) for row in rows)


def trash_restore(pid: str) -> dict[str, Any]:
    if not _trash_owned(pid):
        raise KeyError(pid)
    item = restore_project_from_trash(pid)
    log_op(project_id=pid, action="从回收站恢复", reason="用户把作品从回收站恢复", target=str(item.get("name") or pid))
    return {"id": pid, "name": item.get("name") or pid, "restored": True}


def trash_purge(pid: str) -> dict[str, Any]:
    rows = list_trash()
    item = next((row for row in rows if str(row.get("id")) == str(pid)), None)
    if not item:
        raise KeyError(pid)
    folder = PROJECTS / str(item.get("account") or "local") / pid
    if folder.exists():
        import shutil

        shutil.rmtree(folder, ignore_errors=True)
    from models.store import output_root

    out = output_root() / "local" / pid
    if out.exists():
        import shutil

        shutil.rmtree(out, ignore_errors=True)
    delete_trash(pid)
    return {"id": pid, "purged": True}


def capability_library() -> dict[str, Any]:
    from pipeline.character3d import blender_executable

    data = scan_capabilities()
    items = list(data.get("items") or [])
    grouped: dict[str, list[dict[str, Any]]] = {}
    station_names = {str(item["id"]): str(item["name"]) for item in STATIONS}
    blender_ok = bool(blender_executable())
    vision_models = list(data.get("vision_preview") or []) + list(data.get("vision_final") or [])
    vision_ok = any(bool(model.get("has_key")) for model in vision_models)
    enriched: list[dict[str, Any]] = []
    for item in items:
        row = dict(item)
        entry = str(row.get("entry") or "capabilities")
        row["station_id"] = entry
        row["station"] = station_names.get(entry, "能力库")
        row["locked"] = str(row.get("id")) in LOCKED_CAPABILITIES
        row["closable"] = bool(row.get("closable", True)) and not row["locked"]
        if row.get("id") == "character-3d" and not blender_ok:
            row["available"] = False
            row["unavailable_reason"] = "没有检测到 Blender，改用二维定妆和连戏锁"
        elif row.get("id") == "vision" and not vision_ok:
            row["available"] = False
            row["unavailable_reason"] = "没有配置能看图的模型，不做画面内容校对"
        elif row.get("status") != "可用":
            row["available"] = False
            row["unavailable_reason"] = row.get("unavailable_reason") or f"状态：{row.get('status')}"
        else:
            row["available"] = bool(row.get("available", True))
        enriched.append(row)
        grouped.setdefault(row["station"], []).append(row)
    fallback_map = {
        "cinetic": "先用现有 HyperFrames 画面包装；完整套件接通后再替换。",
        "lemo": "先用生图、分镜和默认风格路线。",
        "reelcue": "配乐音效先用现有配音与剪辑，接入不顺可跳过。",
        "opencreator": "多语言先用现有配音字幕台处理。",
        "musetalk": "角色口型先用现有角色定妆、连戏锁和分镜试看；不影响成片。",
        "manga-image-translator": "先用配音字幕台的「画面文字多语言重排」生成本机预览页。",
    }
    reserved = [
        {**item, "available": False, "closable": False, "fallback": fallback_map.get(str(item.get("id")), "先用现有能力替代。")}
        for item in RESERVED_ROUTES
    ]
    return {
        "items": enriched,
        "grouped": grouped,
        "reserved": reserved,
        "locked": sorted(LOCKED_CAPABILITIES),
        "flows": load_flows(),
        "writer_skills": [
            {
                "id": item["id"],
                "name": item.get("name") or item["id"],
                "can": item.get("can") or "",
                "group": "短剧创作" if str(item.get("id", "")).split("/")[0] == "drama-skills" else "编剧方法",
                "short_id": str(item.get("id", "")).split("/")[-1],
            }
            for item in enriched
            if item.get("kind") == "技能" and str(item.get("id", "")).split("/")[0] in {"drama-skills", "screenwriting-skills"}
        ],
        "qc_locked": True,
        "confirm_locked": True,
    }


def workspace_options() -> dict[str, Any]:
    from pipeline.character3d import blender_executable
    from pipeline.director_presets import public_index
    from pipeline.style_templates import list_templates
    from pipeline.studio_extra import LANG_NAMES, PLATFORM_SIZES
    from pipeline.voice import list_voices

    presets = public_index()
    templates: list[dict[str, Any]] = []
    try:
        data = list_templates(page=1, page_size=60)
        templates = [
            {"id": item.get("id"), "titleZh": item.get("titleZh") or item.get("title") or item.get("id"), "topic": item.get("topic"), "kind": item.get("kind")}
            for item in data.get("items") or []
        ]
    except Exception:  # noqa: BLE001
        templates = []
    voices = [{"name": item.get("name")} for item in list_voices()]
    return {
        "directors": presets.get("directors") or [],
        "lights": presets.get("lights") or [],
        "aesthetics": presets.get("aesthetics") or [],
        "dims": presets.get("dims") or [],
        "templates": templates,
        "voices": voices,
        "languages": LANG_NAMES,
        "platforms": list(PLATFORM_SIZES.keys()),
        "blender": bool(blender_executable()),
        "subtitle_styles": ["默认", "大号", "小号", "顶部", "文艺", "旁白"],
        "picture_routes": [
            {"id": "auto", "name": "按系统规则自动"},
            {"id": "hyperframes", "name": "先出静帧再包装（HyperFrames）"},
            {"id": "still", "name": "只出静帧，不做画面包装"},
        ],
    }
