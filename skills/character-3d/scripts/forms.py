"""Blender geometry helpers. +Z up, -Y toward the front camera."""
from math import atan2, cos, sin, tau, radians, degrees, isfinite
import bpy
from mathutils import Vector


def mesh(name, coords, faces, material=None, collection=None, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(coords, [], faces)
    data.update()
    if material:
        data.materials.append(material)
    if smooth:
        data.polygons.foreach_set("use_smooth", [True] * len(data.polygons))
    obj = bpy.data.objects.new(name, data)
    (collection if collection is not None else bpy.context.collection).objects.link(obj)
    return obj


def interpolate(rows, steps):
    """Shape-preserving cubic interpolation, no overrun at tips or local extrema."""
    values = [tuple(r) for r in rows]
    if len(values) < 2 or steps < 1 or len(set(map(len, values))) != 1:
        raise ValueError("需提供至少两行等长的控制数据，steps 至少为 1")
    slopes = [tuple(y - x for x, y in zip(a, b)) for a, b in zip(values, values[1:])]
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:]):
        tangents.append(tuple(2*x*y/(x+y) if x*y > 0 else 0 for x, y in zip(a, b)))
    tangents.append(slopes[-1])
    for i, (a, b) in enumerate(zip(values, values[1:])):
        for j in range(steps):
            u = j / steps
            t = u*u*(3-2*u)
            yield tuple(x+(y-x)*t+u*(1-u)*((1-u)*v-u*w)
                        for x, y, v, w in zip(a, b, tangents[i], tangents[i+1]))
    yield values[-1]


def _join_rows(name, rows, material, collection, *, wrap, caps):
    rows = [tuple(row) for row in rows]
    n = len(rows[0]) if rows else 0
    minimum = 3 if wrap else 2
    if len(rows) < 2 or n < minimum or any(len(r) != n for r in rows):
        raise ValueError(f"需要至少两行，每行等长且不少于 {minimum} 个点")
    points = [tuple(p) for row in rows for p in row]
    faces = []
    for base in range(0, len(points)-n, n):
        for k in range(n if wrap else n-1):
            i, j = base+k, base+(k+1) % n
            faces.append((i, j, j+n, i+n))
    if caps:
        faces.extend((tuple(reversed(range(n))), tuple(range(len(points)-n, len(points)))))
    return mesh(name, points, faces, material, collection)


def rings(name, rows, material=None, *, caps=True, collection=None):
    """Close each ring around its circumference. Caps only affect the two ends."""
    return _join_rows(name, rows, material, collection, wrap=True, caps=caps)


def panel(name, rows, material=None, *, collection=None):
    """Loft open rows of a cloth panel or ribbon. Keep both side edges free."""
    return _join_rows(name, rows, material, collection, wrap=False, caps=False)


def loft(name, sections, material=None, *, steps=4, sides=48, shape=None,
         caps=True, collection=None):
    """(z, half_width, front_depth, back_depth, center_y [, center_x]) bottom up.
    Optional shape(point, angle, row) -> point varies a ring at a specific angle.
    """
    def contours():
        for row in interpolate(sections, steps):
            z, width, front, back, cy, *cx = row
            ring = []
            for j in range(sides):
                a = tau*j/sides
                p = Vector(((cx[0] if cx else 0) + width*cos(a),
                            cy + (front if sin(a) < 0 else back)*sin(a), z))
                ring.append(shape(p, a, row) if shape else p)
            yield ring
    return rings(name, contours(), material, caps=caps, collection=collection)


def strand_frames(name, path, steps=5, axis=(1, 0, 0)):
    """Share the centre, width and depth vectors between one lock and its details."""
    samples = list(interpolate(path, steps))
    points = [Vector(row[:3]) for row in samples]
    width_axis = Vector(axis).normalized()
    prev = None
    for i, (p, row) in enumerate(zip(points, samples)):
        tangent = (points[min(i+1, len(points)-1)] - points[max(0, i-1)]).normalized()
        if tangent.length_squared < 1e-10:
            raise ValueError(f"{name}: 路径点重叠或反向折回，检查位置 {i}")
        if prev is not None:
            width_axis = prev.rotation_difference(tangent) @ width_axis
        width_axis -= tangent * tangent.dot(width_axis)
        if width_axis.length_squared < 1e-10:
            width_axis = tangent.orthogonal()
        width_axis.normalize()
        depth_axis = tangent.cross(width_axis)
        roll = radians(row[5]) if len(row) > 5 else 0
        x = (width_axis*cos(roll) + depth_axis*sin(roll)) * row[3]
        y = (-width_axis*sin(roll) + depth_axis*cos(roll)) * row[4]
        yield p, x, y
        prev = tangent


