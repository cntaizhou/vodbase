"""Blender-side entry point for run.py."""
from fnmatch import fnmatchcase
import json
import os
import shutil
import subprocess
import tempfile
import math
import re
import runpy
import sys
from pathlib import Path

import bpy
from mathutils import Vector, Matrix

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def bounds(scene):
    points = list(corners())
    if not points:
        raise ValueError("没有可渲染的角色几何体")
    low = Vector(tuple(map(min, zip(*points))))
    high = Vector(tuple(map(max, zip(*points))))
    return (low + high) / 2, high - low


ANGLES = {"front": 0, "quarter": 45, "side": 90, "back": 180, "left": -90, "other": -45}
GEOMETRY = {"MESH", "SURFACE", "CURVE", "CURVES", "FONT", "META"}


def corners():
    """Skip empty evaluated meshes. Include strand radii in the local hair bounds."""
    import numpy as np
    graph = bpy.context.evaluated_depsgraph_get()
    for instance in graph.object_instances:
        obj = instance.object
        if obj.type not in GEOMETRY or obj.hide_render or not instance.show_self:
            continue
        if obj.type == "CURVES":
            from character_audit import hair_data
            xyz, r = hair_data(obj.data)
            if not len(xyz):
                continue
            local = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
            lo, hi = (xyz-r[:, None]).min(0), (xyz+r[:, None]).max(0)
            local = [lo + np.array(v)*(hi-lo) for v in local]
        else:
            mesh = obj.to_mesh()
            try:
                if mesh is None or not mesh.polygons:
                    continue
                local = [tuple(v) for v in obj.bound_box]
                if not local or all(v == (-1., -1., -1.) for v in local):
                    coords = np.empty(len(mesh.vertices)*3, dtype=np.float32)
                    mesh.vertices.foreach_get("co", coords)
                    coords = coords.reshape(-1, 3)
                    local = [(x,y,z) for x in (coords[:,0].min(),coords[:,0].max())
                             for y in (coords[:,1].min(),coords[:,1].max())
                             for z in (coords[:,2].min(),coords[:,2].max())]
            finally:
                obj.to_mesh_clear()
        for v in local:
            point = instance.matrix_world @ Vector(v)
            if not all(math.isfinite(c) for c in point):
                raise ValueError(f"{obj.name} 包含无效坐标")
            yield point


def axes(name):
    """Right, up and camera-back axes, with a stable roll even at the pole."""
    if name in ANGLES:
        yaw, pitch = ANGLES[name], 0
    elif name in ("top", "high"):
        yaw, pitch = (0, 90) if name == "top" else (45, 40)
    else:
        m = re.fullmatch(r"yaw([+-]?\d+(?:\.\d+)?)(?:(up|down)(\d+(?:\.\d+)?))?", name)
        if not m:
            raise ValueError(f"未知机位 {name}，例如 top、high、yaw-65up30")
        yaw = float(m[1])
        pitch = float(m[3] or 0) * (-1 if m[2] == "down" else 1)
        if abs(yaw) > 180 or abs(pitch) > 90:
            raise ValueError("水平角限 ±180°，俯仰限 ±90°")
    a, b = math.radians(yaw), math.radians(pitch)
    right = Vector((math.cos(a), math.sin(a), 0))
    back = Vector((math.sin(a)*math.cos(b), -math.cos(a)*math.cos(b), math.sin(b)))
    return right, back.cross(right), back


def preview_objects(scene, cfg):
    shapes = [o for o in scene.objects if o.type in GEOMETRY]
    for patterns in (cfg["only"], cfg["hide"]):
        for pattern in patterns:
            if not any(fnmatchcase(o.name, pattern) for o in shapes):
                raise ValueError(f"找不到匹配的几何物体 {pattern}")
    for obj in shapes:
        if ((cfg["only"] and not any(fnmatchcase(obj.name, p) for p in cfg["only"]))
                or any(fnmatchcase(obj.name, p) for p in cfg["hide"])):
            obj.hide_render = True
            if obj.name in bpy.context.view_layer.objects:
                obj.hide_set(True)


def ortho_box(scene, shots):
    # The same world-space window must fit even the widest turn or pose.
    points = []
    for frame in dict.fromkeys(f for name, f in shots if name != "scene"):
        scene.frame_set(frame)
        points.extend(corners())
    if not points:
        raise ValueError("没有可见几何体供取景")
    center = (Vector(tuple(map(min, zip(*points)))) + Vector(tuple(map(max, zip(*points))))) / 2
    offsets = [v-center for v in points]
    half = 0
    for name in set(name for name, _ in shots if name != "scene"):
        half = max(half, max(abs(v.dot(axis)) for v in offsets for axis in axes(name)[:2]))
    if half <= 0:
        raise ValueError("几何体的投影大小为零")
    return [*center, 2.26*half]


