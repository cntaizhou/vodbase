from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from app.db import (
    bump_habit,
    list_habits,
    list_ops,
    load_conversation,
    log_op,
    save_conversation,
)
from app.runtime_ctx import bind_call, bind_project, current_account, current_source, reset_call
from app.errors import user_message
from models.store import pick_models, provider_keys
from pipeline import project as proj
from pipeline.capabilities import capability_brief, named_capability_reply, scan_capabilities
from pipeline.runtime import (
    claim_run,
    clear_stop,
    is_running,
    mark_agent_thread,
    release_run,
    request_stop,
    run_status,
    stop_requested,
)
from writer.engine import call_writer, extract_json

WORKBENCH = "_workbench"
THREADS: dict[str, threading.Thread] = {}

KIND_WORDS = (
    ("社媒视频", "social", "自定义"),
    ("社交短片", "social", "自定义"),
    ("Social Media Video", "social", "自定义"),
    ("自拍Vlog", "social", "自拍Vlog"),
    ("时尚特写", "social", "时尚特写"),
    ("POV 互动", "social", "POV 互动"),
    ("连环画", "graphic", "连环画"),
    ("海报", "graphic", "海报"),
    ("平面作品", "graphic", "海报"),
    ("动画电影", "anime", "动画电影"),
    ("动画电视剧", "anime", "动画电视剧"),
    ("动画动漫", "anime", "动漫"),
    ("卡通", "anime", "卡通"),
    ("动漫", "anime", "动漫"),
    ("动画", "anime", "动漫"),
    ("3D 角色", "three", "3D 角色"),
    ("3D角色", "three", "3D 角色"),
    ("立体内容", "three", "3D 角色"),
    ("电影", "drama", "电影"),
    ("电视剧", "drama", "电视剧"),
    ("微短剧", "drama", "微短剧"),
    ("短剧", "drama", "微短剧"),
    ("宣传广告", "promo", "产品广告"),
    ("产品广告", "promo", "产品广告"),
    ("广告", "promo", "产品广告"),
)

HABIT_SKIP = {
    "能做什么",
    "有哪些功能",
    "能力清单",
    "会什么",
    "就按这个做",
    "按这个做",
    "开始做",
    "开始生成",
    "往下做",
    "继续做完",
    "确认",
    "确认剧本",
    "确认预览",
    "确认成片",
    "确认校对",
    "停",
    "停止",
    "继续",
    "习惯",
}
HABIT_NEED = ("纸面", "素面", "素净", "保持", "旁白", "字幕", "不要出字", "横屏", "竖屏", "不要加", "必须", "别出字", "空白纸", "不要出现", "不要印字")
HABIT_QUESTION = ("什么", "吗", "呢", "为什么", "怎么", "怎样", "如何", "附图", "看图", "说明画面", "画面里有", "只根据")


def is_production_habit(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    if len(compact) < 2:
        return False
    if compact in HABIT_SKIP or compact.startswith("确认") or compact.startswith("能做什么"):
        return False
    if any(word in compact for word in ("就按这个做", "按这个做", "能做什么")):
        return False
    if any(word in compact for word in HABIT_QUESTION):
        return False
    return any(word in compact for word in HABIT_NEED)


def wants_script_edit(text: str) -> bool:
    compact = (text or "").replace(" ", "")
    if not compact:
        return False
    edit_ask = any(
        word in compact
        for word in ("改成", "换成", "修改剧本", "改剧本", "改一下剧本", "请改剧本", "把剧本", "改稿", "重写剧本")
    )
    refuse_edit = any(word in compact for word in ("不要改", "别改", "不用改", "不要修改", "先不要改", "不必改"))
    look_only = any(word in compact for word in ("只根据附图", "说明画面", "画面里有什么", "看这张图", "看附图", "请看图", "只看图"))
    if refuse_edit and not edit_ask:
        return False
    if look_only and not edit_ask:
        return False
    if "不要" in compact and not edit_ask:
        return False
    if edit_ask:
        return True
    return "修改" in compact or compact.startswith("改剧本") or compact.startswith("请改")


def _attachment_file_text(name: str, file_data: str) -> str:
    """把前端以 base64 送来的 Word / 文档附件写到临时文件，再用统一的文档解析读取正文。"""
    import base64
    import tempfile

    from app.paths import RUNTIME
    from pipeline.intake import extract_text

    raw = str(file_data or "").strip()
    if not raw:
        return ""
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("附件编码读不出来") from exc
    if not data:
        return ""
    folder = RUNTIME / "tmp" / "chat-attach"
    folder.mkdir(parents=True, exist_ok=True)
    suffix = Path(name or "附件").suffix.lower() or ".bin"
    with tempfile.NamedTemporaryFile(prefix="attach-", suffix=suffix, dir=folder, delete=False) as handle:
        handle.write(data)
        temp_path = Path(handle.name)
    try:
        return extract_text(temp_path, name or temp_path.name)
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def prepare_attachments(attachments: list[dict[str, Any]] | None) -> dict[str, Any]:
    texts: list[dict[str, str]] = []
    images: list[dict[str, str]] = []
    errors: list[str] = []
    for item in attachments or []:
        name = str(item.get("name") or "附件")
        image = str(item.get("image") or "").strip()
        text = str(item.get("text") or "").strip()
        file_data = str(item.get("file_data") or "").strip()
        if image.startswith("data:image"):
            images.append({"name": name, "image": image})
        if not text and file_data:
            try:
                text = _attachment_file_text(name, file_data)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"《{name}》读不出来：{str(exc)[:160]}")
                text = ""
        if text:
            texts.append({"name": name, "text": text[:20000]})
        elif not image and not file_data:
            texts.append({"name": name, "text": ""})
    return {
        "texts": texts,
        "images": images,
        "errors": errors,
        "names": [str(item.get("name") or "附件") for item in attachments or []],
    }


