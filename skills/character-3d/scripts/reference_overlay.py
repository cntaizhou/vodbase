"""Project an author's reference curves onto a saved render. Coordinates are pixels."""
from bisect import bisect_right
import json
import math
import re
import struct
import subprocess


def mapping(value, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name} 需要 JSON 对象")
    return value


def point(pair):
    if not isinstance(pair, list) or len(pair) != 2 or not all(
            type(n) in (int, float) and abs(n) < 1e7 for n in pair):
        raise ValueError("点应为两个有限的像素坐标 [x,y]")
    return complex(*pair)


def xy(p):
    return [round(p.real, 4), round(p.imag, 4)]


def registration(anchors):
    """Least squares orientation-preserving similarity. Never fit the feature being checked."""
    if len(mapping(anchors, "anchors")) < 2:
        raise ValueError("至少需要两对独立的固定对齐点")
    pairs = []
    for pair in anchors.values():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("每个锚点应为 [原图点, 模型图点]")
        pairs.append(tuple(map(point, pair)))
    a, b = (sum(col)/len(pairs) for col in zip(*pairs))
    den = sum(abs(p-a)**2 for p, _ in pairs)
    if den < 1e-8:
        raise ValueError("原图对齐点重合")
    m = sum((p-a).conjugate()*(q-b) for p, q in pairs)/den
    if abs(m) < 1e-8:
        raise ValueError("模型对齐点重合或对应关系无效")
    t = b - m*a

    def project(p):
        return m*p + t

    errors = {k: round(abs(project(p)-q), 4) for k,(p,q) in zip(anchors, pairs)}
    return project, dict(scale=abs(m), degrees_clockwise=math.degrees(math.atan2(m.imag,m.real)),
                         translation=xy(t), anchor_error_px=errors,
                         two_points_only=len(pairs)==2)


def cubic(points):
    if not isinstance(points, list) or len(points) < 4 or (len(points)-1) % 3:
        raise ValueError("每条曲线先给起点，再为每段给两只手柄与终点")
    pts = list(map(point, points))
    yield pts[0]
    for i in range(0, len(pts)-1, 3):
        a,b,c,d = pts[i:i+4]
        for j in range(1, 97):
            u = j / 96
            v = 1-u
            yield v**3*a + 3*v*v*u*b + 3*v*u*u*c + u**3*d


def resample(points):
    """101 corresponding arc fractions, including both endpoints."""
    dist = [0.]
    for a,b in zip(points, points[1:]):
        dist.append(dist[-1]+abs(b-a))
    if dist[-1] < 1e-6:
        raise ValueError("边缘测点不足或曲线长度为零")
    out = []
    for j in range(100):
        pos = dist[-1]*j/100
        i = bisect_right(dist, pos)
        u = (pos-dist[i-1]) / (dist[i]-dist[i-1])
        out.append(points[i-1]*(1-u)+points[i]*u)
    return out+[points[-1]]


def edge_stats(path, axis):
    # Keep original samples for short reversals. Measure turns on equal arc intervals.
    stats = {}
    if axis:
        direction = {"x+":1, "x-":-1, "y+":1j, "y-":-1j}.get(axis)
        if not direction:
            raise ValueError("单向段 axis 只接受 x+ x- y+ y-")
        best = start = 0
        reverse = 0.
        for i,p in enumerate(path):
            delta = ((path[best]-p)*direction.conjugate()).real
            if delta < 0:
                best = i
            if delta > reverse:
                reverse, start = delta, best
        stats.update(reverse_px=round(reverse, 3), reverse_from=xy(path[start]) if reverse else None)
    p = resample(path)
    turns = []
    for a,b,c in zip(p,p[1:],p[2:]):
        d = (b-a).conjugate()*(c-b)
        turns.append(abs(math.degrees(math.atan2(d.imag,d.real))))
    j = max(range(len(turns)), key=turns.__getitem__)
    stats.update(max_turn_deg=round(turns[j],3), turn_at=xy(p[j+1]))
    return stats


def compare(reference, measured):
    expected, actual = resample(reference), resample(measured)
    delta = [q-p for p,q in zip(expected, actual)]
    i = max(range(101), key=lambda j: abs(delta[j]))
    return dict(mean_px=round(sum(map(abs,delta))/101,3), max_px=round(abs(delta[i]),3),
                arc_percent=i, expected=xy(expected[i]), actual=xy(actual[i]), delta_px=xy(delta[i]))


def stroke(buf, w, h, path, rgb, radius):
    """Round, antialiased segments on a transparent RGBA layer for FFmpeg."""
    margin = radius + .5
    for a,b in zip(path, path[1:]):
        d = b-a
        length2 = abs(d)**2
        if length2 < 1e-12:
            continue
        lo, hi = sorted((a.real,b.real))
        xs = range(max(0,math.floor(lo-margin)), min(w,math.ceil(hi+margin)))
        lo, hi = sorted((a.imag,b.imag))
        for y in range(max(0,math.floor(lo-margin)), min(h,math.ceil(hi+margin))):
            for x in xs:
                r = complex(x,y)-a
                u = max(0., min(1., (r*d.conjugate()).real/length2))
                alpha = round(255*min(1.,margin-abs(r-u*d)))
                k = 4*(y*w+x)
                if alpha > 0 and (alpha >= buf[k+3] or buf[k:k+3] != rgb):
                    buf[k:k+4] = rgb + bytes([alpha])


