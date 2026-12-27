"""千幕立体内容：为 3D 场景或产品展示生成简单的三维示意视图（三视角）。"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy


def _clear() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def _cube(name: str, location: tuple[float, float, float], scale: tuple[float, float, float], color: tuple[float, float, float, float]) -> None:
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    mat = bpy.data.materials.new(f"材质-{name}")
    mat.diffuse_color = color
    obj.data.materials.append(mat)


def _cylinder(name: str, location: tuple[float, float, float], radius: float, depth: float, color: tuple[float, float, float, float]) -> None:
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, location=location)
    obj = bpy.context.active_object
    obj.name = name
    mat = bpy.data.materials.new(f"材质-{name}")
    mat.diffuse_color = color
    obj.data.materials.append(mat)


def main() -> None:
    argv = sys.argv
    cfg_path = argv[argv.index("--") + 1] if "--" in argv else ""
    if not cfg_path or not Path(cfg_path).is_file():
        return
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    subtype = str(cfg.get("subtype") or "产品展示")
    out_dir = Path(cfg["out"])
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        pass
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    try:
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.94, 0.93, 0.9, 1)
            bg.inputs[1].default_value = 1.0
    except Exception:
        pass

    _clear()
    if subtype == "产品展示":
        _cube("台面", (0, 0, -0.1), (4.2, 4.2, 0.2), (0.85, 0.82, 0.76, 1))
        _cylinder("展示台", (0, 0, 0.35), 0.9, 0.5, (0.72, 0.7, 0.65, 1))
        _cylinder("产品主体", (0, 0, 1.05), 0.46, 0.9, (0.25, 0.42, 0.34, 1))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.32, location=(0, 0, 1.62))
        cap = bpy.context.active_object
        cap.name = "产品顶部"
        mat = bpy.data.materials.new("材质-顶部")
        mat.diffuse_color = (0.86, 0.76, 0.5, 1)
        cap.data.materials.append(mat)
        _cube("背景板", (0, 2.2, 1.1), (5, 0.12, 2.4), (0.9, 0.88, 0.82, 1))
    else:
        _cube("地面", (0, 0, -0.05), (7, 7, 0.1), (0.85, 0.82, 0.76, 1))
        _cube("后墙", (0, 2.4, 1.3), (6.4, 0.12, 2.6), (0.92, 0.9, 0.85, 1))
        _cube("左墙", (-2.6, 0, 1.3), (0.12, 4.8, 2.6), (0.88, 0.86, 0.8, 1))
        _cube("桌台", (0.6, 0.6, 0.45), (1.8, 0.9, 0.1), (0.62, 0.5, 0.38, 1))
        _cube("桌腿", (0.6, 0.6, 0.22), (0.12, 0.12, 0.44), (0.5, 0.4, 0.3, 1))
        _cube("角色白模", (-0.9, 0.2, 0.9), (0.5, 0.4, 1.8), (0.75, 0.73, 0.68, 1))
        _cube("柜子", (1.6, -0.9, 0.7), (0.9, 0.5, 1.4), (0.68, 0.65, 0.6, 1))
        _cube("盆栽", (-1.2, -0.9, 0.35), (0.35, 0.35, 0.7), (0.45, 0.58, 0.44, 1))

    views = [
        ("视图-1", (4.6, -5.6, 2.6), (math.radians(64), 0, math.radians(38))),
        ("视图-2", (0.0, -6.4, 2.4), (math.radians(68), 0, 0)),
        ("视图-3", (-4.4, -5.4, 2.7), (math.radians(64), 0, math.radians(-38))),
    ]
    for name, location, rotation in views:
        bpy.ops.object.light_add(type="AREA", location=(3.5, -3.5, 6))
        light = bpy.context.active_object
        light.name = f"主光-{name}"
        light.data.energy = 750
        bpy.ops.object.light_add(type="AREA", location=(-4, 1.5, 3.5))
        fill = bpy.context.active_object
        fill.name = f"补光-{name}"
        fill.data.energy = 250
        bpy.ops.object.camera_add(location=location, rotation=rotation)
        scene.camera = bpy.context.active_object
        scene.render.filepath = str(out_dir / f"{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
