"""Read the evaluated scene at a single frame. UV stretch uses the surface metric."""
from contextlib import contextmanager
from fnmatch import fnmatchcase

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from character_materials import textures, image_info
from character_versions import history


def array(items, name, width=1, dtype=np.float32):
    buf = np.empty(len(items)*width, dtype=dtype)
    if buf.size:
        items.foreach_get(name, buf)
    return buf.reshape(-1, width) if width > 1 else buf


def hair_data(data):
    xyz = array(data.attributes["position"].data, "vector", 3)
    radii = data.attributes.get("radius")
    r = array(radii.data, "value") if radii else np.zeros(len(xyz), np.float32)
    return xyz, r


@contextmanager
def evaluated_mesh(obj, graph):
    if obj.type == "CURVES":
        yield None
        return
    mesh = obj.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        if mesh is not None:
            mesh.calc_loop_triangles()
        yield mesh
    finally:
        obj.to_mesh_clear()


def issue(mask, faces):
    return {"count": int(mask.sum()), "example_faces": np.unique(faces[mask])[:12].tolist()}


def uv_stats(mesh, matrix, tiles, threshold):
    tris = mesh.loop_triangles
    faces = array(tris, "polygon_index", dtype=np.int32)
    loops = array(tris, "loops", 3, np.int32)
    ids = array(tris, "vertices", 3, np.int32)
    xyz = array(mesh.vertices, "co", 3) @ np.asarray(matrix.to_3x3(), dtype=float).T
    p = xyz[ids]
    v, w = p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]
    length = np.linalg.norm(v, axis=1)
    area = np.linalg.norm(np.cross(v, w), axis=1)
    geom_ok = np.isfinite(area) & (area > 0) & (length > 0)
    layers = []
    for uv in mesh.uv_layers:
        a = array(uv.uv, "vector", 2).astype(float)[loops]
        finite = np.isfinite(a).all(axis=(1, 2))
        a[~finite] = 0
        du, dv = a[:,1]-a[:,0], a[:,2]-a[:,0]
        det = du[:,0]*dv[:,1] - du[:,1]*dv[:,0]
        ok = finite & geom_ok & (np.abs(det)>1e-14)
        # Flatten each world triangle into its own orthonormal tangent plane.
        # For its UV Jacobian J, sigma_max/sigma_min = sigma_max^2 / |det(J)|.
        l = length[ok, None]
        c1 = du[ok]/l
        x = np.sum(v[ok]*w[ok], axis=1, keepdims=True)/l
        c2 = (dv[ok]-x*c1)*l/area[ok,None]
        trace = np.sum(c1*c1+c2*c2,axis=1)
        product = np.abs(det[ok])/area[ok]
        ratio = np.zeros(len(tris))
        ratio[ok] = .5*(trace+np.sqrt(np.maximum(0,trace**2-4*product**2)))/product
        covered = np.zeros(len(tris), bool)
        corner = np.zeros((len(tris),3), bool)
        for tile in tiles:
            y, x = divmod(tile-1001,10)
            inside = ((a >= (x-1e-6,y-1e-6)) & (a <= (x+1+1e-6,y+1+1e-6))).all(axis=2)
            covered |= inside.all(axis=1)
            corner |= inside
        valid_corners = corner.all(axis=1)
        layers.append({"name": uv.name, "render": uv.active_render,
                       "nonfinite": issue(~finite, faces),
                       "degenerate_uv": issue(finite & ~ok & (np.abs(det)<=1e-14), faces),
                       "outside": issue(finite & ~valid_corners, faces),
                       "cross_tile": issue(finite & valid_corners & ~covered, faces),
                       "stretched": issue(ok & (ratio > threshold), faces),
                       "max_ratio": float(ratio.max()) if ok.any() else None,
                       "measured": int(ok.sum())})
    return {"triangles": len(tris), "degenerate_geometry": issue(~geom_ok, faces),
            "layers": layers, "missing_uv": not layers}


def material_usage(obj, mesh):
    output = []
    counts = np.bincount(array(mesh.polygons, "material_index", dtype=np.int32)) if mesh else []
    for i, slot in enumerate(obj.material_slots):
        mat = slot.material
        output.append({"slot": i, "material": mat.name_full if mat else None,
                       "faces": int(counts[i]) if i<len(counts) else 0,
                       "users": mat.original.users if mat else 0,
                       "textures": [info for _, info in textures(mat, mesh)]})
    return output


def world_points(xyz, obj):
    m = np.asarray(obj.matrix_world, dtype=float)
    return xyz @ m[:3,:3].T + m[:3,3]