def overlay(folder, args, image, ffmpeg, digest):
    def read(filename):
        path = folder / filename
        if path.suffix.lower() != ".json":
            raise ValueError("曲线和实测数据使用 JSON 文件")
        return mapping(json.loads(path.read_text(encoding="utf-8-sig")), filename)

    out = folder / args.out
    if out.suffix.lower() != ".png":
        raise ValueError("--out 使用 PNG 文件名")
    if out.exists():
        raise FileExistsError(out)
    guide = read(args.guide)
    samples = read(args.samples) if args.samples else {}
    source = guide.get("source")
    if not isinstance(source,str) or not source.strip():
        raise ValueError("source 需要写明参考图出处、视角与坐标所在画幅")
    with image.open("rb") as f:
        header = f.read(24)
    if len(header)!=24 or not header.startswith(b"\x89PNG\r\n\x1a\n") or header[12:16]!=b"IHDR":
        raise ValueError("--image 需要单张原尺寸模型 PNG")
    w,h = struct.unpack(">II",header[16:])
    if guide.get("size") != [w,h]:
        raise ValueError(f"模型图尺寸 {w}×{h} 与固定画幅不符")
    project, reg = registration(guide.get("anchors"))
    curves, marks = {}, {}
    paths = []
    measured = mapping(samples.get("curves",{}), "samples.curves")
    observed = mapping(samples.get("marks",{}), "samples.marks")
    img_hash = digest(image)
    if args.samples and (not (measured or observed) or samples.get("image_sha256") != img_hash):
        raise ValueError("实测文件须含本张 PNG 的 image_sha256 和对应曲线或标志点")
    for name, spec in mapping(guide.get("curves"), "curves").items():
        color = str(mapping(spec,name).get("color"))
        if not re.fullmatch("#[0-9a-fA-F]{6}",color):
            raise ValueError(f"{name} 的颜色应为 #RRGGBB")
        path = [project(p) for p in cubic(spec.get("points"))]
        axis = spec.get("axis")
        if axis is not None and (not isinstance(axis,str) or not axis):
            raise ValueError(f"{name} 的 axis 应为方向字符串")
        item = dict(color=color, reference=edge_stats(path, axis))
        if name in measured:
            if not isinstance(measured[name],list):
                raise ValueError(f"{name} 实测边应为点列")
            actual = list(map(point, measured[name]))
            item.update(model=edge_stats(actual,axis), difference=compare(path,actual))
        curves[name] = item
        paths.append((path,bytes.fromhex(color[1:])))
    if not curves:
        raise ValueError("至少提供一条原画曲线")
    if not any(any(0 <= p.real < w and 0 <= p.imag < h for p in path) for path,_ in paths):
        raise ValueError("原画曲线没有可见采样点，请检查机位和锚点")
    radius = max(1., min(w,h)/1050.)
    for name, pair in mapping(guide.get("marks",{}),"marks").items():
        p = project(point(pair))
        marks[name] = dict(target=xy(p))
        if name in observed:
            q = point(observed[name])
            marks[name].update(actual=xy(q), delta_px=xy(q-p), distance_px=round(abs(q-p),3))
        ring = [p+radius*5*complex(math.cos(math.tau*j/32),math.sin(math.tau*j/32)) for j in range(33)]
        paths.append((ring,b"\xff\xb0\x00"))
    unknown = (measured.keys()-curves.keys()) | (observed.keys()-marks.keys())
    if unknown:
        raise ValueError(f"实测名称与原画不对应 {sorted(unknown)}")
    layer = bytearray(4*w*h)
    for path,rgb in paths:
        stroke(layer,w,h,path,rgb,radius)
    cmd = [ffmpeg, "-v","error","-n","-i",image,"-f","rawvideo","-pix_fmt","rgba",
           "-s",f"{w}x{h}","-i","pipe:0","-filter_complex","[0:v][1:v]overlay=format=rgb",
           "-frames:v","1",out]
    proc = subprocess.run(cmd,cwd=folder,input=layer,stderr=subprocess.PIPE,stdout=subprocess.DEVNULL)
    if proc.returncode or not out.is_file():
        raise RuntimeError(proc.stderr.decode("utf-8","replace")[-1500:] or "叠线未生成")
    return dict(overlay=str(out), image=str(image), source=source, size=[w,h], registration=reg,
                guide_sha256=digest(folder/args.guide), image_sha256=img_hash, curves=curves, marks=marks,
                scope="原画线叠在模型图。只比较提供的同向、同段实测点列。二维投影不能证明深度、穿插或相似度。")
