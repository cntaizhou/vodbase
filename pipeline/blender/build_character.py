"""按定妆图做成可编辑三维角色。由 blender -b --python 调用。

先量这张定妆的头、短发、肩、腰、臂、腿和鞋，再用 character-3d 的 forms.loft
做出有厚度的头、短发、颈、上衣、袖、手、裤和鞋。正面轮廓跟这张定妆走，侧面和背面按截面补出体积。
头部颅骨按露肤脸宽起形，正脸用这张定妆的五官和肤色。短发按发际盖在颅骨外，做成有厚度的发壳。
头部阶段先出头部渲染图，确认后再出全身和动画检查图。定妆图只投在有体积的头脸和衣服正面。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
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


def _sock(node, identifier: str, io: str = "in"):
    sockets = node.inputs if io == "in" else node.outputs
    for sock in sockets:
        if sock.identifier == identifier:
            return sock
    raise KeyError(f"{node.name} 没有插座 {identifier}")


def _image_mat(
    name: str,
    image: bpy.types.Image,
    side_color: tuple[float, float, float],
    bg_color: tuple[float, float, float],
    rough: float = 0.62,
    hair_only: bool = False,
    keep_hair: bool = False,
    front_photo: bool = False,
    skin_face: bool = False,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.interpolation = "Linear" if front_photo else "Cubic"
    tex.extension = "EXTEND"
    geo = nodes.new("ShaderNodeNewGeometry")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    facing = nodes.new("ShaderNodeMath")
    facing.operation = "MULTIPLY"
    facing.inputs[1].default_value = -1.0
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.clamp = True
    # 正面保住定妆五官、短发和衣服。侧面和背面改用部件本色，避免平面投影把脸拉到侧脸上。
    if front_photo:
        # 正脸连续用定妆像素。转到侧面后由位置关掉投影，避免脸被拉到侧脸上。
        ramp.inputs["From Min"].default_value = 0.08
        ramp.inputs["From Max"].default_value = 0.42
    else:
        ramp.inputs["From Min"].default_value = -0.05
        ramp.inputs["From Max"].default_value = 0.28
    ramp.inputs["To Min"].default_value = 0.0
    ramp.inputs["To Max"].default_value = 1.0
    # 投到背景灰或轮廓浅灰边时改用部件本色，避免正面留下一圈白边。
    bg = nodes.new("ShaderNodeRGB")
    bg.outputs[0].default_value = (*bg_color, 1.0)
    dist = nodes.new("ShaderNodeVectorMath")
    dist.operation = "DISTANCE"
    bg_ramp = nodes.new("ShaderNodeMapRange")
    bg_ramp.clamp = True
    bg_ramp.inputs["From Min"].default_value = 0.015
    bg_ramp.inputs["From Max"].default_value = 0.20
    bg_ramp.inputs["To Min"].default_value = 0.0
    bg_ramp.inputs["To Max"].default_value = 1.0
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "Look"
    mix_bg = nodes.new("ShaderNodeMix")
    mix_bg.data_type = "RGBA"
    mix_face = nodes.new("ShaderNodeMix")
    mix_face.data_type = "RGBA"
    # Mix 的 A/B 在 5.x 里按类型拆开，必须接到 Color 插座，否则正面会糊成横纹。
    _sock(mix_bg, "A_Color").default_value = (*side_color, 1.0)
    _sock(mix_face, "A_Color").default_value = (*side_color, 1.0)
    links.new(uv.outputs["UV"], tex.inputs["Vector"])
    links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    links.new(sep.outputs["Y"], facing.inputs[0])
    links.new(facing.outputs["Value"], ramp.inputs["Value"])
    links.new(tex.outputs["Color"], dist.inputs[0])
    links.new(bg.outputs[0], dist.inputs[1])
    links.new(dist.outputs["Value"], bg_ramp.inputs["Value"])
    links.new(bg_ramp.outputs["Result"], _sock(mix_bg, "Factor_Float"))
    links.new(tex.outputs["Color"], _sock(mix_bg, "B_Color"))
    sampled = _sock(mix_bg, "Result_Color", "out")
    if hair_only:
        # 头发只采用定妆里的深色发丝，脸和衣服像素改回发色，避免发壳上再印一张脸。
        bw = nodes.new("ShaderNodeRGBToBW")
        hair_ramp = nodes.new("ShaderNodeMapRange")
        hair_ramp.clamp = True
        hair_ramp.inputs["From Min"].default_value = 0.045
        hair_ramp.inputs["From Max"].default_value = 0.16
        hair_ramp.inputs["To Min"].default_value = 1.0
        hair_ramp.inputs["To Max"].default_value = 0.0
        mix_hair = nodes.new("ShaderNodeMix")
        mix_hair.data_type = "RGBA"
        _sock(mix_hair, "A_Color").default_value = (*side_color, 1.0)
        links.new(sampled, bw.inputs["Color"])
        links.new(bw.outputs["Val"], hair_ramp.inputs["Value"])
        links.new(hair_ramp.outputs["Result"], _sock(mix_hair, "Factor_Float"))
        links.new(sampled, _sock(mix_hair, "B_Color"))
        sampled = _sock(mix_hair, "Result_Color", "out")
    pos = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geo.outputs["Position"], pos.inputs["Vector"])
    front_pos = nodes.new("ShaderNodeMapRange")
    front_pos.clamp = True
    # 只有靠前的表面用定妆。侧面和背面的位置已经离开正脸，不能再取正面像素。
    front_pos.inputs["From Min"].default_value = -0.018
    front_pos.inputs["From Max"].default_value = 0.006
    front_pos.inputs["To Min"].default_value = 1.0
    front_pos.inputs["To Max"].default_value = 0.0
    links.new(pos.outputs["Y"], front_pos.inputs["Value"])
    face_amt = nodes.new("ShaderNodeMath")
    face_amt.operation = "MULTIPLY"
    links.new(ramp.outputs["Result"], face_amt.inputs[0])
    links.new(front_pos.outputs["Result"], face_amt.inputs[1])
    links.new(face_amt.outputs["Value"], _sock(mix_face, "Factor_Float"))
    links.new(sampled, _sock(mix_face, "B_Color"))
    color = _sock(mix_face, "Result_Color", "out")
    if keep_hair:
        # 正面留下这张定妆的深色短发。转到侧面后改用发色，避免把刘海拉到侧脸上。
        bw = nodes.new("ShaderNodeRGBToBW")
        hair_ramp = nodes.new("ShaderNodeMapRange")
        hair_ramp.clamp = True
        hair_ramp.inputs["From Min"].default_value = 0.08
        hair_ramp.inputs["From Max"].default_value = 0.30
        hair_ramp.inputs["To Min"].default_value = 1.0
        hair_ramp.inputs["To Max"].default_value = 0.0
        keep_amt = nodes.new("ShaderNodeMath")
        keep_amt.operation = "MULTIPLY"
        mix_keep = nodes.new("ShaderNodeMix")
        mix_keep.data_type = "RGBA"
        links.new(sampled, bw.inputs["Color"])
        links.new(bw.outputs["Val"], hair_ramp.inputs["Value"])
        links.new(hair_ramp.outputs["Result"], keep_amt.inputs[0])
        links.new(ramp.outputs["Result"], keep_amt.inputs[1])
        links.new(keep_amt.outputs["Value"], _sock(mix_keep, "Factor_Float"))
        links.new(color, _sock(mix_keep, "A_Color"))
        links.new(sampled, _sock(mix_keep, "B_Color"))
        color = _sock(mix_keep, "Result_Color", "out")
    if skin_face:
        # 正脸只留这张定妆的五官和皮肤。发丝像素改回肤色，短发由外面的发帽和刘海来做。
        bw = nodes.new("ShaderNodeRGBToBW")
        hair_ramp = nodes.new("ShaderNodeMapRange")
        hair_ramp.clamp = True
        hair_ramp.inputs["From Min"].default_value = 0.10
        hair_ramp.inputs["From Max"].default_value = 0.28
        hair_ramp.inputs["To Min"].default_value = 1.0
        hair_ramp.inputs["To Max"].default_value = 0.0
        mix_skin = nodes.new("ShaderNodeMix")
        mix_skin.data_type = "RGBA"
        _sock(mix_skin, "B_Color").default_value = (*side_color, 1.0)
        links.new(color, bw.inputs["Color"])
        links.new(bw.outputs["Val"], hair_ramp.inputs["Value"])
        links.new(hair_ramp.outputs["Result"], _sock(mix_skin, "Factor_Float"))
        links.new(color, _sock(mix_skin, "A_Color"))
        color = _sock(mix_skin, "Result_Color", "out")
    links.new(color, bsdf.inputs["Base Color"])
    if "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.12
    # 参考图要看清定妆五官、短发和衣服，正面外观不能被硬光洗掉。
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 0.38
    links.new(color, emit.inputs["Color"])
    add = nodes.new("ShaderNodeAddShader")
    links.new(bsdf.outputs["BSDF"], add.inputs[0])
    links.new(emit.outputs["Emission"], add.inputs[1])
    links.new(add.outputs["Shader"], out.inputs["Surface"])
    return mat


def _srgb(color: tuple[float, float, float]) -> tuple[float, float, float]:
    def one(channel: float) -> float:
        value = max(0.0, min(1.0, channel))
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return tuple(one(channel) for channel in color)


def _solid_mat(name: str, color: tuple[float, float, float], rough: float = 0.6) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    # 短发壳开口后，背面法线朝里。裁掉背面会让侧面和背面变成光头。
    mat.use_backface_culling = "发" not in name
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = rough
        if "发" in name:
            wave = mat.node_tree.nodes.new("ShaderNodeTexWave")
            wave.wave_type = "BANDS"
            wave.bands_direction = "Z"
            wave.inputs["Scale"].default_value = 9.0
            wave.inputs["Distortion"].default_value = 1.6
            ramp = mat.node_tree.nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].color = (color[0] * 0.55, color[1] * 0.55, color[2] * 0.55, 1.0)
            ramp.color_ramp.elements[1].color = (min(1.0, color[0] * 1.8), min(1.0, color[1] * 1.8), min(1.0, color[2] * 1.8), 1.0)
            mat.node_tree.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
            mat.node_tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _load_look(path: Path) -> tuple[bpy.types.Image, int, int, list[tuple[int, int, int]]]:
    image = bpy.data.images.load(str(path))
    width, height = image.size
    pixels = list(image.pixels)
    rgb_rows: list[tuple[int, int, int]] = []
    # Blender 像素从下往上。这里改成从上往下，方便按定妆行号取色。
    for y in range(height):
        src_y = height - 1 - y
        for x in range(width):
            i = (src_y * width + x) * 4
            rgb_rows.append(
                (
                    int(max(0.0, min(1.0, pixels[i])) * 255),
                    int(max(0.0, min(1.0, pixels[i + 1])) * 255),
                    int(max(0.0, min(1.0, pixels[i + 2])) * 255),
                )
            )
    return image, width, height, rgb_rows


def _filled_look_image(profile: dict, dest: Path) -> bpy.types.Image:
    # 轮廓外的灰底扩成最近的衣服、皮肤或头发，正面投影时边上不会再留下一圈白边。
    from collections import deque

    width = profile["width"]
    height = profile["height"]
    rgb = list(profile["rgb"])
    bg = tuple(c * 255 for c in profile["bg"])
    seen = [-1] * (width * height)
    queue: deque[int] = deque()
    for i, px in enumerate(rgb):
        if (_is_figure(px, bg) or _is_skin(px)) and not _is_fringe(px, bg):
            seen[i] = 0
            queue.append(i)
    if not queue:
        for i, px in enumerate(rgb):
            if _is_figure(px, bg) or _is_skin(px):
                seen[i] = 0
                queue.append(i)
    filled = list(rgb)
    while queue:
        i = queue.popleft()
        if seen[i] >= 14:
            continue
        x = i % width
        y = i // width
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            j = ny * width + nx
            if seen[j] >= 0:
                continue
            seen[j] = seen[i] + 1
            filled[j] = filled[i]
            queue.append(j)
    image = bpy.data.images.new("定妆投影", width, height, alpha=False)
    pixels = [1.0] * (width * height * 4)
    for y in range(height):
        src_y = height - 1 - y
        for x in range(width):
            r, g, b = filled[src_y * width + x]
            i = (y * width + x) * 4
            pixels[i] = r / 255
            pixels[i + 1] = g / 255
            pixels[i + 2] = b / 255
    image.pixels = pixels
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.filepath_raw = str(dest)
    image.file_format = "PNG"
    image.save()
    image.colorspace_settings.name = "sRGB"
    return image


def _face_edge_span(profile: dict, y: int) -> tuple[int, int]:
    # 从短发外沿往里走，碰到不是头发的像素就停。脸颊阴影也算脸，不能只认最亮的皮肤。
    left, right = _hair_span(profile, y)
    bg = tuple(c * 255 for c in profile["bg"])
    x = left
    while x < right:
        rgb = _sample(profile, x, y)
        if not _is_hair(rgb) and _is_figure(rgb, bg) and sum(rgb) / 3 >= 72:
            break
        x += 1
    r = right
    while r > x:
        rgb = _sample(profile, r, y)
        if not _is_hair(rgb) and _is_figure(rgb, bg) and sum(rgb) / 3 >= 72:
            break
        r -= 1
    if r - x < 16:
        return int(profile["face_left"]), int(profile["face_right"])
    hair_left, hair_right = _hair_span(profile, min(y, int(profile["face_bottom"])))
    # 脸缘停在这张定妆的短发里面，不能跟着肩宽把脸撑开。
    x = max(x, hair_left + 4)
    r = min(r, hair_right - 4)
    mid = float(profile["center_x"])
    half = min((r - x) * 0.5, max(22.0, (hair_right - hair_left) * 0.42))
    return int(round(mid - half)), int(round(mid + half))


def _face_feature_pixel(profile: dict, x: int, y: int) -> bool:
    # 眼睛、眉毛、鼻子和嘴留在脸上。刘海再低也不能把这几处换成肤色。
    eye_y = int(profile.get("eye_y") or profile["face_top"])
    brow_y = int(profile.get("brow_y") or eye_y - 12)
    nose_y = int(profile.get("nose_y") or eye_y + 16)
    mouth_y = int(profile.get("mouth_y") or profile["face_bottom"] - 18)
    left = int(profile.get("eye_left_x") or profile["center_x"] - 12)
    right = int(profile.get("eye_right_x") or profile["center_x"] + 12)
    mid = int(profile.get("mouth_x") or profile["center_x"])
    if abs(y - eye_y) <= 12 and min(abs(x - left), abs(x - right)) <= 14:
        return True
    if abs(y - brow_y) <= 8 and min(abs(x - left), abs(x - right)) <= 16:
        return True
    if abs(y - nose_y) <= 12 and abs(x - mid) <= 12:
        return True
    if abs(y - mouth_y) <= 9 and abs(x - mid) <= 18:
        return True
    return False


def _face_look_image(profile: dict, dest: Path) -> bpy.types.Image:
    # 颅骨正面只留这张定妆的皮肤和五官。发丝改成邻近肤色，短发用外面的发片做出来。
    width = profile["width"]
    height = profile["height"]
    rgb = list(profile["rgb"])
    face_top = int(profile["face_top"])
    face_bottom = min(height - 1, int(profile["face_bottom"]) + 4)
    eye_y = int(profile.get("eye_y") or profile["face_top"])
    mouth_y = int(profile.get("mouth_y") or profile["face_bottom"])
    filled = list(rgb)
    skin_fallback = (214, 176, 156)
    cheek_skin = [
        rgb[y * width + x]
        for y in range(max(face_top, eye_y + 4), min(height, mouth_y))
        for x in range(int(profile["face_left"]), int(profile["face_right"]) + 1)
        if 0 <= x < width and _is_skin(rgb[y * width + x]) and sum(rgb[y * width + x]) / 3 >= 132
    ]
    if cheek_skin:
        cheek_skin.sort(key=lambda px: sum(px))
        skin_fallback = cheek_skin[len(cheek_skin) // 2]
    bg = tuple(int(c * 255) for c in (profile.get("bg") or (0.53, 0.53, 0.52)))
    for y in range(max(0, int(profile["top"])), min(height, int(profile["face_bottom"]) + 10)):
        left, right = _face_edge_span(profile, min(max(y, face_top), int(profile["face_bottom"])))
        hair_left, hair_right = _hair_span(profile, min(y, int(profile["face_bottom"])))
        for x in range(width):
            i = y * width + x
            px = rgb[i]
            if _face_feature_pixel(profile, x, y):
                continue
            luma = sum(px) / 3
            bang = int(profile.get("bang_bottom") or profile["face_top"])
            in_face = left + 2 <= x <= right - 2 and y >= int(profile["face_top"])
            # 脸和五官保留定妆原像素。只把刘海和发丝换成邻近肤色。
            if in_face and y > bang + 1:
                continue
            in_head = hair_left - 1 <= x <= hair_right + 1
            if not in_head:
                continue
            if y > bang + 1:
                continue
            if luma >= 176 and _is_skin(px):
                continue
            nearest = None
            best = 10**9
            for ny in range(max(face_top, y - 16), min(face_bottom, y + 28) + 1):
                for nx in range(max(0, left + 2), min(width - 1, right - 2) + 1):
                    sample = rgb[ny * width + nx]
                    if sum(sample) / 3 < 150 or _face_feature_pixel(profile, nx, ny):
                        continue
                    dist = abs(nx - x) + abs(ny - y)
                    if dist < best:
                        best = dist
                        nearest = sample
            filled[i] = nearest or skin_fallback
    for y in range(face_top, face_bottom + 1):
        for x in range(width):
            if _face_feature_pixel(profile, x, y):
                filled[y * width + x] = rgb[y * width + x]
    image = bpy.data.images.new("定妆脸", width, height, alpha=False)
    pixels = [1.0] * (width * height * 4)
    for y in range(height):
        src_y = height - 1 - y
        for x in range(width):
            r, g, b = filled[src_y * width + x]
            i = (y * width + x) * 4
            pixels[i] = r / 255
            pixels[i + 1] = g / 255
            pixels[i + 2] = b / 255
    image.pixels = pixels
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.filepath_raw = str(dest)
    image.file_format = "PNG"
    image.save()
    image.colorspace_settings.name = "sRGB"
    return image


def _row_bg(rgb_rows, width: int, y: int) -> tuple[float, float, float]:
    samples = [rgb_rows[y * width + x] for x in list(range(0, 18)) + list(range(width - 18, width))]
    return tuple(sum(item[i] for item in samples) / len(samples) for i in range(3))


def _is_figure(rgb: tuple[int, int, int], bg: tuple[float, float, float]) -> bool:
    dist = sum(abs(rgb[i] - bg[i]) for i in range(3))
    luma = sum(rgb) / 3
    bg_luma = sum(bg) / 3
    chroma = max(rgb) - min(rgb)
    # 地面浅灰影子不是人。
    if luma > bg_luma - 20 and chroma < 18:
        return False
    if luma < 96:
        return True
    if chroma > 20 and dist > 30 and luma < bg_luma - 8:
        return True
    if _is_skin(rgb):
        return True
    return False


def _is_skin(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    luma = (r + g + b) / 3
    # 深棕头发也会偏红，不能当成皮肤，否则整行短发会被算进脸，正面出现横缝。
    if luma < 96 or r < 112:
        return False
    if r > 118 and g > 78 and r > g - 2 and g > b - 10 and r - b > 16 and luma > 108:
        return True
    # Blender 读进来的颜色会偏暗，脸颊阴影仍要比头发亮、比头发更偏肤色。
    return r > g + 6 and r > b + 12 and g + 6 >= b and 96 < luma < 220


def _center_run(xs: list[int], center: float) -> tuple[int, int] | None:
    if not xs:
        return None
    runs: list[tuple[int, int]] = []
    start = prev = xs[0]
    for x in xs[1:]:
        if x == prev + 1:
            prev = x
            continue
        runs.append((start, prev))
        start = prev = x
    runs.append((start, prev))
    covering = [run for run in runs if run[0] - 2 <= center <= run[1] + 2 and run[1] - run[0] >= 6]
    if covering:
        return max(covering, key=lambda run: run[1] - run[0])
    near = [run for run in runs if run[1] - run[0] >= 6]
    if not near:
        return None
    return min(near, key=lambda run: abs((run[0] + run[1]) / 2 - center))


def _is_hair(rgb: tuple[int, int, int]) -> bool:
    luma = sum(rgb) / 3
    chroma = max(rgb) - min(rgb)
    return luma < 78 and chroma < 48 and rgb[0] < 90


def _runs_at(rgb_rows, width: int, y: int) -> list[tuple[int, int]]:
    bg = _row_bg(rgb_rows, width, y)
    runs: list[tuple[int, int]] = []
    start = None
    for x in range(width):
        on = _is_figure(rgb_rows[y * width + x], bg)
        if on and start is None:
            start = x
        elif not on and start is not None:
            if x - 1 - start >= 4:
                runs.append((start, x - 1))
            start = None
    if start is not None and width - 1 - start >= 4:
        runs.append((start, width - 1))
    mid = width // 2
    kept = []
    for left, right in runs:
        center = (left + right) / 2
        if abs(center - mid) > width * 0.28 and not (left <= mid <= right):
            continue
        kept.append((left, right))
    return kept


def _sample(profile: dict, px: float, py: float) -> tuple[int, int, int]:
    x = int(max(0, min(profile["width"] - 1, round(px))))
    y = int(max(0, min(profile["height"] - 1, round(py))))
    return profile["rgb"][y * profile["width"] + x]


def _shirt_end(rgb_rows, width: int, rows: list[dict], neck_end: int, leg_start: int) -> int:
    # 上衣下摆取腰腹还是深蓝、再往下变成黑裤的那一行。
    last_shirt = neck_end + 8
    for item in rows:
        y = item["y"]
        if y < neck_end + 12 or y > leg_start + 8:
            continue
        span = item["runs"][-1][1] - item["runs"][0][0] if item["runs"] else 0
        if span < width * 0.18:
            continue
        mid = width // 2
        rgb = rgb_rows[y * width + mid]
        navy = rgb[2] > rgb[0] + 8 and rgb[2] > rgb[1] and sum(rgb) / 3 < 90
        if navy:
            last_shirt = y
    return last_shirt


def analyze_look(path: Path) -> dict:
    image, width, height, rgb_rows = _load_look(path)
    rows = []
    for y in range(height):
        runs = _runs_at(rgb_rows, width, y)
        if runs:
            rows.append({"y": y, "runs": runs})
    if len(rows) < 20:
        raise RuntimeError("定妆图里没有找到人物剪影")
    top = rows[0]["y"]
    bottom = rows[-1]["y"]
    person_h = max(1, bottom - top)
    head_end = top + int(person_h * 0.18)
    for item in rows:
        if item["y"] < top + int(person_h * 0.11):
            continue
        span = item["runs"][-1][1] - item["runs"][0][0]
        if span > width * 0.26:
            head_end = item["y"]
            break
    neck_end = head_end
    for item in rows:
        if item["y"] <= head_end:
            continue
        span = item["runs"][-1][1] - item["runs"][0][0]
        if span > width * 0.32:
            neck_end = item["y"]
            break
    if neck_end <= head_end:
        neck_end = min(bottom, head_end + max(8, int(person_h * 0.025)))
    leg_start = top + int(person_h * 0.52)
    for item in rows:
        if item["y"] < top + int(person_h * 0.45):
            continue
        if len(item["runs"]) >= 2:
            leg_start = item["y"]
            break
    # 鞋只取脚上那段。黑裤也是深色，不能把裤腿算进鞋，否则侧面会变成高靴。
    shoe_rows_y = []
    foot_band = max(22, int(person_h * 0.058))
    for item in rows:
        if item["y"] < bottom - foot_band:
            continue
        dark = 0
        total = 0
        left, right = item["runs"][0][0], item["runs"][-1][1]
        if right - left > width * 0.28:
            continue
        for x in range(left, right + 1, 2):
            total += 1
            if sum(rgb_rows[item["y"] * width + x]) / 3 < 80:
                dark += 1
        if total and dark / total > 0.18:
            shoe_rows_y.append(item["y"])
    if shoe_rows_y:
        bottom = shoe_rows_y[-1]
        rows = [item for item in rows if item["y"] <= bottom]
        person_h = max(1, bottom - top)
    shoe_start = bottom - int(person_h * 0.048)
    if shoe_rows_y:
        shoe_start = max(shoe_rows_y[0], bottom - int(person_h * 0.062))
    centers = []
    for item in rows:
        left = item["runs"][0][0]
        right = item["runs"][-1][1]
        centers.append((left + right) / 2)
    center_x = sum(centers) / len(centers)
    person_h = max(1, bottom - top)
    scale = 1.70 / person_h
    bg = _row_bg(rgb_rows, width, min(height - 1, top + 8))
    face_left, face_right = int(center_x - 40), int(center_x + 40)
    face_top, face_bottom = top + int(person_h * 0.08), head_end
    skin_xs = []
    found_face = False
    for item in rows:
        if not (top + int(person_h * 0.07) <= item["y"] <= head_end):
            continue
        xs = [
            x
            for x in range(item["runs"][0][0], item["runs"][-1][1] + 1)
            if _is_skin(rgb_rows[item["y"] * width + x])
        ]
        span = _center_run(xs, center_x)
        if span and span[1] - span[0] >= 8:
            skin_xs.append((item["y"], span[0], span[1]))
            if not found_face:
                face_top = item["y"]
                found_face = True
            face_bottom = item["y"]
    # 脸宽只取面颊这一段的露肤，不把两侧头发算进去。下颌停在脖子变窄之前。
    cheek_y = min(head_end - 8, face_top + 42)
    cheek_xs = [
        x
        for x in range(max(0, int(center_x) - 70), min(width, int(center_x) + 71))
        if _is_skin(rgb_rows[cheek_y * width + x])
    ]
    cheek_span = _center_run(cheek_xs, center_x)
    if cheek_span and cheek_span[1] - cheek_span[0] >= 28:
        face_left, face_right = cheek_span
    face_w = max(28, face_right - face_left)
    # 嘴角两侧皮肤会变窄，不能把嘴当成下巴。下巴取脖子变窄之前最后一行露肤。
    chin = face_top + int(face_w * 1.30)
    mouth_floor = face_top + int(face_w * 0.92)
    scan_end = min(height - 2, max(head_end + 24, face_top + int(face_w * 1.85)))
    seen_jaw = False
    for y in range(mouth_floor, scan_end):
        xs = [
            x
            for x in range(max(0, face_left - 6), min(width, face_right + 7))
            if _is_skin(rgb_rows[y * width + x])
        ]
        span = _center_run(xs, center_x)
        wide = bool(span) and span[1] - span[0] >= face_w * 0.62
        if wide:
            chin = y
            seen_jaw = True
            continue
        if seen_jaw and y > mouth_floor + 8:
            break
    face_bottom = max(face_top + int(face_w * 1.18), chin)
    if head_end < face_bottom + 2:
        head_end = face_bottom + 4
    if neck_end <= head_end:
        neck_end = min(height - 2, head_end + max(10, int(person_h * 0.02)))
    # 刘海下沿只看脸中间。两侧头发还在，不能把发际算到眼睛上。
    eye_y = face_top + int(max(8, face_bottom - face_top) * 0.30)
    face_mid = (face_left + face_right) / 2
    face_half_px = max(8.0, (face_right - face_left) / 2)
    bang_bottom = top + 8
    bang_left = int(face_mid - face_half_px * 0.38)
    bang_right = int(face_mid + face_half_px * 0.38)
    clear_rows = 0
    for y in range(top, max(top + 8, eye_y - 8)):
        dark = 0
        total = 0
        for x in range(max(0, bang_left), min(width - 1, bang_right) + 1):
            rgb = rgb_rows[y * width + x]
            total += 1
            if _is_hair(rgb) or sum(rgb) / 3 < 96:
                dark += 1
        if total and dark / total >= 0.34:
            bang_bottom = y
            clear_rows = 0
        elif y > top + 12:
            clear_rows += 1
            if clear_rows >= 3 and bang_bottom > top + 8:
                break
    profile = {
        "image": image,
        "width": width,
        "height": height,
        "rgb": rgb_rows,
        "rows": rows,
        "top": top,
        "bottom": bottom,
        "head_end": head_end,
        "neck_end": neck_end,
        "leg_start": leg_start,
        "shoe_start": shoe_start,
        "center_x": center_x,
        "scale": scale,
        "person_h": person_h,
        "face_left": face_left,
        "face_right": face_right,
        "face_top": face_top,
        "face_bottom": face_bottom,
        "bang_bottom": bang_bottom,
        "shirt_end": _shirt_end(rgb_rows, width, rows, neck_end, leg_start),
        "eye_y": eye_y,
        "bg": tuple(c / 255 for c in bg),
    }
    profile.update(_measure_face_marks(profile))
    return profile


def _measure_face_marks(profile: dict) -> dict:
    # 这张定妆是全身远景，脸只有几十像素。用局部最暗点定出左右眼、眉线和唇线。
    rgb_rows = profile["rgb"]
    width = profile["width"]
    face_left = int(profile["face_left"])
    face_right = int(profile["face_right"])
    face_top = int(profile["face_top"])
    face_bottom = int(profile["face_bottom"])
    mid = (face_left + face_right) / 2
    face_h = max(8, face_bottom - face_top)
    eye_band0 = face_top + int(face_h * 0.34)
    eye_band1 = face_top + int(face_h * 0.62)
    brow_band0 = face_top + int(face_h * 0.18)
    brow_band1 = face_top + int(face_h * 0.40)
    mouth_band0 = face_top + int(face_h * 0.62)
    mouth_band1 = min(face_bottom - 2, face_top + int(face_h * 0.92))

    def darkest(y0: int, y1: int, x0: int, x1: int) -> tuple[int, int, float]:
        best = (int((x0 + x1) / 2), int((y0 + y1) / 2), 999.0)
        for y in range(max(0, y0), min(profile["height"], y1 + 1)):
            for x in range(max(0, x0), min(width, x1 + 1)):
                luma = sum(rgb_rows[y * width + x]) / 3
                if luma < best[2]:
                    best = (x, y, luma)
        return best

    face_w = max(28, face_right - face_left)
    # 下巴改到真正的下颌以后，不能再按脸高一半去找眼睛，否则会落到嘴上。
    eye_y = face_top + 28
    brow_y = face_top + 14
    mouth_y = face_top + 58
    eye_left_x = int(round(mid - face_w * 0.18))
    eye_right_x = int(round(mid + face_w * 0.18))

    def darkest_in(y0: int, y1: int, x0: int, x1: int) -> tuple[int, int, float]:
        return darkest(y0, y1, x0, x1)

    # 眼睛只在眉下、鼻上这一段找。再往上会扫到刘海和鬓角，右眼会偏到头发上。
    eye_band0 = face_top + 38
    eye_band1 = min(face_bottom - 40, face_top + 54)
    left_eye = darkest_in(eye_band0, eye_band1, int(mid - face_w * 0.32), int(mid - face_w * 0.08))
    right_eye = darkest_in(eye_band0, eye_band1, int(mid + face_w * 0.08), int(mid + face_w * 0.32))
    if left_eye[2] < 120:
        eye_left_x, left_eye_y = left_eye[0], left_eye[1]
    else:
        left_eye_y = eye_y
    if right_eye[2] < 130:
        eye_right_x, right_eye_y = right_eye[0], right_eye[1]
    else:
        right_eye_y = left_eye_y
    eye_y = int(round((left_eye_y + right_eye_y) / 2))
    brow = darkest_in(max(face_top + 8, eye_y - 24), max(face_top + 10, eye_y - 12), int(mid - face_w * 0.28), int(mid + face_w * 0.28))
    if brow[2] < 160:
        brow_y = brow[1]
    else:
        brow_y = max(face_top + 8, eye_y - 18)
    mouth = darkest_in(eye_y + 20, min(face_bottom - 18, eye_y + 40), int(mid - face_w * 0.14), int(mid + face_w * 0.14))
    if mouth[2] < 130:
        mouth_y = mouth[1]
    else:
        mouth_y = min(face_bottom - 20, eye_y + 28)
    return {
        "eye_y": eye_y,
        "eye_left_x": eye_left_x,
        "eye_right_x": eye_right_x,
        "brow_y": brow_y,
        "brow_left_x": eye_left_x,
        "brow_right_x": eye_right_x,
        "mouth_y": mouth_y,
        "mouth_x": profile["center_x"],
        "nose_y": int(round(eye_y + (mouth_y - eye_y) * 0.48)),
    }


def _z(profile: dict, y: float) -> float:
    return (profile["bottom"] - y) * profile["scale"]


def _x(profile: dict, px: float) -> float:
    return (px - profile["center_x"]) * profile["scale"]


def _section(z: float, half_w: float, front: float, back: float, cy: float = 0.0, cx: float = 0.0):
    return (z, max(0.008, half_w), max(0.010, front), max(0.010, back), cy, cx)


def _smooth_sections(sections: list, radius: int = 3) -> list:
    if len(sections) < 3:
        return sections
    smoothed = []
    for i, row in enumerate(sections):
        lo = max(0, i - radius)
        hi = min(len(sections), i + radius + 1)
        window = sections[lo:hi]
        avg = [sum(item[k] for item in window) / len(window) for k in range(len(row))]
        avg[0] = row[0]
        smoothed.append(tuple(avg))
    return smoothed


def _bump(t: float, center: float, radius: float) -> float:
    if radius <= 0:
        return 0.0
    d = abs(t - center) / radius
    if d >= 1:
        return 0.0
    return (1.0 - d * d) ** 2


def _make_face_shape(profile: dict):
    face_top = profile["face_top"]
    face_bottom = profile["face_bottom"]
    span = max(1, face_bottom - face_top)
    eye_t = (int(profile.get("eye_y") or face_top) - face_top) / span
    brow_t = (int(profile.get("brow_y") or face_top) - face_top) / span
    nose_t = (int(profile.get("nose_y") or face_top) - face_top) / span
    mouth_t = (int(profile.get("mouth_y") or face_bottom) - face_top) / span
    eye_x = abs(_x(profile, float(profile.get("eye_left_x") or profile["face_left"])))

    def _face_shape(point: Vector, angle: float, row) -> Vector:
        z = float(row[0])
        ypix = profile["bottom"] - z / profile["scale"]
        t = (ypix - face_top) / span
        front = max(0.0, -math.sin(angle))
        mid = max(0.0, 1.0 - abs(math.cos(angle)) / 0.42)
        # 眉弓、鼻梁、鼻尖、唇和颏按这张定妆量到的高度鼓起，侧面能看出这张脸。
        point.y -= front * mid * (
            0.006 * _bump(t, brow_t, 0.08)
            + 0.008 * _bump(t, (brow_t + eye_t) / 2, 0.10)
            + 0.010 * _bump(t, nose_t - 0.06, 0.10)
            + 0.016 * _bump(t, nose_t, 0.08)
            + 0.006 * _bump(t, mouth_t, 0.07)
            + 0.008 * _bump(t, 0.92, 0.08)
        )
        if front > 0.2 and 0.28 <= t <= 0.70:
            cheek = max(0.0, 1.0 - abs(abs(math.cos(angle)) - 0.55) / 0.28)
            point.y -= 0.007 * cheek * front
        # 眼窝按左右眼位置收进去，正面能放下杏仁眼。
        if front > 0.28 and abs(t - eye_t) < 0.10:
            socket = max(0.0, 1.0 - abs(abs(point.x) - eye_x) / 0.018)
            point.y += 0.007 * socket * front
        return point

    return _face_shape


def _row_at(profile: dict, y: int) -> dict | None:
    best = None
    best_d = 10**9
    for item in profile["rows"]:
        d = abs(item["y"] - y)
        if d < best_d:
            best = item
            best_d = d
    return best


def _hair_crown_span(profile: dict, y: int) -> tuple[int, int]:
    left, right = _hair_span(profile, y)
    top = int(profile["top"])
    face_top = int(profile["face_top"])
    mid = (left + right) / 2
    half = (right - left) * 0.5
    if y < face_top:
        t = 0.0 if face_top <= top else (y - top) / max(1, face_top - top)
        # 头顶按这张定妆的短发外沿收，不收成圆头盔。
        half *= 0.84 + 0.16 * max(0.0, min(1.0, t)) ** 0.85
    chin = int(profile["face_bottom"])
    if y >= chin - 10:
        # 短发收到下颌，发梢变薄，不在脖子上摊成一圈厚板。
        t = min(1.0, max(0.0, (y - (chin - 10)) / 16))
        half *= 1.0 - 0.30 * t
    return int(mid - half) - 1, int(mid + half) + 1


def _hair_span(profile: dict, y: int) -> tuple[int, int]:
    item = _row_at(profile, y)
    span = _pick_run(item["runs"]) if item else None
    face_half = max(22, int((profile["face_right"] - profile["face_left"]) * 0.92))
    limit_left = int(profile["center_x"] - face_half)
    limit_right = int(profile["center_x"] + face_half)
    if span:
        left, right = span
        # 下颌附近的剪影已经连到肩。短发外沿停在这张定妆的发宽，不能跟着肩宽做成头盔。
        bang = int(profile.get("bang_bottom") or profile["face_top"])
        hair_left, hair_right = limit_left, limit_right
        bang_item = _row_at(profile, bang)
        bang_span = _pick_run(bang_item["runs"]) if bang_item else None
        if bang_span and bang_span[1] - bang_span[0] >= 12:
            hair_left, hair_right = bang_span
        max_half = max(16, int((hair_right - hair_left) * 0.5) + 2)
        mid = float(profile["center_x"])
        if (right - left) * 0.5 > max_half + 4:
            left = int(round(mid - max_half))
            right = int(round(mid + max_half))
        if right - left >= 12:
            return left, right
        return span
    return profile["face_left"] - 10, profile["face_right"] + 10


def _torso_or_neck_span(profile: dict, y: int) -> tuple[int, int] | None:
    span = _inset_span(_torso_span(profile, y), 1)
    if span and span[1] - span[0] >= 8:
        return span
    neck = _neck_span(profile, y)
    pad = 10
    return neck[0] - pad, neck[1] + pad


def _round_crown_mesh(obj: bpy.types.Object) -> None:
    # 颅顶收成圆，但保住头宽。收得太狠会变成尖顶，侧面也不像这张定妆。
    mesh = obj.data
    zs = [v.co.z for v in mesh.vertices]
    if not zs:
        return
    top = max(zs)
    floor = min(zs)
    span = max(0.02, top - floor)
    for vert in mesh.vertices:
        t = (vert.co.z - floor) / span
        if t > 0.78:
            k = (t - 0.78) / 0.22
            shrink = 1.0 - 0.22 * k * k
            vert.co.x *= shrink
            vert.co.y *= shrink
            vert.co.z -= 0.006 * k * k
    mesh.update()


def _round_hair_volume(obj: bpy.types.Object) -> None:
    # 头顶收成短发圆顶，发梢贴着下颌收薄。侧面要看出这张定妆的短发厚度，不留方盒子。
    mesh = obj.data
    zs = [v.co.z for v in mesh.vertices]
    if not zs:
        return
    top = max(zs)
    floor = min(zs)
    span = max(0.02, top - floor)
    for vert in mesh.vertices:
        t = (vert.co.z - floor) / span
        if t > 0.74:
            k = (t - 0.74) / 0.26
            shrink = 1.0 - 0.22 * k * k
            vert.co.x *= shrink
            vert.co.y = vert.co.y * (0.90 + 0.10 * shrink)
            vert.co.z -= 0.004 * k * k
        elif t < 0.22:
            k = (0.22 - t) / 0.22
            shrink = 1.0 - 0.14 * k
            vert.co.x *= shrink
            if vert.co.y > 0:
                vert.co.y *= 0.92 + 0.08 * shrink
    mesh.update()


def _drop_bottom_cap(obj: bpy.types.Object) -> None:
    mesh = obj.data
    zs = [v.co.z for v in mesh.vertices]
    if not zs:
        return
    floor = min(zs) + 0.022
    bm = bmesh.new()
    bm.from_mesh(mesh)
    kill = [face for face in bm.faces if face.calc_center_median().z <= floor and abs(face.normal.z) > 0.55]
    if kill:
        bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _hair_shape(point: Vector, angle: float, row) -> Vector:
    # 后脑和两侧收成圆，发梢贴着下颌，不做成方盒子。
    back = max(0.0, math.sin(angle))
    side = abs(math.cos(angle))
    point.y += 0.012 * back
    if side > 0.55:
        point.x *= 1.01
        point.y *= 1.02
    return point


def _with_round_crown(sections: list, lift: float, rings: int = 6) -> list:
    # 发顶收成圆，不留平盖，也不收成一根小钮。
    if not sections:
        return sections
    top = max(sections, key=lambda row: row[0])
    z, half, front, back, cy, cx = top
    extra = []
    for i in range(1, rings + 1):
        t = i / rings
        shrink = math.cos(t * math.pi / 2)
        extra.append(
            _section(
                z + lift * t,
                max(0.012, half * (0.22 + 0.78 * shrink)),
                max(0.012, front * (0.22 + 0.78 * shrink)),
                max(0.012, back * (0.22 + 0.78 * shrink)),
                cy,
                cx,
            )
        )
    return sections + extra


def _with_crown(sections: list, lift: float, rings: int = 5) -> list:
    # 在最高一环上面再收几圈，头顶和后脑收成圆顶，去掉平盖。
    if not sections:
        return sections
    top = max(sections, key=lambda row: row[0])
    z, half, front, back, cy, cx = top
    extra = []
    for i in range(1, rings + 1):
        t = i / rings
        shrink = math.cos(t * math.pi / 2)
        # 颅顶和发顶都要保住宽度。收成小钮时，侧面会露出一块平顶。
        floor = 0.72
        extra.append(
            _section(
                z + lift * t,
                max(0.010, half * (floor + (1.0 - floor) * shrink)),
                max(0.012, front * (floor + (1.0 - floor) * shrink)),
                max(0.012, back * (floor + (1.0 - floor) * shrink)),
                cy,
                cx,
            )
        )
    return sections + extra


def _volume(name: str, sections: list, material, *, steps: int = 3, sides: int = 32, shape=None, caps: bool = False):
    sections = sorted(sections, key=lambda row: row[0])
    cleaned = [sections[0]]
    for row in sections[1:]:
        if row[0] - cleaned[-1][0] >= 0.003:
            cleaned.append(row)
    if len(cleaned) < 2:
        raise RuntimeError(f"{name} 的截面不够")
    return loft(name, cleaned, material, steps=steps, sides=sides, shape=shape, caps=caps)


def _arm_edges(profile: dict, item: dict) -> tuple[int, int, int, int, int, int]:
    """返回左臂外、左臂内、躯干左、躯干右、右臂内、右臂外。画面左是角色右。"""
    span = _pick_run(item["runs"])
    left, right = span
    y = item["y"]
    width_px = right - left + 1

    def valley(start: int, stop: int, step: int) -> int | None:
        best = None
        best_luma = 999.0
        x = start
        while (step > 0 and x <= stop) or (step < 0 and x >= stop):
            luma = sum(_sample(profile, x, y)) / 3
            if luma < best_luma:
                best_luma = luma
                best = x
            x += step
        if best is None or best_luma > 28:
            return None
        return best

    outer = max(10, int(width_px * 0.34))
    left_gap = valley(left + 6, left + outer, 1)
    right_gap = valley(right - 6, right - outer, -1)
    arm_w = max(16, int(width_px * 0.155))
    if left_gap is None:
        left_gap = left + arm_w
    if right_gap is None:
        right_gap = right - arm_w
    if right_gap - left_gap < 18:
        left_gap = left + arm_w
        right_gap = right - arm_w
    return left, left_gap, left_gap + 1, right_gap - 1, right_gap, right


def _inset_span(span: tuple[int, int] | None, inset: int) -> tuple[int, int] | None:
    if not span:
        return None
    left, right = span
    if right - left <= inset * 2 + 4:
        return span
    return left + inset, right - inset


def _pick_run(runs: list[tuple[int, int]], side: str | None = None) -> tuple[int, int] | None:
    if not runs:
        return None
    if side is None:
        return (runs[0][0], runs[-1][1])
    if len(runs) == 1:
        left, right = runs[0]
        mid = (left + right) // 2
        return (left, mid) if side == "R" else (mid + 1, right)
    ordered = sorted(runs, key=lambda item: item[0])
    return ordered[0] if side == "R" else ordered[-1]


def _face_spans(profile: dict) -> dict[int, tuple[int, int]]:
    # 按定妆皮肤边界量脸宽。下颌行如果只剩半边皮肤，就沿用上一层，再收到颏尖。
    raw: dict[int, tuple[int, int]] = {}
    center = float(profile["center_x"])
    last = (int(profile["face_left"]), int(profile["face_right"]))
    chin = int(profile["face_bottom"])
    eye = int(profile.get("eye_y") or profile["face_top"])
    for item in profile["rows"]:
        y = item["y"]
        if y < profile["top"] or y > chin + 4:
            continue
        span = _pick_run(item["runs"])
        if not span:
            raw[y] = last
            continue
        hair_left, hair_right = span
        edge = _face_edge_span(profile, y)
        xs = [x for x in range(hair_left, hair_right + 1) if _is_skin(_sample(profile, x, y))]
        run = _center_run(xs, center)
        if edge[1] - edge[0] >= 28 and y >= profile["face_top"]:
            run = edge
        if y < profile["face_top"]:
            inset = max(6, int((hair_right - hair_left) * 0.16))
            last = (hair_left + inset, hair_right - inset)
        elif run and run[1] - run[0] >= 18 and run[0] - 6 <= center <= run[1] + 6:
            left, right = run
            left = max(hair_left + 2, left - 1)
            right = min(hair_right - 2, right + 1)
            prev_w = last[1] - last[0]
            width = right - left
            if prev_w >= 24 and (width < prev_w * 0.72 or width > prev_w * 1.28):
                raw[y] = last
                continue
            last = (left, right)
        raw[y] = last
    ys = sorted(raw)
    smoothed: dict[int, tuple[int, int]] = {}
    cheek = None
    for i, y in enumerate(ys):
        window = [raw[ys[j]] for j in range(max(0, i - 5), min(len(ys), i + 6))]
        left = int(sorted(item[0] for item in window)[len(window) // 2])
        right = int(sorted(item[1] for item in window)[len(window) // 2])
        if eye - 4 <= y <= eye + 16:
            cheek = (left, right)
        edge = _face_edge_span(profile, y)
        if edge[1] - edge[0] >= 28:
            left = min(left, edge[0])
            right = max(right, edge[1])
        if cheek and y >= chin - 22:
            t = min(1.0, max(0.0, (y - (chin - 22)) / 22))
            t = t * t * (3 - 2 * t)
            mid = (cheek[0] + cheek[1]) / 2
            half = (cheek[1] - cheek[0]) * 0.5 * (1.0 - 0.12 * t)
            left = int(round(min(left, mid - half)))
            right = int(round(max(right, mid + half)))
        smoothed[y] = (left, right)
    return smoothed


def _neck_span(profile: dict, y: int) -> tuple[int, int]:
    center = profile["center_x"]
    half = max(13.0, (profile["face_right"] - profile["face_left"]) * 0.26)
    return int(center - half), int(center + half)


def _slope_shoulders(shirt: bpy.types.Object, profile: dict) -> None:
    # 肩线按这张定妆从颈侧落到肩头，不再做成一块平顶方盒。
    neck_z = _z(profile, int(profile["neck_end"]))
    top = max(vert.co.z for vert in shirt.data.vertices)
    band = max(0.03, top - (neck_z - 0.055))
    half = max(0.08, max(abs(vert.co.x) for vert in shirt.data.vertices))
    for vert in shirt.data.vertices:
        if vert.co.z < top - band:
            continue
        outer = min(1.0, abs(vert.co.x) / half)
        drop = (vert.co.z - (top - band)) / band
        vert.co.z -= 0.026 * drop * outer * outer
        if outer > 0.72:
            vert.co.x *= 1.0 - 0.04 * drop
    shirt.data.update()


def _torso_span(profile: dict, y: int) -> tuple[int, int] | None:
    prepared = profile.get("torso_spans")
    if prepared:
        if y in prepared:
            return prepared[y]
        nearest = min(prepared, key=lambda row: abs(row - y))
        if abs(nearest - y) <= 8:
            return prepared[nearest]
    item = _row_at(profile, y)
    if not item:
        return None
    _al, _ali, torso_left, torso_right, _ari, _ar = _arm_edges(profile, item)
    if torso_right - torso_left < 8:
        return _pick_run(item["runs"])
    return torso_left, torso_right


def _prepare_torso_spans(profile: dict) -> None:
    # 胯和衣摆几行上，袖缝检测会把躯干收成半边。用邻近行的中位宽度补回，避免侧面和背面露出破洞。
    raw: dict[int, tuple[int, int]] = {}
    start = int(profile["neck_end"]) - 30
    stop = int(profile["leg_start"]) + 48
    for item in profile["rows"]:
        y = item["y"]
        if y < start or y > stop:
            continue
        _al, _ali, torso_left, torso_right, _ari, _ar = _arm_edges(profile, item)
        if torso_right - torso_left >= 8:
            raw[y] = (torso_left, torso_right)
        else:
            picked = _pick_run(item["runs"])
            if picked:
                raw[y] = picked
    if not raw:
        profile["torso_spans"] = {}
        return
    ys = sorted(raw)
    stable: dict[int, tuple[int, int]] = {}
    for y in ys:
        window = [raw[other] for other in ys if abs(other - y) <= 24]
        widths = sorted(span[1] - span[0] for span in window)
        median_w = widths[len(widths) // 2]
        left, right = raw[y]
        width = right - left
        if width >= median_w * 0.88:
            stable[y] = (left, right)
            continue
        mids = sorted((span[0] + span[1]) / 2 for span in window)
        mid = mids[len(mids) // 2]
        half = median_w / 2
        stable[y] = (int(round(mid - half)), int(round(mid + half)))
    profile["torso_spans"] = stable


def _clumps(xs: list[int], gap: int = 3) -> list[tuple[int, int]]:
    if not xs:
        return []
    runs: list[tuple[int, int]] = []
    start = prev = xs[0]
    for x in xs[1:]:
        if x <= prev + gap:
            prev = x
            continue
        runs.append((start, prev))
        start = prev = x
    runs.append((start, prev))
    return runs


def _leg_runs(profile: dict, y: int) -> list[tuple[int, int]]:
    # 只取深色裤腿和鞋。两侧皮肤手不能并进裤腿，否则胯和腿会鼓出一块。
    bg = tuple(c * 255 for c in profile["bg"])
    xs = []
    for x in range(profile["width"]):
        rgb = _sample(profile, x, y)
        if _is_skin(rgb) or not _is_figure(rgb, bg):
            continue
        if sum(rgb) / 3 < 108:
            xs.append(x)
    runs = []
    center = profile["center_x"]
    for left, right in _clumps(xs, 4):
        width = right - left + 1
        if width < 16 or width > 120:
            continue
        mid = (left + right) / 2
        if abs(mid - center) < 8:
            continue
        runs.append((left, right))
    runs.sort(key=lambda run: run[0])
    lefts = [run for run in runs if (run[0] + run[1]) / 2 < center]
    rights = [run for run in runs if (run[0] + run[1]) / 2 > center]
    if not lefts or not rights:
        return []
    left = max(lefts, key=lambda run: run[1] - run[0])
    right = max(rights, key=lambda run: run[1] - run[0])
    return [left, right]


def _limb_span(profile: dict, y: int, side: str, kind: str) -> tuple[int, int] | None:
    item = _row_at(profile, y)
    if not item:
        return None
    if kind == "arm":
        edges = _arm_edges(profile, item)
        # 画面左是角色右侧。
        span = (edges[4], edges[5]) if side == "L" else (edges[0], edges[1])
        if span[1] - span[0] < 4 or span[1] - span[0] > 78:
            return None
        torso = _torso_span(profile, y)
        if torso:
            if side == "L" and span[0] < torso[1] - 8:
                return None
            if side == "R" and span[1] > torso[0] + 8:
                return None
            # 袖口往躯干收进去，正面和背面肩侧不留缝。
            if side == "L":
                span = (min(span[0], torso[1] - 18), span[1])
            else:
                span = (span[0], max(span[1], torso[0] + 18))
        return span
    runs = _leg_runs(profile, y)
    if len(runs) < 2:
        return None
    span = runs[-1] if side == "L" else runs[0]
    left, right = span
    if kind == "leg":
        mid = int(round(profile["center_x"]))
        if side == "L":
            left = min(left, mid + 4)
        else:
            right = max(right, mid - 4)
    if kind == "shoe":
        # 两只鞋在定妆里分开，不能跨过中线并成一块。
        mid = int(round(profile["center_x"]))
        if side == "L":
            left = max(left, mid + 6)
        else:
            right = min(right, mid - 6)
        if right - left < 10:
            return span
        return left, right
    return left, right


def _span_volume(
    profile: dict,
    y0: int,
    y1: int,
    step: int,
    span_fn,
    front_ratio: float,
    back_ratio: float,
    min_front: float,
    min_back: float,
    cy: float = 0.0,
    max_front: float | None = None,
    max_back: float | None = None,
) -> list:
    sections = []
    start = min(y0, y1)
    stop = max(y0, y1)
    y = start
    while y <= stop:
        span = span_fn(y)
        if span and span[1] - span[0] >= 4:
            left, right = int(span[0]) + 1, int(span[1]) - 1
            if right - left < 4:
                left, right = int(span[0]), int(span[1])
            half = max(0.012, (right - left + 1) * 0.5 * profile["scale"])
            cx = _x(profile, (left + right) / 2)
            front = max(min_front, half * front_ratio)
            back = max(min_back, half * back_ratio)
            if max_front is not None:
                front = min(front, max_front)
            if max_back is not None:
                back = min(back, max_back)
            sections.append(_section(_z(profile, y), half, front, back, cy, cx))
        y += step
    span = span_fn(stop)
    if span and span[1] - span[0] >= 4:
        left, right = int(span[0]) + 1, int(span[1]) - 1
        if right - left < 4:
            left, right = int(span[0]), int(span[1])
        half = max(0.012, (right - left + 1) * 0.5 * profile["scale"])
        cx = _x(profile, (left + right) / 2)
        front = max(min_front, half * front_ratio)
        back = max(min_back, half * back_ratio)
        if max_front is not None:
            front = min(front, max_front)
        if max_back is not None:
            back = min(back, max_back)
        last = _section(_z(profile, stop), half, front, back, cy, cx)
        if not sections or abs(sections[-1][0] - last[0]) > 0.002:
            sections.append(last)
    if len(sections) < 2:
        raise RuntimeError("定妆截面不够，没法做出体积")
    return _smooth_sections(sections, 2)


def _face_half_m(profile: dict) -> float:
    return max(0.046, (profile["face_right"] - profile["face_left"]) * 0.5 * profile["scale"])


def _bob_span(profile: dict, y: int) -> tuple[int, int]:
    # 短发外沿跟这张定妆的发缘走。脖子和肩变宽时不能把发壳拉成头盔。
    left, right = _hair_crown_span(profile, y)
    face_half = max(18.0, (profile["face_right"] - profile["face_left"]) * 0.5)
    max_half = face_half * 1.20
    mid = float(profile["center_x"])
    half = (right - left) * 0.5
    if half > max_half:
        left = int(round(mid - max_half))
        right = int(round(mid + max_half))
    return left, right


def _skull_sections(profile: dict) -> list:
    # 颅骨按这张定妆的头高和脸宽起形。颅顶、额、颧、下颌和颏分开收，侧面才是人头，不是上窄下宽的桶。
    top = int(profile["top"]) + 4
    chin = int(profile["face_bottom"])
    face_half = _face_half_m(profile)
    keys = (
        (0.00, 0.62, 0.48, 0.56),
        (0.10, 0.84, 0.74, 0.88),
        (0.22, 0.94, 0.84, 0.98),
        (0.36, 1.00, 0.88, 1.04),
        (0.50, 1.00, 0.92, 1.02),
        (0.64, 0.94, 0.86, 0.96),
        (0.78, 0.80, 0.74, 0.84),
        (0.90, 0.62, 0.58, 0.66),
        (1.00, 0.40, 0.42, 0.46),
    )
    sections = []
    for t, half_k, front_k, back_k in keys:
        y = top + (chin - top) * t
        sections.append(
            _section(
                _z(profile, y),
                max(0.020, face_half * half_k),
                max(0.018, face_half * front_k),
                max(0.018, face_half * back_k),
                -0.006,
                0.0,
            )
        )
    return sections


def _hair_sections(profile: dict) -> list:
    # 短发截面按这张定妆每一层的发缘起形。发壳贴着颅骨，头顶收圆，发梢收到下颌。
    top = int(profile["top"]) - 2
    chin = int(profile["face_bottom"]) + 4
    face_half = _face_half_m(profile)
    sections = []
    y = top
    while y <= chin:
        left, right = _bob_span(profile, min(y, int(profile["face_bottom"]) + 2))
        half = max(face_half * 1.06, (right - left + 1) * 0.5 * profile["scale"])
        t = 0.0 if chin <= top else (y - top) / max(1, chin - top)
        if t < 0.18:
            half *= 0.80 + 0.20 * (t / 0.18)
        if t > 0.62:
            half *= 1.0 - 0.14 * ((t - 0.62) / 0.38)
        # 发壳包在颅骨外。前深只比额头多出短发厚度，避免额前伸出一块平檐。
        front = max(0.042, face_half * 0.84 + 0.008)
        back = max(0.056, face_half * 1.04 + 0.010)
        if t < 0.22:
            front *= 0.86 + 0.14 * (t / 0.22)
        if t > 0.72:
            front *= 0.90
            back *= 0.94
            half *= 0.94
        sections.append(_section(_z(profile, y), half, front, back, 0.002, 0.0))
        y += 3
    left, right = _bob_span(profile, chin)
    half = max(0.024, (right - left + 1) * 0.5 * profile["scale"])
    last = _section(_z(profile, chin), half * 0.90, max(0.062, face_half * 1.08), max(0.070, face_half * 1.18), 0.006, 0.0)
    if not sections or abs(sections[-1][0] - last[0]) > 0.002:
        sections.append(last)
    return _with_round_crown(_smooth_sections(sections, 2), 0.026, 7)


def _add_ears(profile: dict, parts: dict, material) -> None:
    # 耳在眼高、贴着颅侧。短发可以挡住外沿，正面不再伸出两块方片。
    eye_z = _z(profile, int(profile.get("eye_y") or profile["face_top"]))
    face_half = max(0.042, (profile["face_right"] - profile["face_left"]) * 0.5 * profile["scale"])
    for side, sign in (("L", 1.0), ("R", -1.0)):
        cx = sign * (face_half - 0.022)
        sections = [
            _section(eye_z + 0.016, 0.003, 0.003, 0.005, 0.008, cx),
            _section(eye_z + 0.004, 0.004, 0.004, 0.006, 0.009, cx + sign * 0.002),
            _section(eye_z - 0.012, 0.004, 0.003, 0.006, 0.008, cx + sign * 0.001),
            _section(eye_z - 0.022, 0.002, 0.002, 0.004, 0.006, cx),
        ]
        parts[f"耳{side}"] = _volume(f"耳{side}", sections, material, steps=3, sides=16, caps=True)


def _hand_span(profile: dict, y: int, side: str) -> tuple[int, int] | None:
    # 手只取裤侧的皮肤。袖口还是深蓝时不要把手做成一块白。
    xs = [x for x in range(profile["width"]) if _is_skin(_sample(profile, x, y))]
    skin_runs = [run for run in _clumps(xs, 3) if run[1] - run[0] >= 6]
    if not skin_runs:
        return None
    center = profile["center_x"]
    if side == "L":
        chosen = [run for run in skin_runs if run[0] >= center + 16]
        if not chosen:
            return None
        span = max(chosen, key=lambda run: run[1] - run[0])
    else:
        chosen = [run for run in skin_runs if run[1] <= center - 16]
        if not chosen:
            return None
        span = max(chosen, key=lambda run: run[1] - run[0])
    if span[1] - span[0] > 72:
        return None
    return span


def _arm_end(profile: dict, side: str) -> int:
    last = profile["shirt_end"]
    started = False
    stop = min(profile["bottom"] - 8, profile["leg_start"] + 90)
    for item in profile["rows"]:
        y = item["y"]
        if y < profile["neck_end"]:
            continue
        if y > stop:
            break
        span = _hand_span(profile, y, side)
        if span and span[1] - span[0] >= 6:
            last = y
            started = True
        elif started and y > profile["shirt_end"] + 8:
            break
    return last


def _wrist_row(profile: dict, side: str) -> int:
    last = profile["shirt_end"]
    stop = min(profile["bottom"] - 8, profile["shirt_end"] + 80)
    for item in profile["rows"]:
        y = item["y"]
        if y < profile["neck_end"]:
            continue
        if y > stop:
            break
        if _hand_span(profile, y, side):
            return max(profile["neck_end"] + 12, y - 2)
        span = _limb_span(profile, y, side, "arm")
        if span and 8 <= span[1] - span[0] <= 78:
            last = y
    return last


def _leg_start_row(profile: dict) -> int:
    for item in profile["rows"]:
        y = item["y"]
        if y < profile["leg_start"] - 8:
            continue
        if y > profile["leg_start"] + 80:
            break
        if len(_leg_runs(profile, y)) >= 2:
            return y
    return profile["leg_start"]


def build_meshes(profile: dict, look: dict) -> dict[str, bpy.types.Object]:
    filled = profile["image"]
    image = profile.get("look_image") or filled
    face_image = profile.get("face_image") or image
    bg = tuple(profile.get("bg") or (0.53, 0.53, 0.52))
    hair_c = tuple(look.get("hair") or (0.035, 0.028, 0.024))
    hair_c = tuple(min(max(c, 0.03), 0.07) for c in hair_c)
    cloth_c = tuple(look.get("cloth") or (0.09, 0.13, 0.23))
    pants_c = tuple(min(c, 0.07) for c in (look.get("pants") or (0.06, 0.06, 0.07)))
    shoe_c = tuple(min(c, 0.06) for c in (look.get("shoe") or (0.05, 0.05, 0.06)))
    skin_c = tuple(look.get("skin") or (0.76, 0.60, 0.51))
    hair_side = _srgb(hair_c)
    skin_side = _srgb(skin_c)
    cloth_side = _srgb(cloth_c)
    pants_side = _srgb(pants_c)
    shoe_side = _srgb(shoe_c)
    mats = {
        "head": _image_mat("头外观", face_image, skin_side, bg, 0.50, front_photo=True),
        "hair": _solid_mat("发外观", hair_side, 0.58),
        "neck": _image_mat("颈肤", image, skin_side, bg, 0.52, front_photo=True, skin_face=True),
        "hand": _image_mat("手肤", image, skin_side, bg, 0.52, front_photo=True),
        "cloth": _image_mat("衣外观", image, cloth_side, bg, 0.70, front_photo=True),
        "pants": _image_mat("裤外观", image, pants_side, bg, 0.74, front_photo=True),
        "shoe": _image_mat("鞋外观", image, shoe_side, bg, 0.48, front_photo=True),
        "skin": _solid_mat("肤色", skin_side, 0.5),
    }
    profile["face_spans"] = profile.get("face_spans") or _face_spans(profile)
    _prepare_torso_spans(profile)
    parts: dict[str, bpy.types.Object] = {}
    face_shape = _make_face_shape(profile)

    def skull_shape(point: Vector, angle: float, row) -> Vector:
        point = face_shape(point, angle, row)
        # 两侧略收平，俯视更接近蛋形，避免颅骨再胀成圆头盔。
        side = abs(math.cos(angle))
        if side > 0.62:
            point.x *= 0.96
        point.y += 0.008 * max(0.0, math.sin(angle))
        return point

    # 颅骨按这张定妆的脸宽和头高起形。短发盖在颅骨外，正面按发际露出这张脸。
    parts["head"] = _volume(
        "头",
        _with_crown(_skull_sections(profile), 0.022, 6),
        mats["head"],
        steps=6,
        sides=64,
        shape=skull_shape,
        caps=True,
    )
    _round_crown_mesh(parts["head"])
    _drop_bottom_cap(parts["head"])
    _smooth_mesh(parts["head"], 1)
    _relax_depth(parts["head"], 2, keep_front=True)
    # 短发按这张定妆的发缘做成有厚度的发壳。正面按发际露出这张脸。
    parts["hair"] = _build_bob_hair(profile, mats["hair"], parts["head"])
    _add_ears(profile, parts, mats["skin"])
    # 正脸五官留在这张定妆的脸面上。不再另贴卡通眼睛和嘴唇。
    parts["neck"] = _volume(
        "颈",
        _span_volume(
            profile,
            profile["face_bottom"] - 28,
            profile["neck_end"] + 14,
            3,
            lambda y: _neck_span(profile, y),
            0.96,
            1.00,
            0.040,
            0.044,
        ),
        mats["neck"],
        steps=4,
        sides=36,
        caps=True,
    )
    _relax_depth(parts["neck"], 4)
    parts["shirt"] = _volume(
        "上衣",
        _span_volume(
            profile,
            profile["neck_end"] - 10,
            profile["shirt_end"] + 8,
            5,
            lambda y: _inset_span(_torso_span(profile, y), 1) or _torso_or_neck_span(profile, y),
            0.86,
            0.90,
            0.088,
            0.092,
            max_front=0.098,
            max_back=0.102,
        ),
        mats["cloth"],
        steps=3,
        sides=40,
        caps=True,
    )
    _slope_shoulders(parts["shirt"], profile)
    neck_z = _z(profile, int(profile["neck_end"]))
    collar_half = max(0.034, _face_half_m(profile) * 0.62)
    parts["领"] = _volume(
        "领",
        [
            _section(neck_z + 0.018, collar_half, 0.046, 0.048, -0.004, 0.0),
            _section(neck_z - 0.006, collar_half + 0.006, 0.050, 0.052, -0.004, 0.0),
            _section(neck_z - 0.022, collar_half + 0.010, 0.052, 0.054, -0.002, 0.0),
        ],
        mats["cloth"],
        steps=3,
        sides=28,
        caps=False,
    )
    leg0 = _leg_start_row(profile)
    profile["leg_start"] = leg0
    parts["pelvis"] = _volume(
        "裤腰",
        _span_volume(
            profile,
            profile["shirt_end"] - 6,
            leg0 + 110,
            4,
            lambda y: _torso_span(profile, y) or _pick_run((_row_at(profile, y) or {"runs": []})["runs"]),
            0.92,
            0.96,
            0.092,
            0.098,
            max_front=0.108,
            max_back=0.112,
        ),
        mats["pants"],
        steps=3,
        sides=40,
        caps=True,
    )
    for side in ("L", "R"):
        wrist = _wrist_row(profile, side)
        hand_end = _arm_end(profile, side)
        parts[f"sleeve_{side}"] = _volume(
            f"袖{side}",
            _span_volume(
                profile,
                profile["neck_end"] - 16,
                max(profile["neck_end"] + 12, wrist + 28),
                6,
                lambda y, side=side: _limb_span(profile, y, side, "arm"),
                1.02,
                0.96,
                0.054,
                0.050,
                cy=-0.012,
                max_front=0.058,
                max_back=0.054,
            ),
            mats["cloth"],
            steps=3,
            sides=28,
            caps=True,
        )
        hand_y0 = max(wrist - 10, profile["shirt_end"] - 8)
        hand_y1 = max(hand_end, wrist + 28)

        def _hand_row(y, side=side):
            return _hand_span(profile, y, side)

        try:
            hand_sections = _span_volume(
                profile,
                hand_y0,
                hand_y1,
                3,
                _hand_row,
                0.52,
                0.46,
                0.030,
                0.026,
                cy=-0.050,
            )
        except RuntimeError:
            sleeve = _limb_span(profile, wrist, side, "arm") or (
                int(profile["center_x"] + (40 if side == "L" else -70)),
                int(profile["center_x"] + (70 if side == "L" else -40)),
            )
            hand_sections = _span_volume(
                profile,
                wrist,
                wrist + 28,
                4,
                lambda y, sleeve=sleeve: sleeve,
                0.52,
                0.46,
                0.030,
                0.026,
                cy=-0.050,
            )
        parts[f"hand_{side}"] = _volume(
            f"手{side}",
            hand_sections,
            mats["hand"],
            steps=2,
            sides=16,
            caps=True,
        )
        parts[f"leg_{side}"] = _volume(
            f"裤腿{side}",
            _span_volume(
                profile,
                leg0 - 28,
                profile["shoe_start"] + 12,
                6,
                lambda y, side=side: _limb_span(profile, y, side, "leg"),
                0.92,
                0.96,
                0.078,
                0.082,
                max_front=0.090,
                max_back=0.094,
            ),
            mats["pants"],
            steps=3,
            sides=20,
            caps=True,
        )
        parts["裤裆"] = parts.get("裤裆") or _volume(
            "裤裆",
            [
                _section(_z(profile, leg0 - 36), 0.086, 0.094, 0.098, -0.008, 0.0),
                _section(_z(profile, leg0 + 8), 0.080, 0.088, 0.092, -0.006, 0.0),
                _section(_z(profile, leg0 + 48), 0.062, 0.078, 0.082, -0.002, 0.0),
                _section(_z(profile, leg0 + 120), 0.036, 0.064, 0.068, 0.0, 0.0),
            ],
            mats["pants"],
            steps=3,
            sides=20,
            caps=True,
        )
        parts[f"shoe_{side}"] = _volume(
            f"鞋{side}",
            _span_volume(
                profile,
                profile["shoe_start"] - 22,
                profile["bottom"],
                3,
                lambda y, side=side: _limb_span(profile, y, side, "shoe"),
                1.18,
                0.82,
                0.064,
                0.044,
                cy=-0.022,
                max_front=0.078,
                max_back=0.052,
            ),
            mats["shoe"],
            steps=2,
            sides=18,
            caps=True,
        )
    for obj in parts.values():
        _outward(obj)
        _project_uv(obj, profile)
        _smooth(obj)
    metrics = _measure_parts(parts, profile)
    profile["metrics"] = metrics
    return parts


def _head_front_buckets(head: bpy.types.Object) -> dict[tuple[int, int], float]:
    buckets: dict[tuple[int, int], float] = {}
    for vert in head.data.vertices:
        key = (int(round(vert.co.z * 70)), int(round(vert.co.x * 70)))
        buckets[key] = min(buckets.get(key, 9.0), vert.co.y)
    return buckets


def _head_front_at(buckets: dict[tuple[int, int], float], x: float, z: float) -> float | None:
    key = (int(round(z * 70)), int(round(x * 70)))
    near = [
        buckets[item]
        for dz in (-1, 0, 1)
        for dx in (-1, 0, 1)
        if (item := (key[0] + dz, key[1] + dx)) in buckets
    ]
    return min(near) if near else None


def _relax_hair_rim(hair: bpy.types.Object, rounds: int = 5) -> None:
    # 开口边按邻点收顺。锯齿边会把脸框成头盔上的窗。
    mesh = hair.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    for _ in range(rounds):
        updates = []
        for vert in bm.verts:
            if not vert.is_boundary or not vert.link_edges:
                continue
            linked = [
                edge.other_vert(vert).co.copy()
                for edge in vert.link_edges
                if edge.is_boundary
            ]
            if len(linked) < 2:
                continue
            avg = sum(linked, Vector((0.0, 0.0, 0.0))) / len(linked)
            updates.append((vert, vert.co.lerp(avg, 0.55)))
        for vert, co in updates:
            vert.co = co
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _open_bob_face(hair: bpy.types.Object, profile: dict) -> None:
    # 正面按这张定妆的发际露出椭圆脸。刘海停在眉上，两侧头发贴着颊边落下，不挖成方窗。
    bang_z = _z(profile, int(profile.get("bang_bottom") or profile["face_top"]))
    brow_z = _z(profile, int(profile.get("brow_y") or profile["eye_y"] - 12))
    chin_z = _z(profile, int(profile["face_bottom"]))
    face_half = _face_half_m(profile)
    # 刘海盖住额头，下沿停在眉上。定妆刘海比自动量到的发际更低。
    bang_line = bang_z
    mesh = hair.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    kill = []
    span_z = max(0.02, bang_line - chin_z)
    for face in bm.faces:
        center = face.calc_center_median()
        if center.y > -0.008:
            continue
        # 刘海下沿中间略高。开口按椭圆收，下颌处再收窄。
        lift = 0.005 * max(0.0, 1.0 - abs(center.x) / max(0.02, face_half * 0.55))
        if center.z > bang_line - lift or center.z < chin_z + 0.004:
            continue
        t = (bang_line - center.z) / span_z
        oval = math.sin(max(0.0, min(1.0, t)) * math.pi)
        half = face_half * (0.70 + 0.16 * oval)
        if center.z < chin_z + 0.030:
            half *= 0.82
        if abs(center.x) < half:
            kill.append(face)
    if kill:
        bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [vert for vert in bm.verts if not vert.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _shape_bob_sides(hair: bpy.types.Object, profile: dict) -> None:
    # 短发外沿收成这张定妆的波波头。颊侧最宽，颅顶和下颌收窄，发梢贴着下颌，不再垂成直柱。
    top_z = max(vert.co.z for vert in hair.data.vertices)
    bang_z = _z(profile, int(profile.get("bang_bottom") or profile["face_top"]))
    chin_z = _z(profile, int(profile["face_bottom"]))
    brow_z = _z(profile, int(profile.get("brow_y") or profile["eye_y"] - 12))
    face_half = _face_half_m(profile)
    span = max(0.04, top_z - chin_z)
    for vert in hair.data.vertices:
        t = (top_z - vert.co.z) / span
        if t < 0.18:
            limit = face_half * (0.86 + 0.30 * (t / 0.18))
        elif t < 0.62:
            limit = face_half * 1.16
        else:
            k = min(1.0, (t - 0.62) / 0.38)
            limit = face_half * (1.16 - 0.20 * k)
        radial = abs(vert.co.x)
        if radial > limit and radial > 1e-5:
            vert.co.x *= limit / radial
        # 侧发停在耳后。正面颊边只留一窄条，侧面才能看见眉眼和鼻唇。
        if bang_z >= vert.co.z >= chin_z and abs(vert.co.x) > face_half * 0.48 and vert.co.y < -0.008:
            back = min(1.0, (abs(vert.co.x) - face_half * 0.48) / max(0.012, face_half * 0.46))
            vert.co.y = max(vert.co.y, -0.016 - 0.012 * (1.0 - back))
        # 下颌两侧发梢向内收，正面不再在脖子两边垂下两片。
        if vert.co.z < chin_z + 0.050:
            k = (chin_z + 0.050 - vert.co.z) / 0.050
            vert.co.x *= 1.0 - 0.20 * k
            if vert.co.y < 0.0:
                vert.co.z += 0.010 * k * min(1.0, abs(vert.co.x) / max(face_half, 1e-4))
    hair.data.update()


def _build_bob_hair(profile: dict, material, head: bpy.types.Object) -> bpy.types.Object:
    # 先按这张定妆的发缘放出短发外轮廓，再按发际露出脸。发梢收到下颌，发顶收成圆顶。
    hair = _volume(
        "发",
        _hair_sections(profile),
        material,
        steps=4,
        sides=48,
        shape=_hair_shape,
        caps=True,
    )
    _round_hair_volume(hair)
    _smooth_mesh(hair, 1)
    _open_bob_face(hair, profile)
    _relax_hair_rim(hair, 10)
    _shape_bob_sides(hair, profile)
    _round_bob_shell(hair, profile)
    _free_side_profile(hair, profile, head)
    _seat_bangs_on_forehead(hair, head, profile)
    _trim_hair_below_jaw(hair, profile)
    _cover_hair_crown(hair, head)
    _round_hair_volume(hair)
    solid = hair.modifiers.new("发厚", "SOLIDIFY")
    solid.thickness = 0.005
    solid.offset = 0.0
    bpy.context.view_layer.objects.active = hair
    hair.select_set(True)
    bpy.ops.object.modifier_apply(modifier=solid.name)
    hair.select_set(False)
    _trim_hair_below_jaw(hair, profile)
    _shape_bob_sides(hair, profile)
    _relax_hair_rim(hair, 4)
    _outward(hair)
    hair.data.update()
    return hair


def _free_side_profile(hair: bpy.types.Object, profile: dict, head: bpy.types.Object) -> None:
    # 侧面要看见这张定妆的眉、眼、鼻和嘴。只把挡在侧脸前面的头发收回去，侧发外沿仍保持弧线。
    bang_z = _z(profile, int(profile.get("bang_bottom") or profile["face_top"]))
    chin_z = _z(profile, int(profile["face_bottom"]))
    face_half = _face_half_m(profile)
    buckets = _head_front_buckets(head)
    for vert in hair.data.vertices:
        if vert.co.z > bang_z + 0.008 or vert.co.z < chin_z - 0.004:
            continue
        if abs(vert.co.x) < face_half * 0.78:
            continue
        front = _head_front_at(buckets, vert.co.x, vert.co.z)
        if front is None:
            continue
        if vert.co.y < front - 0.004:
            vert.co.y = front - 0.002
    hair.data.update()


def _round_bob_shell(hair: bpy.types.Object, profile: dict) -> None:
    # 短发外轮廓收成圆弧。头顶、后脑和下颌都向内收，不再做成方盒子。
    face_half = _face_half_m(profile)
    chin_z = _z(profile, int(profile["face_bottom"]))
    cheek_z = _z(profile, int(profile.get("eye_y") or profile["face_top"]))
    top = max(vert.co.z for vert in hair.data.vertices)
    bottom = min(vert.co.z for vert in hair.data.vertices)
    for vert in hair.data.vertices:
        radial = abs(vert.co.x)
        if vert.co.z > top - 0.055:
            t = min(1.0, (vert.co.z - (top - 0.055)) / 0.055)
            vert.co.x *= 1.0 - 0.28 * t * t
            if vert.co.y > 0.0:
                vert.co.y *= 1.0 - 0.22 * t * t
            vert.co.z -= 0.006 * t * t
        if vert.co.z < cheek_z:
            t = min(1.0, max(0.0, (cheek_z - vert.co.z) / max(0.02, cheek_z - chin_z)))
            limit = face_half * (1.10 - 0.14 * t)
            if radial > limit and radial > 1e-5:
                vert.co.x *= limit / radial
            if vert.co.y > 0.02:
                vert.co.y *= 1.0 - 0.10 * t
        if vert.co.z < bottom + 0.020 and vert.co.y > 0.01:
            vert.co.y *= 0.92
    hair.data.update()


def _seat_bangs_on_forehead(hair: bpy.types.Object, head: bpy.types.Object, profile: dict) -> None:
    # 刘海贴在额前，停在眉上。伸到脸前方的发片会看成帽檐。
    brow_z = _z(profile, int(profile.get("brow_y") or profile["eye_y"] - 12))
    bang_z = _z(profile, int(profile.get("bang_bottom") or profile["face_top"]))
    face_half = _face_half_m(profile)
    floor = brow_z + 0.008
    buckets = _head_front_buckets(head)
    for vert in hair.data.vertices:
        if vert.co.y > -0.010 or abs(vert.co.x) > face_half * 0.92:
            continue
        front = _head_front_at(buckets, vert.co.x, min(vert.co.z, bang_z + 0.02))
        if front is None:
            front = -0.070
        limit = front - 0.006
        if vert.co.y < limit:
            vert.co.y = limit
    hair.data.update()


def _cover_hair_crown(hair: bpy.types.Object, head: bpy.types.Object) -> None:
    # 发顶盖住颅顶。颅骨露出来时，正面会看成头盔上的一块头皮。
    head_top = max(vert.co.z for vert in head.data.vertices)
    band = head_top - 0.040
    for vert in hair.data.vertices:
        if vert.co.z < band:
            continue
        if vert.co.z < head_top + 0.014:
            t = min(1.0, (head_top + 0.014 - vert.co.z) / 0.040)
            vert.co.z += 0.012 * t
    hair.data.update()


def _trim_hair_below_jaw(obj: bpy.types.Object, profile: dict) -> None:
    # 短发停在下颌，不要垂到脖子上。
    chin_z = _z(profile, int(profile["face_bottom"]) + 2)
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    kill = [face for face in bm.faces if min(vert.co.z for vert in face.verts) < chin_z]
    if kill:
        bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [vert for vert in bm.verts if not vert.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _smooth_mesh(obj: bpy.types.Object, levels: int = 1) -> None:
    # 截面环会在头上留下横棱。细分后再收一次，裸头侧面才是连续的颅骨。
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    modifier = obj.modifiers.new("顺面", "SUBSURF")
    modifier.levels = levels
    modifier.render_levels = levels
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    obj.select_set(False)
    _outward(obj)


def _relax_depth(obj: bpy.types.Object, rounds: int = 8, keep_front: bool = False) -> None:
    # 只顺深度，不收剪影。行与行之间的台阶会在正面留下横纹。
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    for _ in range(rounds):
        updates = []
        for vert in bm.verts:
            if not vert.link_edges:
                continue
            # 正脸的鼻、唇和下颌不能被邻点平均抹平，否则侧面又变回一块平板。
            if keep_front and vert.co.y < -0.012:
                continue
            avg = sum(edge.other_vert(vert).co.y for edge in vert.link_edges) / len(vert.link_edges)
            updates.append((vert, vert.co.y * 0.25 + avg * 0.75))
        for vert, y in updates:
            vert.co.y = y
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _outward(obj: bpy.types.Object) -> None:
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _measure_parts(parts: dict, profile: dict) -> dict:
    def bounds(obj):
        xs, zs = [], []
        for vert in obj.data.vertices:
            co = obj.matrix_world @ vert.co
            xs.append(co.x)
            zs.append(co.z)
        return min(xs), max(xs), min(zs), max(zs)

    metrics = {
        "shoulder_z": _z(profile, profile["neck_end"]),
        "hip_z": _z(profile, profile["leg_start"]),
        "head_z": _z(profile, profile["top"]),
        "neck_z": _z(profile, profile["head_end"]),
        "knee_z": _z(profile, profile["leg_start"]) * 0.52,
    }
    for side in ("L", "R"):
        sx0, sx1, sz0, sz1 = bounds(parts[f"sleeve_{side}"])
        lx0, lx1, lz0, lz1 = bounds(parts[f"leg_{side}"])
        metrics[f"arm_x_{side}"] = (sx0 + sx1) / 2
        metrics[f"wrist_z_{side}"] = sz0
        metrics[f"leg_x_{side}"] = (lx0 + lx1) / 2
        metrics[f"elbow_z_{side}"] = (sz0 + sz1) / 2
    return metrics


def _snap_look_pixel(profile: dict, px: float, py: float) -> tuple[float, float]:
    # 轮廓边上容易投到背景灰。往人物中心收一格，保住定妆衣服和皮肤。
    rgb = _sample(profile, px, py)
    bg = tuple(c * 255 for c in profile["bg"])
    top = int(profile["top"])
    # 定妆头顶以上几行还是灰底。颅顶投到这里会变成一块灰盖。
    if py <= top + 8 and not _is_hair(rgb):
        for ny in range(top + 8, min(int(profile["height"]) - 1, top + 48)):
            if _is_hair(_sample(profile, px, ny)):
                return px, float(ny)
            cx = profile["center_x"]
            nx = px + (1 if cx >= px else -1) * 4
            if _is_hair(_sample(profile, nx, ny)):
                return nx, float(ny)
    if (_is_figure(rgb, bg) or _is_skin(rgb)) and not _is_fringe(rgb, bg):
        return px, py
    cx = profile["center_x"]
    for step in range(1, 36):
        nx = px + (1 if cx >= px else -1) * step
        rgb = _sample(profile, nx, py)
        if (_is_figure(rgb, bg) or _is_skin(rgb)) and not _is_fringe(rgb, bg):
            return nx, py
    return px, py


def _is_fringe(rgb: tuple[int, int, int], bg: tuple[float, float, float]) -> bool:
    luma = sum(rgb) / 3
    bg_luma = sum(bg) / 3
    chroma = max(rgb) - min(rgb)
    return chroma < 22 and luma > bg_luma - 28


def _uv_band(name: str, profile: dict) -> tuple[int, int]:
    # 衣摆和裤腰会互相伸进对方。投影行号要停在本部件的定妆区域，侧面才不会把上衣投成黑裤子。
    if name in {"头", "发"} or name.startswith(("刘海", "侧发", "后发")):
        return int(profile["top"]), int(profile["face_bottom"]) + 6
    if name == "颈":
        return int(profile["face_bottom"]) - 6, int(profile["neck_end"]) + 10
    if name == "上衣" or name.startswith("袖"):
        return int(profile["neck_end"]) + 2, int(profile["shirt_end"]) - 2
    if name in {"裤腰", "裤裆"} or name.startswith("裤腿"):
        return int(profile["shirt_end"]) - 2, int(profile["shoe_start"]) + 4
    if name.startswith("鞋"):
        return int(profile["shoe_start"]) - 10, int(profile["bottom"])
    if name.startswith("手"):
        return int(profile["shirt_end"]) - 6, min(int(profile["bottom"]) - 4, int(profile["shirt_end"]) + 96)
    return 0, int(profile["height"]) - 1


def _project_uv(obj: bpy.types.Object, profile: dict) -> None:
    mesh = obj.data
    uv = mesh.uv_layers.get("Look") or mesh.uv_layers.new(name="Look")
    width = profile["width"]
    height = profile["height"]
    y0, y1 = _uv_band(obj.name, profile)
    for poly in mesh.polygons:
        for loop_index in poly.loop_indices:
            vert = mesh.vertices[mesh.loops[loop_index].vertex_index]
            co = obj.matrix_world @ vert.co
            px = profile["center_x"] + co.x / profile["scale"]
            py = profile["bottom"] - co.z / profile["scale"]
            py = min(y1, max(y0, py))
            px, py = _snap_look_pixel(profile, px, py)
            py = min(y1, max(y0, py))
            uv.data[loop_index].uv = (px / width, 1.0 - py / height)


def _smooth(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.shade_smooth()
    if hasattr(obj.data, "use_auto_smooth"):
        obj.data.use_auto_smooth = True
        obj.data.auto_smooth_angle = math.radians(60)
    mesh = obj.data
    if mesh.uv_layers:
        mesh.uv_layers.active = mesh.uv_layers.get("Look") or mesh.uv_layers[0]
        if hasattr(mesh.uv_layers.active, "active_render"):
            mesh.uv_layers.active.active_render = True
    mesh.update()
    obj.select_set(False)


def build_armature(profile: dict) -> bpy.types.Object:
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "骨架"
    arm = arm_obj.data
    arm.name = "骨架"
    bones = arm.edit_bones
    root = bones[0]
    root.name = "根"
    root.head = (0, 0, 0)
    root.tail = (0, 0, 0.10)

    def add(name: str, head, tail, parent: str | None = None):
        bone = bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent:
            bone.parent = bones[parent]
        return bone

    metrics = profile.get("metrics") or {}
    hip_z = metrics.get("hip_z", _z(profile, profile["leg_start"]))
    shoulder_z = metrics.get("shoulder_z", _z(profile, profile["neck_end"]))
    neck_z = metrics.get("neck_z", _z(profile, profile["head_end"]))
    head_z = metrics.get("head_z", _z(profile, profile["top"]))
    knee_z = metrics.get("knee_z", hip_z * 0.52)
    add("髋", (0, 0, hip_z), (0, 0, hip_z + 0.12), "根")
    add("脊柱", (0, 0, hip_z + 0.12), (0, 0, shoulder_z), "髋")
    add("颈骨", (0, 0, shoulder_z), (0, 0, neck_z), "脊柱")
    add("头骨", (0, 0, neck_z), (0, 0, head_z), "颈骨")
    for side, sign in (("L", 1), ("R", -1)):
        arm_x = metrics.get(f"arm_x_{side}", sign * 0.18)
        wrist_z = metrics.get(f"wrist_z_{side}", hip_z + 0.02)
        elbow_z = metrics.get(f"elbow_z_{side}", (shoulder_z + wrist_z) / 2)
        leg_x = metrics.get(f"leg_x_{side}", sign * 0.07)
        add(f"上臂{side}", (arm_x * 0.72, 0, shoulder_z), (arm_x, 0, elbow_z), "脊柱")
        add(f"前臂{side}", (arm_x, 0, elbow_z), (arm_x, 0, wrist_z), f"上臂{side}")
        add(f"手骨{side}", (arm_x, 0, wrist_z), (arm_x, -0.02, wrist_z - 0.07), f"前臂{side}")
        add(f"大腿{side}", (leg_x, 0, hip_z), (leg_x, 0, knee_z), "髋")
        add(f"小腿{side}", (leg_x, 0, knee_z), (leg_x, 0, 0.08), f"大腿{side}")
        add(f"脚骨{side}", (leg_x, 0, 0.08), (leg_x, -0.08, 0.02), f"小腿{side}")
        add(f"膝修{side}", (leg_x, 0.04, knee_z), (leg_x, 0.08, knee_z), f"小腿{side}")
        add(f"肘修{side}", (arm_x, -0.03, elbow_z), (arm_x, -0.07, elbow_z), f"前臂{side}")
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def _bone_for(name: str) -> str:
    if name.startswith(("头", "发", "耳", "刘海", "侧发", "颅骨", "后发", "眼", "虹", "瞳", "眉", "唇", "鼻", "上睑")):
        return "头骨"
    if name == "颈":
        return "颈骨"
    if name == "上衣":
        return "脊柱"
    if name in {"裤腰", "裤裆"}:
        return "髋"
    for side in ("L", "R"):
        if name == f"袖{side}":
            return f"上臂{side}"
        if name == f"手{side}":
            return f"手骨{side}"
        if name == f"裤腿{side}":
            return f"大腿{side}"
        if name == f"鞋{side}":
            return f"脚骨{side}"
    return "脊柱"


def bind(parts: dict[str, bpy.types.Object], arm_obj: bpy.types.Object, profile: dict) -> None:
    seen = set()
    metrics = profile.get("metrics") or {}
    knee_z = metrics.get("knee_z", _z(profile, profile["leg_start"]) * 0.52)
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
            thigh = obj.vertex_groups.get(f"大腿{side}") or group
            for vert in obj.data.vertices:
                z = (obj.matrix_world @ vert.co).z
                t = max(0.0, min(1.0, (knee_z + 0.05 - z) / 0.10))
                thigh.add([vert.index], 1.0 - t, "REPLACE")
                shin.add([vert.index], t, "REPLACE")
        if obj.name.startswith("袖"):
            side = obj.name[-1]
            elbow_z = metrics.get(f"elbow_z_{side}", _z(profile, profile["neck_end"]) - 0.26)
            shoulder_z = metrics.get("shoulder_z", _z(profile, profile["neck_end"]))
            forearm = obj.vertex_groups.new(name=f"前臂{side}")
            upper = obj.vertex_groups.get(f"上臂{side}") or group
            spine = obj.vertex_groups.get("脊柱") or obj.vertex_groups.new(name="脊柱")
            for vert in obj.data.vertices:
                z = (obj.matrix_world @ vert.co).z
                # 肩头留在躯干上，抬臂时袖子不会整段离开上衣。
                hold = max(0.0, min(1.0, (z - (shoulder_z - 0.14)) / 0.12))
                t = max(0.0, min(1.0, (elbow_z + 0.04 - z) / 0.08))
                spine.add([vert.index], hold, "REPLACE")
                upper.add([vert.index], (1.0 - hold) * (1.0 - t), "REPLACE")
                forearm.add([vert.index], (1.0 - hold) * t, "REPLACE")


def add_correctives(parts: dict[str, bpy.types.Object], profile: dict) -> None:
    metrics = profile.get("metrics") or {}
    knee_z = metrics.get("knee_z", _z(profile, profile["leg_start"]) * 0.52)
    for side in ("L", "R"):
        leg = parts[f"leg_{side}"]
        leg.shape_key_add(name="Basis")
        key = leg.shape_key_add(name="膝屈修正")
        for vert in key.data:
            if knee_z - 0.035 <= vert.co.z <= knee_z + 0.035:
                vert.co.y -= 0.006
        key.value = 0.0
        sleeve = parts[f"sleeve_{side}"]
        sleeve.shape_key_add(name="Basis")
        elbow = sleeve.shape_key_add(name="肘屈修正")
        elbow_z = metrics.get(f"elbow_z_{side}", _z(profile, profile["neck_end"]) - 0.26)
        for vert in elbow.data:
            if elbow_z - 0.035 <= vert.co.z <= elbow_z + 0.035:
                vert.co.y -= 0.005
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

    for frame, arm, knee in ((1, 0.0, 0.0), (12, 1.15, 0.0), (24, 0.2, 1.25), (36, 0.0, 0.0)):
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
            driver.driver.expression = "min(1.0, abs(knee) / 1.25)"


def place_reference(path: str, head_z: float) -> None:
    if not path or not Path(path).is_file():
        return
    img = bpy.data.images.load(path)
    empty = bpy.data.objects.new("定妆参考", None)
    empty.empty_display_type = "IMAGE"
    empty.data = img
    empty.location = (0.95, 0, head_z * 0.55)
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
        scene.eevee.taa_render_samples = 64
    world = bpy.data.worlds.new("灰底")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.53, 0.53, 0.52, 1.0)
        bg.inputs[1].default_value = 0.72
    scene.world = world
    sun = bpy.data.lights.new("主光", "SUN")
    sun.energy = 1.15
    sun_obj = bpy.data.objects.new("主光", sun)
    sun_obj.rotation_euler = (math.radians(48), math.radians(6), math.radians(18))
    bpy.context.collection.objects.link(sun_obj)
    fill = bpy.data.lights.new("辅光", "AREA")
    fill.energy = 28
    fill.size = 2.2
    fill_obj = bpy.data.objects.new("辅光", fill)
    fill_obj.location = (-0.5, -1.6, 1.65)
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
    out_dir.mkdir(parents=True, exist_ok=True)
    _clear()
    profile = analyze_look(look_path)
    profile["look_image"] = profile["image"]
    profile["face_spans"] = _face_spans(profile)
    mid_span = profile["face_spans"].get(int(profile["eye_y"])) or _face_edge_span(profile, int(profile["eye_y"]))
    cheek_w = profile["face_right"] - profile["face_left"]
    if 36 <= mid_span[1] - mid_span[0] <= cheek_w + 6:
        profile["face_left"] = mid_span[0]
        profile["face_right"] = mid_span[1]
    profile.update(_measure_face_marks(profile))
    profile["image"] = _filled_look_image(profile, out_dir / "定妆投影.png")
    profile["face_image"] = _face_look_image(profile, out_dir / "定妆脸.png")
    parts = build_meshes(profile, look)
    arm = build_armature(profile)
    bind(parts, arm, profile)
    add_correctives(parts, profile)
    add_check_action(arm)
    head_z = _z(profile, profile["top"])
    place_reference(str(look_path), head_z)
    setup_world()
    head_target = Vector((0, 0, _z(profile, (profile["top"] + profile["face_bottom"]) / 2) + 0.01))
    body_target = Vector((0, 0, head_z * 0.50))
    head_ortho = max(0.36, (_z(profile, profile["top"]) - _z(profile, profile["face_bottom"])) * 1.28)
    body_ortho = max(1.72, head_z * 1.04)
    renders = {}
    if stage in {"head", "all"}:
        for name, yaw in (("正面", 0), ("四分之三", 45), ("侧面", 90)):
            dest = out_dir / f"头部-{name}.png"
            render_shot(dest, head_target, yaw, head_ortho)
            renders[f"head_{name}"] = str(dest)
    if stage in {"body", "all"}:
        for name, yaw in (("正面", 0), ("侧面", 90), ("背面", 180), ("四分之三", 40)):
            dest = out_dir / f"全身-{name}.png"
            render_shot(dest, body_target, yaw, body_ortho)
            renders[f"body_{name}"] = str(dest)
        apply_pose_for_check(12)
        dest = out_dir / "动画检查-抬臂.png"
        render_shot(dest, body_target, 20, body_ortho)
        renders["anim_arm"] = str(dest)
        apply_pose_for_check(24)
        dest = out_dir / "动画检查-屈膝.png"
        render_shot(dest, body_target, 20, body_ortho)
        renders["anim_knee"] = str(dest)
        apply_pose_for_check(1)
    blend_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)
    glb_path = blend_path.with_suffix(".glb")
    glb_error = ""
    try:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB", use_selection=False)
    except Exception as exc:  # noqa: BLE001
        glb_error = str(exc)[:160]
    result = {
        "ok": True,
        "blend": str(blend_path),
        "glb": str(glb_path) if glb_path.is_file() else "",
        "glb_error": glb_error,
        "bones": len(arm.data.bones),
        "meshes": len([obj for obj in bpy.data.objects if obj.type == "MESH"]),
        "actions": len(bpy.data.actions),
        "renders": renders,
        "stage": stage,
        "skill_steps": [
            "character-3d/forms.loft 按这张定妆量出的截面做头、短发、颈、上衣、袖、手、裤和鞋",
            "character-3d 正面按这张定妆做出脸、刘海、短发、上衣、裤子和鞋子，侧面和背面补出体积",
            "character-rig-craft 绑骨、膝肘修形和动画检查",
        ],
        "profile": {
            "top": profile["top"],
            "bottom": profile["bottom"],
            "head_end": profile["head_end"],
            "leg_start": profile["leg_start"],
            "scale": profile["scale"],
            "face": [profile["face_left"], profile["face_right"], profile["face_top"], profile["face_bottom"]],
            "marks": [profile.get("eye_y"), profile.get("eye_left_x"), profile.get("eye_right_x"), profile.get("mouth_y"), profile.get("brow_y")],
            "bang_bottom": profile["bang_bottom"],
            "shirt_end": profile["shirt_end"],
            "neck_end": profile["neck_end"],
        },
    }
    print("QIANMU_3D " + json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
