"""按定妆图做成可编辑三维角色。由 blender -b --python 调用。

建模用 character-3d 的 forms.loft / sweep / hair_lock / panel。
不用定妆照片贴到体块上。脸、短发、上衣、裤子和鞋按定妆外形做出来。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "character-3d" / "scripts"))
from forms import hair_lock, loft, panel, sweep  # noqa: E402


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
            if "Specular IOR Level" in bsdf.inputs:
                bsdf.inputs["Specular IOR Level"].default_value = 0.28
    except Exception:
        pass
    return mat


def _as_color(value, fallback: tuple[float, float, float]) -> tuple[float, float, float]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return (float(value[0]), float(value[1]), float(value[2]))
    return fallback


def _darken(color: tuple[float, float, float], limit: float) -> tuple[float, float, float]:
    peak = max(color)
    if peak <= limit:
        return color
    scale = limit / peak
    return tuple(round(c * scale, 4) for c in color)  # type: ignore[return-value]


def _mesh(name: str, primitive: str, **kwargs) -> bpy.types.Object:
    getattr(bpy.ops.mesh, primitive)(**kwargs)
    obj = bpy.context.active_object
    obj.name = name
    return obj


def _assign(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def _smooth(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.shade_smooth()
    obj.select_set(False)


def _face_shape(point: Vector, angle: float, row) -> Vector:
    z = float(row[0])
    front = math.sin(angle) < -0.28
    center = abs(math.cos(angle)) < 0.38
    if front and center and 1.548 <= z <= 1.582:
        point.y -= 0.018
    if front and center and 1.518 <= z <= 1.538:
        point.y -= 0.008
    if front and not center and 1.552 <= z <= 1.590:
        point.y += 0.006
    if 1.458 <= z <= 1.492 and front:
        point.x *= 0.90
        point.y -= 0.004
    if front and 1.500 <= z <= 1.522 and abs(point.x) < 0.028:
        point.y -= 0.003
    return point


def _bob_shape(point: Vector, angle: float, row) -> Vector:
    z = float(row[0])
    frontness = max(0.0, -math.sin(angle))
    if z < 1.628 and frontness > 0.16:
        point.y += 0.102 * frontness
        point.x *= 1.0 + 0.04 * frontness
    if z >= 1.655 and frontness > 0.4:
        point.y -= 0.006
    return point


def build_meshes(look: dict) -> dict[str, bpy.types.Object]:
    skin = _as_color(look.get("skin"), (0.76, 0.60, 0.51))
    hair_c = _darken(_as_color(look.get("hair"), (0.08, 0.06, 0.05)), 0.055)
    cloth = _darken(_as_color(look.get("cloth"), (0.09, 0.13, 0.23)), 0.16)
    if cloth[2] < cloth[0] + 0.03:
        cloth = (0.055, 0.078, 0.145)
    pants_c = _darken(_as_color(look.get("pants"), (0.08, 0.08, 0.10)), 0.042)
    shoe_c = _darken(_as_color(look.get("shoe"), (0.05, 0.06, 0.07)), 0.045)
    mats = {
        "skin": _mat("皮肤", skin, 0.48),
        "hair": _mat("头发", hair_c, 0.38),
        "cloth": _mat("上衣", cloth, 0.72),
        "pants": _mat("裤子", pants_c, 0.74),
        "shoe": _mat("鞋", shoe_c, 0.42),
        "sole": _mat("鞋底", (0.03, 0.03, 0.035), 0.55),
        "eye": _mat("虹膜", (0.14, 0.09, 0.06), 0.22),
        "white": _mat("眼白", (0.94, 0.93, 0.91), 0.30),
        "brow": _mat("眉", hair_c, 0.48),
        "lip": _mat("唇", (min(1.0, skin[0] * 1.02), skin[1] * 0.70, skin[2] * 0.68), 0.42),
    }
    scale = float(look.get("height_scale") or 1.0)
    width = float(look.get("width_scale") or 1.0)
    s = scale
    w = max(0.90, min(1.08, width))

    head = loft(
        "头",
        [
            (1.458 * s, 0.040 * s, 0.038 * s, 0.034 * s, -0.002),
            (1.488 * s, 0.060 * s, 0.056 * s, 0.048 * s, -0.006),
            (1.518 * s, 0.076 * s, 0.072 * s, 0.060 * s, -0.008),
            (1.548 * s, 0.084 * s, 0.080 * s, 0.068 * s, -0.008),
            (1.578 * s, 0.086 * s, 0.078 * s, 0.074 * s, -0.004),
            (1.608 * s, 0.082 * s, 0.070 * s, 0.078 * s, 0.000),
            (1.642 * s, 0.072 * s, 0.058 * s, 0.076 * s, 0.004),
            (1.676 * s, 0.048 * s, 0.038 * s, 0.054 * s, 0.006),
            (1.702 * s, 0.016 * s, 0.014 * s, 0.018 * s, 0.006),
        ],
        mats["skin"],
        steps=4,
        sides=36,
        shape=_face_shape,
    )
    neck = loft(
        "颈",
        [
            (1.348 * s, 0.038 * s, 0.034 * s, 0.032 * s, 0.000),
            (1.396 * s, 0.036 * s, 0.032 * s, 0.030 * s, -0.002),
            (1.452 * s, 0.038 * s, 0.034 * s, 0.032 * s, -0.002),
        ],
        mats["skin"],
        steps=3,
        sides=20,
    )
    body = loft(
        "身体",
        [
            (0.90 * s, 0.118 * w, 0.078 * s, 0.068 * s, 0.00),
            (1.04 * s, 0.108 * w, 0.074 * s, 0.064 * s, 0.00),
            (1.18 * s, 0.128 * w, 0.084 * s, 0.070 * s, 0.00),
            (1.32 * s, 0.142 * w, 0.076 * s, 0.066 * s, 0.00),
            (1.358 * s, 0.078 * w, 0.048 * s, 0.044 * s, 0.00),
        ],
        mats["skin"],
        steps=3,
        sides=28,
    )
    shirt = loft(
        "上衣",
        [
            (0.968 * s, 0.148 * w, 0.102 * s, 0.092 * s, 0.00),
            (1.070 * s, 0.142 * w, 0.098 * s, 0.088 * s, 0.00),
            (1.195 * s, 0.154 * w, 0.106 * s, 0.094 * s, 0.00),
            (1.300 * s, 0.170 * w, 0.102 * s, 0.090 * s, 0.00),
            (1.352 * s, 0.158 * w, 0.080 * s, 0.072 * s, 0.00),
            (1.386 * s, 0.074 * w, 0.050 * s, 0.046 * s, 0.00),
        ],
        mats["cloth"],
        steps=4,
        sides=32,
    )
    collar = loft(
        "领口",
        [
            (1.352 * s, 0.056 * s, 0.044 * s, 0.040 * s, -0.006),
            (1.382 * s, 0.060 * s, 0.046 * s, 0.042 * s, -0.004),
            (1.406 * s, 0.050 * s, 0.038 * s, 0.036 * s, 0.000),
        ],
        mats["cloth"],
        steps=2,
        sides=24,
    )
    pelvis = loft(
        "裤腰",
        [
            (0.848 * s, 0.128 * w, 0.090 * s, 0.082 * s, 0.00),
            (0.930 * s, 0.136 * w, 0.094 * s, 0.086 * s, 0.00),
            (0.992 * s, 0.132 * w, 0.090 * s, 0.082 * s, 0.00),
        ],
        mats["pants"],
        steps=3,
        sides=28,
    )

    hair_cap = loft(
        "发盖",
        [
            (1.492 * s, 0.108 * s, 0.070 * s, 0.112 * s, 0.018),
            (1.530 * s, 0.114 * s, 0.074 * s, 0.116 * s, 0.016),
            (1.575 * s, 0.116 * s, 0.078 * s, 0.118 * s, 0.012),
            (1.620 * s, 0.114 * s, 0.086 * s, 0.116 * s, 0.008),
            (1.660 * s, 0.104 * s, 0.090 * s, 0.108 * s, 0.004),
            (1.695 * s, 0.078 * s, 0.070 * s, 0.086 * s, 0.002),
            (1.722 * s, 0.026 * s, 0.022 * s, 0.028 * s, 0.002),
        ],
        mats["hair"],
        steps=4,
        sides=36,
        shape=_bob_shape,
    )
    locks = []
    bang_specs = (
        ("刘海左外", -0.050, 0.024, 1.618),
        ("刘海左", -0.022, 0.022, 1.610),
        ("刘海中", 0.002, 0.024, 1.606),
        ("刘海右", 0.028, 0.022, 1.612),
        ("刘海右外", 0.052, 0.020, 1.620),
    )
    for name, x, half, tip_z in bang_specs:
        lock, _strokes = hair_lock(
            name,
            [
                (x * 0.50, -0.016 * s, 1.700 * s, (half + 0.006) * s, 0.010 * s),
                (x * 0.80, -0.068 * s, 1.658 * s, (half + 0.008) * s, 0.009 * s),
                (x, -0.086 * s, 1.632 * s, half * s, 0.008 * s),
                (x * 0.94, -0.080 * s, tip_z * s, half * 0.72 * s, 0.006 * s),
            ],
            mats["hair"],
            steps=4,
            sides=12,
        )
        locks.append(lock)
    for side, sign in (("L", 1), ("R", -1)):
        lock, _strokes = hair_lock(
            f"侧发{side}",
            [
                (sign * 0.070 * s, -0.012 * s, 1.676 * s, 0.026 * s, 0.014 * s),
                (sign * 0.100 * s, -0.028 * s, 1.612 * s, 0.028 * s, 0.014 * s),
                (sign * 0.102 * s, -0.022 * s, 1.548 * s, 0.026 * s, 0.012 * s),
                (sign * 0.088 * s, -0.008 * s, 1.500 * s, 0.018 * s, 0.010 * s),
            ],
            mats["hair"],
            steps=4,
            sides=12,
        )
        locks.append(lock)
        back, _strokes = hair_lock(
            f"后发{side}",
            [
                (sign * 0.036 * s, 0.048 * s, 1.688 * s, 0.034 * s, 0.018 * s),
                (sign * 0.072 * s, 0.086 * s, 1.610 * s, 0.036 * s, 0.018 * s),
                (sign * 0.068 * s, 0.092 * s, 1.540 * s, 0.030 * s, 0.015 * s),
                (sign * 0.050 * s, 0.070 * s, 1.492 * s, 0.022 * s, 0.012 * s),
            ],
            mats["hair"],
            steps=4,
            sides=12,
        )
        locks.append(back)

    parts: dict[str, bpy.types.Object] = {
        "head": head,
        "neck": neck,
        "body": body,
        "shirt": shirt,
        "collar": collar,
        "pelvis": pelvis,
        "hair": hair_cap,
    }
    for index, lock in enumerate(locks):
        parts[f"lock_{index}"] = lock

    for side, sign in (("L", 1), ("R", -1)):
        sleeve = sweep(
            f"袖{side}",
            [
                (sign * 0.158 * w, 0.000, 1.332 * s, 0.054 * s, 0.048 * s),
                (sign * 0.196 * w, 0.000, 1.180 * s, 0.046 * s, 0.040 * s),
                (sign * 0.206 * w, -0.004, 1.020 * s, 0.040 * s, 0.036 * s),
                (sign * 0.206 * w, -0.006, 0.868 * s, 0.036 * s, 0.032 * s),
            ],
            mats["cloth"],
            steps=4,
            sides=16,
        )
        hand = loft(
            f"手{side}",
            [
                (0.792 * s, 0.018 * s, 0.013 * s, 0.011 * s, -0.010, sign * 0.206 * w),
                (0.828 * s, 0.024 * s, 0.016 * s, 0.013 * s, -0.008, sign * 0.206 * w),
                (0.868 * s, 0.022 * s, 0.014 * s, 0.012 * s, -0.004, sign * 0.206 * w),
            ],
            mats["skin"],
            steps=2,
            sides=12,
        )
        fingers = []
        for fi, dx in enumerate((-0.013, -0.004, 0.005, 0.014)):
            finger = sweep(
                f"指{side}{fi}",
                [
                    (sign * 0.206 * w + dx * s, -0.012, 0.798 * s, 0.0052 * s, 0.0044 * s),
                    (sign * 0.206 * w + dx * s, -0.016, 0.758 * s, 0.0048 * s, 0.0038 * s),
                    (sign * 0.206 * w + dx * s, -0.014, 0.732 * s, 0.0036 * s, 0.0030 * s),
                ],
                mats["skin"],
                steps=2,
                sides=8,
            )
            fingers.append(finger)
        thumb = sweep(
            f"拇指{side}",
            [
                (sign * 0.190 * w, -0.004, 0.838 * s, 0.007 * s, 0.006 * s),
                (sign * 0.178 * w, -0.016, 0.808 * s, 0.006 * s, 0.005 * s),
                (sign * 0.174 * w, -0.020, 0.786 * s, 0.0045 * s, 0.004 * s),
            ],
            mats["skin"],
            steps=2,
            sides=8,
        )
        leg = loft(
            f"裤腿{side}",
            [
                (0.078 * s, 0.040 * s, 0.038 * s, 0.038 * s, 0.000, sign * 0.070 * w),
                (0.280 * s, 0.044 * s, 0.042 * s, 0.042 * s, 0.000, sign * 0.070 * w),
                (0.500 * s, 0.052 * s, 0.048 * s, 0.050 * s, 0.000, sign * 0.068 * w),
                (0.720 * s, 0.058 * s, 0.054 * s, 0.056 * s, 0.000, sign * 0.064 * w),
                (0.900 * s, 0.062 * s, 0.056 * s, 0.058 * s, 0.000, sign * 0.056 * w),
            ],
            mats["pants"],
            steps=3,
            sides=18,
        )
        shoe = loft(
            f"鞋{side}",
            [
                (0.000 * s, 0.036 * s, 0.078 * s, 0.040 * s, -0.022, sign * 0.070 * w),
                (0.022 * s, 0.040 * s, 0.086 * s, 0.044 * s, -0.020, sign * 0.070 * w),
                (0.048 * s, 0.038 * s, 0.058 * s, 0.038 * s, -0.006, sign * 0.070 * w),
                (0.074 * s, 0.034 * s, 0.032 * s, 0.032 * s, 0.004, sign * 0.070 * w),
            ],
            mats["shoe"],
            steps=3,
            sides=16,
        )
        sole = loft(
            f"鞋底{side}",
            [
                (0.000 * s, 0.038 * s, 0.082 * s, 0.042 * s, -0.022, sign * 0.070 * w),
                (0.012 * s, 0.040 * s, 0.086 * s, 0.044 * s, -0.022, sign * 0.070 * w),
            ],
            mats["sole"],
            steps=1,
            sides=14,
        )
        ear = loft(
            f"耳{side}",
            [
                (1.542 * s, 0.009 * s, 0.007 * s, 0.011 * s, 0.008, sign * 0.084 * s),
                (1.572 * s, 0.012 * s, 0.009 * s, 0.014 * s, 0.010, sign * 0.088 * s),
                (1.598 * s, 0.009 * s, 0.007 * s, 0.011 * s, 0.008, sign * 0.084 * s),
            ],
            mats["skin"],
            steps=2,
            sides=12,
        )
        white = _mesh(
            f"眼白{side}",
            "primitive_uv_sphere_add",
            radius=0.0136 * s,
            location=(sign * 0.029 * s, -0.084 * s, 1.574 * s),
            segments=16,
            ring_count=10,
        )
        white.scale = (1.12, 0.40, 0.76)
        iris = _mesh(
            f"虹膜{side}",
            "primitive_uv_sphere_add",
            radius=0.0088 * s,
            location=(sign * 0.029 * s, -0.090 * s, 1.573 * s),
            segments=14,
            ring_count=8,
        )
        iris.scale = (1.0, 0.40, 1.05)
        pupil = _mesh(
            f"瞳孔{side}",
            "primitive_uv_sphere_add",
            radius=0.0042 * s,
            location=(sign * 0.029 * s, -0.093 * s, 1.573 * s),
            segments=12,
            ring_count=8,
        )
        brow = sweep(
            f"眉{side}",
            [
                (sign * 0.014 * s, -0.080 * s, 1.598 * s, 0.0034 * s, 0.0024 * s),
                (sign * 0.032 * s, -0.082 * s, 1.604 * s, 0.0038 * s, 0.0026 * s),
                (sign * 0.048 * s, -0.076 * s, 1.598 * s, 0.0030 * s, 0.0022 * s),
            ],
            mats["brow"],
            steps=3,
            sides=8,
        )
        _assign(white, mats["white"])
        _assign(iris, mats["eye"])
        _assign(pupil, mats["brow"])
        parts.update(
            {
                f"sleeve_{side}": sleeve,
                f"hand_{side}": hand,
                f"thumb_{side}": thumb,
                f"leg_{side}": leg,
                f"shoe_{side}": shoe,
                f"sole_{side}": sole,
                f"ear_{side}": ear,
                f"white_{side}": white,
                f"iris_{side}": iris,
                f"pupil_{side}": pupil,
                f"brow_{side}": brow,
            }
        )
        for index, finger in enumerate(fingers):
            parts[f"finger_{side}_{index}"] = finger

    nose = loft(
        "鼻",
        [
            (1.536 * s, 0.011 * s, 0.014 * s, 0.006 * s, -0.086),
            (1.554 * s, 0.013 * s, 0.020 * s, 0.008 * s, -0.092),
            (1.572 * s, 0.010 * s, 0.014 * s, 0.006 * s, -0.082),
        ],
        mats["skin"],
        steps=2,
        sides=12,
    )
    parts["nose"] = nose

    lips = panel(
        "唇",
        [
            [(-0.014 * s, -0.084 * s, 1.524 * s), (0.000, -0.088 * s, 1.522 * s), (0.014 * s, -0.084 * s, 1.524 * s)],
            [(-0.016 * s, -0.086 * s, 1.516 * s), (0.000, -0.090 * s, 1.514 * s), (0.016 * s, -0.086 * s, 1.516 * s)],
            [(-0.012 * s, -0.082 * s, 1.508 * s), (0.000, -0.086 * s, 1.506 * s), (0.012 * s, -0.082 * s, 1.508 * s)],
        ],
        mats["lip"],
    )
    parts["lips"] = lips

    for obj in parts.values():
        if obj.type == "MESH":
            _smooth(obj)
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
    root.tail = (0, 0, 0.10 * scale)
    w = max(0.90, min(1.08, width))

    def add(name: str, head, tail, parent: str | None = None):
        bone = bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent:
            bone.parent = bones[parent]
        return bone

    add("髋", (0, 0, 0.90 * scale), (0, 0, 1.02 * scale), "根")
    add("脊柱", (0, 0, 1.02 * scale), (0, 0, 1.32 * scale), "髋")
    add("颈骨", (0, 0, 1.32 * scale), (0, 0, 1.45 * scale), "脊柱")
    add("头骨", (0, 0, 1.45 * scale), (0, 0, 1.68 * scale), "颈骨")
    for side, sign in (("L", 1), ("R", -1)):
        add(f"上臂{side}", (sign * 0.15 * w, 0, 1.32 * scale), (sign * 0.20 * w, 0, 1.04 * scale), "脊柱")
        add(f"前臂{side}", (sign * 0.20 * w, 0, 1.04 * scale), (sign * 0.206 * w, 0, 0.86 * scale), f"上臂{side}")
        add(f"手骨{side}", (sign * 0.206 * w, 0, 0.86 * scale), (sign * 0.206 * w, -0.02, 0.74 * scale), f"前臂{side}")
        add(f"大腿{side}", (sign * 0.06 * w, 0, 0.90 * scale), (sign * 0.070 * w, 0, 0.50 * scale), "髋")
        add(f"小腿{side}", (sign * 0.070 * w, 0, 0.50 * scale), (sign * 0.070 * w, 0, 0.08 * scale), f"大腿{side}")
        add(f"脚骨{side}", (sign * 0.070 * w, 0, 0.08 * scale), (sign * 0.070 * w, -0.08, 0.02 * scale), f"小腿{side}")
        add(f"膝修{side}", (sign * 0.070 * w, 0.04, 0.50 * scale), (sign * 0.070 * w, 0.08, 0.50 * scale), f"小腿{side}")
        add(f"肘修{side}", (sign * 0.20 * w, -0.03, 1.04 * scale), (sign * 0.20 * w, -0.07, 1.04 * scale), f"前臂{side}")
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def _bone_for(name: str) -> str:
    if name.startswith(("头", "发", "刘海", "侧发", "后发", "耳", "眼", "虹", "瞳", "眉", "唇", "鼻")):
        return "头骨"
    if name == "颈":
        return "颈骨"
    if name in {"身体", "上衣", "领口"}:
        return "脊柱"
    if name == "裤腰":
        return "髋"
    for side in ("L", "R"):
        if name == f"袖{side}":
            return f"上臂{side}"
        if name.startswith((f"手{side}", f"指{side}", f"拇指{side}")):
            return f"手骨{side}"
        if name == f"裤腿{side}":
            return f"大腿{side}"
        if name in {f"鞋{side}", f"鞋底{side}"}:
            return f"脚骨{side}"
        if name.endswith(side) and name.startswith(("耳", "眼白", "虹膜", "瞳孔", "眉")):
            return "头骨"
    if name.startswith(("刘海", "侧发", "后发", "发盖")):
        return "头骨"
    return "脊柱"


def bind(parts: dict[str, bpy.types.Object], arm_obj: bpy.types.Object) -> None:
    seen = set()
    for obj in parts.values():
        if obj.name in seen or obj.type != "MESH":
            continue
        seen.add(obj.name)
        bone = _bone_for(obj.name)
        if bone not in arm_obj.data.bones:
            bone = "脊柱"
        obj.parent = arm_obj
        group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        group.add([v.index for v in obj.data.vertices], 1.0, "REPLACE")
        modifier = obj.modifiers.new("绑定", "ARMATURE")
        modifier.object = arm_obj
        if obj.name.startswith("裤腿"):
            side = obj.name[-1]
            shin = obj.vertex_groups.new(name=f"小腿{side}")
            lower = [v.index for v in obj.data.vertices if (obj.matrix_world @ v.co).z < 0.50]
            upper = [v.index for v in obj.data.vertices if (obj.matrix_world @ v.co).z >= 0.50]
            if lower:
                shin.add(lower, 1.0, "REPLACE")
                group.remove(lower)
            if upper:
                group.add(upper, 1.0, "REPLACE")
        if obj.name.startswith("袖"):
            side = obj.name[-1]
            forearm = obj.vertex_groups.new(name=f"前臂{side}")
            lower = [v.index for v in obj.data.vertices if (obj.matrix_world @ v.co).z < 1.06]
            upper = [v.index for v in obj.data.vertices if (obj.matrix_world @ v.co).z >= 1.06]
            if lower:
                forearm.add(lower, 1.0, "REPLACE")
                group.remove(lower)
            if upper:
                group.add(upper, 1.0, "REPLACE")


def add_correctives(parts: dict[str, bpy.types.Object]) -> None:
    for side in ("L", "R"):
        leg = parts[f"leg_{side}"]
        leg.shape_key_add(name="Basis")
        key = leg.shape_key_add(name="膝屈修正")
        for vert in key.data:
            world_z = vert.co.z
            if 0.46 <= world_z <= 0.56:
                vert.co.y += 0.010
                vert.co.x *= 1.03
        key.value = 0.0
        sleeve = parts[f"sleeve_{side}"]
        sleeve.shape_key_add(name="Basis")
        elbow = sleeve.shape_key_add(name="肘屈修正")
        for vert in elbow.data:
            if 1.00 <= vert.co.z <= 1.08:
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

    for frame, arm, knee in ((1, 0.0, 0.0), (12, 1.15, 0.0), (24, 0.2, 1.1), (36, 0.0, 0.0)):
        key_rot("上臂L", frame, (0.0, 0.0, -arm))
        key_rot("前臂L", frame, (0.0, 0.0, -arm * 0.25))
        key_rot("小腿L", frame, (knee, 0, 0))
        key_rot("大腿L", frame, (-knee * 0.25, 0, 0))
    bpy.ops.object.mode_set(mode="OBJECT")
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 36
    scene.frame_set(1)
    for side in ("L", "R"):
        leg = bpy.data.objects.get(f"裤腿{side}")
        if leg and leg.data.shape_keys:
            driver = leg.data.shape_keys.key_blocks["膝屈修正"].driver_add("value")
            driver.driver.type = "SCRIPTED"
            var = driver.driver.variables.new()
            var.name = "knee"
            var.targets[0].id = arm_obj
            var.targets[0].data_path = f'pose.bones["小腿{side}"].rotation_euler[0]'
            driver.driver.expression = "min(1.0, abs(knee) / 1.1)"


def place_reference(path: str, scale: float) -> None:
    if not path or not Path(path).is_file():
        return
    img = bpy.data.images.load(path)
    empty = bpy.data.objects.new("定妆参考", None)
    empty.empty_display_type = "IMAGE"
    empty.data = img
    empty.location = (0.95, 0, 0.9 * scale)
    empty.rotation_euler = (math.radians(90), 0, math.radians(90))
    empty.scale = (0.9, 0.9, 0.9)
    empty.hide_render = True
    bpy.context.collection.objects.link(empty)


def setup_world() -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 720
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 24
    world = bpy.data.worlds.new("灰底")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.55, 0.55, 0.56, 1.0)
        bg.inputs[1].default_value = 0.28
    scene.world = world
    sun = bpy.data.lights.new("主光", "SUN")
    sun.energy = 0.85
    sun_obj = bpy.data.objects.new("主光", sun)
    sun_obj.rotation_euler = (math.radians(42), math.radians(8), math.radians(22))
    bpy.context.collection.objects.link(sun_obj)
    fill = bpy.data.lights.new("辅光", "AREA")
    fill.energy = 12
    fill.size = 1.6
    fill_obj = bpy.data.objects.new("辅光", fill)
    fill_obj.location = (-0.7, -1.3, 1.65)
    bpy.context.collection.objects.link(fill_obj)
    cam_data = bpy.data.cameras.new("相机")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("相机", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam


def look_at(cam: bpy.types.Object, target: Vector, distance: float, yaw_deg: float, ortho: float) -> None:
    yaw = math.radians(yaw_deg)
    cam.location = target + Vector((math.sin(yaw) * distance, -math.cos(yaw) * distance, 0.02))
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = ortho


def render_shot(path: Path, target: Vector, yaw: float, ortho: float) -> None:
    cam = bpy.context.scene.camera
    look_at(cam, target, 3.2, yaw, ortho)
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def apply_pose_for_check(frame: int) -> None:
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
    arm = build_armature(scale, width)
    bind(parts, arm)
    add_correctives(parts)
    add_check_action(arm)
    place_reference(str(look_path), scale)
    setup_world()
    head_target = Vector((0, 0, 1.58 * scale))
    body_target = Vector((0, 0, 0.88 * scale))
    renders = {}
    if stage in {"head", "all"}:
        for name, yaw in (("正面", 0), ("四分之三", 45), ("侧面", 90)):
            dest = out_dir / f"头部-{name}.png"
            render_shot(dest, head_target, yaw, 0.50 * scale)
            renders[f"head_{name}"] = str(dest)
    if stage in {"body", "all"}:
        for name, yaw in (("正面", 0), ("侧面", 90), ("背面", 180), ("四分之三", 40)):
            dest = out_dir / f"全身-{name}.png"
            render_shot(dest, body_target, yaw, 1.92 * scale)
            renders[f"body_{name}"] = str(dest)
        apply_pose_for_check(12)
        dest = out_dir / "动画检查-抬臂.png"
        render_shot(dest, body_target, 20, 1.92 * scale)
        renders["anim_arm"] = str(dest)
        apply_pose_for_check(24)
        dest = out_dir / "动画检查-屈膝.png"
        render_shot(dest, body_target, 20, 1.92 * scale)
        renders["anim_knee"] = str(dest)
        apply_pose_for_check(1)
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
        "skill_steps": [
            "character-3d/forms.loft 头、颈、身体、上衣、裤腰、裤腿、鞋、手、发盖、鼻",
            "character-3d/forms.hair_lock 刘海、侧发、后发",
            "character-3d/forms.sweep 袖、手指、眉",
            "character-3d/forms.panel 唇",
            "character-3d 定妆参考图只放进工程，不参与渲染贴图",
            "character-rig-craft 绑骨、膝肘修形和动画检查",
        ],
    }
    print("QIANMU_3D " + json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
