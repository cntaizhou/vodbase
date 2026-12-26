"""已有 3D 资产（GLB/GLTF）用 Blender 后台渲染产品展示图。

复用 `runtime/blender` 里的 Blender，把作品 `角色/` 下已上传或已生成的 GLB 模型导入棚拍场景，
渲染三张展示图（正面、右前 45°、右侧）到作品 `立体展示/` 目录，并记入 payload.model_showcase。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from app.db import log_op, now
from pipeline import project as proj
from pipeline.character3d import blender_executable

SHOWCASE_SCRIPT = Path(__file__).resolve().parent / "blender" / "showcase_model.py"


def _find_model(pid: str) -> Path | None:
    folder = proj._dir(pid)
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    character = payload.get("character") or {}
    candidates: list[Path] = []
    rel_model = str(character.get("model_file") or "")
    if rel_model:
        candidates.append(folder / rel_model)
    candidates.extend(
        [
            folder / "角色" / "三维模型.glb",
            folder / "角色" / "三维模型.gltf",
            folder / "角色" / "角色.glb",
            folder / "角色" / "角色.gltf",
        ]
    )
    for item in candidates:
        if item.is_file() and item.stat().st_size > 500:
            return item
    if (folder / "角色").is_dir():
        for found in sorted((folder / "角色").glob("*.glb")):
            if found.is_file() and found.stat().st_size > 500:
                return found
    return None


def render_model_showcase(pid: str, width: int = 960, height: int = 540) -> dict[str, Any]:
    """把已有 GLB/GLTF 模型交给 Blender 渲染三张产品展示图；没有 Blender 或模型时给出明确说明。"""
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = proj._dir(pid)
    model = _find_model(pid)
    if not model:
        raise RuntimeError("作品里还没有可用的三维模型（GLB/GLTF）。先在三维资产台生成或上传一个模型。")
    exe = blender_executable()
    if not exe or not SHOWCASE_SCRIPT.is_file():
        raise RuntimeError("本机没有检测到 Blender，暂时不能后台渲染产品展示图。已保留 GLB/VRM 页面预览。")
    out_dir = folder / "立体展示"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("视图-*.png"):
        old.unlink(missing_ok=True)
    cfg_path = out_dir / "配置.json"
    cfg_path.write_text(
        json.dumps(
            {
                "glb": str(model.resolve()),
                "out": str(out_dir.resolve()),
                "width": int(width),
                "height": int(height),
                "title": str(view.get("title") or view.get("name") or ""),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    proc = subprocess.run(
        [str(exe), "-b", "--python", str(SHOWCASE_SCRIPT), "--", str(cfg_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=300,
    )
    files = sorted(out_dir.glob("视图-*.png"))
    if proc.returncode != 0 or len(files) < 1 or any(item.stat().st_size < 1000 for item in files):
        tail = (proc.stderr or proc.stdout or "")[-300:]
        raise RuntimeError("Blender 渲染产品展示图失败：" + tail.strip())
    frames = [str(item.relative_to(folder)).replace("\\", "/") for item in files]
    model_rel = str(model.relative_to(folder)).replace("\\", "/")
    info = {
        "frames": frames,
        "engine": "Blender",
        "model": model_rel,
        "width": int(width),
        "height": int(height),
        "views": ["正面", "右前 45°", "右侧"],
        "note": "把已有 GLB 模型导入 Blender 棚拍场景渲染的三张产品展示图；模型和页面预览（model-viewer）都保留。",
        "updated_at": now(),
    }
    payload["model_showcase"] = info
    proj._persist(view, payload, str(view.get("step") or "character"), str(view.get("status") or "已渲染产品展示图"))
    log_op(project_id=pid, action="Blender 渲染产品展示图", reason=f"{model_rel}：{len(frames)} 张", target="三维资产台")
    try:
        from pipeline.workspace import _append_schedule

        _append_schedule(pid, "Blender 渲染产品展示图", f"{model_rel}：{len(frames)} 张", "三维资产台")
    except Exception:  # noqa: BLE001
        pass
    return info
