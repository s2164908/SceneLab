# ISARC 2027 site assets: attribution

The three site shells (`site_slab_v1`, `site_road_v1`, `site_laydown_v1`) draw with the assets below. Every one is
CC0 1.0 (public domain); credit is not required and is given as a courtesy. The bytes are copied unchanged from
`/data/scenelab-assets/incoming/isarc27-site/` (sha256 in its `MANIFEST.json`) into
`UnityProjectV3/Assets/SceneLabV3/Site/<id>/`; only the 1k diffuse maps (and the FBX meshes) are imported.

Powered by Poly Haven

| Asset | Kind | Authors | Page | Licence | Used for |
|---|---|---|---|---|---|
| Concrete Floor Worn 001 (`concrete_floor_worn_001`) | texture | Dimitrios Savva; Rico Cilliers | https://polyhaven.com/a/concrete_floor_worn_001 | CC0-1.0 | slab top (site_slab_v1) |
| Concrete Layers (`concrete_layers`) | texture | Amal Kumar | https://polyhaven.com/a/concrete_layers | CC0-1.0 | slab section, the pit walls (site_slab_v1); replaces `rebar_reinforced_concrete` (Q14) |
| Dirt (`dirt`) | texture | Charlotte Baglioni | https://polyhaven.com/a/dirt | CC0-1.0 | lower level (site_slab_v1); ground beside the haul road (site_road_v1) |
| Plywood (`plywood`) | texture | Rob Tuytel | https://polyhaven.com/a/plywood | CC0-1.0 | hoarding walls (site_laydown_v1); formwork stacks |
| Rusty Metal (`rusty_metal`) | texture | Rob Tuytel | https://polyhaven.com/a/rusty_metal | CC0-1.0 | rebar bundles |
| Gravel Road (`gravel_road`) | texture | Amal Kumar | https://polyhaven.com/a/gravel_road | CC0-1.0 | haul road (site_road_v1) |
| Gravel Floor (`gravel_floor`) | texture | Jenelle van Heerden; Matterfield | https://polyhaven.com/a/gravel_floor | CC0-1.0 | laydown floor (site_laydown_v1); road shoulders (site_road_v1) |
| Cement Bag (`cement_bag`) | model | PierreB3D | https://polyhaven.com/a/cement_bag | CC0-1.0 | decoration |
| Barrel 02 (`Barrel_02`) | model | Jorge Camacho | https://polyhaven.com/a/Barrel_02 | CC0-1.0 | decoration |
| Portable Generator (`portable_generator`) | model | James Ray Cock | https://polyhaven.com/a/portable_generator | CC0-1.0 | decoration |
| Wooden Ladder (`wooden_ladder`) | model | Miroslav Turura | https://polyhaven.com/a/wooden_ladder | CC0-1.0 | decoration |
| Modular Chainlink Fence (`modular_chainlink_fence`) | model | Amal Kumar; James Ray Cock | https://polyhaven.com/a/modular_chainlink_fence | CC0-1.0 | fence mesh panels (wire texture only; posts are primitives) |
| Concrete Road Barrier (`concrete_road_barrier`) | model | Amal Kumar | https://polyhaven.com/a/concrete_road_barrier | CC0-1.0 | decoration |
| Oil Tin (`oil_tin`) | model | Niklas | https://polyhaven.com/a/oil_tin | CC0-1.0 | held object appearance (site_laydown_v1) |
| Tool Cart (`tool_cart`) | model | Savva Zakharov | https://polyhaven.com/a/tool_cart | CC0-1.0 | placement target appearance (site_laydown_v1) |
| Wooden Crate 01 (`wooden_crate_01`) | model | James Ray Cock | https://polyhaven.com/a/wooden_crate_01 | CC0-1.0 | decoration |
| Hand Truck (`hand_truck`) | model | Mutanzom3D | https://polyhaven.com/a/hand_truck | CC0-1.0 | decoration |

Already admitted in the repository (DEC-37), CC0 1.0, by Kenney (www.kenney.nl):

| Asset | Kit | Licence | Used for |
|---|---|---|---|
| `A09/truck.fbx` | Car Kit by Kenney | CC0-1.0 | the site truck: appearance mesh of `car_v1` on `site_road_v1` |
| `A06/construction-cone.fbx` | City Kit (Roads) by Kenney | CC0-1.0 | traffic cones |
| `tractor-shovel.fbx` (copied to `Site/machinery/tractor-shovel/`; drawn with the Car Kit `colormap.png` that A09 already carries) | Car Kit by Kenney | CC0-1.0 | background wheel loader (site_laydown_v1) |

