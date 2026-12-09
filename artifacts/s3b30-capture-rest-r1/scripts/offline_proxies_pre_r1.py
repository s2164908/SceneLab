"""Offline DM1a calibration: presence per caster under different caster proxies, on clean captures."""
import sys, json, math, statistics
from pathlib import Path
import numpy as np
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2 import shadows as S
from scenelab.verify_v2.traces import load_trace

def jackal_parts(b, wheels=True):
    # chassis_link at y = 0.0635; chassis collision box 0.42 (fwd) x 0.31 (lat) x 0.184, centre +0.092
    th = math.radians(b.yaw_deg)
    ax = np.array([math.cos(th), 0, -math.sin(th)]); az = np.array([math.sin(th), 0, math.cos(th)])
    c0 = np.array([b.cx, 0.0, b.cz])
    parts = [S.Box("chassis", b.cx, 0.0635 + 0.092, b.cz, 0.155, 0.092, 0.21, b.yaw_deg)]
    if wheels:
        for f in (0.131, -0.131):
            for l in (0.187795, -0.187795):
                p = c0 + f * az + l * ax
                parts.append(S.Box("w", p[0], 0.098, p[2], 0.02, 0.098, 0.098, b.yaw_deg))
    return parts

def footprint_union(parts, sun, view, proj, w, h, core):
    polys = []
    for p in parts:
        g = S.shadow_footprint(p, sun)
        if core: g = S.shrink(g)
        px = S._to_pixels(g, view, proj, w, h, 0.05)
        if px is not None: polys.append(px)
    return polys

def evaluate(root, ep, spec_p, cat_p, proxy, shift_t=None):
    spec = SceneSpec.model_validate_json((root/spec_p).read_bytes())
    cat = Catalogue.model_validate_json((root/cat_p).read_bytes())
    trace = load_trace(ep/"trace")
    frames = json.loads((ep/"capture/frames.json").read_text())
    shell = [(f"wall:{w['name']}", S._wall_box(w)) for w in frames.get("walls", [])] + [(b.id, b) for b in S._feature_boxes(spec)]
    out = []
    for s in frames["samples"]:
        if "probe" not in s["kind"]: continue
        w, h, t = s["width"], s["height"], float(s["t"]); sun = s["sun_forward"]
        view = np.array(s["world_to_camera"]).reshape(4,4); proj = np.array(s["projection"]).reshape(4,4)
        shadowed, support = S._probe(ep/"capture"/s["file"])
        tb = t if shift_t is None else shift_t(t)
        if tb is None: continue
        boxes = S._boxes_at(t, spec, cat, trace)
        boxes_b = S._boxes_at(tb, spec, cat, trace)
        for rid in spec.robots:
            if rid not in boxes_b: continue
            b = boxes_b[rid]
            if proxy == "box": parts = [b]
            elif proxy == "chassis": parts = jackal_parts(b, wheels=False)
            elif proxy == "colliders": parts = jackal_parts(b, wheels=True)
            mine = S._mask(footprint_union(parts, sun, view, proj, w, h, True), w, h)
            others_polys = []
            for k, bk in [*boxes.items(), *shell]:
                if k == rid: continue
                g = S.shadow_footprint(bk, sun)
                px = S._to_pixels(g, view, proj, w, h, 0.05)
                if px is not None: others_polys.append(S._dilate(px, S.GHOST_DILATION_PX))
            if shift_t is not None:  # the robot at t is a real caster too
                g = S.shadow_footprint(boxes[rid], sun); px = S._to_pixels(g, view, proj, w, h, 0.05)
                if px is not None: others_polys.append(S._dilate(px, S.GHOST_DILATION_PX))
            others = S._mask(others_polys, w, h)
            region = mine & ~others
            nr, ns = int(region.sum()), int((region & support).sum())
            if not mine.any(): st = "off_image"
            elif nr == 0: st = "overlapped"
            elif ns < S.MEASURABLE_FLOOR_PX: st = "below_floor"
            elif ns / nr < S.VISIBLE_SHARE_MIN: st = "occluded"
            else: st = "measured"
            pres = float((region & support & shadowed).sum()) / ns if st == "measured" else None
            out.append(dict(file=s["file"], camera=s["camera"], t=t, caster=rid, status=st, support=ns, presence=pres))
    return out

def report(name, rows):
    by = {}
    for r in rows: by.setdefault(r["camera"], []).append(r)
    allm = [r["presence"] for r in rows if r["status"] == "measured"]
    print(f"{name}: measured {len(allm)}/{len(rows)} min={min(allm) if allm else None}")
    for cam, rs in sorted(by.items()):
        m = sorted(r["presence"] for r in rs if r["status"] == "measured")
        st = {}
        for r in rs: st[r["status"]] = st.get(r["status"], 0) + 1
        if m: print(f"   {cam:14s} n={len(m):3d} min={m[0]:.3f} p5={m[int(0.05*len(m))]:.3f} med={statistics.median(m):.3f} max={m[-1]:.3f} px_med={statistics.median([r['support'] for r in rs if r['status']=='measured'])} {st}")
        else: print(f"   {cam:14s} unmeasured {st}")

if __name__ == "__main__":
    root = Path(sys.argv[1]); ep = Path(sys.argv[2]); spec_p, cat_p = sys.argv[3], sys.argv[4]
    for proxy in sys.argv[5].split(","):
        rows = evaluate(root, ep, spec_p, cat_p, proxy)
        report(proxy, rows)
        json.dump(rows, open(f"rows_{ep.parent.parent.name}_{ep.parent.name}_{proxy}.json", "w"))
