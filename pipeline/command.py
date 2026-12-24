from __future__ import annotations

from pathlib import Path
from typing import Any

from app.agent_keys import lookup_account
from app.disk import disk_status
from app.paths import PROJECTS, ROOT
from app.runtime_ctx import bind_call, reset_call
from pipeline import project as proj
from pipeline.agent import THREADS, _current_confirm, _waiting_text, handle_message, load_chat
from pipeline.cost import cost_limit_reached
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
    last_error = str(payload.get("last_error") or "")
    result.update(
        {
            "project_name": str(view.get("name") or ""),
            "step": str(view.get("step") or ""),
            "status": str(view.get("status") or ""),
            "waiting_confirm": bool(waiting_for),
            "waiting_for": waiting_for,
            "stopped_for_cost": bool(payload.get("cost_stopped") or cost_hit),
            "cost_note": str(payload.get("cost_note") or cost_note),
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
