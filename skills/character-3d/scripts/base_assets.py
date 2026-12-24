"""Blender-side model intake, VRM 0 naming and reproducible geometry inventory."""

from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path
import json
import math
import struct
import uuid

import bpy
import numpy as np
from mathutils import Matrix

from character_versions import file_hash, history, record, reopen


def coords(data):
    a = np.empty((len(data), 3), dtype=np.float32)
    data.foreach_get("co", a.ravel())
    return a.astype(float)


def transform(a, mat):
    w = np.asarray(mat, dtype=float)
    return a @ w[:3, :3].T + w[:3, 3]


def world(ob, data=None):
    return transform(coords(ob.data.vertices if data is None else data), ob.matrix_world)


def topology(me):
    h = sha256(struct.pack("<III", len(me.vertices), len(me.polygons), len(me.loops)))
    for col, field in ((me.polygons, "loop_start"), (me.loops, "vertex_index")):
        a = np.empty(len(col), np.int32)
        col.foreach_get(field, a)
        h.update(a.tobytes())
    return h.hexdigest()


def blocks(ob):
    return ob.data.shape_keys.key_blocks if ob.data.shape_keys else ()


def mesh(name):
    ob = bpy.context.scene.objects.get(name)
    if ob is None or ob.type != "MESH":
        raise ValueError(f"找不到网格 {name}")
    return ob


def measurements(ob, points):
    """Orthographic ratios in the project frame. Eye separation uses bone centers."""
    span = np.ptp(points, axis=0)
    if min(span[0], span[2]) <= 1e-7:
        return {}
    ratios = {"width_height": float(span[0] / span[2]), "depth_height": float(span[1] / span[2])}
    rig = ob.find_armature()
    if rig and ("face" in ob.name.lower() or "head" in ob.name.lower() or len(blocks(ob)) > 120):
        for left, right in (
            ("Eye_L", "Eye_R"),
            ("eye_L", "eye_R"),
            ("Eye.L", "Eye.R"),
            ("J_Adj_L_FaceEyeSet", "J_Adj_R_FaceEyeSet"),
            ("J_Adj_L_FaceEye", "J_Adj_R_FaceEye"),
        ):
            if left in rig.data.bones and right in rig.data.bones:
                x = [(rig.matrix_world @ rig.data.bones[n].head_local).x for n in (left, right)]
                ratios["eye_separation"] = float(abs(x[0] - x[1]) / span[0])
                break
    elif all(n in bpy.context.scene.objects for n in ("Echo_EyeL", "Echo_EyeR")):
        x = [world(mesh(n))[:, 0].mean() for n in ("Echo_EyeL", "Echo_EyeR")]
        ratios["eye_separation"] = float(abs(x[0] - x[1]) / span[0])
    return ratios


def inventory():
    objects, rigs, missing = [], {}, set()
    for ob in bpy.context.scene.objects:
        if ob.type == "ARMATURE":
            rigs[ob.name] = {b.name: b.parent.name if b.parent else None for b in ob.data.bones}
        if ob.type != "MESH" or not ob.data.polygons:
            continue
        m = ob.data
        p = world(ob)
        if not np.isfinite(p).all():
            raise ValueError(f"{ob.name} 坐标非有限")
        rig = ob.find_armature()
        deform = {
            g.index
            for g in ob.vertex_groups
            if rig and g.name in rig.data.bones and rig.data.bones[g.name].use_deform
        }
        sums = np.array([sum(g.weight for g in v.groups if g.group in deform) for v in m.vertices])
        keys = blocks(ob)
        inactive = []
        for k in list(keys)[1:]:
            delta = coords(k.data) - coords(k.relative_key.data)
            if not np.isfinite(delta).all():
                raise ValueError(f"{ob.name}/{k.name} 包含无效形变")
            if np.max(abs(delta)) < 1e-7:
                inactive.append(k.name)
        mats = [s.material for s in ob.material_slots if s.material]
        for mat in mats:
            if mat.node_tree:
                for node in mat.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image and not node.image.packed_file:
                        if not Path(bpy.path.abspath(node.image.filepath)).is_file():
                            missing.add(node.image.name)
        objects.append(
            dict(
                name=ob.name,
                vertices=len(p),
                triangles=sum(len(f.vertices) - 2 for f in m.polygons),
                quads=sum(len(f.vertices) == 4 for f in m.polygons),
                topology=topology(m),
                xyz=[p.min(0).tolist(), p.max(0).tolist()],
                materials=[m.name for m in mats],
                uv=list(m.uv_layers.keys()),
                armature=rig.name if rig else None,
                groups=list(ob.vertex_groups.keys()),
                unweighted=int((sums < 1e-6).sum()),
                weight_sum_outliers=int((abs(sums - 1) > 0.01).sum()) if rig else None,
                ratios=measurements(ob, p),
                keys=[k.name for k in list(keys)[1:]],
                empty_keys=inactive,
            )
        )
    if not objects:
        raise ValueError("未找到可用网格")
    credits = [
        json.loads(t.as_string())
        for t in bpy.data.texts
        if t.name.startswith("character-3d.attribution.json")
    ]
    return dict(objects=objects, rigs=rigs, missing_textures=sorted(missing), credits=credits)


