"""Trace wired image inputs and create throwaway render-only material diagnostics."""
import colorsys
import math
from pathlib import Path
import bpy


def surface(mat):
    tree = mat.node_tree if mat else None
    if not tree:
        return None
    active = [n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output]
    if not active:
        return None
    target = {"CYCLES": "CYCLES", "BLENDER_EEVEE": "EEVEE"}.get(bpy.context.scene.render.engine)
    n = next((n for n in active if n.target == target), active[0])
    return n.inputs.get("Surface")


def incoming(sock):
    if sock and sock.is_linked:
        return next((l.from_socket for l in sock.links if not l.is_muted), None)
    return None


def active_nodes(mat):
    """Structural reachability only. A linked mix branch can still have weight zero."""
    root = surface(mat)
    if root is None:
        return
    pending = [(incoming(i), ()) for i in root.node.inputs]
    visited = set()
    while pending:
        out, stack = pending.pop()
        if not out or (out, stack) in visited:
            continue
        visited.add((out, stack))
        node = out.node
        if node.mute:
            pending.extend((incoming(l.from_socket), stack) for l in node.internal_links if l.to_socket == out)
            continue
        yield node
        if node.type == "GROUP" and node.node_tree and node not in stack:
            for inside in node.node_tree.nodes:
                if inside.type == 'GROUP_OUTPUT' and inside.is_active_output:
                    pending.extend((incoming(i), stack+(node,)) for i in inside.inputs
                                   if i.identifier == out.identifier)
        elif node.type == "GROUP_INPUT" and stack:
            pending.extend((incoming(i), stack[:-1]) for i in stack[-1].inputs
                           if i.identifier == out.identifier)
        else:
            pending.extend((incoming(i), stack) for i in node.inputs if i.enabled)


def image_info(image):
    if not image:
        return {"state": "unassigned"}
    path = bpy.path.abspath(image.filepath, library=image.library) if image.filepath else None
    if image.packed_file:
        state = "packed"
    elif image.source in {"GENERATED", "VIEWER"}:
        state = "memory"
    elif image.source == "TILED":
        state = "tiled"
    else:
        state = "external" if path and Path(path).is_file() else "missing"
    return {"image": image.name_full, "path": path, "state": state, "size": list(image.size),
            "color_space": image.colorspace_settings.name, "alpha_mode": image.alpha_mode}


def coordinate(node, mesh):
    source = incoming(node.inputs.get("Vector"))
    if node.projection != "FLAT":
        return None, node.projection
    if source and source.node.type == "UVMAP":
        if source.node.from_instancer:
            return None, "instancer"
        if source.node.uv_map:
            return source.node.uv_map, "named"
    elif source and not (source.node.type == "TEX_COORD" and source.name == "UV"):
        return None, "indirect:" + source.node.type
    return next((u.name for u in mesh.uv_layers if u.active_render), None) if mesh is not None else None, "render"


def textures(mat, mesh):
    seen = set()
    for n in active_nodes(mat):
        if n.type != "TEX_IMAGE" or n in seen:
            continue
        seen.add(n)
        uv, mode = coordinate(n, mesh)
        yield n, dict(image_info(n.image), node=n.name, uv=uv, mapping=mode,
                      uv_found=bool(mesh is not None and uv and mesh.uv_layers.get(uv)))


def sample(node, uv):
    """Read one source texel. Never equate it to a filtered shader result."""
    im = node.image
    if im is None or im.source not in {"FILE", "GENERATED"} or not all(map(math.isfinite, uv)):
        return None
    w, h = im.size
    if not w or not h or im.channels < 1:
        return None
    def wrap(v):
        if node.extension == "REPEAT":
            return v % 1.
        if node.extension == "MIRROR":
            return 1.-abs((v % 2.)-1.)
        return min(max(v, 0.), 1.)
    if node.extension == "CLIP" and not all(0 <= c <= 1 for c in uv):
        return [0., 0., 0., 0.]
    x, y = min(w-1,int(w*wrap(uv[0]))), min(h-1,int(h*wrap(uv[1])))
    start = (y*w+x)*im.channels
    values = list(im.pixels[start:start+im.channels])
    return values if all(map(math.isfinite, values)) else None


