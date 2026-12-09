"""Capability 4, recommendation v2 (lane S2): the int-81 centre grip with a capsule forearm collider.

For each seed's measured stance (stage31-cap4-clearance-r1 telemetry), the forearm as a capsule of radius R along
the elbow-wrist axis: clearance to the box at the pick and along the carry, the box tilt in the carry and at the
place, joint margins.  Uses scripts/cap4_grasp_model.py (same directory; project venv).

    .venv/bin/python scripts/cap4_capsule_check.py 11:0.0225:0 22:0.0225:0 33:0.0225:0     # seed:radius_m:holder_toe_deg
"""

import json
import math
import sys

import numpy as np

import cap4_grasp_model as G

D = G.D
SEEDS = {
    11: ((-0.012739, 1.093959, 0.999457), (-0.244146, 1.2, 1.380503)),
    22: ((-0.007, 1.093959, 1.024), (-0.242, 1.2, 1.381)),
    33: ((0.007, 1.093959, 1.020), (-0.238, 1.2, 1.383)),
}


def scene(seed):
    torso, box = SEEDS[seed]
    t = np.array(torso)
    sc = G.Scene.__new__(G.Scene)
    sc.pick = np.array(box) - t
    sc.place = G.PLACE_W - t
    sc.shelf = (G.SHELF_W[0] - t, G.SHELF_W[1])
    sc.table = (G.TABLE_W[0] - t, G.TABLE_W[1])
    return sc


def capsule_clear(f, r, c, B):
    s = np.linspace(0, 0.26, 53)[:, None]
    P = f["wrist"] - s * f["fdir"]  # forearm axis, wrist to elbow
    return float(G.sdf_box(P, c, B, G.BOX_H).min()) - r


def run(seed, r, toe=0.0):
    sc = scene(seed)
    nR = G.pad_normal(1, toe)
    nL = G.pad_normal(-1, 0)
    qR, rR, fR, _ = G.grasp(1, sc, nR, 0.0, 0.0)
    qL, rL, fL, _ = G.grasp(-1, sc, nL, 0.0, 0.0)
    off = fR["H"].T @ (sc.pick - fR["wrist"])
    X = fR["H"].T
    offL = fL["wrist"] - sc.pick + np.array([-0.004, 0, 0])
    q = qR.copy()
    ql = qL.copy()
    tl = []
    cR = cL = 1e9
    lim = 99
    abd = [0, 0]
    for c in [sc.pick, *G.path_points(sc)]:
        for _ in range(2):
            q, _, f = G.solve(1, c - G.frames(1, q)["H"] @ off, q, nR, iters=60)
        B = f["H"] @ X
        bc = f["wrist"] + f["H"] @ off
        up = B @ np.array([0, 1.0, 0])
        tl.append(math.degrees(math.acos(min(1, up[1]))))
        ql, _, fl = G.solve(-1, bc + B @ offL, ql, B @ nL, w=0.02, iters=60)
        cR = min(cR, capsule_clear(f, r, bc, B))
        cL = min(cL, capsule_clear(fl, r, bc, B))
        lim = min(lim, G.limit_margin(q, 90), G.limit_margin(ql, 90))
        abd = [max(abd[0], abs(q[1]) / D), max(abd[1], abs(ql[1]) / D)]
    return dict(
        seed=seed,
        r_mm=r * 1000,
        toe=toe,
        reach=[round(rR * 1000, 1), round(rL * 1000, 1)],
        pick_clear=[
            round(capsule_clear(fR, r, sc.pick, G.I3) * 1000, 1),
            round(capsule_clear(fL, r, sc.pick, G.I3) * 1000, 1),
        ],
        carry_clear=[round(cR * 1000, 1), round(cL * 1000, 1)],
        tilt_lift_end=round(tl[10], 1),
        tilt_mid=round(tl[23], 1),
        tilt_place=round(tl[-1], 1),
        lim=round(lim, 1),
        abd_max=[round(x) for x in abd],
    )


for spec in sys.argv[1:]:
    s, r, t = spec.split(":")
    print(json.dumps(run(int(s), float(r), float(t))), flush=True)
