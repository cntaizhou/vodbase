"""千幕本机服务状态与启停（千幕、Casdoor、ACE-Step、Postiz）。"""

from __future__ import annotations

import socket
from typing import Any

from app.paths import RUNTIME, ROOT


def _port_open(port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def status_all() -> list[dict[str, Any]]:
    """快速检查四个本机服务的端口/安装状态（只做 socket 探测，不阻塞页面）。"""
    casdoor_installed = (RUNTIME / "casdoor" / "extracted" / "casdoor.exe").is_file()
    ace_installed = (
        (RUNTIME / "ace-step" / "extracted" / "acestep" / "api_server.py").is_file()
        or (RUNTIME / "ace-step" / "ACE-Step-1.5" / "acestep" / "api_server.py").is_file()
    )
    postiz_dir = RUNTIME / "postiz"
    postiz_ready = (postiz_dir / "config").is_dir() or (ROOT / "deploy" / "postiz" / "docker-compose.yml").is_file()
    return [
        {
            "id": "qianmu",
            "name": "千幕服务",
            "port": 8765,
            "installed": True,
            "running": True,
            "startable": False,
            "note": "当前网页所在服务",
        },
        {
            "id": "casdoor",
            "name": "Casdoor 账号服务",
            "port": 8000,
            "installed": casdoor_installed,
            "running": _port_open(8000),
            "startable": casdoor_installed,
            "note": "登录、账号、角色与单点登录",
        },
        {
            "id": "ace-step",
            "name": "ACE-Step 1.5 配乐模型",
            "port": 8001,
            "installed": ace_installed,
            "running": _port_open(8001),
            "startable": ace_installed,
            "note": "本机原模型配乐（约占用 8.5GB 显存）",
        },
        {
            "id": "postiz",
            "name": "Postiz 海外发布",
            "port": 4007,
            "installed": postiz_ready,
            "running": _port_open(4007),
            "startable": postiz_ready,
            "note": "Docker 自托管的发帖与排期",
        },
    ]


def start_service(service_id: str) -> dict[str, Any]:
    key = str(service_id or "").strip().lower()
    if key == "casdoor":
        from pipeline import casdoor

        casdoor.ensure_daemon(timeout=60)
        casdoor.ensure_provisioned()
        return {"ok": True, "service": key, "note": "Casdoor 账号服务已启动。", "services": status_all()}
    if key in {"ace-step", "ace_step", "acestep"}:
        from pipeline import ace_music

        ace_music.ensure_api(timeout=300)
        return {"ok": True, "service": "ace-step", "note": "ACE-Step 1.5 配乐模型服务已启动。", "services": status_all()}
    if key == "postiz":
        from pipeline import postiz

        result = postiz.up_postiz()
        return {"ok": True, "service": key, "note": "Postiz 已启动。", "detail": result, "services": status_all()}
    raise RuntimeError("这个服务不需要单独启动，或服务名不正确。")
