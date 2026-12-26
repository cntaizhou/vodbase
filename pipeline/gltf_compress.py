"""已有 GLB 模型压缩（glTF-Transform，MIT）。

在开发目录内用 Node 调用 @gltf-transform/core 的 dedup / prune / weld / quantize，
保留未压缩原件，输出压缩副本供 model-viewer 预览。不生成模型。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.db import log_op, now
from app.paths import ROOT
from pipeline import project as proj

SCRIPT = ROOT / "app" / "web" / "scripts" / "gltf_compress.mjs"


def _node() -> str:
    found = shutil.which("node")
    if not found:
        raise RuntimeError("本机没有找到 node，无法运行 glTF-Transform")
    return found


def compress_project_model(pid: str) -> dict[str, Any]:
    view = proj.project_view(pid)
    payload = view.get("payload") or {}
    folder = proj._dir(pid)
    character = dict(payload.get("character") or {})
    source_rel = str(character.get("model_file") or "")
    if not source_rel:
        candidate = folder / "角色" / "角色.glb"
        if candidate.is_file():
            source_rel = "角色/角色.glb"
    if not source_rel:
        raise RuntimeError("还没有可压缩的三维模型（角色.glb）。先生成三维角色或上传模型。")
    source = folder / source_rel
    if not source.is_file():
        raise RuntimeError("三维模型文件不存在，无法压缩")
    original_rel = source_rel.replace(".glb", "-未压缩.glb")
    original = folder / original_rel
    if not original.exists():
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, original)
    out_rel = source_rel.replace(".glb", "-compressed.glb")
    out_path = folder / out_rel
    if not SCRIPT.is_file():
        raise RuntimeError("缺少 scripts/gltf_compress.mjs，无法压缩模型")
    proc = subprocess.run(
        [_node(), str(SCRIPT), str(source), str(out_path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=180,
    )
    if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size < 200:
        raise RuntimeError((proc.stderr or proc.stdout or "glTF-Transform 压缩失败")[-240:])
    before = source.stat().st_size
    after = out_path.stat().st_size
    if after >= before:
        # 压缩没有变小就不替换预览
        out_path.unlink(missing_ok=True)
        raise RuntimeError(f"压缩后体积没有变小（原 {before} 字节），已保留原件")
    character["model_file"] = out_rel
    character["model_original"] = original_rel
    character["model_compress"] = {"before": before, "after": after, "engine": "glTF-Transform", "at": now()}
    payload["character"] = character
    proj._persist(view, payload, str(view.get("step") or "character"), str(view.get("status") or ""))
    log_op(project_id=pid, action="压缩三维模型", reason=f"glTF-Transform：{before} → {after} 字节，保留未压缩原件 {original_rel}", target="三维资产台")
    return proj.project_view(pid)
