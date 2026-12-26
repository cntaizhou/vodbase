from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.paths import ROOT

CANDIDATES = (
    ROOT / "vendor" / "ffmpeg-skill" / "scripts",
    ROOT / "vendor" / "ffmpeg-skill",
    ROOT / "runtime" / "ffmpeg-skill" / "scripts",
    ROOT / "skills" / "ffmpeg-skill" / "scripts",
)


def skill_script(name: str) -> Path | None:
    for folder in CANDIDATES:
        path = folder / name
        if path.exists():
            return path
    return None


def skill_ready() -> bool:
    return all(skill_script(name) for name in ("join.py", "caption.py", "loudness.py", "probe.py"))


def run_skill(name: str, args: list[str], timeout: int = 600) -> dict[str, Any]:
    script = skill_script(name)
    if not script:
        raise FileNotFoundError(f"还没有找到剪辑工具 {name}")
    cmd = [sys.executable, str(script), *args, "--json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)
    payload: dict[str, Any] = {}
    raw = (proc.stdout or "").strip()
    if raw:
        try:
            payload = json.loads(raw.splitlines()[-1])
        except json.JSONDecodeError:
            payload = {"raw": raw[-800:]}
    if proc.returncode != 0:
        detail = ""
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or "")
            elif err:
                detail = str(err)
        raise RuntimeError(detail or (proc.stderr or raw or f"{name} 没有完成")[:300])
    payload["ok"] = True
    payload["tool"] = name
    return payload
