from __future__ import annotations

import subprocess
from typing import Any

from app.toolpath import ensure_tool_path, which_tool


def _run(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=15)
        return out.strip().splitlines()[0]
    except Exception as exc:  # noqa: BLE001
        return f"不可用：{exc}"


def check_env() -> dict[str, Any]:
    ensure_tool_path()
    gpu = "没有在用"
    gpu_name = ""
    try:
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used", "--format=csv,noheader"],
            text=True,
            timeout=10,
        ).strip()
        gpu_name = raw
        util = raw.split(",")[1].strip().replace("%", "").strip()
        gpu = "正在用" if util.isdigit() and int(util) > 8 else "没有在用"
    except Exception:
        gpu_name = "未检测到 NVIDIA 显卡工具"
    return {
        "node": _run(["node", "-v"]) if which_tool("node") else "缺少 Node",
        "python": _run(["python", "--version"]) if which_tool("python") else "缺少 Python",
        "ffmpeg": _run([which_tool("ffmpeg") or "ffmpeg", "-version"]) if which_tool("ffmpeg") else "缺少 FFmpeg",
        "git": _run(["git", "--version"]) if which_tool("git") else "缺少 Git",
        "gpu": gpu,
        "gpu_detail": gpu_name,
        "ready": all(which_tool(x) for x in ("node", "python", "ffmpeg", "git")),
    }