def vrm_names(path):
    with path.open("rb") as f:
        magic, v, size, n, typ = struct.unpack("<4sIII4s", f.read(20))
        if magic != b"glTF" or v != 2 or size != path.stat().st_size or n > size - 20 or typ != b"JSON":
            raise ValueError("无效的 VRM 容器")
        doc = json.loads(f.read(n))
    ext = doc.get("extensions", {}).get("VRM")
    if not ext:
        raise ValueError("这里只转换 VRM 0.x 网格与形态键。VRM 1.0 请先用专用插件导入")
    for i, m in enumerate(doc["meshes"]):
        names = m["primitives"][0].get("extras", {}).get("targetNames")
        if not names:
            continue
        for node in doc["nodes"]:
            if node.get("mesh") != i:
                continue
            ob = mesh(node["name"])
            keys = blocks(ob)
            if len(keys) != len(names) + 1:
                raise ValueError("VRM 形态键顺序无法验证")
            for key, name in zip(list(keys)[1:], names):
                key.name = name.split("Fcl_")[-1]
    return ext.get("meta", {})


def color_material(mat, image):
    # Flat reference color for the Blender copy. Unity's shader is not part of the asset.
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    rgb = tree.nodes.new("ShaderNodeTexImage")
    rgb.image = image
    rgb.location = (-720, 80)
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.location = (-390, 70)
    trans = tree.nodes.new("ShaderNodeBsdfTransparent")
    trans.location = (-390, 220)
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.location = (-180, 80)
    tree.links.new(rgb.outputs["Color"], emit.inputs["Color"])
    tree.links.new(rgb.outputs["Alpha"], mix.inputs[0])
    tree.links.new(trans.outputs[0], mix.inputs[1])
    tree.links.new(emit.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs["Surface"])
    tree.nodes.active = rgb
    mat.use_backface_culling = True


def outfit(path, settings, cfg):
    """Attach an authored FBX clothing rig with identical shared rest bones."""
    src = (path.parent / settings["file"]).resolve(strict=True)
    if src.suffix.lower() != ".fbx" or file_hash(src) != settings["sha256"]:
        raise FileExistsError("服装源与清单不符")
    cfg["ref"].append(str(src))
    scene = bpy.context.scene
    target = mesh(settings["body"]).find_armature()
    existing = set(scene.objects)
    bpy.ops.import_scene.fbx(filepath=str(src), use_anim=False)
    incoming = set(scene.objects) - existing
    rigs = [o for o in incoming if o.type == "ARMATURE"]
    if len(rigs) != 1 or not target:
        raise ValueError("需具有单一衣物骨架及目标身体骨架")
    donor = rigs[0]
    if not np.allclose(target.matrix_world, donor.matrix_world, atol=1e-5):
        raise ValueError("服装与身体的世界坐标不一致")
    bones = target.data.bones
    extra = []
    for b in donor.data.bones:
        parent = b.parent.name if b.parent else None
        if b.name not in bones:
            extra.append((b.name, parent, b.matrix_local.copy(), b.length, b.use_deform))
        else:
            other = bones[b.name]
            if parent != (other.parent.name if other.parent else None) or not np.allclose(
                b.matrix_local, other.matrix_local, atol=1e-5
            ):
                raise ValueError(f"服装静置骨骼不匹配 {b.name}")
    if len(extra) == len(donor.data.bones):
        raise ValueError("服装与身体没有共用骨骼")
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for name, parent, matrix, length, deform in extra:
            new = target.data.edit_bones.new(name)
            new.head = matrix.translation
            new.tail = new.head + matrix.col[1].xyz * length
            new.matrix = matrix
            new.use_deform = deform
        for name, parent, *_ in extra:
            if parent:
                target.data.edit_bones[name].parent = target.data.edit_bones[parent]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    for ob in incoming:
        if ob.type == "MESH":
            before = ob.matrix_world.copy()
            ob.parent = target
            ob.matrix_world = before
            for mod in ob.modifiers:
                if mod.type == "ARMATURE" and mod.object == donor:
                    mod.object = target
    bpy.data.objects.remove(donor, do_unlink=True)


