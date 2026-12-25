from __future__ import annotations

import threading
import uuid
from typing import Any, Callable

from app.db import log_op, now
from app.runtime_ctx import current_account, current_source

LOCK = threading.RLock()
LINES: dict[str, dict[str, Any]] = {}
GPU_SLOT = threading.Lock()
GPU_QUEUE: list[str] = []
MAX_LINES = 120

TASKS: dict[str, dict[str, Any]] = {
    "previs": {"label": "白模预演", "gpu": False},
    "multilang": {"label": "多语言字幕翻译", "gpu": False},
    "multilang-dub": {"label": "外语配音版", "gpu": True},
    "three-showcase": {"label": "3D 场景/产品展示", "gpu": True},
    "character-looks": {"label": "角色三维定妆", "gpu": True},
}


def _public(line: dict[str, Any], pid: str = "") -> dict[str, Any]:
    row = {
        "id": line["id"],
        "project_id": line["project_id"],
        "task": line["task"],
        "label": line["label"],
        "kind": line["kind"],
        "status": line["status"],
        "progress": line.get("progress") or 0,
        "message": line.get("message") or "",
        "error": line.get("error") or "",
        "account": line.get("account") or "",
        "queue_position": 0,
        "created_at": line["created_at"],
        "started_at": line.get("started_at") or "",
        "finished_at": line.get("finished_at") or "",
    }
    with LOCK:
        if line["id"] in GPU_QUEUE:
            row["queue_position"] = GPU_QUEUE.index(line["id"]) + 1
    return row


def project_lines(pid: str) -> list[dict[str, Any]]:
    with LOCK:
        rows = [dict(line) for line in LINES.values() if line.get("project_id") == pid]
    rows.sort(key=lambda item: item.get("created_seq", 0), reverse=True)
    return [_public(row) for row in rows[:12]]


def _set(line_id: str, **changes: Any) -> None:
    with LOCK:
        line = LINES.get(line_id)
        if line:
            line.update(changes)


def submit(pid: str, task: str, runner: Callable[[Callable[[int, str], None]], str], account: str = "", source: str = "") -> dict[str, Any]:
    spec = TASKS.get(task)
    if not spec:
        raise RuntimeError("未知的线路任务")
    line_id = uuid.uuid4().hex[:10]
    account_value = account or current_account()
    source_value = source or current_source()
    with LOCK:
        seq = max([int(item.get("created_seq") or 0) for item in LINES.values()] or [0]) + 1
        LINES[line_id] = {
            "id": line_id,
            "project_id": pid,
            "task": task,
            "label": spec["label"],
            "kind": "显卡" if spec["gpu"] else "本机",
            "gpu": bool(spec["gpu"]),
            "status": "排队中",
            "progress": 0,
            "message": "等待开始",
            "error": "",
            "account": account_value,
            "source": source_value,
            "created_seq": seq,
            "created_at": now(),
            "started_at": "",
            "finished_at": "",
        }
        if spec["gpu"]:
            GPU_QUEUE.append(line_id)
        # 清理太旧的结束记录
        finished = sorted(
            [item for item in LINES.values() if item.get("status") in {"已完成", "失败", "已取消"}],
            key=lambda item: item.get("created_seq", 0),
        )
        while len(LINES) > MAX_LINES and finished:
            old = finished.pop(0)
            LINES.pop(old["id"], None)

    def worker() -> None:
        from app.runtime_ctx import bind_call, reset_call

        tokens = bind_call(account_value, source_value)
        gpu_held = False
        try:
            if spec["gpu"]:
                with GPU_SLOT:
                    with LOCK:
                        if line_id in GPU_QUEUE:
                            GPU_QUEUE.remove(line_id)
                        cancelled = LINES.get(line_id, {}).get("status") == "已取消"
                    if cancelled:
                        return
                    gpu_held = True
                    _set(line_id, status="进行中", started_at=now(), message="显卡进行中")
                    _run(line_id, runner)
                return
            with LOCK:
                if LINES.get(line_id, {}).get("status") == "已取消":
                    return
            _set(line_id, status="进行中", started_at=now(), message="进行中")
            _run(line_id, runner)
        finally:
            if spec["gpu"] and not gpu_held:
                with LOCK:
                    if line_id in GPU_QUEUE:
                        GPU_QUEUE.remove(line_id)
            reset_call(tokens)

    def _run(target_id: str, fn: Callable[[Callable[[int, str], None]], str]) -> None:
        def progress(value: int, message: str = "") -> None:
            _set(target_id, progress=max(0, min(100, int(value))), message=message or "进行中")

        try:
            message = fn(progress)
            _set(target_id, status="已完成", progress=100, message=message or "已完成", finished_at=now())
            notify(target_id, "success", message or "已完成")
        except Exception as exc:  # noqa: BLE001
            _set(target_id, status="失败", error=str(exc)[:300], message=str(exc)[:120], finished_at=now())
            notify(target_id, "error", str(exc)[:160] or "任务失败")

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    with LOCK:
        line = dict(LINES[line_id])
    return _public(line)


def notify(line_id: str, kind: str, message: str) -> None:
    """长任务完成或失败时写一条通知，离开页面后回来还能看到。"""
    try:
        from app.db import add_notification
        from pipeline import project as proj

        with LOCK:
            line = dict(LINES.get(line_id) or {})
        if not line:
            return
        pid = str(line.get("project_id") or "")
        label = str(line.get("label") or "后台任务")
        title = ""
        try:
            view = proj.project_view(pid)
            title = str(view.get("name") or pid)
        except Exception:  # noqa: BLE001
            title = pid
        station_map = {
            "previs": "previs",
            "multilang": "voice",
            "multilang-dub": "voice",
            "three-showcase": "character",
            "character-looks": "character",
        }
        add_notification(
            kind=kind,
            title=("已完成：" if kind == "success" else "失败：") + label,
            body=f"作品「{title}」{label}：{message}",
            target="/project/" + pid + "/studio/" + station_map.get(str(line.get("task") or ""), "home"),
            project_id=pid,
            account=str(line.get("account") or ""),
        )
    except Exception:  # noqa: BLE001
        pass


def cancel(line_id: str) -> dict[str, Any]:
    with LOCK:
        line = LINES.get(line_id)
        if not line:
            raise RuntimeError("找不到这条线路")
        if line.get("status") == "排队中":
            if line_id in GPU_QUEUE:
                GPU_QUEUE.remove(line_id)
            line.update(status="已取消", message="排队已取消", finished_at=now())
            return _public(line)
        if line.get("status") == "进行中":
            line.update(status="取消中", message="会在当前镜头或当前步骤做完后停下")
            pid = str(line.get("project_id") or "")
            target = _public(line)
        else:
            return _public(line)
    if pid:
        from pipeline.runtime import request_stop

        request_stop(pid)
        log_op(project_id=pid, action="取消线路", reason=f"用户在界面取消线路 {line_id}", target="主工作台")
    return target