def _see_attached_images(images: list[dict[str, str]], question: str) -> str:
    from pipeline.vision_review import describe_images, pick_vision_model

    model = pick_vision_model(True)
    if not model:
        return "没有能看图的模型，附图里的画面我这会儿看不到。"
    paths = []
    from app.paths import RUNTIME
    from PIL import Image

    folder = RUNTIME / "tmp" / "chat-images"
    folder.mkdir(parents=True, exist_ok=True)
    for index, item in enumerate(images):
        raw = item["image"].split(",", 1)[-1]
        import base64
        import io

        dest = folder / f"attach-{index}.jpg"
        try:
            with Image.open(io.BytesIO(base64.b64decode(raw))) as image:
                rgb = image.convert("RGB")
                rgb.thumbnail((1280, 720))
                rgb.save(dest, "JPEG", quality=85)
        except Exception:
            return "附图没有读出来，请再附一次。"
        paths.append(dest)
    try:
        return describe_images(
            model,
            "请看用户附上的图片，用中文说明画面里有什么、和用户这句话的关系。不要编造没看见的内容。\n用户说："
            + (question or "请看这些图"),
            paths,
            "_chat",
            "对话看图",
            "试看档",
        )
    except Exception:
        return "附图这会儿没有看成，请稍后再附一次。"


def _account_habits() -> list[dict[str, Any]]:
    return list_habits(current_account())


def _say_model(project_id: str, prompt: str, history: list[dict[str, Any]]) -> str:
    messages = [{"role": "system", "content": _system_prompt()}]
    for item in history[-12:]:
        role = "assistant" if item.get("role") == "agent" else "user"
        messages.append({"role": role, "content": str(item.get("text") or "")})
    messages.append({"role": "user", "content": prompt})
    from models.client import chat

    candidates = pick_models("文本推理", "试看档", project_id=project_id)
    last = ""
    for model in candidates:
        if not provider_keys(model["provider"]):
            continue
        if not model.get("call_id") and model.get("call_id_status") == "待核对":
            continue
        try:
            result = chat(model["provider"], model, messages, timeout=60)
            return str(result.get("text") or "").strip()
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
            continue
    raise RuntimeError(last or "没有调通文本模型，陈景天这会儿没法对话。")


def _system_prompt() -> str:
    habits = _account_habits()
    habit_text = "；".join(f"{item['pattern']}（{item.get('note') or '已记下'}）" for item in habits[:8]) or "还没有记下的习惯"
    return (
        "你是千幕里的对话智能体，名字叫陈景天。介绍自己时用陈景天。产品名是千幕。\n"
        "用中文大白话回答。不要提内部工具名，不要让用户选工具或模型，不要说出密钥。\n"
        "确认点不能跳过：确认剧本、确认预览、确认成片，以及回改后的重新确认。用户说确认，和页面上点确认一样。\n"
        "用户说中间不用停、直接做到成片时，仍要在确认点停下，并说明确认点不能跳过。\n"
        "最终指令之前，不要开始会花钱的正式生成。\n"
        "路线由千幕规则决定，你只把用户的话转成已有操作。\n"
        f"已记下的习惯：{habit_text}。用户这次另有要求时，以这次为准。习惯不能跳过确认。\n"
        + capability_brief(16)
    )


def conversation_key(project_id: str | None) -> str:
    return project_id or WORKBENCH


def load_chat(project_id: str | None) -> dict[str, Any]:
    scan_capabilities()
    key = conversation_key(project_id)
    data = load_conversation(key)
    payload = {}
    status = {}
    if project_id and project_id != WORKBENCH:
        try:
            view = proj.project_view(project_id)
            payload = view.get("payload") or {}
            chat_kind = str(view.get("kind") or "promo")
            chat_subtype = str(view.get("subtype") or "")
            status = {
                "id": view.get("id"),
                "name": view.get("name"),
                "status": view.get("status"),
                "step": view.get("step"),
                "kind": chat_kind,
                "subtype": chat_subtype,
                "running": is_running(project_id),
                "stop": bool(run_status(project_id).get("stop")),
            }
        except KeyError:
            status = {"missing": True}
    return {
        "name": "陈景天",
        "project_id": project_id or "",
        "messages": data.get("messages") or [],
        "draft": data.get("draft") or {},
        "project": status,
        "ops": list_ops(project_id or "", 12),
        "habits": _account_habits(),
        "vision_note": payload.get("vision_note") or "",
        "waiting": _waiting_text(payload, chat_kind, chat_subtype) if payload else "",
    }


def _waiting_text(payload: dict[str, Any], kind: str = "promo", subtype: str = "") -> str:
    if not payload:
        return ""
    key = "anime" if kind == "animation" else kind
    if payload.get("script") and not payload.get("script_confirmed"):
        if key == "graphic":
            copy_word = "脚本" if str(subtype or "") == "连环画" else "文案"
            return f"现在停在确认{copy_word}。你看过后可以说确认。"
        if key == "three":
            return "现在停在确认资产说明。你看过后可以说确认。"
        return "现在停在确认剧本。你看过后可以说确认。"
    from pipeline.character3d import character_waiting

    waiting_character = character_waiting(payload)
    if waiting_character == "head":
        return "现在停在确认头部渲染图。你看过头部后可以说确认。"
    if waiting_character == "body":
        return "现在停在确认全身渲染图。你看过全身后可以说确认。"
    if payload.get("preview_file") and not payload.get("preview_confirmed"):
        if key == "graphic":
            return "现在停在确认画面预览。你看过预览图后可以说确认。"
        return "现在停在确认预览。你看过试看后可以说确认。"
    if key == "graphic":
        if (payload.get("film_file") or payload.get("poster_files") or (payload.get("comic_pages") or {}).get("pages")) and not payload.get("film_confirmed"):
            return "现在停在确认成图。你看过成图后可以说确认成片。"
        return ""
    if key == "three":
        if (payload.get("three_showcase") or payload.get("model_showcase") or (payload.get("character") or {}).get("model_file")) and not payload.get("film_confirmed"):
            return "现在停在确认成片。你看过 3D 成果后可以说确认成片。"
        return ""
    if payload.get("film_file") and not payload.get("film_confirmed"):
        return "现在停在确认成片。你看过成片后可以说确认。"
    if payload.get("voice_preview_done") and not payload.get("voice_locked"):
        return "请先听试听，再说锁定音色。"
    if payload.get("subtitles_ready") and not payload.get("proofread_done"):
        return "字幕时间轴已经出来。请校对后说确认校对。"
    return ""


