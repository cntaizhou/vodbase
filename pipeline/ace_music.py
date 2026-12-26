"""ACE-Step 1.5 本机音乐生成接入（ACE-Music/ACE-Step-1.5，MIT）。

本机部署在 runtime/ace-step/：Windows 便携包解压后的 python_embedded 与
acestep/api_server.py（REST API，默认 http://127.0.0.1:8001）。模型来自 ModelScope。

流程：确保 API 服务在跑（必要时后台启动）→ POST /release_task → 轮询 /query_result
→ GET /v1/audio 下载音频到作品「配乐/」。用户已提供音乐时仍优先用用户的音乐。
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

from app.db import log_op, now
from app.paths import RUNTIME
from pipeline import project as proj

ACE_ROOT = RUNTIME / "ace-step"
API_BASE = os.environ.get("ACESTEP_API_URL", "http://127.0.0.1:8001").rstrip("/")

MOOD_PROMPTS: dict[str, dict[str, Any]] = {
    "calm": {
        "label": "舒缓",
        "prompt": "Calm cinematic instrumental background music, soft piano and warm strings, slow gentle pulse, 72 bpm, serene and spacious, no vocals",
        "bpm": 72,
    },
    "warm": {
        "label": "温暖",
        "prompt": "Warm heartfelt instrumental background music, acoustic guitar and soft pads, cozy nostalgic mood, 84 bpm, no vocals",
        "bpm": 84,
    },
    "bright": {
        "label": "明快",
        "prompt": "Bright upbeat instrumental commercial background music, clean synth plucks and light percussion, energetic and optimistic, 104 bpm, no vocals",
        "bpm": 104,
    },
    "tense": {
        "label": "悬疑",
        "prompt": "Tense suspense instrumental background music, low drone, ticking pulse and dissonant strings, mysterious cinematic mood, 78 bpm, no vocals",
        "bpm": 78,
    },
}

_LAST_API_START: dict[str, Any] = {"at": 0.0, "proc": None}


def _port_open(host: str, port: int = 8001) -> bool:
    import socket

    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def _candidate_roots() -> list[Path]:
    return [
        ACE_ROOT / "ACE-Step-1.5",
        ACE_ROOT / "extracted",
        ACE_ROOT,
    ]


def _api_script() -> Path | None:
    for base in _candidate_roots():
        item = base / "acestep" / "api_server.py"
        if item.is_file():
            return item
    return None


def _python_exe() -> Path | None:
    script = _api_script()
    if script:
        app_root = script.parent.parent
        for name in ("python_embeded", "python_embedded", ".venv"):
            folder = app_root / name
            for exe in (folder / "python.exe", folder / "Scripts" / "python.exe"):
                if exe.is_file():
                    return exe
    for base in _candidate_roots():
        for name in ("python_embeded", "python_embedded", ".venv"):
            folder = base / name
            for exe in (folder / "python.exe", folder / "Scripts" / "python.exe"):
                if exe.is_file():
                    return exe
    return None


def _app_root() -> Path | None:
    script = _api_script()
    if not script:
        return None
    return script.parent.parent


def install_state() -> dict[str, Any]:
    python = _python_exe()
    script = _api_script()
    app_root = _app_root()
    checkpoints = (app_root / "checkpoints") if app_root else None
    models = []
    if checkpoints and checkpoints.is_dir():
        for sub in checkpoints.iterdir():
            if sub.is_dir():
                models.append(sub.name)
    return {
        "installed": bool(python and script),
        "python": str(python) if python else "",
        "script": str(script) if script else "",
        "app_root": str(app_root) if app_root else "",
        "checkpoints": str(checkpoints) if checkpoints else "",
        "models": models,
        "port_open": _port_open("127.0.0.1", 8001),
        "api_base": API_BASE,
        "package": "ACE-Step-1.5（ACE-Music/ACE-Step-1.5，MIT）",
    }


def _health() -> dict[str, Any] | None:
    try:
        with httpx.Client(timeout=3, trust_env=False) as client:
            res = client.get(API_BASE + "/health")
            if res.status_code < 400:
                return res.json()
    except Exception:  # noqa: BLE001
        pass
    return None


def api_running() -> bool:
    if not _port_open("127.0.0.1", 8001):
        return False
    return _health() is not None


def ensure_api(timeout: float = 300.0, lm_model: str = "acestep-5Hz-lm-0.6B") -> bool:
    """确保 ACE-Step API 服务在跑；没跑就用便携包 python 后台启动并等待端口。"""
    if api_running():
        return True
    python = _python_exe()
    script = _api_script()
    app_root = _app_root()
    if not python or not script or not app_root:
        raise RuntimeError("ACE-Step 1.5 还没有安装到 runtime/ace-step（需要解压便携包并下载模型）。")
    env = os.environ.copy()
    env.setdefault("ACESTEP_DOWNLOAD_SOURCE", "modelscope")
    env.setdefault("ACESTEP_LM_BACKEND", "pt")
    env.setdefault("PYTHONUTF8", "1")
    log_path = ACE_ROOT / "api_server.log"
    log_file = log_path.open("a", encoding="utf-8", errors="ignore")
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(
        [
            str(python),
            "-u",
            str(script),
            "--port",
            "8001",
            "--download-source",
            "modelscope",
            "--lm-model-path",
            lm_model,
        ],
        cwd=str(app_root),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        creationflags=creation,
    )
    _LAST_API_START.update({"at": time.time(), "proc": proc, "log": str(log_path)})
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(3)
        if proc.poll() is not None:
            tail = ""
            try:
                tail = log_path.read_text(encoding="utf-8", errors="ignore")[-300:]
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(f"ACE-Step API 启动后退出（exit {proc.returncode}）。{tail}")
        if api_running():
            return True
    raise RuntimeError(f"等待 ACE-Step API 启动超时（{int(timeout)} 秒）。可以查看 {log_path}")


def _mood(mood: str) -> tuple[str, dict[str, Any]]:
    key = str(mood or "calm").strip().lower()
    if key not in MOOD_PROMPTS:
        key = "calm"
    return key, MOOD_PROMPTS[key]


def _download_audio(file_url: str, dest: Path, timeout: float = 120.0) -> None:
    url = file_url if file_url.startswith("http") else API_BASE + file_url
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=True) as client:
        with client.stream("GET", url) as res:
            res.raise_for_status()
            with dest.open("wb") as handle:
                for chunk in res.iter_bytes():
                    handle.write(chunk)
    if not dest.is_file() or dest.stat().st_size < 2000:
        raise RuntimeError("ACE-Step 返回的音频文件太小，没有保存")


def generate_ace_music(
    pid: str,
    mood: str = "calm",
    seconds: float | None = None,
    *,
    prompt_override: str = "",
    timeout: float = 900.0,
) -> dict[str, Any]:
    """用 ACE-Step 1.5 本机生成配乐，写入作品「配乐/」。失败时抛错，由调用方决定是否回退。"""
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = proj._dir(pid)
    key, spec = _mood(mood)
    total_shots = sum(max(0.0, float(item.get("duration") or 0)) for item in (payload.get("storyboard") or []))
    target = float(seconds) if seconds else (total_shots or 15.0)
    target = max(10.0, min(300.0, target))
    ensure_api()
    prompt = str(prompt_override or "").strip() or str(spec["prompt"])
    body: dict[str, Any] = {
        "prompt": prompt,
        "lyrics": "",
        "thinking": False,
        "model": "acestep-v15-turbo",
        "audio_duration": round(target, 1),
        "bpm": int(spec["bpm"]),
        "time_signature": "4",
        "inference_steps": 8,
        "batch_size": 1,
        "audio_format": "mp3",
        "use_random_seed": True,
        "lm_model_path": "acestep-5Hz-lm-0.6B",
        "lm_backend": "pt",
    }
    with httpx.Client(timeout=60, trust_env=False) as client:
        res = client.post(API_BASE + "/release_task", json=body)
        if res.status_code >= 400:
            raise RuntimeError(f"ACE-Step 提交失败 HTTP {res.status_code}: {res.text[:200]}")
        data = res.json()
        task_id = str(((data.get("data") or {}) if isinstance(data, dict) else {}).get("task_id") or "")
        if not task_id:
            raise RuntimeError(f"ACE-Step 没有返回任务号：{str(data)[:200]}")
        deadline = time.time() + timeout
        audio_url = ""
        last_status: Any = None
        while time.time() < deadline:
            time.sleep(3)
            q = client.post(API_BASE + "/query_result", json={"task_id_list": [task_id]})
            if q.status_code >= 400:
                continue
            items = q.json().get("data") or []
            if not items:
                continue
            item = items[0]
            last_status = item.get("status")
            if int(item.get("status") or 0) == 1:
                result_raw = item.get("result")
                try:
                    parsed = json.loads(result_raw) if isinstance(result_raw, str) else result_raw
                except Exception:  # noqa: BLE001
                    parsed = []
                for row in parsed or []:
                    if isinstance(row, dict) and str(row.get("file") or "").startswith("/v1/audio"):
                        audio_url = str(row["file"])
                        break
                if audio_url:
                    break
                raise RuntimeError(f"ACE-Step 任务成功但没有返回音频地址：{str(item)[:200]}")
            if int(item.get("status") or 0) == 2:
                raise RuntimeError(f"ACE-Step 生成失败：{str(item)[:240]}")
        if not audio_url:
            raise RuntimeError(f"等待 ACE-Step 生成超时（{int(timeout)} 秒），最后状态 {last_status}")
    dest = folder / "配乐" / f"ACE-Step配乐-{key}.mp3"
    _download_audio(audio_url, dest)
    info = {
        "file": f"配乐/{dest.name}",
        "name": dest.stem,
        "mood": key,
        "mood_label": spec["label"],
        "seconds": round(target, 2),
        "bpm": int(spec["bpm"]),
        "engine": "ACE-Step 1.5（本机，acestep-v15-turbo）",
        "task_id": task_id,
        "prompt": prompt,
        "at": now(),
        "note": "由本机 ACE-Step 1.5 生成；用户上传的音乐仍优先使用。",
    }
    payload["bgm_generated"] = info
    proj._persist(view, payload, str(view.get("step") or "timeline"), str(view.get("status") or ""))
    log_op(project_id=pid, action="ACE-Step 生成配乐", reason=f"情绪 {spec['label']}，约 {round(target, 1)} 秒", target="剪辑时间线台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "ACE-Step 生成配乐", f"情绪 {spec['label']}，约 {round(target, 1)} 秒", "剪辑时间线台")
    except Exception:  # noqa: BLE001
        pass
    return info