def study_style(scene, style):
    if style in ("render", "projection", "probe"):
        return
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.film_transparent = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.
    scene.view_settings.gamma = 1.
    scene.world = bpy.data.worlds.new("Review white")
    scene.world.color = (1., 1., 1.)
    s = scene.display.shading
    line = style == "line"
    s.background_type = "WORLD"
    s.light = "FLAT" if line else "STUDIO"
    s.color_type = "SINGLE"
    s.single_color = (1., 1., 1.) if line else (.68, .68, .68)
    s.show_object_outline = line
    s.object_outline_color = (.01, .01, .01)
    s.show_cavity = not line
    s.show_specular_highlight = False
    s.show_xray = False
    s.show_shadows = False


def preview(scene, folder, cfg):
    # Reopened comparison session only. Never save changes to the source.
    main_camera = scene.camera
    render = scene.render
    aspect = render.resolution_y / render.resolution_x
    shots, files, heights = [], [], []
    name_parts = [cfg["version"], cfg["label"]]
    if cfg["style"] != "render":
        name_parts.append(cfg["style"])
    stem = "-".join(filter(None, name_parts))
    for shot in cfg["shots"]:
        name, sep, number = shot.partition(":")
        frame = int(number) if sep else scene.frame_start
        if name == "scene" and not main_camera:
            raise ValueError("工程没有主相机")
        if name != "scene":
            axes(name)
        target = folder / f"{stem}-{name}-{frame:04d}.png"
        if cfg["command"] != "probe" and (target.exists() or str(target) in files or target.name == cfg["sheet"]):
            raise FileExistsError(f"{target} 重名，换 --label 或 --sheet")
        shots.append((name, frame))
        files.append(str(target))
    preview_objects(scene, cfg)
    diagnostic = {}
    if cfg["style"] in ("checker", "alpha", "layers"):
        from character_materials import override
        diagnostic = override(scene, cfg["style"], GEOMETRY)
    else:
        study_style(scene, cfg["style"])
        if cfg["style"] == "projection":
            diagnostic["skipped_hair"] = [ob.name_full for ob in scene.objects
                                          if ob.type == "CURVES" and not ob.hide_render]
    box = None
    if any(name != "scene" for name, _ in shots):
        box = cfg["box"] or ortho_box(scene, shots)
        center, scale = Vector(box[:3]), box[3]
        camera = bpy.data.objects.new("Review", bpy.data.cameras.new("Review"))
        scene.collection.objects.link(camera)
        camera.data.type = "ORTHO"
        camera.data.ortho_scale = scale
        camera.data.clip_start = max(0.000001, scale*.001)
        camera.data.clip_end = scale*50
    render.resolution_percentage = 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_depth = "8"
    render.image_settings.color_mode = "RGBA" if render.film_transparent else "RGB"
    render.resolution_x = cfg["size"]
    ratio = (render.pixel_aspect_x, render.pixel_aspect_y)
    for (name, frame), target in zip(shots, files):
        scene.frame_set(frame)
        render.use_border = False
        render.use_crop_to_border = False
        if name == "scene":
            scene.camera = main_camera
            render.resolution_y = round(cfg["size"] * aspect)
            render.pixel_aspect_x, render.pixel_aspect_y = ratio
        else:
            right, up, direction = axes(name)
            scene.camera = camera
            camera.location = center + direction * (scale*20)
            camera.rotation_euler = Matrix((right, up, direction)).transposed().to_euler()
            render.resolution_y = cfg["size"]
            render.pixel_aspect_x = render.pixel_aspect_y = 1
        bpy.context.view_layer.update()
        if cfg["command"] == "probe":
            from character_probe import probe
            return dict(probe(scene, cfg["pixel"], GEOMETRY), box=box, shot=cfg["shot"])
        heights.append(render.resolution_y)
        render.filepath = target
        if cfg["style"] == "projection":
            from visible_lines import project
            project(scene, target, GEOMETRY)
        elif "FINISHED" not in bpy.ops.render.render(write_still=True):
            raise RuntimeError(target)
        if not Path(target).is_file():
            raise RuntimeError(target)
    return {"previews": files, "heights": heights, "box": box, "style": cfg["style"],
            "diagnostic": diagnostic, "shots": cfg["shots"], "size": cfg["size"]}