def _append(project_id: str | None, role: str, text: str, extra: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    key = conversation_key(project_id)
    data = load_conversation(key)
    messages = list(data.get("messages") or [])
    item = {"role": role, "text": text, "name": "陈景天" if role == "agent" else "我"}
    source = current_source()
    if source == "指挥接口":
        item["source"] = "指挥接口"
        item["from"] = "指挥接口"
    if extra:
        item.update(extra)
    messages.append(item)
    save_conversation(key, messages, data.get("draft") or {})
    return messages


def _save_draft(project_id: str | None, draft: dict[str, Any]) -> None:
    key = conversation_key(project_id)
    data = load_conversation(key)
    save_conversation(key, data.get("messages") or [], draft)


def _habit(text: str) -> None:
    compact = re.sub(r"\s+", "", text)[:40]
    if not is_production_habit(compact):
        return
    bump_habit(current_account(), compact, text[:80])


def _kind_from_text(text: str) -> tuple[str, str]:
    for word, kind, subtype in KIND_WORDS:
        if word in text:
            return kind, subtype
    return "promo", "产品广告"


def _duration_from_text(text: str, kind: str) -> int | None:
    match = re.search(r"(\d+)\s*秒", text)
    if match:
        return int(match.group(1))
    return None


def _looks_like_final(text: str) -> bool:
    return any(word in text for word in ("就按这个做", "开始做", "开始生成", "往下做", "继续做完", "按这个做"))


def _looks_like_skip(text: str) -> bool:
    return any(word in text for word in ("中间不用停", "直接做到成片", "不用确认", "跳过确认"))


def _current_confirm(payload: dict[str, Any], kind: str = "promo", subtype: str = "") -> str:
    key = "anime" if kind == "animation" else kind
    if payload.get("script") and not payload.get("script_confirmed"):
        return "script"
    from pipeline.character3d import character_waiting

    waiting_character = character_waiting(payload)
    if waiting_character:
        return waiting_character
    if payload.get("preview_file") and not payload.get("preview_confirmed"):
        return "preview"
    if key == "graphic":
        if (payload.get("film_file") or payload.get("poster_files") or (payload.get("comic_pages") or {}).get("pages")) and not payload.get("film_confirmed"):
            return "film"
        return ""
    if key == "three":
        if (payload.get("three_showcase") or payload.get("model_showcase") or (payload.get("character") or {}).get("model_file")) and not payload.get("film_confirmed"):
            return "film"
        return ""
    if payload.get("subtitles_ready") and not payload.get("proofread_done"):
        return "proofread"
    if payload.get("film_file") and not payload.get("film_confirmed"):
        return "film"
    return ""


def _progress_reply(pid: str) -> str:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    waiting = _waiting_text(payload, str(view.get("kind") or "promo"), str(view.get("subtype") or ""))
    vision = payload.get("vision_note") or ""
    text = f"现在是「{view.get('name')}」，状态：{view.get('status')}。"
    if waiting:
        text += waiting
    if vision:
        text += vision
    if is_running(pid):
        text += "这部作品正在制作。"
    return text


def _shot_reason(pid: str, text: str) -> str:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    shots = payload.get("storyboard") or []
    match = re.search(r"镜头\s*([0-9A-Za-z]+)", text)
    shot = None
    if match:
        wanted = match.group(1)
        shot = next((item for item in shots if str(item.get("id")) in {wanted, f"S{wanted}", f"镜头{wanted}"} or str(item.get("id")).endswith(wanted)), None)
    if not shot and shots:
        shot = shots[0]
    if not shot:
        return "现在还没有分镜记录，没法说明这个镜头为什么这样做。"
    route = shot.get("route") or "已经按规则安排"
    reason = shot.get("route_reason") or "按作品类型和镜头内容自动安排"
    return f"镜头 {shot.get('id')} 的画面是：{shot.get('visual') or '未写'}。路线按已有规则定为 {route}。原因：{reason}。时长 {shot.get('duration')} 秒，跟确认稿。"


def _last_ops_reply(pid: str) -> str:
    rows = list_ops(pid, 8)
    if not rows:
        return "这部作品还没有陈景天的操作记录。"
    lines = ["刚才这些是按操作记录说的："]
    for item in rows:
        lines.append(f"- {item.get('created_at')} {item.get('actor')} {item.get('action')}：{item.get('reason') or item.get('target') or ''}")
    return "\n".join(lines)


def handle_message(
    text: str,
    project_id: str | None = None,
    attachments: list[dict[str, Any]] | None = None,
    source: str = "对话",
    account: str = "",
) -> dict[str, Any]:
    from app.runtime_ctx import reset_project

    tokens = bind_call(account or current_account(), source or current_source())
    project_token = bind_project(project_id or "")
    try:
        return _handle_message(text, project_id, attachments)
    finally:
        reset_call(tokens)
        reset_project(project_token)


def _handle_message(text: str, project_id: str | None = None, attachments: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    scan_capabilities()
    spoken = (text or "").strip()
    prepared = prepare_attachments(attachments)
    context = spoken
    if prepared["texts"]:
        chunks = [spoken] if spoken else []
        for item in prepared["texts"]:
            if item.get("text"):
                chunks.append(f"附件《{item['name']}》：\n{item['text']}")
        context = "\n".join(chunks).strip()
    if prepared["images"]:
        seen = _see_attached_images(prepared["images"], context)
        context = (context + "\n附图内容：" + seen).strip()
    if prepared.get("errors"):
        context = (context + "\n" + "\n".join(prepared["errors"])).strip()
        route_text = (route_text + " 附件读取失败，请说明原因。").strip()
    if prepared["names"] and not context:
        context = "收到附件：" + "、".join(prepared["names"])
    if not context:
        raise RuntimeError("请先说要做什么。")
    route_text = spoken or "请看我附上的内容。"
    _append(project_id, "user", context)
    _habit(route_text)
    try:
        reply, new_id = _dispatch(route_text, project_id, prepared, context)
    except Exception as exc:  # noqa: BLE001
        reply = user_message(exc, "这一步没有做成。我看过原因后，你再说一次要怎么改。")
        new_id = project_id
        if project_id:
            log_op(project_id=project_id, action="处理失败", reason=reply, target=text[:80])
    target_id = new_id or project_id
    if target_id and project_id in {None, "", WORKBENCH} and target_id != WORKBENCH:
        old = load_conversation(WORKBENCH)
        current = load_conversation(target_id)
        merged = list(old.get("messages") or []) + list(current.get("messages") or [])
        save_conversation(target_id, merged, current.get("draft") or old.get("draft") or {})
    _append(target_id, "agent", reply)
    return load_chat(target_id)


def _dispatch(
    text: str,
    project_id: str | None,
    prepared: dict[str, Any] | None = None,
    context: str | None = None,
) -> tuple[str, str | None]:
    spoken = context or text
    compact = text.replace(" ", "")
    if compact in {"停", "停止", "叫停", "先停"} or compact.startswith("停"):
        if not project_id:
            return "现在没有正在做的作品。", project_id
        request_stop(project_id)
        log_op(project_id=project_id, action="叫停", reason="用户说停", target="当前步骤")
        return "好，当前镜头或当前步骤做完后停下。已经做完的部分会保留。之后可以说继续。", project_id

    if any(word in compact for word in ("能做什么", "有哪些功能", "能力清单", "会什么")):
        return "我是陈景天。我按千幕的能力清单办事，不能绕开规则，也不能跳过确认。\n" + capability_brief(12), project_id

    named = named_capability_reply(text)
    if named:
        return named, project_id

    if project_id and any(word in compact for word in ("我的组合", "能力组合", "选了哪些能力", "用了哪些能力", "按什么组合")):
        from pipeline import workspace as ws

        return ws.combo_brief(project_id), project_id

    if project_id and compact in {"确认画布提案", "应用画布提案", "确认应用画布提案", "确认画布"}:
        from pipeline import workspace as ws

        row_now = proj._payload(project_id)
        payload_now = row_now.get("payload") or {}
        proposal = payload_now.get("pending_canvas_proposal") or {}
        if not proposal.get("nodes") and not proposal.get("edges"):
            return "现在没有等你确认的画布提案。", project_id
        ws.canvas_assist_apply(project_id, proposal.get("nodes") or [], proposal.get("edges") or [])
        payload_now.pop("pending_canvas_proposal", None)
        proj._persist(row_now, payload_now, row_now.get("step") or "preview", row_now.get("status") or "画布已更新")
        log_op(project_id=project_id, action="应用画布提案", reason="用户在对话里确认画布提案", target="画布台")
        ws._append_schedule(project_id, "应用画布提案", "对话确认应用", "画布台")
        return "画布提案已应用并写入作品画布。可以到画布台查看。", project_id

    if project_id and compact in {"取消画布提案", "放弃画布提案"}:
        row_now = proj._payload(project_id)
        payload_now = row_now.get("payload") or {}
        if "pending_canvas_proposal" in payload_now:
            payload_now.pop("pending_canvas_proposal", None)
            proj._persist(row_now, payload_now, row_now.get("step") or "preview", row_now.get("status") or "已放弃画布提案")
        return "已放弃画布提案。", project_id

    if project_id and any(
        word in compact for word in ("画布上", "画布中", "加节点", "加一个节点", "新建节点", "画布加", "连到分镜")
    ):
        from pipeline import workspace as ws

        proposal = ws.canvas_assist(project_id, text)
        row_now = proj._payload(project_id)
        payload_now = row_now.get("payload") or {}
        payload_now["pending_canvas_proposal"] = {
            "summary": proposal.get("summary") or "",
            "nodes": proposal.get("nodes") or [],
            "edges": proposal.get("edges") or [],
        }
        proj._persist(row_now, payload_now, row_now.get("step") or "preview", row_now.get("status") or "待确认画布提案")
        log_op(project_id=project_id, action="生成画布提案", reason=text[:80], target="画布台")
        return (
            f"画布提案：{proposal.get('summary') or ''} 回复「确认画布提案」才写进画布，回复「取消画布提案」放弃。",
            project_id,
        )

    if "流程" in compact and any(word in compact for word in ("用我的流程", "按我的流程", "按这个流程", "用流程", "按流程", "套用流程")):
        from pipeline import workspace as ws

        flows = ws.load_flows()
        if not flows:
            return "还没有保存过我的流程。进入作品的「能力库与我的流程」勾选能力后保存，再来对我说用哪个流程。", project_id
        picked = next((item for item in flows if str(item.get("name") or "") and str(item.get("name")) in text), None)
        if not picked:
            names = "、".join(f"「{item.get('name')}」" for item in flows)
            return f"请点名要用哪套我的流程：{names}。", project_id
        if not project_id:
            return f"可以先用「新建作品」或开始创作，在创建时选择我的流程「{picked.get('name')}」开始。", project_id
        ws.start_custom(project_id, {"flow_id": str(picked.get("id"))})
        return ws.combo_brief(project_id), project_id

    asking_template = any(word in compact for word in ("模板", "风格库", "有没有某种风格"))
    asking_preset = any(word in compact for word in ("导演预设", "风格预设", "布光", "机位", "美学配方", "防翻车", "有没有某种拍法"))
    starting_work = any(word in compact for word in ("做一条", "做一部", "做个", "新建", "开始做"))
    if asking_preset and not starting_work:
        from pipeline.director_presets import recommend_presets

        kind = ""
        if project_id:
            try:
                kind = str(proj.project_view(project_id).get("kind") or "")
            except KeyError:
                kind = ""
        return recommend_presets(text, kind), project_id
    if asking_template and not starting_work:
        from pipeline.style_templates import recommend_templates

        return recommend_templates(text), project_id

    if "习惯" in compact:
        habits = _account_habits()
        if not habits:
            return "同一类要求出现两次及以上，我才会记成习惯。现在还没有。", project_id
        lines = ["我记下的习惯如下。你这次另有要求时，以这次为准。"]
        for item in habits:
            lines.append(f"- {item['pattern']}：出现 {item['count']} 次。{item.get('note') or ''}")
        return "\n".join(lines), project_id

    if project_id and any(word in compact for word in ("刚才改了什么", "操作记录", "做了什么")):
        return _last_ops_reply(project_id), project_id

    if project_id and any(word in compact for word in ("现在到哪", "进度", "做到哪")):
        return _progress_reply(project_id), project_id

    if project_id and ("为什么" in compact and "镜头" in compact):
        return _shot_reason(project_id, text), project_id

    if _looks_like_skip(text):
        extra = ""
        if project_id:
            extra = _progress_reply(project_id)
        return "确认点不能跳过。剧本、角色头部、角色全身、预览和成片还是要你确认。费用上限也还有效。" + extra, project_id

    if not project_id:
        return _start_or_continue(spoken, prepared)

    view = proj.project_view(project_id)
    payload = view.get("payload") or {}

    if compact in {"继续", "接着做"} or compact.startswith("继续"):
        clear_stop(project_id)
        log_op(project_id=project_id, action="继续", reason="用户说继续", target=view.get("status") or "")
        kind_now = str(view.get("kind") or "promo")
        subtype_now = str(view.get("subtype") or "")
        if _waiting_text(payload, kind_now, subtype_now):
            return "已经接着这部作品。" + _waiting_text(payload, kind_now, subtype_now), project_id
        _start_autorun(project_id)
        return "我继续往下做。到确认点会停下来。", project_id

    if compact in {"确认", "确认剧本", "确认预览", "确认成片", "确认成图", "确认校对", "确认头部", "确认全身", "确认头部渲染图", "确认全身渲染图"} or compact.startswith("确认"):
        return _confirm(project_id, compact, payload, str(view.get("kind") or "promo"), str(view.get("subtype") or "")), project_id

    if any(word in compact for word in ("剪映草稿", "导出剪映", "装进本机剪映", "装进剪映")):
        if not payload.get("film_confirmed"):
            return "成片还没有确认，不能导出剪映草稿。确认点不能跳过。", project_id
        if any(word in compact for word in ("装进本机剪映", "装进剪映")):
            proj.install_jianying_draft(project_id)
            log_op(project_id=project_id, action="装进本机剪映", reason="用户要求写入剪映草稿库", target="剪映草稿")
            note = (proj.project_view(project_id).get("payload") or {}).get("jianying_install_note") or "已装进本机剪映。"
            return str(note), project_id
        proj.export_jianying_draft(project_id)
        log_op(project_id=project_id, action="导出剪映草稿", reason="用户选择导出剪映草稿", target="剪映草稿")
        draft = (proj.project_view(project_id).get("payload") or {}).get("jianying_draft") or {}
        path = draft.get("dir") or "作品导出目录"
        return f"剪映草稿已写到 {path}。默认不装进剪映，也不代替成片交付。草稿默认不烧水印。", project_id

    if "锁定" in compact and "音色" in compact:
        proj.lock_voice(project_id)
        log_op(project_id=project_id, action="锁定音色", reason="用户在对话里锁定音色", target="配音")
        _start_autorun(project_id)
        return "音色已锁定。我继续往下做，到确认点会停。", project_id

    if _looks_like_final(text):
        if is_running(project_id):
            return "这部作品正在制作，没有再开一轮，也没有重复调用生成。", project_id
        from pipeline import workspace as ws

        brief = ws.combo_brief(project_id)
        log_op(project_id=project_id, action="最终指令", reason=f"{brief} {text[:60]}", target=view.get("name") or project_id)
        ws._append_schedule(project_id, "最终指令", f"{brief} {text[:60]}", "主工作台")
        _start_autorun(project_id)
        return f"收到。{brief}我按你的最终指令往下做，到确认点、费用上限或必须由你决定的地方会停。你可以随时插话或说停。", project_id

    if payload.get("script") and wants_script_edit(text):
        if is_running(project_id):
            return "这部作品正在制作，先等当前步骤做完，或者说停。", project_id
        new_script = _rewrite_script(project_id, spoken, payload)
        proj.save_script(project_id, new_script)
        log_op(project_id=project_id, action="修改剧本", reason=text[:80], target="剧本")
        return "我已按你的话改了剧本，并留下上一版。回改后要重新确认剧本。", project_id

    if not payload.get("script"):
        draft = load_conversation(project_id).get("draft") or {}
        draft["idea"] = ((draft.get("idea") or "") + "\n" + spoken).strip()
        _save_draft(project_id, draft)
        if draft.get("idea") and (draft.get("kind") or view.get("kind")):
            proj.write_plan_and_script(project_id)
            log_op(project_id=project_id, action="写出策划和稿", reason="对话里补全想法后开始写", target="剧本")
            return "策划和稿已经写好。请看一遍，满意后说确认。确认前我不会往后正式生成。", project_id
        return "我记下了。还差作品类型或想法的话，请再补一句。", project_id

    try:
        reply = _say_model(project_id, spoken, load_conversation(project_id).get("messages") or [])
        return reply or _progress_reply(project_id), project_id
    except Exception:
        return _progress_reply(project_id), project_id


def _start_or_continue(text: str, prepared: dict[str, Any] | None = None) -> tuple[str, str | None]:
    if "继续" in text:
        projects = proj.all_projects()
        if not projects:
            return "还没有作品。你可以说要做哪一类，并写下想法。", None
        pid = projects[0]["id"]
        return f"接着做「{projects[0]['name']}」。" + _progress_reply(pid), pid
    kind, subtype = _kind_from_text(text)
    duration = _duration_from_text(text, kind)
    idea = text
    novel = ""
    for item in (prepared or {}).get("texts") or []:
        body = str(item.get("text") or "")
        name = str(item.get("name") or "")
        if any(word in name for word in ("小说", "剧本", "脚本")) or len(body) > 80:
            novel = (novel + "\n" + body).strip()
    if novel and novel not in idea:
        idea = (idea + "\n" + novel).strip()
    if not any(word in text for word in ("做", "拍", "写", "广告", "短剧", "海报", "连环画", "平面", "想法", "社媒", "模板")) and len(text) < 4:
        return "我是陈景天。你可以说要做宣传广告、微短剧、海报、连环画或社媒视频，并写下想法。", None
    created = proj.create_project(
        {
            "name": "",
            "kind": kind,
            "subtype": subtype,
            "idea": idea,
            "novel": novel,
            "duration": duration,
            "aspect": "9:16" if kind in {"drama", "social"} else "16:9",
        }
    )
    pid = created["id"]
    log_op(project_id=pid, action="新建作品", reason=text[:80], target=created.get("name") or pid)
    if is_running(pid):
        return "这部作品正在制作，没有再开一轮。", pid
    proj.write_plan_and_script(pid)
    log_op(project_id=pid, action="写出策划和稿", reason="新建后先写到确认剧本", target="剧本")
    return (
        f"我是陈景天。已经建好作品「{created.get('name')}」。策划和稿写好了，请看一遍，满意后说确认。"
        "确认前不会正式生成。原来的分步页面也可以继续用。",
        pid,
    )


def _confirm(pid: str, compact: str, payload: dict[str, Any], kind: str = "promo", subtype: str = "") -> str:
    key = "anime" if kind == "animation" else kind
    waiting = _current_confirm(payload, kind, subtype)
    if compact == "确认剧本" or (compact == "确认" and waiting == "script"):
        proj.confirm_script(pid)
        if key == "graphic":
            copy_word = "脚本" if str(subtype or "") == "连环画" else "文案"
            log_op(project_id=pid, action=f"确认{copy_word}", reason=f"用户在对话里确认{copy_word}", target="编剧台")
            _start_autorun(pid)
            return f"{copy_word}已确认。我接着写画面分镜并做出预览图，做好后停下来等你确认预览。"
        if key == "three":
            log_op(project_id=pid, action="确认资产说明", reason="用户在对话里确认资产说明", target="三维资产台")
            _start_autorun(pid)
            return "资产说明已确认。我接着做三维资产和 3D 预览，做好后停下来等你确认成片。"
        log_op(project_id=pid, action="确认剧本", reason="用户在对话里确认剧本", target="剧本")
        _start_autorun(pid)
        view = proj.project_view(pid)
        from pipeline.character3d import needs_character_assets

        if needs_character_assets(str(view.get("kind") or "promo"), view.get("payload") or {}):
            return "剧本已确认。我先做角色定妆。如果做成了三维角色，会先给你看头部渲染图，再看全身渲染图。做好后停下来等你确认。"
        return "剧本已确认。我接着写分镜并做试看，做好后停下来等你确认预览。"
    if compact in {"确认头部", "确认头部渲染图"} or (compact == "确认" and waiting == "head"):
        proj.confirm_character_head(pid)
        log_op(project_id=pid, action="确认头部渲染图", reason="用户确认头部后再做全身", target="角色三维")
        payload = proj.project_view(pid).get("payload") or {}
        if (payload.get("character") or {}).get("mode") == "2d":
            _start_autorun(pid)
            return "头部这一步没有做成三维，已改用原来的二维定妆和连戏锁，作品继续往下做。"
        return "头部已确认。全身渲染图已经出来，请看过后说确认。"
    if compact in {"确认全身", "确认全身渲染图"} or (compact == "确认" and waiting == "body"):
        proj.confirm_character_body(pid)
        log_op(project_id=pid, action="确认全身渲染图", reason="用户确认全身后才生成镜头", target="角色三维")
        _start_autorun(pid)
        return "全身已确认。多角度渲染图会作为角色参考，我接着写分镜并做试看。"
    if compact == "确认预览" or (compact == "确认" and waiting == "preview"):
        proj.confirm_preview(pid)
        log_op(project_id=pid, action="确认预览", reason="用户在对话里确认预览", target="预览")
        plan = (proj.project_view(pid).get("payload") or {}).get("generate_plan") or {}
        shots = plan.get("model_shots") or len((proj.project_view(pid).get("payload") or {}).get("storyboard") or [])
        if key == "graphic":
            return "预览已确认。成片档正式出图还没开始，你再说就按这个做或直接到出图台点正式出图。"
        return (
            f"预览已确认。正式生成前说明：这次要做 {shots} 个镜头，档位是成片档。"
            "你再说就按这个做，我才开始正式生成。"
        )
    if compact == "确认校对" or (compact == "确认" and waiting == "proofread"):
        cues = ((proj.project_view(pid).get("payload") or {}).get("subtitles") or {}).get("cues") or []
        proj.update_proofread(pid, cues, True)
        log_op(project_id=pid, action="确认校对", reason="用户在对话里确认字幕校对", target="字幕")
        proj.burn_subtitles_and_assemble(pid)
        log_op(project_id=pid, action="烧录成片", reason="校对确认后烧进画面", target="成片")
        return "字幕已确认并烧进成片。请看成片，满意后说确认成片。"
    if compact in {"确认成片", "确认成图"} or (compact == "确认" and waiting == "film"):
        proj.confirm_film(pid)
        if key == "graphic":
            log_op(project_id=pid, action="确认成图", reason="用户在对话里确认成图", target="成片")
            return "成图已确认。可以到导出台导出成图或印刷 PDF。"
        log_op(project_id=pid, action="确认成片", reason="用户在对话里确认成片", target="成片")
        return "成片已确认。可以在作品页导出。剪映草稿是可选项，默认不导出。"
    if waiting:
        return "现在还不能这样确认。" + _waiting_text(payload, kind, subtype)
    return "现在没有等你确认的步骤。" + _progress_reply(pid)


def _rewrite_script(pid: str, text: str, payload: dict[str, Any]) -> str:
    work = str(proj.project_view(pid).get("kind") or "promo")
    kind = work if work in {"promo", "drama", "graphic", "social"} else "drama"
    prompt = (
        "按用户这一次的修改要求改写下面剧本。只输出改写后的完整中文稿，不要解释。\n"
        f"修改要求：{text}\n原稿：\n{payload.get('script') or ''}"
    )
    result = call_writer(kind, "成片档", "对话改稿", prompt, pid)
    return result["text"]


def _start_autorun(pid: str) -> None:
    if is_running(pid) and not stop_requested(pid):
        return
    thread = THREADS.get(pid)
    if thread and thread.is_alive():
        return
    worker = threading.Thread(
        target=_autorun,
        args=(pid, current_account(), current_source()),
        daemon=True,
    )
    THREADS[pid] = worker
    worker.start()


def _autorun(pid: str, account: str = "local", source: str = "对话") -> None:
    from app.runtime_ctx import reset_project

    tokens = bind_call(account, source)
    project_token = bind_project(pid)
    mark_agent_thread(True)
    try:
        claim_run(pid, "对话往下做")
    except RuntimeError:
        mark_agent_thread(False)
        reset_call(tokens)
        reset_project(project_token)
        return
    try:
        clear_stop(pid)
        while True:
            if stop_requested(pid):
                log_op(project_id=pid, action="已停下", reason="用户叫停，当前步骤已结束", target="制作")
                _append(pid, "agent", "已停下。做完的部分还在。要继续时说继续。")
                return
            view = proj.project_view(pid)
            payload = view.get("payload") or {}
            kind_now = str(view.get("kind") or "promo")
            subtype_now = str(view.get("subtype") or "")
            key_now = "anime" if kind_now == "animation" else kind_now
            waiting = _current_confirm(payload, kind_now, subtype_now)
            if waiting in {"script", "head", "body", "preview", "film"}:
                note = _waiting_text(payload, kind_now, subtype_now)
                _append(pid, "agent", note or "做到确认点了，请你确认。")
                log_op(project_id=pid, action="停在确认点", reason=note, target=waiting)
                return
            if waiting == "proofread":
                _append(pid, "agent", "字幕时间轴已经出来。请校对后说确认校对。确认前不烧进画面。")
                log_op(project_id=pid, action="停在字幕校对", reason="确认校对前不烧录", target="字幕")
                return
            if not payload.get("script"):
                proj.write_plan_and_script(pid)
                log_op(project_id=pid, action="写出策划和稿", reason="最终指令后先写到确认剧本", target="剧本")
                continue
            if not payload.get("script_confirmed"):
                if key_now == "graphic":
                    copy_word = "脚本" if subtype_now == "连环画" else "文案"
                    _append(pid, "agent", f"请先确认{copy_word}。确认前我不会往后做。")
                elif key_now == "three":
                    _append(pid, "agent", "请先确认资产说明。确认前我不会往后做。")
                else:
                    _append(pid, "agent", "请先确认剧本。确认前我不会往后做。")
                return
            if key_now == "graphic":
                if not payload.get("storyboard"):
                    proj.build_storyboard(pid)
                    log_op(project_id=pid, action="写出画面分镜", reason="文案确认后按规则写画面分镜", target="画面与版式台")
                    continue
                if not payload.get("preview_file"):
                    proj.render_shots(pid, True)
                    log_op(project_id=pid, action="做出画面预览", reason="平面作品用试看档出预览图", target="画面与版式台")
                    continue
                if not payload.get("preview_confirmed"):
                    _append(pid, "agent", "预览图已经做好。请看预览，满意后说确认。")
                    return
                if not (payload.get("film_file") or payload.get("poster_files")):
                    proj.render_shots(pid, False)
                    log_op(project_id=pid, action="正式出图", reason="预览确认后按成片档正式出图", target="出图台")
                    continue
                if not payload.get("film_confirmed"):
                    _append(pid, "agent", "成图已经做好。请看成图，满意后说确认成片。")
                    return
                _append(pid, "agent", "成图已确认，可以到导出台导出。")
                return
            from pipeline.character3d import character_waiting, characters_ready, needs_character_assets

            if needs_character_assets(kind_now, payload) and not characters_ready(payload):
                if not (payload.get("character") or {}).get("look_file"):
                    proj.prepare_character_looks(pid)
                    log_op(project_id=pid, action="做出角色定妆", reason="剧本确认后先定妆，再决定是否做三维角色", target="角色")
                    payload = proj.project_view(pid).get("payload") or {}
                waiting = character_waiting(payload)
                if waiting == "head":
                    _append(pid, "agent", "头部渲染图已经出来。请先确认头部，再看全身。")
                    log_op(project_id=pid, action="停在确认点", reason="先确认头部渲染图", target="head")
                    return
                if waiting == "body":
                    _append(pid, "agent", "全身渲染图已经出来。请确认全身。")
                    log_op(project_id=pid, action="停在确认点", reason="再确认全身渲染图", target="body")
                    return
                if (payload.get("character") or {}).get("mode") == "2d":
                    _append(pid, "agent", (payload.get("character") or {}).get("fallback_note") or "这次改用二维定妆和连戏锁，作品继续做。")
            if key_now == "three":
                if subtype_now != "3D 角色" and not payload.get("three_showcase"):
                    try:
                        from pipeline.workspace import build_three_showcase

                        build_three_showcase(pid)
                        log_op(project_id=pid, action="生成 3D 展示", reason="资产说明确认后生成三维展示", target="3D 展示台")
                    except Exception as exc:  # noqa: BLE001
                        _append(pid, "agent", f"3D 生成没有完成：{str(exc)[:160]}")
                        return
                    continue
                if not payload.get("film_confirmed"):
                    _append(pid, "agent", "3D 资产已经做好。请查看后说确认成片。")
                    return
                _append(pid, "agent", "成片已确认，可以到导出台导出。")
                return
            if not payload.get("storyboard"):
                proj.build_storyboard(pid)
                log_op(project_id=pid, action="写出分镜", reason="剧本确认后按规则写分镜", target="分镜")
                continue
            if not payload.get("previs_runtime_done"):
                try:
                    from pipeline.workspace import combo_options

                    options = combo_options(pid)
                except Exception:  # noqa: BLE001
                    options = {}
                if options.get("previs"):
                    try:
                        from pipeline.previs import build_previs

                        build_previs(pid)
                        log_op(project_id=pid, action="生成白模预演", reason="按自定义组合写分镜后生成白模预演", target="预演台")
                    except Exception:  # noqa: BLE001
                        pass
                    row_after = proj._payload(pid)
                    payload_after = row_after.get("payload") or {}
                    payload_after["previs_runtime_done"] = True
                    proj._persist(row_after, payload_after, row_after.get("step") or "preview", row_after.get("status") or "待试看")
                    payload = proj.project_view(pid).get("payload") or {}
                    view = proj.project_view(pid)
                    continue
            if not payload.get("preview_file"):
                proj.render_shots(pid, True)
                log_op(project_id=pid, action="做出试看", reason="分镜完成后做试看并看图校对", target="预览")
                continue
            if not payload.get("preview_confirmed"):
                _append(pid, "agent", "试看已经做好。请看预览，满意后说确认。")
                return
            if not (view.get("files") or {}).get("picture"):
                # 正式生成要等用户最终指令。确认预览后如果已经在自动跑，可以继续。
                from pipeline.cost import cost_action_value, cost_limit_reached, cost_warning_reached

                hit, note = cost_limit_reached(pid)
                if hit and cost_action_value() == "block":
                    payload["cost_stopped"] = True
                    payload["cost_note"] = note
                    current = proj.project_view(pid)
                    from pipeline.project import _persist

                    _persist(current, payload, current.get("step") or "generate", "因费用上限停下")
                    _append(pid, "agent", note)
                    log_op(project_id=pid, action="因费用上限停下", reason=note, target="正式生成")
                    return
                warn_hit, warn_note = cost_warning_reached(pid)
                if hit:
                    payload["cost_stopped"] = False
                    payload["cost_note"] = ""
                    payload["cost_warning"] = note
                    _append(pid, "agent", note + "（费用上限设为仅提醒，继续正式生成）")
                elif warn_hit:
                    payload["cost_stopped"] = False
                    payload["cost_note"] = ""
                    payload["cost_warning"] = warn_note
                    _append(pid, "agent", warn_note)
                else:
                    payload["cost_stopped"] = False
                    payload["cost_note"] = ""
                    payload["cost_warning"] = ""
                proj.render_shots(pid, False)
                log_op(project_id=pid, action="正式生成画面", reason="预览确认后按成片档生成并看图校对", target="画面")
                continue
            if not payload.get("voice_preview_done"):
                proj.preview_voice(pid)
                log_op(project_id=pid, action="试听配音", reason="正式画面后先试听", target="配音")
                _append(pid, "agent", "配音试听好了。请听过后说锁定音色。")
                return
            if not payload.get("voice_locked"):
                _append(pid, "agent", "请先锁定音色。锁定前不开始正式配音。")
                return
            if not payload.get("voice_done"):
                proj.formal_voice(pid)
                log_op(project_id=pid, action="正式配音", reason="音色锁定后按确认稿时长配音", target="配音")
                continue
            if not payload.get("subtitles_ready"):
                proj.make_subtitles(pid)
                log_op(project_id=pid, action="做出字幕时间轴", reason="正式配音后出字幕", target="字幕")
                continue
            if payload.get("needs_recut"):
                proj.recut_after_review(pid)
                log_op(project_id=pid, action="重新粗剪", reason="返工后重剪", target="剪辑")
                continue
            if not payload.get("film_file"):
                if not payload.get("proofread_done"):
                    _append(pid, "agent", "请先确认字幕校对。")
                    return
                proj.burn_subtitles_and_assemble(pid)
                log_op(project_id=pid, action="烧录成片", reason="校对确认后合成", target="成片")
                continue
            _append(pid, "agent", _progress_reply(pid))
            return
    except Exception as exc:  # noqa: BLE001
        message = user_message(exc, "往下做的时候停住了。")
        log_op(project_id=pid, action="自动处理失败", reason=message, target="制作")
        _append(pid, "agent", message + " 已经做完的部分还在。你可以改要求，或者说重试。")
    finally:
        release_run(pid)
        mark_agent_thread(False)
        reset_call(tokens)
        reset_project(project_token)


def stop_project(pid: str) -> dict[str, Any]:
    request_stop(pid)
    log_op(project_id=pid, action="叫停", reason="用户叫停", target="当前步骤")
    return load_chat(pid)
