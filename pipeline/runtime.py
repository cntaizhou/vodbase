from __future__ import annotations

import threading
from typing import Any

LOCK = threading.Lock()
RUNS: dict[str, dict[str, Any]] = {}
STOPS: set[str] = set()
AGENT_THREAD = threading.local()


def mark_agent_thread(active: bool) -> None:
    AGENT_THREAD.active = active


def is_agent_thread() -> bool:
    return bool(getattr(AGENT_THREAD, "active", False))


def request_stop(pid: str) -> None:
    with LOCK:
        STOPS.add(pid)
        job = RUNS.get(pid)
        if job:
            job["stop"] = True


def clear_stop(pid: str) -> None:
    with LOCK:
        STOPS.discard(pid)
        job = RUNS.get(pid)
        if job:
            job["stop"] = False


def stop_requested(pid: str) -> bool:
    with LOCK:
        return pid in STOPS or bool((RUNS.get(pid) or {}).get("stop"))


def is_running(pid: str) -> bool:
    with LOCK:
        job = RUNS.get(pid) or {}
        return bool(job.get("running"))


def claim_run(pid: str, stage: str) -> None:
    ident = threading.get_ident()
    with LOCK:
        job = RUNS.get(pid) or {}
        owner = job.get("owner")
        if job.get("running") and owner and owner != ident:
            raise RuntimeError("这部作品正在制作，没有再开一轮，也没有重复调用生成。")
        RUNS[pid] = {
            "running": True,
            "owner": ident,
            "stage": stage,
            "stop": pid in STOPS,
            "depth": int(job.get("depth") or 0) + 1,
        }


def release_run(pid: str) -> None:
    ident = threading.get_ident()
    with LOCK:
        job = RUNS.get(pid)
        if not job:
            return
        if job.get("owner") and job.get("owner") != ident:
            return
        depth = int(job.get("depth") or 1) - 1
        if depth <= 0:
            RUNS.pop(pid, None)
        else:
            job["depth"] = depth
            RUNS[pid] = job


def bind_worker(account: str, source: str) -> None:
    from app.runtime_ctx import bind_call

    bind_call(account, source)


def run_status(pid: str) -> dict[str, Any]:
    with LOCK:
        job = dict(RUNS.get(pid) or {})
        job["stop"] = pid in STOPS or bool(job.get("stop"))
        job["running"] = bool(job.get("running"))
        return job
