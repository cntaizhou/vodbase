from __future__ import annotations

from pathlib import Path
from typing import Any

from app.agent_keys import lookup_account
from app.db import log_op
from app.disk import disk_status
from app.paths import PROJECTS, ROOT
from app.runtime_ctx import bind_call, current_account, reset_call
from pipeline import project as proj
from pipeline.agent import THREADS, _current_confirm, _waiting_text, handle_message, load_chat
from pipeline.cost import cost_limit_reached, cost_warning_reached
from pipeline.runtime import is_running, run_status


class CommandAuthError(RuntimeError):
    pass


class CommandDenied(RuntimeError):
    pass


def require_account(raw_key: str) -> str:
    if not (raw_key or "").strip():
        raise CommandAuthError("没有访问密钥，指挥接口拒绝调用。")
    account = lookup_account(raw_key)
    if not account:
        raise CommandAuthError("访问密钥不对，指挥接口拒绝调用。")
    return account


def _project_account(row: dict[str, Any]) -> str:
    return str(row.get("account") or "local")


def resolve_project(account: str, project: str) -> str | None:
    text = (project or "").strip()
    if not text:
        return None
    try:
        row = proj.project_view(text)
        if _project_account(row) != account:
            raise CommandDenied("这个密钥只能操作对应账号的作品。")
        return str(row["id"])
    except KeyError:
        pass
    matches = [item for item in proj.all_projects(account) if str(item.get("name") or "") == text]
    if len(matches) == 1:
        return str(matches[0]["id"])
    if len(matches) > 1:
        raise CommandDenied("有多部作品叫这个名字，请改用作品编号。")
    raise CommandDenied("没有找到这部作品，或者它不属于这个账号。")


def _abs_if_exists(path: Path) -> str:
    if path.exists():
        return str(path)
    return ""


def _waiting_item(payload: dict[str, Any]) -> str:
    waiting = _current_confirm(payload)
    names = {
        "script": "确认剧本",
        "head": "确认头部渲染图",
        "body": "确认全身渲染图",
        "preview": "确认预览",
        "proofread": "确认校对",
        "film": "确认成片",
    }
    if waiting:
        return names.get(waiting, waiting)
    if payload.get("voice_preview_done") and not payload.get("voice_locked"):
        return "锁定音色"
    return ""


def build_result(
    *,
    account: str,
    reply: str,
    project_id: str | None,
    error: str = "",
    handled: str = "",
) -> dict[str, Any]:
    result = {
        "ok": not error,
        "reply": reply,
        "account": account,
        "project_id": project_id or "",
        "project_name": "",
        "step": "",
        "status": "",
        "waiting_confirm": False,
        "waiting_for": "",
        "stopped_for_cost": False,
        "cost_note": "",
        "cost_warning": "",
        "error": error,
        "handled": handled or ("已处理" if not error else "没有做成"),
        "preview": "",
        "film": "",
        "running": False,
        "source": "指挥接口",
        "disk": disk_status(),
    }
    if not project_id:
        return result
    view = proj.project_view(project_id)
    if _project_account(view) != account:
        raise CommandDenied("这个密钥只能操作对应账号的作品。")
    payload = view.get("payload") or {}
    folder = PROJECTS / account / project_id
    if not folder.exists():
        folder = PROJECTS / "local" / project_id
    waiting_for = _waiting_item(payload)
    cost_hit, cost_note = cost_limit_reached(project_id)
    from pipeline.cost import cost_action_value

    cost_blocks = cost_action_value() == "block"
    warn_hit, warn_note = cost_warning_reached(project_id)
    last_error = str(payload.get("last_error") or "")
    result.update(
        {
            "project_name": str(view.get("name") or ""),
            "step": str(view.get("step") or ""),
            "status": str(view.get("status") or ""),
            "waiting_confirm": bool(waiting_for),
            "waiting_for": waiting_for,
            "stopped_for_cost": bool(cost_blocks and (payload.get("cost_stopped") or cost_hit)),
            "cost_note": str((payload.get("cost_note") if cost_blocks else "") or cost_note),
            "cost_warning": str(payload.get("cost_warning") or (warn_note if warn_hit else "")),
            "error": error or last_error,
            "preview": _abs_if_exists(folder / "preview.mp4"),
            "film": _abs_if_exists(folder / "final.mp4"),
            "running": is_running(project_id),
            "stop": bool(run_status(project_id).get("stop")),
            "waiting": _waiting_text(payload),
        }
    )
    export_file = str(payload.get("export_file") or "")
    if export_file:
        exported = ROOT / export_file
        if exported.exists():
            result["film"] = str(exported)
    return result


def _wait_autorun(project_id: str | None) -> None:
    if not project_id:
        return
    thread = THREADS.get(project_id)
    if thread and thread.is_alive():
        thread.join()


