"""Blender polishing of the ISARC 2027 background machinery (Task 17 round 2).

Run only as
    blender -b --factory-startup --disable-autoexec --python scripts/isarc27_blender/polish_machinery.py -- <command> <options>
(this script is ours and committed before it is run; never a script from an asset pack). Appearance only.

Commands (all write only the files named by --out / --json / --png):
  crane   --input Crane-On-Ground.fbx --out tower_crane.fbx --height 30
          The jib is found from the mesh itself (longest chord of the top 15 % of the model), the model is turned about
          the vertical so that the jib lies exactly along -Y, the origin is the mast foot, the lowest point is z = 0.
  truck   --input Trucks.fbx --node "Dumper Truck Red" --front -y --length 8 --out dump_truck.fbx
          One truck node only, front (cab) turned to -Y, origin at the footprint centre, lowest point z = 0.
  iacox   --input excavadora_0.blend --frame 1 --front -x --scale 1.5 --out iacox_excavator.fbx
          The excavator meshes of the animation file, evaluated at one frame (constraints and animation applied, no rig
          and no animation in the output), joined into one mesh with a small palette texture holding the material colours.
  preview --input FILE [--node NAME] --png OUT   (diagnostic render of an unprocessed file, four views)
  facts   --input FILE.fbx   (axis settings, unit scale and vertex extent of a binary FBX, read directly)
  compare --item PATH,FRONT,SCALE[,TEXTURE] [--item ...] --png BASE   (side-by-side render of machines, same camera and light)

Convention of every output: metres, Z up while in Blender, the machine's front (jib / cab / boom) toward Blender -Y,
exported as FBX with Y up and -Z forward (Blender's standard Unity settings) so that, in Unity, the front is +Z at
yaw 0; origin at the footprint centre on the ground (mast foot for the crane).
"""

import argparse
import hashlib
import json
import math
import os
import struct
import sys
import zlib

import bpy
import numpy as np
from mathutils import Matrix, Vector

BLENDER_TAG = "5.2.3 LTS (hash e13b728c6880)"


# --- scene helpers -----------------------------------------------------------------------------------

def script_args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_any(path):
    before = set(bpy.data.objects)
    low = path.lower()
    if low.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    elif low.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise SystemExit("unsupported input " + path)
    bpy.context.view_layer.update()
    return [o for o in bpy.data.objects if o not in before]


def keep_only(objs):
    keep = set(objs)
    for obj in list(bpy.data.objects):
        if obj not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)


def bake_world(objs):
    """Bring every transform (and parent) into the mesh data, leaving identity object transforms."""
    bpy.context.view_layer.update()
    for obj in objs:
        mw = obj.matrix_world.copy()
        obj.parent = None
        obj.data.transform(mw)
        obj.matrix_world = Matrix.Identity(4)
        obj.data.update()