def stream(scene, folder, cfg):
    # One scratch image, independent of the length of the animation.
    movie = folder / (cfg["version"] + ".mp4")
    render = scene.render
    fps = render.fps / render.fps_base
    fd, still = tempfile.mkstemp(prefix="stream-", suffix=".png", dir=folder.parent / ".temp")
    os.close(fd)
    render.filepath = still
    cmd = [cfg["encoder"], "-nostdin", "-v", "error", "-n", "-framerate", str(fps),
           "-f", "image2pipe", "-vcodec", "png", "-i", "pipe:0", "-an",
           "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-crf", "17",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(movie)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
        for frame in range(cfg["start"], cfg["end"]+1):
            scene.frame_set(frame)
            if "FINISHED" not in bpy.ops.render.render(write_still=True):
                raise RuntimeError(f"渲染失败 {frame}")
            with open(still, "rb") as f:
                shutil.copyfileobj(f, enc.stdin)
    if enc.returncode or not movie.is_file():
        raise RuntimeError("FFmpeg 编码失败")
    return {"movie": str(movie), "fps": fps, "frames": cfg["end"]-cfg["start"]+1,
            "scratch": still}


def animate(scene, folder, cfg):
    if not scene.camera:
        raise ValueError("请在建模脚本中指定主相机")
    output = folder / (cfg["version"] + "-frames")
    render = scene.render
    scene.frame_start, scene.frame_end = cfg["start"], cfg["end"]
    scene.frame_step = 1
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.use_file_extension = True
    if cfg.get("stream"):
        return stream(scene, folder, cfg)
    output.mkdir(exist_ok=False)
    render.filepath = str(output / "frame-######")
    if "FINISHED" not in bpy.ops.render.render(animation=True):
        raise RuntimeError("动画渲染未完成")
    return {"pattern": str(output / "frame-%06d.png"), "fps": render.fps / render.fps_base}


def main(cfg):
    from project_paths import project_dir
    folder = project_dir(cfg["project"])
    version = cfg["version"]
    project = Path(cfg["blend"]) if cfg.get("blend") else folder / (version + ".blend")
    op = cfg["command"]
    if op in ("base-import", "base-inspect"):
        from base_assets import load_asset
        return load_asset(folder, cfg)
    if op == "build":
        if project.exists():
            raise FileExistsError(f"{project} 已存在，请用 --version 命名新版本")
        sys.path.insert(0, str(folder))
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if cfg.get("rigify") and "rigify" not in bpy.context.preferences.addons:
            bpy.ops.preferences.addon_enable(module="rigify")
        bpy.context.preferences.filepaths.save_version = 0
        script = folder / cfg.get("script", "model.py")
        module = runpy.run_path(str(script))
        module["build"](folder, [Path(f) for f in cfg["ref"]])
        bpy.context.view_layer.update()
        bounds(bpy.context.scene)
        from character_versions import record
        record(folder, script, cfg)
        if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(project), compress=True):
            raise RuntimeError("保存失败")
    elif Path(bpy.data.filepath).resolve() != project:
        raise RuntimeError("打开的工程与请求的文件不一致")
    from character_versions import file_hash
    if op != "build" and file_hash(project) != cfg["source_hash"]:
        raise FileExistsError("打开期间源工程已经变化")
    scene = bpy.context.scene
    result = {"blend": str(project), "blender": bpy.app.version_string,
              "sha256": cfg.get("source_hash") or file_hash(project),
              "meshes": len(bpy.data.meshes), "bones": sum(len(a.bones) for a in bpy.data.armatures),
              "actions": len(bpy.data.actions)}
    if op == "build":
        result["script"] = str(script)
        result["refs"] = cfg["ref"]
    elif op in ("preview", "probe"):
        result.update(preview(scene, folder, cfg))
    elif op in ("inspect", "check-uv"):
        from character_audit import examine
        result.update(examine(scene, cfg, GEOMETRY))
    elif op == "deform-check":
        from base_deform import evaluate
        reference = None
        if cfg.get("baseline"):
            from character_versions import reopen
            baseline = Path(cfg["baseline"])
            result["baseline_sha256"] = file_hash(baseline)
            reopen(baseline)
            reference = []
            evaluate(cfg["params"], capture=reference)
            reopen(project)
            scene = bpy.context.scene
            if file_hash(project)!=cfg["source_hash"] or file_hash(baseline)!=result["baseline_sha256"]:
                raise FileExistsError("变形检查期间工程发生变化")
        shots = []
        window = []
        def draw(index, ob, siblings):
            group = [x.name for x in [ob,*siblings]]
            if window and window[0]!=group:
                raise ValueError("同一张表情拼图须保持同一组网格")
            opt = dict(cfg, shots=["front:1"], only=group, hide=[], style="render",
                       label=Path(cfg["sheet"]).stem+"-"+str(index), box=window[1] if window else None)
            rendered = preview(scene, folder, opt)
            if not window:
                window.extend([group,rendered["box"]])
            shots.extend(rendered["previews"])
        result.update(evaluate(cfg["params"], draw if cfg["sheet"] else None, reference=reference))
        result["previews"] = shots
    elif op in ("compare", "patch", "base-fit", "face-fit", "shape-transfer", "garment-fit"):
        from character_versions import revision
        result.update(revision(project, folder, cfg))
    elif op == "animate":
        result.update(animate(scene, folder, cfg))
    return result


if __name__ == "__main__":
    options = json.loads(sys.argv[sys.argv.index("--") + 1])
    try:
        document = json.dumps(main(options), ensure_ascii=True, allow_nan=False)
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        document = json.dumps({"failure": {"type": type(exc).__name__, "message": str(exc)}})
    print("CHARACTER_JSON", document)
