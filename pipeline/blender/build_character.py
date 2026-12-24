"""在 Blender 后台按定妆图做成可编辑角色。由 blender -b --python 调用。"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "character-3d" / "scripts"))
from forms import loft  # noqa: E402


def _args() -> dict:
    raw = sys.argv[sys.argv.index("--") + 1 :]
    if not raw:
        raise SystemExit("缺少参数 JSON")
    return json.loads(Path(raw[0]).read_text(encoding="utf-8"))


def _clear() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0


def _mat(name: str, color: tuple[float, float, float], rough: float = 0.55) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    try:
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*color, 1.0)
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = rough
    except Exception:
        pass
    return mat


def _tex_mat(name: str, image_path: str, fallback: tuple[float, float, float]) -> bpy.types.Material:
    mat = _mat(name, fallback, 0.5)
    if not image_path or not Path(image_path).is_file():
        return mat
    try:
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(image_path)
        tex.interpolation = "Cubic"
        if bsdf:
            links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    except Exception:
        pass
    return mat


def _assign(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def _mesh(name: str, primitive: str, **kwargs) -> bpy.types.Object:
    getattr(bpy.ops.mesh, primitive)(**kwargs)
    obj = bpy.context.active_object
    obj.name = name
    return obj


def _smooth(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.shade_smooth()
    obj.select_set(False)


def build_meshes(look: dict) -> dict[str, bpy.types.Object]:
    skin = tuple(look.get("skin") or (0.86, 0.68, 0.56))
    hair_c = tuple(look.get("hair") or (0.12, 0.09, 0.08))
    cloth = tuple(look.get("cloth") or (0.18, 0.24, 0.38))
    pants_c = tuple(look.get("pants") or (0.12, 0.12, 0.13))
    shoe_c = tuple(look.get("shoe") or (0.1, 0.1, 0.1))
    mats = {
        "skin": _mat("皮肤", skin, 0.48),
        "hair": _mat("头发", hair_c, 0.62),
        "cloth": _mat("上衣", cloth, 0.7),
        "pants": _mat("下装", pants_c, 0.72),
        "shoe": _mat("鞋", shoe_c, 0.45),
        "eye": _mat("眼睛", (0.12, 0.1, 0.09), 0.25),
        "white": _mat("眼白", (0.93, 0.93, 0.91), 0.3),
    }
    scale = float(look.get("height_scale") or 1.0)
    width = float(look.get("width_scale") or 1.0)
    s = scale
    w = width

    head = loft(
        "头",
        [
            (1.40 * s, 0.045 * s, 0.04 * s, 0.04 * s, 0.00),
            (1.45 * s, 0.078 * s, 0.072 * s, 0.062 * s, -0.004),
            (1.51 * s, 0.098 * s, 0.092 * s, 0.078 * s, -0.006),
            (1.57 * s, 0.104 * s, 0.096 * s, 0.088 * s, -0.002),
            (1.63 * s, 0.096 * s, 0.082 * s, 0.090 * s, 0.004),
            (1.68 * s, 0.070 * s, 0.058 * s, 0.072 * s, 0.008),
            (1.715 * s, 0.022 * s, 0.020 * s, 0.024 * s, 0.010),
        ],
        mats["skin"],
        steps=3,
        sides=32,
    )
    hair = loft(
        "头发",
        [
            (1.575 * s, 0.092 * s, 0.006 * s, 0.112 * s, 0.034),
            (1.62 * s, 0.100 * s, 0.010 * s, 0.116 * s, 0.030),
            (1.67 * s, 0.096 * s, 0.016 * s, 0.110 * s, 0.024),
            (1.71 * s, 0.070 * s, 0.016 * s, 0.088 * s, 0.018),
            (1.738 * s, 0.022 * s, 0.010 * s, 0.026 * s, 0.012),
        ],
        mats["hair"],
        steps=3,
        sides=28,
    )
    neck = _mesh("颈", "primitive_cylinder_add", radius=0.042 * s, depth=0.09 * s, location=(0, 0, 1.385 * s))
    torso = loft(
        "胸廓",
        [
            (0.90 * s, 0.13 * w, 0.09 * s, 0.08 * s, 0.00),
            (1.02 * s, 0.125 * w, 0.085 * s, 0.075 * s, 0.00),
            (1.16 * s, 0.155 * w, 0.100 * s, 0.085 * s, 0.00),
            (1.28 * s, 0.168 * w, 0.090 * s, 0.080 * s, 0.00),
            (1.34 * s, 0.12 * w, 0.070 * s, 0.060 * s, 0.00),
        ],
        mats["cloth"],
        steps=3,
        sides=28,
    )
    shirt = loft(
        "上衣",
        [
            (0.92 * s, 0.145 * w, 0.100 * s, 0.090 * s, 0.00),
            (1.04 * s, 0.140 * w, 0.098 * s, 0.086 * s, 0.00),
            (1.18 * s, 0.172 * w, 0.112 * s, 0.096 * s, 0.00),
            (1.30 * s, 0.180 * w, 0.100 * s, 0.088 * s, 0.00),
            (1.35 * s, 0.10 * w, 0.060 * s, 0.055 * s, 0.00),
        ],
        mats["cloth"],
        steps=3,
        sides=28,
    )
    pelvis = loft(
        "骨盆",
        [
            (0.78 * s, 0.12 * w, 0.085 * s, 0.08 * s, 0.00),
            (0.88 * s, 0.135 * w, 0.095 * s, 0.085 * s, 0.00),
            (0.96 * s, 0.13 * w, 0.09 * s, 0.08 * s, 0.00),
        ],
        mats["pants"],
        steps=2,
        sides=24,
    )
    parts = {
        "pelvis": pelvis,
        "torso": torso,
        "neck": neck,
        "head": head,
        "hair": hair,
        "shirt": shirt,
        "skirt": pelvis,
    }
    for side, sign in (("L", 1), ("R", -1)):
        shoulder = _mesh(f"肩{side}", "primitive_uv_sphere_add", radius=0.048 * s, location=(sign * 0.175 * w, 0, 1.28 * s))
        upper = _mesh(
            f"上臂{side}",
            "primitive_cylinder_add",
            radius=0.038 * s,
            depth=0.26 * s,
            location=(sign * 0.195 * w, 0, 1.14 * s),
        )
        lower = _mesh(
            f"前臂{side}",
            "primitive_cylinder_add",
            radius=0.032 * s,
            depth=0.24 * s,
            location=(sign * 0.20 * w, 0, 0.90 * s),
        )
        hand = _mesh(f"手{side}", "primitive_uv_sphere_add", radius=0.034 * s, location=(sign * 0.20 * w, -0.01, 0.76 * s))
        hand.scale = (0.75, 0.55, 1.15)
        thigh = _mesh(
            f"大腿{side}",
            "primitive_cylinder_add",
            radius=0.052 * s,
            depth=0.38 * s,
            location=(sign * 0.07 * w, 0, 0.64 * s),
        )
        shin = _mesh(
            f"小腿{side}",
            "primitive_cylinder_add",
            radius=0.040 * s,
            depth=0.40 * s,
            location=(sign * 0.07 * w, 0, 0.26 * s),
        )
        foot = _mesh(f"脚{side}", "primitive_cube_add", size=0.08 * s, location=(sign * 0.07 * w, -0.025, 0.05 * s))
        foot.scale = (0.75, 1.8, 0.55)
        parts.update(
            {
                f"shoulder_{side}": shoulder,
                f"upper_{side}": upper,
                f"lower_{side}": lower,
                f"hand_{side}": hand,
                f"thigh_{side}": thigh,
                f"shin_{side}": shin,
                f"foot_{side}": foot,
            }
        )
        _assign(shoulder, mats["cloth"])
        _assign(upper, mats["cloth"])
        _assign(lower, mats["cloth"])
        _assign(hand, mats["skin"])
        _assign(thigh, mats["pants"])
        _assign(shin, mats["pants"])
        _assign(foot, mats["shoe"])

    _assign(neck, mats["skin"])
    for obj in parts.values():
        if obj.name not in {"头", "头发", "胸廓", "上衣", "骨盆"}:
            _smooth(obj)
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        obj.select_set(False)
    return parts


def build_armature(scale: float, width: float) -> bpy.types.Object:
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "骨架"
    arm = arm_obj.data
    arm.name = "骨架"
    bones = arm.edit_bones
    root = bones[0]
    root.name = "根"
    root.head = (0, 0, 0)
    root.tail = (0, 0, 0.12 * scale)
    w = width

    def add(name: str, head, tail, parent: str | None = None):
        bone = bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent:
            bone.parent = bones[parent]
        return bone

    add("髋", (0, 0, 0.88 * scale), (0, 0, 1.00 * scale), "根")
    add("脊柱", (0, 0, 1.00 * scale), (0, 0, 1.28 * scale), "髋")
    add("颈骨", (0, 0, 1.28 * scale), (0, 0, 1.40 * scale), "脊柱")
    add("头骨", (0, 0, 1.40 * scale), (0, 0, 1.68 * scale), "颈骨")
    for side, sign in (("L", 1), ("R", -1)):
        add(f"上臂{side}", (sign * 0.16 * w, 0, 1.28 * scale), (sign * 0.20 * w, 0, 1.02 * scale), "脊柱")
        add(f"前臂{side}", (sign * 0.20 * w, 0, 1.02 * scale), (sign * 0.20 * w, 0, 0.80 * scale), f"上臂{side}")
        add(f"手骨{side}", (sign * 0.20 * w, 0, 0.80 * scale), (sign * 0.20 * w, -0.02, 0.74 * scale), f"前臂{side}")
        add(f"大腿{side}", (sign * 0.07 * w, 0, 0.88 * scale), (sign * 0.07 * w, 0, 0.48 * scale), "髋")
        add(f"小腿{side}", (sign * 0.07 * w, 0, 0.48 * scale), (sign * 0.07 * w, 0, 0.08 * scale), f"大腿{side}")
        add(f"脚骨{side}", (sign * 0.07 * w, 0, 0.08 * scale), (sign * 0.07 * w, 0.1, 0.03 * scale), f"小腿{side}")
        add(f"膝修{side}", (sign * 0.07 * w, 0.04, 0.48 * scale), (sign * 0.07 * w, 0.08, 0.48 * scale), f"小腿{side}")
        add(f"肘修{side}", (sign * 0.20 * w, -0.03, 1.02 * scale), (sign * 0.20 * w, -0.07, 1.02 * scale), f"前臂{side}")
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def bind(parts: dict[str, bpy.types.Object], arm_obj: bpy.types.Object) -> None:
    mapping = {
        "pelvis": "髋",
        "torso": "脊柱",
        "neck": "颈骨",
        "head": "头骨",
        "hair": "头骨",
        "shirt": "脊柱",
        "skirt": "髋",
        "shoulder_L": "上臂L",
        "shoulder_R": "上臂R",
        "upper_L": "上臂L",
        "upper_R": "上臂R",
        "lower_L": "前臂L",
        "lower_R": "前臂R",
        "hand_L": "手骨L",
        "hand_R": "手骨R",
        "thigh_L": "大腿L",
        "thigh_R": "大腿R",
        "shin_L": "小腿L",
        "shin_R": "小腿R",
        "foot_L": "脚骨L",
        "foot_R": "脚骨R",
    }
    seen = set()
    for key, bone in mapping.items():
        obj = parts[key]
        if obj.name in seen:
            continue
        seen.add(obj.name)
        obj.parent = arm_obj
        group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        indices = [v.index for v in obj.data.vertices]
        group.add(indices, 1.0, "REPLACE")
        modifier = obj.modifiers.new("绑定", "ARMATURE")
        modifier.object = arm_obj


def add_correctives(parts: dict[str, bpy.types.Object]) -> None:
    for side in ("L", "R"):
        shin = parts[f"shin_{side}"]
        shin.shape_key_add(name="Basis")
        key = shin.shape_key_add(name="膝屈修正")
        for vert in key.data:
            if vert.co.z > 0.02:
                vert.co.y += 0.008
                vert.co.x *= 1.02
        key.value = 0.0
        lower = parts[f"lower_{side}"]
        lower.shape_key_add(name="Basis")
        elbow = lower.shape_key_add(name="肘屈修正")
        for vert in elbow.data:
            if abs(vert.co.z) < 0.04:
                vert.co.y += 0.006
        elbow.value = 0.0


def add_check_action(arm_obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    action = bpy.data.actions.new("动画检查")
    arm_obj.animation_data_create()
    arm_obj.animation_data.action = action
    pose = arm_obj.pose.bones

    def key_rot(name: str, frame: int, rot) -> None:
        bone = pose[name]
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = rot
        bone.keyframe_insert(data_path="rotation_euler", frame=frame)

    for frame, arm, knee in ((1, 0.0, 0.0), (12, 0.9, 0.0), (24, 0.2, 1.1), (36, 0.0, 0.0)):
        key_rot("上臂L", frame, (arm, 0, 0))
        key_rot("前臂L", frame, (arm * 0.4, 0, 0))
        key_rot("小腿L", frame, (knee, 0, 0))
        key_rot("大腿L", frame, (-knee * 0.25, 0, 0))
    bpy.ops.object.mode_set(mode="OBJECT")
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 36
    scene.frame_set(1)
    for side in ("L", "R"):
        shin = bpy.data.objects.get(f"小腿{side}")
        if shin and shin.data.shape_keys:
            driver = shin.data.shape_keys.key_blocks["膝屈修正"].driver_add("value")
            driver.driver.type = "SCRIPTED"
            var = driver.driver.variables.new()
            var.name = "knee"
            var.targets[0].id = arm_obj
            var.targets[0].data_path = f'pose.bones["小腿{side}"].rotation_euler[0]'
            driver.driver.expression = "min(1.0, abs(knee) / 1.1)"


def project_look(parts: dict[str, bpy.types.Object], look_path: str, look: dict) -> None:
    look_path = str(look.get("projection") or look_path)
    if not look_path or not Path(look_path).is_file():
        return
    meshes = []
    seen = set()
    for obj in parts.values():
        if obj.name in seen or obj.type != "MESH":
            continue
        seen.add(obj.name)
        meshes.append(obj)
    if not meshes:
        return
    xs, zs = [], []
    for obj in meshes:
        for vert in obj.data.vertices:
            co = obj.matrix_world @ vert.co
            xs.append(co.x)
            zs.append(co.z)
    xmin, xmax = min(xs), max(xs)
    zmin, zmax = min(zs), max(zs)
    box = look.get("person_box") or [0.28, 0.04, 0.72, 0.96]
    bx0, by0, bx1, by1 = [float(v) for v in box]
    for obj in meshes:
        mesh = obj.data
        if not mesh.uv_layers:
            mesh.uv_layers.new(name="UVMap")
        uv = mesh.uv_layers.active.data
        base = mesh.materials[0] if mesh.materials else None
        fallback = tuple(base.diffuse_color[:3]) if base else (0.5, 0.5, 0.5)
        tex = _tex_mat(f"{obj.name}-定妆", look_path, fallback)
        if len(mesh.materials) < 2:
            mesh.materials.append(tex)
        else:
            mesh.materials[1] = tex
        project_this = obj.name != "头发"
        for poly in mesh.polygons:
            front = project_this and poly.normal.y < -0.02
            poly.material_index = 1 if front else 0
            for loop_index in poly.loop_indices:
                vert = mesh.vertices[mesh.loops[loop_index].vertex_index]
                co = obj.matrix_world @ vert.co
                nx = 0.0 if xmax == xmin else (co.x - xmin) / (xmax - xmin)
                nz = 0.0 if zmax == zmin else (co.z - zmin) / (zmax - zmin)
                u = bx0 + nx * (bx1 - bx0)
                v_img = by0 + (1.0 - nz) * (by1 - by0)
                uv[loop_index].uv = (u, 1.0 - v_img)


def place_reference(path: str, scale: float) -> None:
    if not path or not Path(path).is_file():
        return
    img = bpy.data.images.load(path)
    empty = bpy.data.objects.new("定妆参考", None)
    empty.empty_display_type = "IMAGE"
    empty.data = img
    empty.location = (0.85, 0, 0.9 * scale)
    empty.rotation_euler = (math.radians(90), 0, math.radians(90))
    empty.scale = (0.9, 0.9, 0.9)
    empty.hide_render = True
    bpy.context.collection.objects.link(empty)


def setup_world() -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 720
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    world = bpy.data.worlds.new("灰底")
    world.color = (0.82, 0.82, 0.82)
    scene.world = world
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "TEXTURE"
    shading.show_shadows = True
    light_data = bpy.data.lights.new("主光", "SUN")
    light_data.energy = 2.0
    light = bpy.data.objects.new("主光", light_data)
    light.rotation_euler = (math.radians(45), math.radians(15), math.radians(30))
    bpy.context.collection.objects.link(light)
    cam_data = bpy.data.cameras.new("相机")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("相机", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam


def look_at(cam: bpy.types.Object, target: Vector, distance: float, yaw_deg: float, ortho: float) -> None:
    yaw = math.radians(yaw_deg)
    cam.location = target + Vector((math.sin(yaw) * distance, -math.cos(yaw) * distance, 0.04))
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = ortho


def render_shot(path: Path, target: Vector, yaw: float, ortho: float) -> None:
    cam = bpy.context.scene.camera
    look_at(cam, target, 4.0, yaw, ortho)
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def apply_pose_for_check(arm_obj: bpy.types.Object, frame: int) -> None:
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()


def main() -> None:
    cfg = _args()
    look_path = Path(cfg["look"])
    out_dir = Path(cfg["out"])
    blend_path = Path(cfg["blend"])
    stage = cfg.get("stage") or "all"
    look = cfg.get("look_info") or {}
    scale = float(look.get("height_scale") or 1.0)
    width = float(look.get("width_scale") or 1.0)
    out_dir.mkdir(parents=True, exist_ok=True)
    _clear()
    parts = build_meshes(look)
    project_look(parts, str(look_path), look)
    arm = build_armature(scale, width)
    bind(parts, arm)
    add_correctives(parts)
    add_check_action(arm)
    place_reference(str(look_path), scale)
    setup_world()
    head_target = Vector((0, 0, 1.56 * scale))
    body_target = Vector((0, 0, 0.88 * scale))
    renders = {}
    if stage in {"head", "all"}:
        for name, yaw in (("正面", 0), ("四分之三", 45), ("侧面", 90)):
            dest = out_dir / f"头部-{name}.png"
            render_shot(dest, head_target, yaw, 0.42 * scale)
            renders[f"head_{name}"] = str(dest)
    if stage in {"body", "all"}:
        for name, yaw in (("正面", 0), ("侧面", 90), ("背面", 180), ("四分之三", 40)):
            dest = out_dir / f"全身-{name}.png"
            render_shot(dest, body_target, yaw, 1.95 * scale)
            renders[f"body_{name}"] = str(dest)
        apply_pose_for_check(arm, 12)
        dest = out_dir / "动画检查-抬臂.png"
        render_shot(dest, body_target, 20, 1.95 * scale)
        renders["anim_arm"] = str(dest)
        apply_pose_for_check(arm, 24)
        dest = out_dir / "动画检查-屈膝.png"
        render_shot(dest, body_target, 20, 1.95 * scale)
        renders["anim_knee"] = str(dest)
        apply_pose_for_check(arm, 1)
    blend_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)
    result = {
        "ok": True,
        "blend": str(blend_path),
        "bones": len(arm.data.bones),
        "meshes": len([obj for obj in bpy.data.objects if obj.type == "MESH"]),
        "actions": len(bpy.data.actions),
        "renders": renders,
        "stage": stage,
    }
    print("QIANMU_3D " + json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