def command_say(
    key: str,
    text: str,
    project: str = "",
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    account = require_account(key)
    tokens = bind_call(account, "指挥接口")
    try:
        project_id = resolve_project(account, project) if project else None
        chat = handle_message(text, project_id, attachments or [], source="指挥接口", account=account)
        new_id = str(chat.get("project_id") or project_id or "")
        _wait_autorun(new_id or None)
        chat = load_chat(new_id or None)
        messages = chat.get("messages") or []
        reply = ""
        for item in reversed(messages):
            if item.get("role") == "agent":
                reply = str(item.get("text") or "")
                break
        return build_result(account=account, reply=reply, project_id=new_id or None, handled="已把这句话交给陈景天")
    except CommandAuthError:
        raise
    except CommandDenied as exc:
        return build_result(account=account, reply=str(exc), project_id=None, error=str(exc), handled="已拒绝")
    except Exception as exc:  # noqa: BLE001
        message = str(exc) or "这句话没有处理完。"
        return build_result(account=account, reply=message, project_id=None, error=message, handled="处理失败")
    finally:
        reset_call(tokens)


RUN_STAGES: list[dict[str, Any]] = [
    {"id": "开始", "aliases": ["开始", "input", "write", "策划"]},
    {"id": "剧本", "aliases": ["剧本", "确认剧本", "script"]},
    {"id": "定妆", "aliases": ["定妆", "角色", "角色定妆", "character"]},
    {"id": "分镜", "aliases": ["分镜", "分镜和试看", "storyboard"]},
    {"id": "预览", "aliases": ["预览", "试看", "确认预览", "preview"]},
    {"id": "生成", "aliases": ["生成", "正式生成", "generate"]},
    {"id": "配音", "aliases": ["配音", "音色", "锁定音色", "voice"]},
    {"id": "字幕", "aliases": ["字幕", "字幕校对", "校对", "proofread", "subtitles"]},
    {"id": "成片", "aliases": ["成片", "确认成片", "film"]},
    {"id": "导出", "aliases": ["导出", "export"]},
]


def normalize_stage(value: str) -> str:
    text = str(value or "").strip()
    for stage in RUN_STAGES:
        if text == stage["id"] or text.lower() in [alias.lower() for alias in stage["aliases"]]:
            return str(stage["id"])
    raise CommandDenied("不认识这个阶段：" + (text or "（空）"))


def _stage_index(stage_id: str) -> int:
    for index, stage in enumerate(RUN_STAGES):
        if stage["id"] == stage_id:
            return index
    return 0


def run_project(project: str, from_stage: str = "开始", to_stage: str = "导出") -> dict[str, Any]:
    """命令行 run：和网页向导走同一套调度函数，按阶段推进，仍停在剧本、预览、成片等确认点。"""
    tokens = bind_call(current_account(), "命令行")
    try:
        account = current_account()
        begin = normalize_stage(from_stage)
        end = normalize_stage(to_stage)
        begin_index, end_index = _stage_index(begin), _stage_index(end)
        if end_index < begin_index:
            raise CommandDenied("结束阶段不能早于开始阶段")
        project_id = resolve_project(account, project)
        if not project_id:
            raise CommandDenied("请指定作品名或作品编号。")
        log_op(project_id=project_id, action="命令行 run", reason=f"{begin} → {end}", target="主工作台")
        from pipeline.workspace import _append_schedule

        _append_schedule(project_id, "命令行 run", f"{begin} → {end}", "主工作台")

        def current() -> dict[str, Any]:
            return proj.project_view(project_id)

        def stop(reply: str, handled: str = "已处理") -> dict[str, Any]:
            return build_result(account=account, reply=reply, project_id=project_id, handled=handled)

        # 1. 开始与剧本：没有稿先写稿，没确认就停在确认剧本
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("script"):
            if end_index >= _stage_index("剧本"):
                proj.write_plan_and_script(project_id)
                return stop("策划和稿已经写好。请先看一遍并确认剧本；确认前不会往后正式生成。", "已写出策划和稿")
            return stop("还没有可运行的稿。")
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("script_confirmed") and end_index >= _stage_index("剧本"):
            return stop("剧本还没有确认。命令行和网页一样，停在确认剧本，不能跳过。", "等待确认剧本")
        if end_index == _stage_index("开始") or end_index == _stage_index("剧本"):
            return stop("已到指定阶段。下一步看剧本并确认。")

        # 2. 角色定妆（需要时）
        from pipeline.character3d import character_waiting, characters_ready, needs_character_assets

        view = current()
        kind_now = str(view.get("kind") or "promo")
        payload = view.get("payload") or {}
        if needs_character_assets(kind_now, payload) and not characters_ready(payload):
            if not (payload.get("character") or {}).get("look_file"):
                proj.prepare_character_looks(project_id)
                view = current()
                payload = view.get("payload") or {}
            waiting = character_waiting(payload)
            if waiting == "head":
                return stop("头部渲染图已经出来。请先确认头部，再看全身。", "等待确认头部")
            if waiting == "body":
                return stop("全身渲染图已经出来。请确认全身。", "等待确认全身")
        if end_index == _stage_index("定妆"):
            return stop("角色定妆已就绪。")

        # 3. 分镜
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("storyboard"):
            proj.build_storyboard(project_id)
        if end_index == _stage_index("分镜"):
            return stop("分镜已经写出。下一步做试看并停在确认预览。")

        # 4. 试看：做好后停在确认预览
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("preview_file"):
            proj.render_shots(project_id, True)
            return stop("试看已经做好。请看预览，满意后确认预览。", "等待确认预览")
        if not payload.get("preview_confirmed"):
            return stop("试看已经做好。请看预览，满意后确认预览。", "等待确认预览")
        if end_index == _stage_index("预览"):
            return stop("预览已经确认。")

        # 5. 正式生成
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("picture_file"):
            proj.render_shots(project_id, False)
        if end_index == _stage_index("生成"):
            return stop("正式画面已经生成。下一步试听并锁定音色。")

        # 6. 配音：试听并停在锁定音色；锁定后正式配音
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("voice_preview_done"):
            proj.preview_voice(project_id)
            return stop("配音试听好了。请听过后锁定音色。锁定前不开始正式配音。", "等待锁定音色")
        if not payload.get("voice_locked"):
            return stop("请先锁定音色。锁定前不开始正式配音。", "等待锁定音色")
        if not payload.get("voice_done"):
            proj.formal_voice(project_id)
        if end_index == _stage_index("配音"):
            return stop("正式配音已经完成。下一步做字幕时间轴并校对。")

        # 7. 字幕：时间轴出来后停在字幕校对
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("subtitles_ready"):
            proj.make_subtitles(project_id)
            return stop("字幕时间轴已经出来。请校对后确认字幕校对。确认前不烧进画面。", "等待确认字幕校对")
        if not payload.get("proofread_done"):
            return stop("字幕时间轴已经出来。请校对后确认字幕校对。确认前不烧进画面。", "等待确认字幕校对")
        if end_index == _stage_index("字幕"):
            return stop("字幕已经确认校对。")

        # 8. 成片：合成后停在确认成片
        view = current()
        payload = view.get("payload") or {}
        if not payload.get("film_file"):
            proj.burn_subtitles_and_assemble(project_id)
            return stop("成片已经合成。请看成片，满意后确认成片。", "等待确认成片")
        if not payload.get("film_confirmed"):
            return stop("成片还没有确认。请看成片并确认成片；确认前不能导出。", "等待确认成片")
        if end_index == _stage_index("成片"):
            return stop("成片已经确认。")

        # 9. 导出：只有成片确认后才导出
        payload = current().get("payload") or {}
        if not payload.get("film_confirmed"):
            return stop("成片还没有确认。确认前不能导出。", "等待确认成片")
        proj.export_film(project_id, False, "", False)
        return stop("已经导出成片。交付文件、封面、多平台规格和水印按需在导出台选择。", "已导出成片")
    except CommandDenied as exc:
        return build_result(account=current_account(), reply=str(exc), project_id=None, error=str(exc), handled="已拒绝")
    except Exception as exc:  # noqa: BLE001
        message = str(exc) or "命令行运行没有完成。"
        return build_result(account=current_account(), reply=message, project_id=None, error=message, handled="处理失败")
    finally:
        reset_call(tokens)


def command_status(key: str, project: str) -> dict[str, Any]:
    account = require_account(key)
    tokens = bind_call(account, "指挥接口")
    try:
        project_id = resolve_project(account, project)
        chat = load_chat(project_id)
        messages = chat.get("messages") or []
        reply = ""
        for item in reversed(messages):
            if item.get("role") == "agent":
                reply = str(item.get("text") or "")
                break
        if not reply and project_id:
            reply = str((chat.get("project") or {}).get("status") or "已读到这部作品的进度。")
        return build_result(account=account, reply=reply, project_id=project_id, handled="已读取进度")
    except CommandAuthError:
        raise
    except CommandDenied as exc:
        return build_result(account=account, reply=str(exc), project_id=None, error=str(exc), handled="已拒绝")
    except Exception as exc:  # noqa: BLE001
        message = str(exc) or "进度没有读出来。"
        return build_result(account=account, reply=message, project_id=None, error=message, handled="读取失败")
    finally:
        reset_call(tokens)
