"""千幕白模预演：在 Blender 里按镜头搭一个简单白模场景并渲染一帧。"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy


def _clear() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def _cube(name: str, location: tuple[float, float, float], scale: tuple[float, float, float]) -> None:
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale


def main() -> None:
    argv = sys.argv
    cfg_path = argv[argv.index("--") + 1] if "--" in argv else ""
    if not cfg_path or not Path(cfg_path).is_file():
        return
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    out_dir = Path(cfg["out"])
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        pass
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.film_transparent = False
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    try:
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.92, 0.9, 0.86, 1)
            bg.inputs[1].default_value = 1.0
    except Exception:
        pass
    # 灯光
    bpy.ops.object.light_add(type="AREA", location=(3, -3, 6))
    light = bpy.context.active_object
    light.data.energy = 600
    # 相机
    bpy.ops.object.camera_add(location=(5, -7, 3), rotation=(math.radians(68), 0, math.radians(32)))
    camera = bpy.context.active_object
    scene.camera = camera
    shots = cfg.get("shots") or []
    for index, shot in enumerate(shots):
        _clear()
        # 重新建灯光、相机和地面
        bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))
        ground = bpy.context.active_object
        ground.name = "地面"
        mat = bpy.data.materials.get("白模地面") or bpy.data.materials.new("白模地面")
        mat.diffuse_color = (0.85, 0.82, 0.76, 1)
        ground.data.materials.append(mat)
        _cube("白模人物", (-0.8 if index % 2 == 0 else 0.9, 0.2, 0.9), (0.6, 0.45, 1.8))
        _cube("白模道具", (1.4 if index % 2 == 0 else -1.3, 0.6, 0.45), (0.9, 0.7, 0.9))
        _cube("白模背景", (0, 3.2, 1.2), (6, 0.3, 2.4))
        bpy.ops.object.light_add(type="AREA", location=(3, -3, 6))
        bpy.context.active_object.data.energy = 800
        bpy.ops.object.camera_add(location=(4.5, -6.5 + (index % 3) * 0.8, 2.8), rotation=(math.radians(68), 0, math.radians(32)))
        scene.camera = bpy.context.active_object
        name = str(shot.get("id") or f"S{index + 1:02d}")
        scene.render.filepath = str(out_dir / f"{name}-三维预演.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
