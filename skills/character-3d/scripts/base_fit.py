"""Non-destructive Blender fitting operations run inside character_versions.revision."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from base_assets import blocks, mesh, coords, transform, world, topology
from base_deform import fields, number, set_keys


def edit_vertices(ob, warp):
    if ob.data.users != 1:
        raise ValueError(f"{ob.name} 有共享网格，先把目标设成单用户")
    inv = ob.matrix_world.inverted()
    keys = blocks(ob)
    for data in [k.data for k in keys] if keys else [ob.data.vertices]:
        out = transform(warp(world(ob, data)), inv)
        if not np.isfinite(out).all():
            raise ValueError("修形产生无效坐标")
        arr = np.ascontiguousarray(out, dtype=np.float32).ravel()
        data.foreach_set("co", arr)
    if keys:
        ob.data.vertices.foreach_set("co", coords(keys[0].data).astype(np.float32).ravel())
    ob.data.update()
    ob.update_tag()


def edit_rig(rig, warp, predicate):
    if not rig:
        return 0
    if rig.data.users != 1:
        raise ValueError("共享骨架不可直接改静置位置")
    bpy.context.view_layer.objects.active = rig
    hidden = rig.hide_get()
    rig.hide_set(False)
    rig.select_set(True)
    inv = rig.matrix_world.inverted()
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bones = [b for b in rig.data.edit_bones if predicate(b)]
        points = np.array([list(v) for b in bones for v in (b.head, b.tail)])
        if not len(points):
            return 0
        moved = transform(warp(transform(points, rig.matrix_world)), inv)
        for b, (h, t) in zip(bones, moved.reshape(-1, 2, 3)):
            b.head, b.tail = Vector(h), Vector(t)
        return len(bones)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.hide_set(hidden)


def fit_body(p):
    fields(
        p,
        [
            "body",
            "head",
            "keys",
            "height",
            "leg_scale",
            "shoulder_scale",
            "hip_scale",
            "exclude",
            "follow_keys",
        ],
    )
    body = mesh(p["body"])
    rig = body.find_armature()
    changed = []
    values = p.get("keys", {})
    synced = {}
    if values:
        set_keys(body, values)
        for name in p.get("follow_keys", []):
            ob = mesh(name)
            if not rig or ob.find_armature() != rig or ob == body:
                raise ValueError(f"{name} 不是同骨架衣物")
            matched = {k: v for k, v in values.items() if k in blocks(ob)}
            if not matched:
                raise ValueError(f"{name} 没有指定的同名键，请改用表面适配")
            set_keys(ob, matched)
            synced[name] = matched
    if not any(k in p for k in ("height", "leg_scale", "shoulder_scale", "hip_scale")):
        if not values:
            raise ValueError("需要指定体型键或比例")
        return dict(keys=values, followed=synced)
    if not rig or "Hips" not in rig.data.bones:
        raise ValueError("比例适配需要具有 Hips 的静置骨架")
    if "Neck" not in rig.data.bones:
        raise ValueError("比例适配需要 Neck 骨骼")
    if any(
        b.constraints or not np.allclose(np.asarray(b.matrix_basis), np.eye(4), atol=1e-5)
        for b in rig.pose.bones
    ):
        raise ValueError("有控制约束或非静置姿态，请用静置版做比例适配")

    def z(name):
        return (rig.matrix_world @ rig.data.bones[name].head_local).z

    hip, shoulder = z("Hips"), z("Neck")
    points = world(body)
    floor = points[:, 2].min()
    head = mesh(p["head"]) if p.get("head") else None
    if head and head.find_armature() != rig:
        raise ValueError("头部与身体骨架不一致")
    top = max(points[:, 2].max(), world(head)[:, 2].max() if head else floor)
    if not floor < hip < shoulder < top:
        raise ValueError("预期 Z 向上、脚低于髋、髋低于颈")
    leg = number(p.get("leg_scale", 1), 0.75, 1.3, "leg_scale")
    shoulders = number(p.get("shoulder_scale", 1), 0.75, 1.3, "shoulder_scale")
    hips = number(p.get("hip_scale", 1), 0.75, 1.3, "hip_scale")
    adjusted = top - floor + (leg - 1) * (hip - floor)
    scale = number(p.get("height", float(adjusted)), 0.01, 1000, "height") / adjusted

    def warp(xyz):
        q = xyz.copy()
        x, y, h = xyz.T
        hip_w = np.exp(-(((h - hip) / ((shoulder - hip) * 0.43)) ** 2))
        arm_w = np.exp(-(((h - shoulder) / ((shoulder - hip) * 0.36)) ** 2))
        arm_w *= np.clip(abs(x) / ((shoulder - hip) * 0.34), 0, 1)
        q[:, 0] *= (1 + (hips - 1) * hip_w + (shoulders - 1) * arm_w) * scale
        q[:, 1] *= scale
        q[:, 2] = floor + (h - floor + (leg - 1) * np.minimum(h - floor, hip - floor)) * scale
        return q

    excluded = {mesh(n) for n in p.get("exclude", [])}
    if body in excluded or head in excluded:
        raise ValueError("不可排除指定头部或身体")
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH" and ob not in excluded and ob.find_armature() == rig:
            edit_vertices(ob, warp)
            changed.append(ob.name)
    count = edit_rig(rig, warp, lambda b: True)
    return dict(
        meshes=changed,
        rest_bones=count,
        keys=values,
        followed=synced,
        scale=float(scale),
        initial_span=float(top - floor),
        target_span=float(adjusted * scale),
    )


def fit_face(p):
    controls = [
        "face_width",
        "jaw_width",
        "chin_length",
        "eye_distance",
        "eye_width",
        "eye_height",
        "eye_level",
        "mouth_width",
        "mouth_level",
        "nose_depth",
        "eye_tilt",
    ]
    fields(p, ["face", "also", "landmarks", "keys", *controls])
    ob = mesh(p.get("face", "Face"))
    if p.get("keys"):
        set_keys(ob, p["keys"])
    if not set(controls).intersection(p):
        if not p.get("keys"):
            raise ValueError("缺少面部参数")
        return dict(keys=p["keys"])
    anchors = p.get("landmarks", {})
    fields(anchors, ["eye", "mouth", "nose"])
    if any(len(anchors.get(n, [])) != 3 for n in ("eye", "mouth", "nose")):
        raise ValueError("在世界坐标指定 eye（正 X 侧）、mouth、nose 三个中心")
    eye, mouth, nose = [np.array(anchors[n], dtype=float) for n in ("eye", "mouth", "nose")]
    a = world(ob)
    lo, hi = a.min(0), a.max(0)
    cx = (lo[0] + hi[0]) * 0.5
    h = hi[2] - lo[2]
    if not (h > 0 and cx < eye[0] < hi[0] and lo[2] < mouth[2] < eye[2] < hi[2]):
        raise ValueError("眼口定位超出脸型，预期 Z 向上、面朝 -Y")

    def factor(k):
        if k in ("eye_tilt", "eye_level", "mouth_level", "nose_depth"):
            return number(
                p.get(k, 0), -0.25 if k == "eye_tilt" else -0.08, 0.25 if k == "eye_tilt" else 0.08, k
            )
        return number(p.get(k, 1), 0.7, 1.3, k) - 1

    c = {k: factor(k) for k in controls}

    def warp(xyz):
        q = xyz.copy()
        x, y, z = xyz.T
        side = np.tanh((x - cx) / (0.032 * h))
        dx = abs(x - cx) - (eye[0] - cx)

        def falloff(center, rx, ry, rz, dist):
            return np.exp(
                -(
                    (dist / (rx * h)) ** 4
                    + ((y - center[1]) / (ry * h)) ** 4
                    + ((z - center[2]) / (rz * h)) ** 4
                )
            )

        ew = falloff(eye, 0.205, 0.27, 0.15, dx)
        mw = falloff(mouth, 0.147, 0.23, 0.08, x - mouth[0])
        nw = falloff(nose, 0.077, 0.12, 0.078, x - nose[0])
        lower = np.clip((eye[2] - z) / (0.25 * h), 0, 1)
        front = np.clip((eye[1] - y + 0.32 * h) / (0.25 * h), 0, 1)
        q[:, 0] += (x - cx) * (c["face_width"] + c["jaw_width"] * lower * front)
        q[:, 0] += ew * side * (dx * c["eye_width"] + (eye[0] - cx) * c["eye_distance"])
        q[:, 0] += mw * (x - mouth[0]) * c["mouth_width"]
        q[:, 1] -= nw * h * c["nose_depth"]
        q[:, 2] += ew * ((z - eye[2]) * c["eye_height"] + h * c["eye_level"] + dx * c["eye_tilt"])
        q[:, 2] += (
            mw * h * c["mouth_level"] - lower * front * np.maximum(mouth[2] - z, 0) * c["chin_length"]
        )
        return q

    objs = [ob] + [mesh(n) for n in p.get("also", [])]
    if len(set(objs)) != len(objs):
        raise ValueError("面部联动对象重复")
    for item in objs:
        edit_vertices(item, warp)
    count = edit_rig(ob.find_armature(), warp, lambda b: "eye" in b.name.lower())
    return dict(
        meshes=[o.name for o in objs],
        rest_bones=count,
        shapes=sum(max(len(blocks(o)) - 1, 0) for o in objs),
        parameters=p,
    )


def external(path, name):
    with bpy.data.libraries.load(path, link=False) as (source, out):
        if name not in source.objects:
            raise ValueError(f"参考文件找不到 {name}")
        out.objects = [name]
    ob = out.objects[0]
    if not ob or ob.type != "MESH":
        raise ValueError("参考对象必须是网格")
    # Evaluate object/parent transforms before accessing world coordinates.
    chain = ob
    while chain:
        if chain.name not in bpy.context.scene.objects:
            bpy.context.scene.collection.objects.link(chain)
        chain = chain.parent
    bpy.context.view_layer.update()
    return ob


def release(ob):
    while ob:
        parent = ob.parent
        bpy.data.objects.remove(ob, do_unlink=True)
        ob = parent


def require_match(src, dst):
    if topology(src.data) != topology(dst.data):
        raise ValueError("顶点数、面顺序或顶点索引不一致，拒绝按序传递")


def transfer(cfg):
    dst = mesh(cfg["object"])
    src = external(cfg["donor"], cfg["donor_object"] or dst.name)
    require_match(src, dst)
    if dst.data.users != 1:
        raise ValueError("目标网格共享")
    if (
        not src.data.shape_keys
        or not src.data.shape_keys.use_relative
        or (dst.data.shape_keys and not dst.data.shape_keys.use_relative)
    ):
        raise ValueError("需要相对形态键")
    keys = blocks(src)
    if not blocks(dst):
        dst.shape_key_add(name="Basis", from_mix=False)
    targets = blocks(dst)
    for name in cfg["keys"]:
        if name not in keys or keys[name] == keys[0] or name == targets[0].name:
            raise ValueError(f"无可用源形态键 {name}")
        if name in targets and not cfg["replace"]:
            raise FileExistsError(f"已有同名键 {name}")
        donor = keys[name]
        if donor.vertex_group and donor.vertex_group not in dst.vertex_groups:
            raise ValueError(f"目标缺少形态键遮罩 {donor.vertex_group}")
        delta = world(src, donor.data) - world(src, donor.relative_key.data)
        if not np.isfinite(delta).all():
            raise ValueError("无效的形态差")
        key = targets.get(name) or dst.shape_key_add(name=name, from_mix=False)
        key.relative_key = targets[0]
        key.vertex_group = donor.vertex_group
        key.slider_min, key.slider_max = donor.slider_min, donor.slider_max
        out = transform(world(dst, targets[0].data) + delta, dst.matrix_world.inverted())
        key.data.foreach_set("co", out.astype(np.float32).ravel())
    release(src)
    dst.data.update()
    return dict(object=dst.name, keys=cfg["keys"], topology=topology(dst.data))


def garment(cfg):
    body, cloth = mesh(cfg["body"]), mesh(cfg["garment"])
    if cloth == body:
        raise ValueError("衣物与身体必须为不同对象")
    gap = number(cfg["max_gap"], 1e-7, 1000, "max_gap")
    src = external(cfg["reference"], body.name)
    require_match(src, body)

    def basis(ob):
        # Resolve body shape keys only. No pose, subdivision or topology-changing modifier.
        state = [(m, m.show_viewport) for m in ob.modifiers]
        try:
            for m, _ in state:
                m.show_viewport = False
            bpy.context.view_layer.update()
            view = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            require_match(view, ob)
            return world(view)
        finally:
            for m, enabled in state:
                m.show_viewport = enabled
            bpy.context.view_layer.update()

    a, b = basis(src), basis(body)
    tri = np.array([list(t.vertices) for t in src.data.loop_triangles], dtype=int)
    tree = BVHTree.FromPolygons(a.tolist(), tri.tolist(), all_triangles=True)
    pts = world(cloth)
    hits = [tree.find_nearest(Vector(x)) for x in pts]
    if any(i is None or dist > gap for _, _, i, dist in hits):
        raise ValueError("部分服装点超出初始匹配间距，请核对静置姿态和 max-gap")
    ids = tri[[i for _, _, i, _ in hits]]
    near = np.array([list(v) for v, _, _, _ in hits])
    mats = np.concatenate([a[ids].transpose(0, 2, 1), np.ones((len(ids), 1, 3))], axis=1)
    weights = np.einsum("nij,nj->ni", np.linalg.pinv(mats), np.column_stack([near, np.ones(len(near))]))
    weights = weights.clip(0, 1)
    weights /= weights.sum(axis=1, keepdims=True)
    shift = np.einsum("ni,nij->nj", weights, (b - a)[ids])
    if not np.isfinite(shift).all():
        raise ValueError("无效的衣物位移")
    edit_vertices(cloth, lambda x: x + shift)
    if cfg["weights"]:
        rig = body.find_armature()
        if not rig or cloth.find_armature() not in (None, rig):
            raise ValueError("缺少目标骨架或衣物已绑定不同骨架")
        names = {
            g.index: g.name
            for g in body.vertex_groups
            if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
        }
        groups = {
            i: cloth.vertex_groups.get(n) or cloth.vertex_groups.new(name=n) for i, n in names.items()
        }
        for g in cloth.vertex_groups:
            if g.name in rig.data.bones and rig.data.bones[g.name].use_deform:
                g.remove(list(range(len(pts))))
        for j, (face, w) in enumerate(zip(ids, weights)):
            v = {}
            for n, s in zip(face, w):
                for g in body.data.vertices[int(n)].groups:
                    if g.group in names:
                        v[g.group] = v.get(g.group, 0) + s * g.weight
            total = sum(v.values())
            if total <= 1e-7:
                raise ValueError(f"衣物点 {j} 没有可转移的权重")
            for i, value in v.items():
                if value:
                    groups[i].add([j], float(value / total), "REPLACE")
        if not any(m.type == "ARMATURE" and m.object == rig for m in cloth.modifiers):
            cloth.modifiers.new("Body binding", "ARMATURE").object = rig
    release(src)
    return dict(
        object=cloth.name,
        vertices=len(pts),
        max_gap=max(h[-1] for h in hits),
        max_displacement=float(np.linalg.norm(shift, axis=1).max()),
        weights=cfg["weights"],
    )


def apply(cfg):
    op = cfg["command"]
    if op == "base-fit":
        return fit_body(cfg["params"])
    if op == "face-fit":
        return fit_face(cfg["params"])
    if op == "shape-transfer":
        return transfer(cfg)
    if op == "garment-fit":
        return garment(cfg)
    raise ValueError(op)