def coords(obj):
    n = len(obj.data.vertices)
    a = np.empty(n * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", a)
    return a.reshape(n, 3).astype(np.float64)


def move(obj, matrix):
    obj.data.transform(matrix)
    obj.data.update()


def remove_loose(obj):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return len(loose)


def front_vector(front):
    return {"+x": (1.0, 0.0), "-x": (-1.0, 0.0), "+y": (0.0, 1.0), "-y": (0.0, -1.0)}[front]


def turn_front_to_minus_y(obj, front):
    dx, dy = front_vector(front)
    angle = -math.pi / 2.0 - math.atan2(dy, dx)
    move(obj, Matrix.Rotation(angle, 4, "Z"))
    return math.degrees(angle)


def ground_at_footprint(obj, band_m):
    """Lowest point to z = 0; origin at the centre of the XY box of the vertices within band_m of the ground."""
    v = coords(obj)
    low = v[:, 2].min()
    mask = v[:, 2] <= low + band_m
    lo = v[mask, :2].min(axis=0)
    hi = v[mask, :2].max(axis=0)
    centre = (lo + hi) / 2.0
    move(obj, Matrix.Translation((-centre[0], -centre[1], -low)))
    return [float(centre[0]), float(centre[1]), float(low)]


def scale_mesh(obj, factor):
    move(obj, Matrix.Scale(factor, 4))


def bbox(obj):
    v = coords(obj)
    return v.min(axis=0), v.max(axis=0)


def counts(obj):
    me = obj.data
    return {
        "verts": len(me.vertices),
        "faces": len(me.polygons),
        "tris": int(sum(max(1, len(p.vertices) - 2) for p in me.polygons)),
    }


# --- export and checks -------------------------------------------------------------------------------

def export_fbx(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=path,
        use_selection=True,
        object_types={"MESH"},
        use_mesh_modifiers=True,
        mesh_smooth_type="OFF",
        add_leaf_bones=False,
        bake_anim=False,
        axis_forward="-Z",
        axis_up="Y",
        global_scale=1.0,
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_NONE",
        bake_space_transform=True,
        path_mode="STRIP",
        embed_textures=False,
        use_custom_props=False,
    )


def read_fbx_binary(path):
    """A minimal binary-FBX reader: returns the node tree [(name, props, children)]."""
    data = open(path, "rb").read()
    assert data[:20] == b"Kaydara FBX Binary  ", "not a binary FBX"
    version = struct.unpack_from("<I", data, 23)[0]
    wide = version >= 7500
    head = 25 if wide else 13

    def prop(pos):
        t = chr(data[pos])
        pos += 1
        if t in "YCIFDL":
            fmt = {"Y": "<h", "C": "<?", "I": "<i", "F": "<f", "D": "<d", "L": "<q"}[t]
            return struct.unpack_from(fmt, data, pos)[0], pos + struct.calcsize(fmt)
        if t in "SR":
            n = struct.unpack_from("<I", data, pos)[0]
            raw = data[pos + 4:pos + 4 + n]
            return (raw.decode("latin-1") if t == "S" else raw), pos + 4 + n
        if t in "fdilb":
            n, enc, clen = struct.unpack_from("<III", data, pos)
            pos += 12
            raw = data[pos:pos + clen]
            if enc == 1:
                raw = zlib.decompress(raw)
            dt = {"f": "<f4", "d": "<f8", "i": "<i4", "l": "<i8", "b": "?"}[t]
            return np.frombuffer(raw, dtype=dt, count=n), pos + clen
        raise ValueError(t)

    def node(pos):
        if wide:
            end, nprops, plen, nlen = struct.unpack_from("<QQQB", data, pos)
            pos += 25
        else:
            end, nprops, plen, nlen = struct.unpack_from("<IIIB", data, pos)
            pos += 13
        if end == 0:
            return None, pos
        name = data[pos:pos + nlen].decode("latin-1")
        pos += nlen
        props = []
        for _ in range(nprops):
            value, pos = prop(pos)
            props.append(value)
        children = []
        while pos < end:
            child, pos = node(pos)
            if child is None:
                break
            children.append(child)
        return (name, props, children), end

    pos = head + 0
    nodes = []
    pos = 27
    while pos < len(data):
        n, pos = node(pos)
        if n is None:
            break
        nodes.append(n)
    return nodes


def fbx_facts(path):
    """UnitScaleFactor, axis settings and vertex extent of an FBX file, and the size Unity will give it
    (file extent x UnitScaleFactor / 100, the importer's 'Convert Units' rule)."""
    nodes = read_fbx_binary(path)
    facts = {}

    def walk(items):
        for name, props, children in items:
            if name == "P" and props and props[0] in (
                    "UnitScaleFactor", "UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis",
                    "CoordAxisSign"):
                facts[props[0]] = props[-1]
            if name == "Vertices":
                v = np.asarray(props[0]).reshape(-1, 3)
                facts.setdefault("_v", []).append(v)
            walk(children)

    walk(nodes)
    v = np.concatenate(facts.pop("_v"))
    facts["file_extent_min"] = [round(float(x), 3) for x in v.min(axis=0)]
    facts["file_extent_max"] = [round(float(x), 3) for x in v.max(axis=0)]
    scale = facts.get("UnitScaleFactor", 1.0) / 100.0
    facts["unity_size_m"] = [round(float(x), 3) for x in (v.max(axis=0) - v.min(axis=0)) * scale]
    return facts


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def finish(obj, out, extra):
    """Export, then re-import the exported file and report what a reader of it sees."""
    export_fbx(obj, out)
    facts = fbx_facts(out)
    report = dict(extra)
    report.update({"out": out, "bytes": os.path.getsize(out), "sha256": sha256(out), "fbx": facts, **counts(obj)})
    lo, hi = bbox(obj)
    report["blender_bbox_min"] = [round(float(x), 3) for x in lo]
    report["blender_bbox_max"] = [round(float(x), 3) for x in hi]
    print("RESULT " + json.dumps(report))
    return report


# --- crane -------------------------------------------------------------------------------------------

def cmd_crane(a):
    reset()
    objs = import_any(a.input)
    meshes = [o for o in objs if o.type == "MESH"]
    assert len(meshes) == 1, [o.name for o in meshes]
    obj = meshes[0]
    keep_only([obj])
    bake_world([obj])
    removed = remove_loose(obj)
    v = coords(obj)
    low, high = v[:, 2].min(), v[:, 2].max()
    foot_mask = v[:, 2] <= low + 0.03 * (high - low)
    foot = v[foot_mask, :2].mean(axis=0)
    top = v[v[:, 2] >= low + 0.85 * (high - low), :2]
    # the longest chord of the top region is the jib (plus the counter-jib); the tip is the end farther from the mast
    d = np.linalg.norm(top[:, None, :] - top[None, :, :], axis=2)
    i, j = np.unravel_index(np.argmax(d), d.shape)
    tip, tail = (top[i], top[j]) if np.linalg.norm(top[i] - foot) > np.linalg.norm(top[j] - foot) else (top[j], top[i])
    jib = tip - tail
    jib_deg = math.degrees(math.atan2(jib[1], jib[0]))
    print("CRANE foot", foot, "tip", tip, "tail", tail, "jib angle before", round(jib_deg, 2))
    angle = math.radians(-90.0 - jib_deg)
    move(obj, Matrix.Rotation(angle, 4, "Z"))
    # origin at the mast foot, lowest point at z = 0
    v = coords(obj)
    foot = v[v[:, 2] <= low + 0.03 * (high - low), :2].mean(axis=0)
    move(obj, Matrix.Translation((-foot[0], -foot[1], -v[:, 2].min())))
    scale_mesh(obj, a.height / (high - low))
    v = coords(obj)
    top = v[v[:, 2] >= 0.85 * v[:, 2].max(), :2]
    chord = top.max(axis=0) - top.min(axis=0)
    obj.name = "tower_crane"
    obj.data.name = "tower_crane"
    report = finish(obj, a.out, {
        "command": "crane",
        "removed_loose_verts": removed,
        "jib_angle_before_deg": round(jib_deg, 3),
        "rotated_about_z_deg": round(math.degrees(angle), 3),
        "jib_top_region_extent_xy_after": [round(float(x), 3) for x in chord],
        "scale": round(a.height / (high - low), 6),
    })
    write_json(a.json, report)


# --- dump truck --------------------------------------------------------------------------------------

def cmd_truck(a):
    reset()
    objs = import_any(a.input)
    obj = next(o for o in objs if o.type == "MESH" and o.name == a.node)
    keep_only([obj])
    bake_world([obj])
    removed = remove_loose(obj)
    turned = turn_front_to_minus_y(obj, a.front)
    ground_at_footprint(obj, 0.5)
    lo, hi = bbox(obj)
    longest = max(hi[0] - lo[0], hi[1] - lo[1])
    factor = a.length / longest
    scale_mesh(obj, factor)
    obj.name = "dump_truck"
    obj.data.name = "dump_truck"
    v = coords(obj)
    lo, hi = v.min(axis=0), v.max(axis=0)
    span = hi[1] - lo[1]
    front_max_z = float(v[v[:, 1] <= lo[1] + 0.2 * span, 2].max())
    rear_max_z = float(v[v[:, 1] >= hi[1] - 0.2 * span, 2].max())
    report = finish(obj, a.out, {
        "command": "truck",
        "highest_point_in_front_fifth_m": round(front_max_z, 3),
        "highest_point_in_rear_fifth_m": round(rear_max_z, 3),
        "node": a.node,
        "removed_loose_verts": removed,
        "front_in_import_coords": a.front,
        "rotated_about_z_deg": round(turned, 3),
        "scale": round(factor, 6),
    })
    write_json(a.json, report)


# --- Iacox excavator ---------------------------------------------------------------------------------

SKIP_NAMES = {"Terreno", "Icosphere", "Tierra_pala", "Tierrra"}   # ground, spoil heaps and the soil particles


def material_colour(mat):
    """The colour the material is drawn with: the Principled BSDF behind the Cycles/All output, else the viewport colour."""
    if mat is None:
        return (0.2, 0.2, 0.2)
    if mat.use_nodes and mat.node_tree:
        outs = [n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]
        for want in ("CYCLES", "ALL"):
            for out in outs:
                if out.target != want or not out.inputs["Surface"].is_linked:
                    continue
                src = out.inputs["Surface"].links[0].from_node
                if src.bl_idname == "ShaderNodeBsdfPrincipled" and not src.inputs["Base Color"].is_linked:
                    return tuple(src.inputs["Base Color"].default_value[:3])
                if src.bl_idname == "ShaderNodeBsdfDiffuse":
                    return tuple(src.inputs["Color"].default_value[:3])
    return tuple(mat.diffuse_color[:3])


def write_png(path, rgb):
    """An 8-bit RGB PNG from an (h, w, 3) uint8 array (rows top to bottom)."""
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(tag, body):
        c = struct.pack(">I", len(body)) + tag + body
        return c + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                 chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def cmd_iacox(a):
    reset()
    bpy.ops.wm.open_mainfile(filepath=a.input, load_ui=False)
    scene = bpy.context.scene
    scene.frame_set(a.frame)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    parts = []
    palette = {}                      # colour tuple -> index
    swatch_of_material = {}
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type != "MESH" or obj.name in SKIP_NAMES:
            continue
        ev = obj.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        me.transform(ev.matrix_world)
        slots = [s.material for s in obj.material_slots]
        attr = me.attributes.new("cidx", "INT", "FACE")
        for poly in me.polygons:
            mat = slots[poly.material_index] if poly.material_index < len(slots) else None
            colour = tuple(round(x, 4) for x in material_colour(mat))
            attr.data[poly.index].value = palette.setdefault(colour, len(palette))
        piece = bpy.data.objects.new("piece_" + obj.name, me)
        bpy.context.scene.collection.objects.link(piece)
        parts.append((piece, obj.name))
    colours = sorted(palette, key=palette.get)
    print("IACOX pieces", len(parts), "colours", len(colours))
    # one mesh: every part carries, per face, the index of its colour in the integer face attribute cidx
    objs = [p for p, _ in parts]
    for p in objs:
        p.data.materials.clear()
    bpy.ops.object.select_all(action="DESELECT")
    for p in objs:
        p.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    keep_only([joined])
    me = joined.data
    removed = remove_loose(joined)
    # UVs: every face samples the centre of its colour's swatch in a 64 x 64 palette (8 x 8 cells of 8 px)
    cell = 8
    size = 64
    assert len(colours) <= (size // cell) ** 2
    me.uv_layers.new(name="palette")
    for old in [l for l in me.uv_layers if l.name != "palette"]:
        me.uv_layers.remove(old)
    uv = me.uv_layers["palette"]
    cidx = me.attributes["cidx"]
    for poly in me.polygons:
        idx = cidx.data[poly.index].value
        cx = (idx % (size // cell)) * cell + cell / 2.0
        cy = (idx // (size // cell)) * cell + cell / 2.0
        for loop in poly.loop_indices:
            uv.data[loop].uv = (cx / size, cy / size)
        poly.material_index = 0
    me.attributes.remove(cidx)
    # the palette PNG is written here (8-bit sRGB, row 0 of the file is the top, so Blender's v = 0 is the last row)
    px = np.zeros((size, size, 3), dtype=np.uint8)
    for idx, col in enumerate(colours):
        x0 = (idx % (size // cell)) * cell
        y0 = (idx // (size // cell)) * cell
        px[y0:y0 + cell, x0:x0 + cell, :] = [int(round(to_srgb(c) * 255.0)) for c in col]
    palette_path = os.path.join(os.path.dirname(a.out), "iacox_palette.png")
    write_png(palette_path, px[::-1])
    img = bpy.data.images.load(palette_path)
    img.colorspace_settings.name = "sRGB"
    mat = bpy.data.materials.new("iacox_palette")
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    me.materials.append(mat)
    # orient, ground, scale
    turned = turn_front_to_minus_y(joined, a.front)
    ground_at_footprint(joined, 0.3)
    scale_mesh(joined, a.scale)
    joined.name = "excavator"
    me.name = "excavator"
    report = finish(joined, a.out, {
        "command": "iacox",
        "frame": a.frame,
        "pieces": len(parts),
        "colours": len(colours),
        "palette_png": palette_path,
        "palette_png_sha256": sha256(palette_path),
        "palette_colours_linear": colours,
        "removed_loose_verts": removed,
        "front_in_blend_coords": a.front,
        "rotated_about_z_deg": round(turned, 3),
        "scale": a.scale,
        "skipped_objects": sorted(SKIP_NAMES),
    })
    write_json(a.json, report)


# --- rendering (diagnostic only) ---------------------------------------------------------------------

def setup_render(width, height, samples=8):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.film_transparent = False
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "TEXTURE"
    shading.show_cavity = False
    shading.show_shadows = True
    shading.shadow_intensity = 0.4
    scene.view_settings.view_transform = "Standard"
    scene.display.render_aa = str(samples) if str(samples) in ("OFF", "FXAA", "5", "8", "11", "16", "32") else "8"
    world = bpy.data.worlds.new("w")
    world.color = (0.55, 0.68, 0.85)
    scene.world = world


def add_ground(size, z=0.0):
    me = bpy.data.meshes.new("ground")
    s = size
    me.from_pydata([(-s, -s, z - 0.02), (s, -s, z - 0.02), (s, s, z - 0.02), (-s, s, z - 0.02)], [], [(0, 1, 2, 3)])
    obj = bpy.data.objects.new("ground", me)
    bpy.context.scene.collection.objects.link(obj)
    mat = bpy.data.materials.new("ground")
    mat.diffuse_color = (0.33, 0.24, 0.17, 1.0)
    me.materials.append(mat)
    return obj


def camera_shot(centre, azimuth, elevation, distance, lens, out):
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = lens
    cam_data.clip_end = 1000
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    az, el = math.radians(azimuth), math.radians(elevation)
    direction = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = Vector(centre) + direction * distance
    cam.rotation_euler = (Vector(centre) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.filepath = out
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def cmd_preview(a):
    reset()
    objs = import_any(a.input)
    meshes = [o for o in objs if o.type == "MESH" and (a.node is None or o.name == a.node)]
    keep_only(meshes)
    bake_world(meshes)
    v = np.concatenate([coords(o) for o in meshes])
    lo, hi = v.min(axis=0), v.max(axis=0)
    centre = (lo + hi) / 2.0
    diag = float(np.linalg.norm(hi - lo))
    print("PREVIEW bbox", lo, hi)
    add_ground(diag * 2, z=lo[2])
    setup_render(960, 540)
    base = a.png[:-4]
    for name, az in (("front", 0), ("right", 90), ("back", 180), ("left", 270)):
        camera_shot(centre, az + 20, 22, diag * 1.5, 40, base + "-" + name + ".png")


def cmd_compare(a):
    reset()
    x = 0.0
    placed = []
    centres = []
    top = 0.0
    info = []
    for item in a.item:
        path, front, scale, *texture = item.split(",")
        objs = import_any(path)
        meshes = [o for o in objs if o.type == "MESH"]
        keep_only(placed + meshes)
        bake_world(meshes)
        bpy.ops.object.select_all(action="DESELECT")
        for m in meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        obj = bpy.context.view_layer.objects.active
        keep_only(placed + [obj])
        placed.append(obj)
        if texture:
            # a point-filtered colour texture for files that do not carry theirs (the OBJ atlas, the crane/truck palette)
            mat = bpy.data.materials.new("texture")
            mat.use_nodes = True
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(texture[0])
            tex.interpolation = "Closest"
            mat.node_tree.links.new(tex.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
            obj.data.materials.clear()
            obj.data.materials.append(mat)
        turn_front_to_minus_y(obj, front)
        ground_at_footprint(obj, 0.3)
        scale_mesh(obj, float(scale))
        lo, hi = bbox(obj)
        move(obj, Matrix.Translation((x - (lo[0] + hi[0]) / 2.0, 0, 0)))
        lo, hi = bbox(obj)
        centres.append(Vector(((lo[0] + hi[0]) / 2.0, 0.0, hi[2] / 2.0)))
        top = max(top, float(hi[2]))
        info.append({"item": os.path.basename(path), **counts(obj),
                     "size_m": [round(float(h - l), 2) for h, l in zip(hi, lo)]})
        x += 10.0
    print("COMPARE " + json.dumps(info))
    centre = sum(centres, Vector()) / len(centres)
    add_ground(60)
    setup_render(1280, 720)
    span = 10.0 * len(a.item)
    camera_shot(centre, 25, 18, span * 1.2 + 6, 45, a.png + "-3q.png")
    camera_shot(centre, 90, 8, span * 1.4 + 6, 45, a.png + "-side.png")
    camera_shot(centre, 40, 32, span * 1.9 + 14, 28, a.png + "-far.png")
    camera_shot(centre, 0, 12, span * 1.3 + 6, 45, a.png + "-front.png")


def cmd_facts(a):
    print("FACTS " + json.dumps({"input": a.input, **fbx_facts(a.input)}))


def write_json(path, data):
    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, path)


def main():
    p = argparse.ArgumentParser(prog="polish_machinery.py")
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("crane")
    c.add_argument("--input", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--height", type=float, default=30.0)
    c.add_argument("--json")
    t = sub.add_parser("truck")
    t.add_argument("--input", required=True)
    t.add_argument("--node", required=True)
    t.add_argument("--front", required=True, choices=["+x", "-x", "+y", "-y"])
    t.add_argument("--length", type=float, default=8.0)
    t.add_argument("--out", required=True)
    t.add_argument("--json")
    i = sub.add_parser("iacox")
    i.add_argument("--input", required=True)
    i.add_argument("--frame", type=int, default=1)
    i.add_argument("--front", required=True, choices=["+x", "-x", "+y", "-y"])
    i.add_argument("--scale", type=float, default=1.5)
    i.add_argument("--out", required=True)
    i.add_argument("--json")
    v = sub.add_parser("preview")
    v.add_argument("--input", required=True)
    v.add_argument("--node")
    v.add_argument("--png", required=True)
    f = sub.add_parser("facts")
    f.add_argument("--input", required=True)
    m = sub.add_parser("compare")
    m.add_argument("--item", action="append", required=True)
    m.add_argument("--png", required=True)
    a = p.parse_args(script_args())
    {"crane": cmd_crane, "truck": cmd_truck, "iacox": cmd_iacox, "preview": cmd_preview, "compare": cmd_compare, "facts": cmd_facts}[a.command](a)


main()
