"""千幕立体内容：把已有 GLB/GLTF 三维资产放进 Blender 棚拍场景，渲染三张产品展示图。

用法：blender -b --python showcase_model.py -- <配置.json>
配置字段：glb（模型路径）、out（输出目录）、title（可选说明）。
输出：视图-1.png（正面）、视图-2.png（右前 45°）、视图-3.png（右侧）。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def _clear() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def _import_glb(path: Path) -> list:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    return [obj for obj in bpy.data.objects if obj not in before]


def _bbox(objects: list) -> tuple[Vector, Vector]:
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for obj in objects:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            lo.x = min(lo.x, world.x)
            lo.y = min(lo.y, world.y)
            lo.z = min(lo.z, world.z)
            hi.x = max(hi.x, world.x)
            hi.y = max(hi.y, world.y)
            hi.z = max(hi.z, world.z)
    if lo.x > hi.x:
        return Vector((-1.0, -1.0, 0.0)), Vector((1.0, 1.0, 2.0))
    return lo, hi


def _material(name: str, color: tuple[float, float, float, float]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.82
    return mat


def _plane(name: str, location: tuple[float, float, float], size: float, color: tuple[float, float, float, float]) -> None:
    bpy.ops.mesh.primitive_plane_add(size=size, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(_material(f"材质-{name}", color))


def _backdrop(name: str, location: tuple[float, float, float], scale: tuple[float, float, float], color: tuple[float, float, float, float]) -> None:
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(_material(f"材质-{name}", color))


def _add_light(name: str, location: tuple[float, float, float], energy: float, size: float) -> None:
    bpy.ops.object.light_add(type="AREA", location=location)
    light = bpy.context.active_object
    light.name = name
    light.data.energy = energy
    light.data.size = size
    target = Vector((0, 0, 1.0))
    direction = target - light.location
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _render_view(name: str, location: Vector, target: Vector, dest: Path, lens: float = 50.0) -> None:
    bpy.ops.object.camera_add(location=location)
    camera = bpy.context.active_object
    camera.name = f"相机-{name}"
    camera.data.lens = lens
    direction = target - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.filepath = str(dest)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(camera, do_unlink=True)


def main() -> None:
    argv = sys.argv
    cfg_path = argv[argv.index("--") + 1] if "--" in argv else ""
    if not cfg_path or not Path(cfg_path).is_file():
        return
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    glb = Path(str(cfg.get("glb") or ""))
    if not glb.is_file():
        raise SystemExit("找不到三维模型文件")
    out_dir = Path(str(cfg["out"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:  # noqa: BLE001
        pass
    scene.render.resolution_x = int(cfg.get("width") or 960)
    scene.render.resolution_y = int(cfg.get("height") or 540)
    scene.render.film_transparent = False
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    try:
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.94, 0.93, 0.90, 1)
            bg.inputs[1].default_value = 1.0
    except Exception:  # noqa: BLE001
        pass

    _clear()
    imported = _import_glb(glb)
    if not imported:
        raise SystemExit("模型里没有可渲染的对象")
    # 有些建模脚本会在角色外面套一个超大的背景球（Icosphere）；它会把取景撑大、把角色淹没，渲染时隐藏。
    meshes = [o for o in imported if o.type == "MESH"]
    if len(meshes) > 1:
        sized = sorted(meshes, key=lambda o: max(o.dimensions), reverse=True)
        biggest, second = max(sized[0].dimensions), max(sized[1].dimensions)
        if biggest > second * 2.2 and sized[0].name.split(".")[0].lower() in {"icosphere", "sphere", "背景", "backdrop"}:
            sized[0].hide_render = True
            sized[0].hide_viewport = True
            imported = [o for o in imported if o is not sized[0]]
    lo, hi = _bbox(imported)
    size = hi - lo
    center = (lo + hi) / 2
    # 把模型放到地面中心，按最大边长归一到约 2 个单位，保证不同模型都能取景
    longest = max(size.x, size.y, size.z, 1e-4)
    scale = 2.0 / longest
    offset = Vector((-center.x, -center.y, -lo.z))
    for obj in imported:
        if obj.parent is None:
            obj.location = (obj.location + offset) * scale
            obj.scale = obj.scale * scale
    # 重新计算归一后的高度，用于机位
    bpy.context.view_layer.update()
    new_lo, new_hi = _bbox(imported)
    height = max(0.4, new_hi.z - new_lo.z)
    radius = max(0.3, max(new_hi.x - new_lo.x, new_hi.y - new_lo.y) * 0.5)

    _plane("地面", (0, 0, 0), max(12.0, radius * 12), (0.50, 0.47, 0.42, 1))
    _backdrop("背景板", (0, radius * 3.2 + 2.0, height + 2.0), (radius * 8 + 8, 0.12, height + 5), (0.36, 0.34, 0.31, 1))
    _add_light("主光", (radius * 3.0 + 2.0, -radius * 3.2 - 2.5, height + 4.5), 1400.0, 4.0)
    _add_light("补光", (-radius * 3.2 - 2.0, -radius * 1.6 - 1.0, height + 2.2), 500.0, 3.0)
    _add_light("轮廓光", (0.0, radius * 2.6 + 2.0, height + 3.6), 700.0, 2.5)

    target = Vector((0, 0, height * 0.48))
    dist = max(3.2, radius * 3.0 + height * 1.35)
    views = [
        ("视图-1", Vector((0.0, -dist, height * 0.72))),
        ("视图-2", Vector((dist * 0.68, -dist * 0.72, height * 0.80))),
        ("视图-3", Vector((dist, -dist * 0.06, height * 0.66))),
    ]
    for name, loc in views:
        _render_view(name, loc, target, out_dir / f"{name}.png")


if __name__ == "__main__":
    main()
