"""Read-only inspection of a downloaded machinery asset (ISARC 2027, Task 17 round 2).

Run only as
    blender -b --factory-startup --disable-autoexec --python scripts/isarc27_blender/inspect_asset.py -- <input> [--json OUT]
Prints the scene content (objects, types, dimensions, materials, faces, modifiers, animation, armatures) of a
.fbx, .obj or .blend file. Writes nothing except the optional JSON summary.
"""

import json
import sys

import bpy
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"input": None, "json": None}
    it = iter(argv)
    for a in it:
        if a == "--json":
            out["json"] = next(it)
        else:
            out["input"] = a
    if out["input"] is None:
        raise SystemExit("usage: inspect_asset.py -- <input> [--json OUT]")
    return out


def load(path):
    low = path.lower()
    if low.endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if low.endswith(".fbx"):
            bpy.ops.import_scene.fbx(filepath=path)
        elif low.endswith(".obj"):
            bpy.ops.wm.obj_import(filepath=path)
        else:
            raise SystemExit("unsupported input: " + path)


def world_bbox(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def main():
    a = args()
    load(a["input"])
    scene = bpy.context.scene
    print("BLENDER", bpy.app.version_string, bpy.app.build_hash.decode())
    print("SCENE unit scale", scene.unit_settings.scale_length, "frames", scene.frame_start, scene.frame_end)
    summary = {"input": a["input"], "objects": [], "materials": [], "actions": [a.name for a in bpy.data.actions]}
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        row = {
            "name": obj.name,
            "type": obj.type,
            "parent": obj.parent.name if obj.parent else None,
            "collections": [c.name for c in obj.users_collection],
            "location": [round(v, 4) for v in obj.location],
            "rotation_euler": [round(v, 4) for v in obj.rotation_euler],
            "scale": [round(v, 4) for v in obj.scale],
            "modifiers": [(m.type, m.name) for m in obj.modifiers],
            "constraints": [c.type for c in obj.constraints],
            "hide_viewport": obj.hide_viewport,
            "hide_render": obj.hide_render,
            "animated": bool(obj.animation_data and (obj.animation_data.action or obj.animation_data.drivers)),
        }
        if obj.type == "MESH":
            me = obj.data
            row["verts"] = len(me.vertices)
            row["faces"] = len(me.polygons)
            row["tris"] = sum(max(1, len(p.vertices) - 2) for p in me.polygons)
            row["materials"] = [s.material.name if s.material else None for s in obj.material_slots]
            row["uv_layers"] = [u.name for u in me.uv_layers]
            lo, hi = world_bbox(obj)
            row["world_bbox_min"] = [round(v, 3) for v in lo]
            row["world_bbox_max"] = [round(v, 3) for v in hi]
            row["vertex_groups"] = len(obj.vertex_groups)
            row["shape_keys"] = len(me.shape_keys.key_blocks) if me.shape_keys else 0
        if obj.type == "ARMATURE":
            row["bones"] = len(obj.data.bones)
        summary["objects"].append(row)
        print(json.dumps(row))
    for mat in bpy.data.materials:
        info = {"name": mat.name, "users": mat.users, "use_nodes": mat.use_nodes,
                "diffuse_color": [round(v, 3) for v in mat.diffuse_color]}
        if mat.use_nodes and mat.node_tree:
            nodes = []
            for n in mat.node_tree.nodes:
                d = {"type": n.bl_idname, "name": n.name}
                if n.bl_idname == "ShaderNodeBsdfPrincipled":
                    d["base_color"] = [round(v, 3) for v in n.inputs["Base Color"].default_value]
                    d["base_color_linked"] = n.inputs["Base Color"].is_linked
                    d["metallic"] = round(n.inputs["Metallic"].default_value, 3)
                    d["roughness"] = round(n.inputs["Roughness"].default_value, 3)
                if n.bl_idname == "ShaderNodeTexImage":
                    d["image"] = n.image.name if n.image else None
                    d["packed"] = bool(n.image and n.image.packed_file)
                    d["filepath"] = n.image.filepath if n.image else None
                nodes.append(d)
            info["nodes"] = nodes
        summary["materials"].append(info)
        print("MATERIAL", json.dumps(info))
    for img in bpy.data.images:
        print("IMAGE", img.name, img.size[:], "packed" if img.packed_file else "external", img.filepath)
    for coll in bpy.data.collections:
        print("COLLECTION", coll.name, [o.name for o in coll.objects][:40])
    if a["json"]:
        with open(a["json"], "w") as fh:
            json.dump(summary, fh, indent=1)


main()