def sweep(name, path, material=None, *, steps=5, sides=16, axis=(1, 0, 0),
          caps=True, collection=None):
    """(x, y, z, half_width, half_thickness [, roll_degrees]) from root to tip."""
    contours = [[p+x*cos(tau*j/sides)+y*sin(tau*j/sides) for j in range(sides)]
                for p,x,y in strand_frames(name, path, steps, axis)]
    return rings(name, contours, material, caps=caps, collection=collection)


def hair_lock(name, path, material=None, *, details=(), steps=5, sides=16,
              axis=(1, 0, 0), collection=None, uv=True):
    """Add a shaped lock, optional flow UV and surface-following strokes.

    Each detail is (suffix, polar angle in degrees, radius / local width, material).
    Return the main mesh and strokes. Angles follow section roll, including bends.
    """
    frames = list(strand_frames(name, path, steps, axis))
    if sides < 3 or any(min(x.length, y.length) <= 0 for _, x, y in frames):
        raise ValueError("发束截面宽厚必须为正，每环至少 3 个点")
    rows = [[p+x*cos(tau*j/sides)+y*sin(tau*j/sides) for j in range(sides)]
            for p, x, y in frames]
    body = rings(name, rows, material, collection=collection)
    if uv:
        mesh_data = body.data
        layer = mesh_data.uv_layers.new(name="Flow")
        dist = [0.]
        for i in range(1, len(frames)):
            dist.append(dist[-1]+(frames[i][0]-frames[i-1][0]).length)
        if dist[-1] <= 0:
            raise ValueError("发束路径长度为零")
        # Develop each section by its actual perimeter, so tapered tips don't
        # inherit the texture width of the fattest part of the lock.
        arcs = []
        for ring in rows:
            arc = [0.]
            for i, point in enumerate(ring):
                arc.append(arc[-1]+(point-ring[(i+1)%sides]).length)
            arcs.append(arc)
        scale = min(1/dist[-1], .78/max(a[-1] for a in arcs))
        # Separate end islands. Each face corner gets its own U at the wrap seam.
        for face in mesh_data.polygons:
            row, j = divmod(face.index, sides)
            if face.index < sides*(len(rows)-1):
                coords = [(.39+scale*(arcs[r][k]-.5*arcs[r][-1]), scale*dist[r])
                          for k,r in ((j,row),(j+1,row),(j+1,row+1),(j,row+1))]
            else:
                start = face.index == len(mesh_data.polygons)-2
                center = .25 if start else .75
                _, x, y = frames[0 if start else -1]
                cap = min(scale, .09/x.length, .22/y.length)
                coords = [(.89+cap*x.length*cos(tau*(v%sides)/sides),
                           center+cap*y.length*sin(tau*(v%sides)/sides))
                          for v in face.vertices]
            for i, pair in zip(face.loop_indices, coords):
                layer.uv[i].vector = pair
    strokes = []
    for label, angle, ratio, mat in details:
        if ratio <= 0:
            raise ValueError("附属线宽度必须为正")
        a = radians(angle)
        fine = []
        for p,x,y in frames:
            centre = p+x*cos(a)+y*sin(a)
            radius = min(x.length*ratio, y.length*.45)
            fine.append([centre+radius*(x.normalized()*cos(tau*j/8)+y.normalized()*sin(tau*j/8))
                         for j in range(8)])
        strokes.append(rings(name+"."+label, fine, mat, collection=collection))
    return body, strokes