def probe_material(mat, mesh, maps):
    inputs = []
    alpha = None
    output = incoming(surface(mat))
    mask = None
    if output and output.node.type == 'BSDF_PRINCIPLED':
        a = output.node.inputs["Alpha"]
        mask = incoming(a)
        if not mask:
            alpha = a.default_value
    for node, info in textures(mat, mesh):
        uv = maps.get(info["uv"])
        texel = sample(node, uv) if uv else None
        if mask and node == mask.node and mask.name == "Alpha" and texel and len(texel) == 4:
            alpha = texel[3]
        inputs.append(dict(info, texel=texel))
    return {"textures": inputs, "alpha_hint": alpha}


def tint(tree, color, grid):
    node = tree.nodes.new("ShaderNodeEmission")
    node.inputs[0].default_value = (*color, 1.)
    if grid:
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = grid
        tree.links.new(tex.outputs[0], node.inputs[0])
    return node.outputs[0]


def neutral(mat, color, grid, style, warnings):
    result = mat.copy() if mat else bpy.data.materials.new("Diagnostic")
    result.use_nodes = True
    tree = result.node_tree
    dest = surface(result)
    if not dest:
        dest = tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"]
    ink = tint(tree, color, grid)
    if style == "checker":
        tree.links.new(ink, dest)
        return result
    # Retain the shader mixing network and transparent branches. Replace opaque leaves.
    def visit(sock):
        src = incoming(sock)
        if not src:
            tree.links.new(ink, sock)
            return
        n = src.node
        if n.type == 'BSDF_TRANSPARENT':
            return
        if n.type in {'MIX_SHADER', 'ADD_SHADER', 'REROUTE'}:
            for inp in n.inputs:
                if inp.type == 'SHADER':
                    visit(inp)
            return
        if n.type == "BSDF_PRINCIPLED":
            mask = n.inputs["Alpha"]
            link = incoming(mask)
            if link or mask.default_value != 1.:
                mix = tree.nodes.new("ShaderNodeMixShader")
                mix.inputs[0].default_value = mask.default_value
                if link:
                    tree.links.new(link, mix.inputs[0])
                tree.links.new(tree.nodes.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
                tree.links.new(ink, mix.inputs[2])
                tree.links.new(mix.outputs[0], sock)
                return
        elif n.type not in {"EMISSION", "BSDF_DIFFUSE"}:
            warnings.add(f"{mat.name if mat else '-'}: {n.type} 按不透明近似")
        tree.links.new(ink, sock)
    visit(dest)
    return result


def override(scene, style, kinds):
    grid, colors, warnings = None, {}, set()
    if style == 'checker':
        grid = bpy.data.images.new("UV direction", width=1024, height=1024)
        grid.generated_type = "COLOR_GRID"
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    scene.render.use_compositing = scene.render.use_sequencer = False
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure, scene.view_settings.gamma = 0., 1.
    scene.view_settings.look = "None"
    for i, ob in enumerate(sorted(scene.objects, key=lambda o: o.name_full)):
        if ob.type not in kinds or ob.hide_render or not ob.visible_get():
            continue
        color = (.55,)*3
        if style == "layers":
            color = colorsys.hsv_to_rgb(i*.61803398875 % 1., .84, .92)
            colors[ob.name_full] = list(color)
        use_grid = grid
        if grid and not any(u.active_render for u in getattr(ob.data, "uv_layers", ())):
            warnings.add(f"{ob.name_full}: 无渲染 UV，标为洋红")
            color, use_grid = (1.,0.,1.), None
        if not ob.material_slots:
            ob.data.materials.append(None)
        for slot in ob.material_slots:
            orig = slot.material
            slot.link = "OBJECT"
            slot.material = neutral(orig, color, use_grid, style, warnings)
    return {"linear_rgb": colors, "warnings": sorted(warnings),
            "coverage": "render UV" if grid else "Principled Alpha / Transparent BSDF"}
