"""Offline: the Jackal's DM1a with exact mesh-hull footprints (vertices from the committed mesh assets) vs the per-mesh boxes."""
import sys, json, statistics
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")
from meshverts import vertices
from scenelab.verify_v2 import shadows as S
D = Path("/home/user/Dev/projects/SceneLab/.claude/worktrees/s3b30-capture-rest-f42d58/UnityProjectV2/Assets/SceneLabV2/Catalogue/A01/Meshes")
MESH = {n: vertices(str(D / f"{n}.asset")) for n in ("jackal-base_0", "jackal-fender_0", "jackal-wheel_0")}

class Hull:
    def __init__(self, pts): self.pts = pts
    def corners(self): return self.pts

def world_hull(part):
    name = part.id.split("/")[-1]
    v, c, e = MESH[name]
    axes = np.array(part.axes)  # rows a, b, c
    M = np.stack([axes[0] / e[0], axes[1] / e[1], axes[2] / e[2]], axis=1)
    t = np.array(part.center) - M @ c
    return Hull((M @ v.T).T + t)

ep = Path(sys.argv[1]); rid = sys.argv[2]
frames = json.loads((ep / "capture/frames.json").read_text())
res = {"box": {}, "hull": {}}
for s in frames["samples"]:
    if "probe" not in s["kind"]: continue
    w, h = s["width"], s["height"]; sun = s["sun_forward"]
    view = np.array(s["world_to_camera"]).reshape(4, 4); proj = np.array(s["projection"]).reshape(4, 4)
    shadowed, support = S._probe(ep / "capture" / s["file"])
    parts = S.logged_parts(s, rid)
    for kind, casters in (("box", parts), ("hull", [world_hull(p) for p in parts])):
        m = S._mask(S._parts_to_pixels(casters, sun, view, proj, (w, h), 0.05, True), w, h) & support
        if m.sum() < 200: continue
        res[kind].setdefault(s["camera"], []).append(float((m & shadowed).sum() / m.sum()))
for kind, by in res.items():
    for cam, v in by.items():
        v = sorted(v); print(f"{kind:5s} {cam:12s} n={len(v):3d} min={v[0]:.3f} p5={v[int(0.05*len(v))]:.3f} med={statistics.median(v):.3f}")