def target_tree(scene, graph, name):
    target = scene.objects.get(name)
    if not target or target.type != "MESH":
        raise ValueError(f"找不到目标网格 {name}")
    obj = target.evaluated_get(graph)
    with evaluated_mesh(obj, graph) as m:
        if not m or not m.loop_triangles:
            raise ValueError(f"{name} 没有可测量的三角面")
        xyz = world_points(array(m.vertices, "co", 3), obj)
        if not np.isfinite(xyz).all():
            raise ValueError(f"{name} 包含无效坐标")
        return BVHTree.FromPolygons(xyz, array(m.loop_triangles, "vertices", 3, np.int32),
                                    all_triangles=True)


def clearance(obj, mesh, tree):
    if obj.type == "CURVES":
        xyz, r = hair_data(obj.data)
        if "radius" not in obj.data.attributes:
            return {"skipped":"missing radius"}
        # Largest singular value is an upper bound for any transformed section.
        radius = r * np.linalg.norm(np.asarray(obj.matrix_world.to_3x3(), dtype=float), 2)
        method = "control points minus outer radius bound"
    elif mesh is not None:
        xyz = array(mesh.vertices, "co", 3)
        radius = np.zeros(len(xyz))
        method = "evaluated surface vertices"
    else:
        return {"skipped":"no surface"}
    points = world_points(xyz, obj)
    ok = np.isfinite(points).all(axis=1) & np.isfinite(radius) & (radius>=0)
    samples, close, minimum, idx = 0, 0, None, None
    for i in np.flatnonzero(ok):
        _, _, _, dist = tree.find_nearest(points[i])
        if dist is None:
            continue
        gap = float(dist-radius[i])
        samples += 1
        close += int(gap <= 1e-7)
        if minimum is None or gap < minimum:
            minimum, idx = gap, int(i)
    return {"method": method, "measured": samples, "unmeasured": len(points)-samples,
            "minimum": minimum, "nearest_index": idx, "contact_candidates": close}


def examine(scene, cfg, kinds):
    if cfg.get("frame") is not None:
        scene.frame_set(cfg["frame"])
    graph = bpy.context.evaluated_depsgraph_get()
    uv = cfg["command"] == "check-uv"
    target = cfg.get("clearance_to")
    tree = target_tree(scene, graph, target) if target else None
    selected = [o for o in scene.objects if not uv or o.type in kinds]
    for pat in cfg["only"]:
        if not any(fnmatchcase(o.name, pat) for o in selected):
            raise ValueError(f"未找到对象 {pat}")
    rows = []
    for ob in sorted(selected, key=lambda x:x.name_full):
        if cfg["only"] and not any(fnmatchcase(ob.name,p) for p in cfg["only"]):
            continue
        obj = ob.evaluated_get(graph)
        item = {"name": ob.name_full, "type": obj.type}
        rows.append(item)
        if not uv:
            item.update(visible=ob.visible_get(), hide_render=ob.hide_render,
                        parent=ob.parent.name_full if ob.parent else None,
                        modifiers=[{"name": m.name, "type": m.type, "viewport": m.show_viewport,
                                    "render": m.show_render} for m in ob.modifiers],
                        groups=[g.name for g in ob.vertex_groups])
        if obj.type not in kinds:
            if tree is not None:
                item["clearance"] = {"skipped":"non geometry"}
            continue
        if obj.type == "CURVES":
            xyz, r = hair_data(obj.data)
            item["hair"] = {"curves": len(obj.data.curves), "points": len(r),
                            "invalid_position": int((~np.isfinite(xyz).all(axis=1)).sum()),
                            "radius_present": "radius" in obj.data.attributes,
                            "invalid_radius": int((~np.isfinite(r) | (r<0)).sum())}
        if obj.type == "CURVE":
            item["splines"] = len(obj.data.splines)
        with evaluated_mesh(obj, graph) as mesh:
            item["materials"] = material_usage(obj, mesh)
            if tree is not None:
                item["clearance"] = (clearance(obj, mesh, tree) if ob.name != target
                                     else {"skipped":"self"})
            if mesh is None:
                item["skipped"] = "no evaluated triangle surface for UV"
                continue
            item.update(vertices=len(mesh.vertices), faces=len(mesh.polygons),
                        uv_layers=[u.name for u in mesh.uv_layers])
            if uv:
                item.update(uv_stats(mesh, obj.matrix_world, cfg["tiles"], cfg["stretch"]))
    out = {"frame": scene.frame_current, "objects": rows,
           "scope": "scene objects, evaluated viewport, linked shader inputs; no render-weight inference"}
    if uv:
        out.update(tiles=cfg["tiles"], stretch=cfg["stretch"],
                   metric="triangle anisotropy in normalized UV / world units",
                   checked=sum(len(i.get("layers", [])) for i in rows))
    else:
        out.update(camera=scene.camera.name_full if scene.camera else None, clearance_to=target,
                   history=history(), images=[image_info(im) for im in bpy.data.images
                                             if im.source != "VIEWER"])
    return out