Not imported from the incoming set: `rebar_reinforced_concrete` (imported first, then dropped for `concrete_layers`, Q14), `cleaner_tin_01` (the held object uses `oil_tin`), the
chain-link fence FBX and its post maps, and every normal, roughness, metal, AO and displacement map.

## Background construction machinery (Task 17)

Static, collider-free background machinery for the three site shells. The downloaded files are kept unchanged under
`/data/scenelab-assets/incoming/isarc27-machinery/` (sha256 in its `MANIFEST.json`, downloaded 2026-11-02 without a
login). The Majadroid crane and dump truck were processed in Blender (see below) and the processed files are in
`UnityProjectV3/Assets/SceneLabV3/Site/machinery/processed/`; the palette, the excavator and its atlas are copied
unchanged into `Site/machinery/majadroid/` and `Site/machinery/heyheythere/`.

| Asset | Kind | Authors | Page | Licence | Used for |
|---|---|---|---|---|---|
| 3D House Construction Site (LowPoly; CC0): `Crane-On-Ground.fbx`, processed in Blender (`processed/tower_crane.fbx`) | model (modified) | Majadroid (Maik Hoffmann) | https://opengameart.org/content/3d-house-construction-site-lowpoly-cc0 | CC0-1.0 | tower crane, background (site_slab_v1) |
| same pack: `Trucks.fbx`, processed in Blender (`processed/dump_truck.fbx`, only the `Dumper Truck Red` node) | model (modified) | Majadroid (Maik Hoffmann) | same | CC0-1.0 | dump truck, background (site_road_v1) |
| same pack: `ImphenziaPalette01-256-Gradient.png` | texture (colour palette) | Imphenzia (www.imphenzia.com), shipped with the pack | same | CC0-1.0 (the pack states CC0; "Color Palette by Imphenzia") | the pack's meshes sample this palette |
| Low-Poly Construction Kit Free v1.0.1: `obj/excavator.obj` (static) and `textures/atlas.png` | model + colour atlas | heyheythere | https://heyheythere.itch.io/low-poly-construction-kit-free | **CC BY 4.0** (attribution required) | excavator, background (site_road_v1); copied to `Site/machinery/heyheythere/` |

Required credit (CC BY 4.0, the pack's README.txt):

> Low-Poly Construction Kit Free by heyheythere - https://heyheythere.itch.io/low-poly-construction-kit-free - CC BY 4.0

The kit's page discloses AI-assisted code, text and models (no generative image or 3D model). The excavator OBJ and
its atlas are used exactly as downloaded (not modified: same sha256 as in `MANIFEST.json`; scaled to its authored
8.3 m length and rotated by the placement at build time, which is not an edit of the file). The Godot project,
`.blend` source and animated FBX/GLB were not used or opened.

Processing in Blender (Majadroid files, CC0; Blender 5.2.3 LTS, run as `blender -b --factory-startup
--disable-autoexec --python scripts/isarc27_blender/polish_machinery.py -- ...`, our script, committed before it was
run; outputs, hashes and arguments in `MANIFEST.json` under `processed`): the crane is turned about the vertical so
its jib lies exactly along one axis (it was 26 degrees off), moved so its origin is the mast foot on the ground, and
scaled to 30 m; the dump truck is cut out of the six-truck file (one node), moved to the ground and scaled to 8 m
long. Both are exported as FBX in metres with the front along one axis; vertices are otherwise unchanged and the
UVs still sample the Imphenzia palette. Appearance only. The CC0 licence needs no credit; the change is recorded
here for traceability.

The Majadroid pack's own text: "This art package is published under CC0 licence. Attribution is not required but
appreciated." The Kenney `tractor-shovel` is listed in the Kenney table above (copied unchanged; the Car Kit's
`colormap.png` is byte-identical to A09's). The pack's `.blend` files were not opened.

Considered and not used: Iacox, "Excavator" (https://opengameart.org/content/excavator, CC0), a wheeled excavator in a
Blender animation file. It was converted to a static candidate in Blender for a comparison render against
heyheythere's excavator (heyheythere's kept: a closer match to the other low-poly machines at 944 against 23,515
triangles, and it needs no processing), and is not in the Unity project.
