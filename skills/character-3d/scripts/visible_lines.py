"""Visible geometry lines for a static Blender camera. No material or wireframe pass."""
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


def surfaces(graph, inverse, kinds):
    vertices, triangles, labels = [], [], []
    offset = 0
    for instance in graph.object_instances:
        obj = instance.object
        if obj.type not in kinds or obj.type == "CURVES" or obj.hide_render or not instance.show_self:
            continue
        mesh = obj.to_mesh()
        if mesh is None:
            continue
        try:
            mesh.calc_loop_triangles()
            n = len(mesh.loop_triangles)
            if not n:
                continue
            xyz = np.empty((len(mesh.vertices), 3), np.float32)
            indices = np.empty((n, 3), np.int32)
            mesh.vertices.foreach_get("co", xyz.ravel())
            mesh.loop_triangles.foreach_get("vertices", indices.ravel())
            matrix = np.asarray(inverse @ instance.matrix_world, dtype=np.float32)
            vertices.append(xyz @ matrix[:3, :3].T + matrix[:3, 3])
            triangles.append(indices + offset)
            labels.append(np.full(n, len(labels) + 1, np.int32))
            offset += len(xyz)
        finally:
            obj.to_mesh_clear()
    if not triangles:
        raise ValueError("没有可投影的可见几何体")
    tree = BVHTree.FromPolygons(np.concatenate(vertices), np.concatenate(triangles),
                                all_triangles=True)
    return tree, np.concatenate(labels)


def view(scene):
    # Work in camera space. Ray origins and clipping use the same view frame as Blender.
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    camera = scene.camera.evaluated_get(graph)
    data = camera.data
    if data.type not in {"ORTHO", "PERSP"}:
        raise ValueError("几何投影只支持正交或透视相机")
    frame = np.asarray(data.view_frame(scene=scene), dtype=float)
    perspective = data.type == "PERSP"
    if perspective:
        frame /= -frame[:, 2:3]
    w, h = scene.render.resolution_x, scene.render.resolution_y
    return graph, camera, frame, perspective, w, h


def project(scene, path, kinds):
    graph, camera, frame, perspective, w, h = view(scene)
    data = camera.data
    tree, ids = surfaces(graph, camera.matrix_world.normalized().inverted(), kinds)
    aa = 2 if max(w, h) <= 1024 else 1
    W, H = w*aa, h*aa
    x0, y0 = frame[:, :2].min(axis=0)
    dx, dy = np.ptp(frame[:, :2], axis=0) / (W, H)
    near, far = data.clip_start, data.clip_end
    obj_id = np.zeros((H, W), np.int32)
    depth = np.zeros((H, W), np.float32)
    normal = np.zeros((H, W, 3), np.float32)
    xs = (x0 + (np.arange(W)+.5)*dx).tolist()
    cast = tree.ray_cast
    ray = Vector((0, 0, -1))
    for j in range(H):
        y = float(y0 + (j+.5)*dy)
        for i, x in enumerate(xs):
            if perspective:
                ray = Vector((x, y, -1))
                origin = near*ray
                distance = (far-near)*ray.length
            else:
                origin = Vector((x, y, -near))
                distance = far-near
            point, n, face, _ = cast(origin, ray, distance)
            if face is not None:
                obj_id[j, i] = ids[face]
                depth[j, i] = -point.z
                normal[j, i] = n
    if not obj_id.any():
        raise ValueError("画幅内没有可见表面，请检查相机、--box 和部件显隐")

    # Boundaries, sharp creases and depth jumps on the same folded surface.
    # Compare adjacent slopes to avoid outlining a steep but continuous plane.
    ink = np.zeros_like(obj_id, dtype=bool)
    for axis, pitch in ((0, dy), (1, dx)):
        ids2 = obj_id.swapaxes(0, axis)
        z = depth.swapaxes(0, axis)
        normals = normal.swapaxes(0, axis)
        dst = ink.swapaxes(0, axis)
        edges = ids2[1:] != ids2[:-1]
        cosine = np.einsum("ijk,ijk->ij", normals[1:], normals[:-1])
        delta = np.abs(np.diff(z, axis=0))
        adjacent = np.pad(delta, ((1, 1), (0, 0)), mode="edge")
        slope = np.maximum(adjacent[2:], adjacent[:-2])
        step = pitch * np.minimum(z[1:], z[:-1]) if perspective else pitch
        jump = (delta > 3*step) & (delta > 2*slope)
        edges |= (ids2[1:] > 0) & ((cosine < .65) | jump)
        dst[1:] |= edges
        if aa == 2:
            dst[:-1] |= edges
    shade = 1 - ink.reshape(h, aa, w, aa).mean(axis=(1, 3))
    pixels = np.ones((h, w, 4), dtype=np.float32)
    pixels[:, :, :3] = shade[:, :, None]
    image = bpy.data.images.new("Visible geometry", width=w, height=h, alpha=False)
    try:
        image.pixels.foreach_set(pixels.ravel())
        image.file_format = "PNG"
        image.filepath_raw = path
        image.save()
    finally:
        bpy.data.images.remove(image)