def _bezier_rows(guide):
    """Control polygon in guide-local space, with independent width, thickness and roll."""
    if guide.type != "CURVE" or len(guide.data.splines) != 1:
        raise ValueError("需要一条贝塞尔导向线")
    spline = guide.data.splines[0]
    pts = spline.bezier_points
    depth = guide["half_depth"]
    steps = guide["lock_steps"]
    if spline.type != "BEZIER" or spline.use_cyclic_u or len(pts) != len(depth) or len(pts) < 2:
        raise ValueError("保持单条开放贝塞尔曲线，每个控制点对应一个半厚值")
    if type(steps) != int or steps < 1:
        raise ValueError("每段采样数至少为 1")
    dims = [(p.radius, d, degrees(p.tilt)) for p,d in zip(pts,depth)]
    if any(min(w,d) <= 0 or not all(map(isfinite,(w,d,r))) for w,d,r in dims):
        raise ValueError("发束半宽与半厚须为正，控制值须有限")
    rows = []
    for i, section in enumerate(interpolate(dims, steps)):
        k = min(i//steps,len(pts)-2)
        a,b = pts[k],pts[k+1]
        u = (i-k*steps)/steps
        v = 1-u
        p = (v**3*a.co + 3*v*v*u*a.handle_right + 3*v*u*u*b.handle_left + u**3*b.co)
        rows.append((*p,*section))
    coords = list(guide["lock_section"])
    if len(coords) < 6 or len(coords)%2 or not all(map(isfinite,coords)):
        raise ValueError("截面需要至少三个有限的二维点")
    profile = list(zip(coords[::2],coords[1::2]))
    # Ordered around the centre, so caps and sides keep the same winding.
    turns = [atan2(x*v-y*u, x*u+y*v) for (x,y),(u,v) in zip(profile,profile[1:]+profile[:1])]
    if min(turns) <= 0 or max(turns) >= tau/2 or abs(sum(turns)-tau) > 1e-6:
        raise ValueError("截面请绕原点逆时针排列，相邻点不要重合或跨过中心")
    frames = strand_frames(guide.name, rows, 1, guide["lock_axis"])
    return [[p+x*u+y*v for u,v in profile] for p,x,y in frames]


def bezier_lock(name, path, material=None, *, profile=None, steps=10,
                axis=(1,0,0), collection=None):
    """Create an editable Bezier guide and one unbranched mesh. No background drivers."""
    path = list(path)
    if len(path) < 2 or any(len(r) not in (5,6) for r in path):
        raise ValueError("至少两行 (x,y,z,半宽,半厚[,扭转角])")
    if any(not all(map(isfinite,r)) or min(r[3:5]) <= 0 for r in path):
        raise ValueError("控制值须有限，半宽、半厚须为正")
    if profile is None:
        profile = [(cos(tau*j/24),sin(tau*j/24)) for j in range(24)]
    profile = list(profile)
    if any(len(pair)!=2 for pair in profile) or type(steps)!=int or steps < 1:
        raise ValueError("截面点须为二维，每段采样数须为正整数")
    if len(axis)!=3 or not all(map(isfinite,axis)) or Vector(axis).length < 1e-8:
        raise ValueError("请给定有效的初始宽度方向")
    data = bpy.data.curves.new(name+".Path","CURVE")
    data.dimensions = "3D"
    data.resolution_u = steps
    guide = bpy.data.objects.new(name+".Path",data)
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(path)-1)
    for p,r in zip(spline.bezier_points,path):
        p.co = r[:3]
        p.radius = r[3]
        p.tilt = radians(r[5]) if len(r)==6 else 0.
    for p in spline.bezier_points:
        p.handle_left_type = p.handle_right_type = "AUTO"
    guide["half_depth"] = [float(r[4]) for r in path]
    guide["lock_axis"] = list(map(float,axis))
    guide["lock_steps"] = steps
    guide["lock_section"] = [float(c) for pair in profile for c in pair]
    guide.hide_render = True
    (collection if collection is not None else bpy.context.collection).objects.link(guide)
    bpy.context.view_layer.update()
    rows = _bezier_rows(guide)
    body = rings(name,rows,material,collection=collection)
    body.parent = guide
    body["lock_grid"] = [len(rows),len(rows[0])]
    return guide,body


def sync_bezier_lock(body):
    """Resample after editing the guide in Object Mode. Preserve topology and attributes."""
    guide = body.parent
    if body.type != "MESH" or guide is None or "lock_grid" not in body:
        raise ValueError("只支持由 bezier_lock 创建且仍关联导向线的发束")
    if body.mode != "OBJECT" or guide.mode != "OBJECT" or body.data.shape_keys or body.data.users != 1:
        raise ValueError("退出编辑模式，只更新未共享且无形态键的生成网格")
    bpy.context.view_layer.update()
    rows = _bezier_rows(guide)
    n,m = len(rows),len(rows[0])
    data = body.data
    if (list(body["lock_grid"]) != [n,m] or len(data.vertices)!=n*m or
            len(data.polygons)!=(n-1)*m+2):
        raise ValueError("采样行列或拓扑已改变，不能原位更新")
    for i in range((n-1)*m):
        j = i+1 if (i+1)%m else i+1-m
        if tuple(data.polygons[i].vertices) != (i,j,j+m,i+m):
            raise ValueError("发束的面连接或点序已改变，不能原位更新")
    data.vertices.foreach_set("co",[c for row in rows for p in row for c in p])
    data.update()
    return body


def surface_point(target, origin, direction, offset=0.):
    """Project a world-space guide onto the final evaluated mesh, preserving a normal gap."""
    graph = bpy.context.evaluated_depsgraph_get()
    obj = target.evaluated_get(graph)
    world = obj.matrix_world
    inv = world.inverted()
    local = inv.to_3x3() @ Vector(direction)
    if not local.length:
        raise ValueError("贴合方向不能为零")
    ok, point, normal, face = obj.ray_cast(inv @ Vector(origin), local.normalized())
    if not ok:
        raise ValueError(f"{target.name} 贴合射线未命中，起点 {tuple(origin)}")
    n = (inv.to_3x3().transposed() @ normal).normalized()
    return world @ point + offset*n, n, face
