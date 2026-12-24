"""Intersect the pixel centre with all evaluated triangles, including back surfaces."""
from mathutils import Vector
import numpy as np
from visible_lines import view
from character_audit import array, evaluated_mesh
from character_materials import probe_material


def intersections(points, triangles, origin, direction, near, far):
    # Two-sided Möller–Trumbore. Process bounded batches, keep coincident layers.
    for start in range(0, len(triangles), 32768):
        p = points[triangles[start:start+32768]]
        a = p[:,0]
        e1, e2 = p[:,1]-a, p[:,2]-a
        h = np.cross(direction, e2)
        det = (e1*h).sum(1)
        good = np.abs(det) > 1e-12*np.linalg.norm(e1,axis=1)*np.linalg.norm(e2,axis=1)
        inv = np.divide(1., det, out=np.zeros_like(det), where=good)
        s = origin-a
        u = inv*(s*h).sum(1)
        q = np.cross(s, e1)
        v = inv*(q @ direction)
        dist = inv*(q*e2).sum(1)
        good &= (u>=-1e-8) & (v>=-1e-8) & (u+v<=1+1e-8) & (dist>=near) & (dist<=far)
        for i in np.flatnonzero(good):
            yield start+int(i), float(dist[i]), np.array([1.-u[i]-v[i],u[i],v[i]])


def probe(scene, pixel, kinds):
    graph, camera, frame, perspective, w, h = view(scene)
    x, y = pixel
    if not 0 <= x < w or not 0 <= y < h:
        raise ValueError(f"像素越界，宽高为 {w} × {h}，从左上角 (0,0) 起")
    xy = frame[:,:2]
    px, py = xy.min(0) + np.ptp(xy, axis=0)*[(x+.5)/w, 1-(y+.5)/h]
    world = camera.matrix_world.normalized()
    ray = Vector((px, py, -1)) if perspective else Vector((0,0,-1))
    factor = ray.length
    origin = np.asarray(world @ (Vector((0,0,0)) if perspective else Vector((px,py,0))), dtype=float)
    direction = np.asarray((world.to_3x3() @ ray).normalized(), dtype=float)
    near, far = camera.data.clip_start*factor, camera.data.clip_end*factor
    hits, skipped = [], []
    for instance in graph.object_instances:
        ob = instance.object
        if ob.type not in kinds or ob.hide_render or not instance.show_self:
            continue
        with evaluated_mesh(ob, graph) as mesh:
            if mesh is None or not mesh.loop_triangles:
                skipped.append(ob.name_full)
                continue
            matrix = np.asarray(instance.matrix_world, dtype=float)
            pts = array(mesh.vertices, "co", 3) @ matrix[:3,:3].T + matrix[:3,3]
            tris = array(mesh.loop_triangles, "vertices", 3, np.int32)
            faces = set()
            for idx, t, bary in intersections(pts, tris, origin, direction, near, far):
                tri = mesh.loop_triangles[idx]
                face = tri.polygon_index
                if face in faces:
                    continue
                faces.add(face)
                slot = mesh.polygons[face].material_index
                mat = ob.material_slots[slot].material if slot<len(ob.material_slots) else None
                maps = {}
                for layer in mesh.uv_layers:
                    uv = bary @ np.array([layer.uv[i].vector[:] for i in tri.loops])
                    maps[layer.name] = uv.tolist() if np.isfinite(uv).all() else None
                hits.append({"object": ob.name_full, "instance": instance.random_id, "face": face,
                             "triangle": idx, "distance": t, "world": (origin+t*direction).tolist(),
                             "material": mat.name_full if mat else None, "uv": maps,
                             **probe_material(mat, mesh, maps)})
    hits.sort(key=lambda hit: hit["distance"])
    return {"pixel": pixel, "resolution": [w,h], "frame": scene.frame_current,
            "hits": hits, "skipped": sorted(set(skipped)), "origin": origin.tolist(),
            "direction": direction.tolist(), "scope": "pixel center; evaluated triangles; nearest source texels, not composited opacity"}
