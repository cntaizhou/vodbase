from __future__ import annotations

import os
import shutil
from pathlib import Path


def _windows_registry_path() -> str:
    if os.name != "nt":
        return ""
    try:
        import winreg
    except ImportError:
        return ""
    chunks: list[str] = []
    locations = (
        (winreg.HKEY_CURRENT_USER, r"Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    )
    for root, sub in locations:
        try:
            with winreg.OpenKey(root, sub) as key:
                value, _ = winreg.QueryValueEx(key, "Path")
                if value:
                    chunks.append(str(value))
        except OSError:
            continue
    return os.pathsep.join(chunks)


_ORIGINAL_PATH = os.environ.get("PATH", "")
_PATH_READY = False


def ensure_tool_path() -> None:
    global _PATH_READY
    if _PATH_READY:
        return
    extra = _windows_registry_path()
    local_ffmpeg = Path.home() / "AppData" / "Local" / "ffmpeg"
    extras: list[str] = []
    if extra:
        extras.append(extra)
    if local_ffmpeg.exists():
        for bin_dir in local_ffmpeg.glob("*/bin"):
            extras.append(str(bin_dir))
        direct = local_ffmpeg / "bin"
        if direct.exists():
            extras.append(str(direct))
    seen: set[str] = set()
    parts: list[str] = []
    for chunk in extras + [_ORIGINAL_PATH]:
        for item in chunk.split(os.pathsep):
            key = item.strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            parts.append(item.strip())
    os.environ["PATH"] = os.pathsep.join(parts)
    _PATH_READY = True


def which_tool(name: str) -> str | None:
    ensure_tool_path()
    return shutil.which(name)