def prepare(path, cfg):
    mapping = cfg.get("mapping", {})
    ext = path.suffix.lower()
    if ext != ".blend":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if ext == ".fbx":
            result = bpy.ops.import_scene.fbx(filepath=str(path), use_anim=False)
        else:
            result = bpy.ops.import_scene.gltf(filepath=str(path))
        if "FINISHED" not in result:
            raise ValueError("导入失败")
    elif Path(bpy.data.filepath).resolve() != path:
        raise ValueError("加载的 .blend 与指定源文件不一致")
    meta = vrm_names(path) if ext == ".vrm" else {}
    if mapping.get("outfit"):
        outfit(path, mapping["outfit"], cfg)
    scene = bpy.context.scene
    patterns = cfg["only"] or mapping.get("only", [])
    if patterns:
        keep = set()
        for pattern in patterns:
            matched = {o for o in scene.objects if o.type == "MESH" and fnmatchcase(o.name, pattern)}
            if not matched:
                raise ValueError(f"没有匹配网格 {pattern}")
            keep.update(matched)
        # Keep rig ancestry, modifier dependencies and custom bone controls.
        todo = list(keep)
        while todo:
            ob = todo.pop()
            refs = [ob.parent, ob.find_armature()]
            refs.extend(getattr(m, "object", None) for m in ob.modifiers)
            refs.extend(getattr(c, "target", None) for c in ob.constraints)
            if ob.pose:
                for b in ob.pose.bones:
                    refs.append(b.custom_shape)
                    refs.extend(getattr(c, "target", None) for c in b.constraints)
            for ref in refs:
                if ref and ref not in keep:
                    keep.add(ref)
                    todo.append(ref)
        for ob in list(scene.objects):
            if ob not in keep:
                bpy.data.objects.remove(ob, do_unlink=True)
    for old, new in mapping.get("rename", {}).items():
        if old in scene.objects:
            if old != new and new in scene.objects:
                raise ValueError(f"重名 {new}")
            scene.objects[old].name = new
    yaw = cfg.get("yaw")
    if yaw is None:
        yaw = mapping.get("yaw", 180 if ext == ".vrm" else 0)
    if yaw:
        rot = Matrix.Rotation(math.radians(yaw), 4, "Z")
        for ob in scene.objects:
            if not ob.parent:
                ob.matrix_world = rot @ ob.matrix_world
    for im in bpy.data.images:
        if im.packed_file or im.source != "FILE":
            continue
        local = path.parent / Path(im.filepath).name
        if local.is_file():
            # Native .blend imports can retain absolute source paths on Save As.
            im.filepath = bpy.path.relpath(str(local)) if ext == ".blend" else str(local)
            im.reload()
    for name, rel in mapping.get("images", {}).items():
        img = bpy.data.images.get(name)
        if img:
            img.filepath = str((path.parent / rel).resolve(strict=True))
            img.reload()
    for name, rel in mapping.get("colors", {}).items():
        mat = bpy.data.materials.get(name)
        if mat is None:
            raise ValueError(f"材质不存在 {name}")
        tex = (path.parent / rel).resolve(strict=True)
        if str(tex) not in cfg["ref"]:
            cfg["ref"].append(str(tex))
        color_material(mat, bpy.data.images.load(str(tex), check_existing=True))
    if mapping.get("flat_textures"):
        for mat in bpy.data.materials:
            if mat.node_tree:
                images = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
                if len(images) == 1:
                    color_material(mat, images[0])
    if mapping.get("normalize_weights"):
        for ob in scene.objects:
            rig = ob.find_armature() if ob.type == "MESH" else None
            if rig:
                ids = {
                    g.index
                    for g in ob.vertex_groups
                    if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
                }
                for v in ob.data.vertices:
                    active = [g for g in v.groups if g.group in ids]
                    total = sum(g.weight for g in active)
                    if total and abs(total - 1) > 1e-6:
                        for g in active:
                            g.weight /= total
    if mapping.get("colors") or ext in (".glb", ".vrm"):
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0
        scene.view_settings.gamma = 1
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 2
        scene.cycles.use_denoising = False
        scene.render.film_transparent = True
        scene.render.use_compositing = False
        scene.render.use_sequencer = False
    bpy.context.view_layer.update()
    return meta


def frame_asset(rows):
    """Frame the actual meshes rather than the armature/custom control extents."""
    scene = bpy.context.scene
    parts = [
        m
        for m in rows
        if not scene.objects[m["name"]].hide_render
        and any(not c.hide_render for c in scene.objects[m["name"]].users_collection)
    ]
    if not parts:
        return
    xyz = np.array([m["xyz"] for m in parts])
    lo = xyz[:, 0].min(0)
    hi = xyz[:, 1].max(0)
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    focus = scene.objects.get("Face") or scene.objects[parts[0]["name"]]
    if focus.name in bpy.context.view_layer.objects:
        bpy.context.view_layer.objects.active = focus
        focus.select_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            space.overlay.show_overlays = False
            space.shading.type = "SOLID"
            space.shading.light = "FLAT" if "Face" in scene.objects else "STUDIO"
            space.shading.color_type = "TEXTURE" if "Face" in scene.objects else "SINGLE"
            region = space.region_3d
            region.view_perspective = "ORTHO"
            region.view_rotation = Matrix.Rotation(math.pi / 2, 3, "X").to_quaternion()
            region.view_location = (hi + lo) / 2
            region.view_distance = float(max(hi - lo)) * 1.8
            space.clip_start = min(space.clip_start, 0.001)


def load_asset(folder, cfg):
    path = Path(cfg["source"])
    meta = prepare(path, cfg)
    result = dict(source=str(path), sha256=cfg["source_hash"], inventory=inventory(), metadata=meta)
    if file_hash(path) != cfg["source_hash"]:
        raise FileExistsError("导入期间源文件发生变化")
    if cfg["command"] == "base-inspect":
        return result
    target = folder / (cfg["version"] + ".blend")
    if target.exists():
        raise FileExistsError(target)
    mapping = cfg.get("mapping", {})
    info = dict(
        source=str(path),
        sha256=cfg["source_hash"],
        credit=mapping.get("credit"),
        license=mapping.get("license", meta.get("licenseName", "unverified")),
        url=mapping.get("url"),
        changes="Blender import; see character-3d.history.json for selection and changes",
    )
    note = bpy.data.texts.new("character-3d.attribution.json")
    note.use_fake_user = True
    note.write(json.dumps(info, ensure_ascii=False, indent=2))
    result["inventory"]["credits"].append(info)
    if cfg.get("mapping", {}).get("frame", True):
        frame_asset(result["inventory"]["objects"])
    entry = record(folder, None, cfg)
    temp = folder / (".pending-" + uuid.uuid4().hex + ".blend")
    bpy.context.preferences.filepaths.save_version = 0
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(
        filepath=str(temp), copy=True, relative_remap=True, compress=True
    ):
        raise RuntimeError("母版保存失败")
    reopen(temp)
    if history()[-1] != entry or inventory() != result["inventory"]:
        raise RuntimeError(f"重开后清单有变化，保留 {temp}")
    if target.exists():
        raise FileExistsError(target)
    temp.rename(target)
    result.update(
        blend=str(target),
        entry=entry,
        sha256=file_hash(target),
        blender=bpy.app.version_string,
        meshes=len(bpy.data.meshes),
        bones=sum(len(a.bones) for a in bpy.data.armatures),
        actions=len(bpy.data.actions),
    )
    return result
