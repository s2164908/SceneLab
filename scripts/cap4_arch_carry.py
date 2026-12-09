"""Capability 4 (lane S2): the "arch" carry, a low lift near the pick and the place, higher and further from the body
mid-transfer, with the centre grip, the capsule forearm and the follower 30 mm clear. For each seed's measured stance
it reports the box's distance to the torso, head, upper arms, forearms and furniture, the box tilt, and joint margins.
Uses scripts/cap4_grasp_model.py (same directory; project venv).

    .venv/bin/python scripts/cap4_arch_carry.py 11:0.06:0.12:0.46:0.3 22:0.06:0.12:0.46:0.8 33:0.06:0.12:0.46:2.5
        # seed:end_lift_m:mid_lift_m:mid_depth_m:holder_toe_deg
"""

import json
import math
import sys

import numpy as np

import cap4_grasp_model as G

H_HEAD = np.array([0.09, 0.11, 0.09])
C_HEAD = np.array([0, 0.40, 0])


def margins(p):
    deg = p / G.D
    return np.array(
        [
            min(deg[0] + 80, 75 - deg[0]),
            90 - abs(deg[1]),
            min(deg[2] + 130, 5 - deg[2]),
            100 - abs(deg[3]),
            90 - abs(deg[4]),
        ]
    )


def capsule_clear(f, c, b, r=0.0225):
    s = np.linspace(0, 0.26, 53)[:, None]
    pts = f["wrist"] - s * f["fdir"]
    return float(G.sdf_box(pts, c, b, G.BOX_H).min()) - r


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


def path(sc, end_lift, mid_lift, depth, k_end=8, k_mid=28):
    a = sc.pick + np.array([0, end_lift, 0])
    b = sc.place + np.array([0, end_lift, 0])
    pts = [sc.pick + (a - sc.pick) * i / k_end for i in range(1, k_end + 1)]
    for i in range(1, k_mid + 1):
        s = 0.5 - 0.5 * math.cos(math.pi * i / k_mid)
        bump = math.sin(math.pi * s)
        c = a + (b - a) * s
        c = c + np.array([0, (mid_lift - end_lift) * bump, 0])
        c[2] = c[2] + max(0.0, depth - c[2]) * bump
        pts.append(c)
    pts += [b + (sc.place - b) * i / k_end for i in range(1, k_end + 1)]
    return pts


def run(seed, end_lift, mid_lift, depth, toeL=0.0, fclear=0.03, toeR=0.0):
    sc = scene(seed)
    n = G.pad_normal(1, toeR)
    nL = G.pad_normal(-1, toeL)
    q0, _, f0, _ = G.grasp(1, sc, n, 0.0, 0.0)
    qL0, _, fL0, _ = G.grasp(-1, sc, nL, 0.0, 0.0)
    off = f0["H"].T @ (sc.pick - f0["wrist"])
    X = f0["H"].T
    offL = fL0["wrist"] - sc.pick + np.array([-fclear, 0, 0])
    pts = path(sc, end_lift, mid_lift, depth)
    q = q0.copy()
    ql = qL0.copy()
    mR = np.full(5, 99.0)
    mL = np.full(5, 99.0)
    d = {k: (1e9, 0) for k in ("torso", "head", "upper", "foreR", "foreL", "furn")}
    tmax = 0
    dev = 0
    tl = []
    for i, c in enumerate(pts):
        for _ in range(2):
            q, _res, f = G.solve(1, c - G.frames(1, q)["H"] @ off, q, n, iters=60)
        B = f["H"] @ X
        bc = f["wrist"] + f["H"] @ off
        dev = max(dev, np.linalg.norm(bc - c))
        ql, _, fl = G.solve(-1, bc + B @ offL, ql, B @ nL, w=0.02, iters=60)
        mR = np.minimum(mR, margins(q))
        mL = np.minimum(mL, margins(ql))
        u = B @ np.array([0, 1.0, 0])
        t = math.degrees(math.acos(min(1, u[1])))
        tmax = max(tmax, t)
        tl.append(round(t))
        vals = {
            "torso": G.obb_dist(np.zeros(3), G.I3, G.H_TORSO, bc, B, G.BOX_H),
            "head": G.obb_dist(C_HEAD, G.I3, H_HEAD, bc, B, G.BOX_H),
            "upper": min(
                G.obb_dist(f["sh"], f["R"], G.H_UPPER, bc, B, G.BOX_H),
                G.obb_dist(fl["sh"], fl["R"], G.H_UPPER, bc, B, G.BOX_H),
            ),
            "foreR": capsule_clear(f, bc, B),
            "foreL": capsule_clear(fl, bc, B),
        }
        if 4 <= i < len(pts) - 4:
            vals["furn"] = min(
                G.obb_dist(bc, B, G.BOX_H, sc.shelf[0], G.I3, sc.shelf[1]),
                G.obb_dist(bc, B, G.BOX_H, sc.table[0], G.I3, sc.table[1]),
            )
        for k, v in vals.items():
            if v < d[k][0]:
                d[k] = (v, i)
    return dict(
        seed=seed,
        toeR=toeR,
        end=end_lift,
        mid=mid_lift,
        depth=depth,
        toeL=toeL,
        box_dev_mm=round(dev * 1000),
        max_tilt=round(tmax),
        tilt_at=[tl[7], tl[22], tl[-9], tl[-1]],
        margin_min=[round(mR.min()), round(mL.min())],
        abd_wr=[[round(mR[1]), round(mR[4])], [round(mL[1]), round(mL[4])]],
        **{k: f"{v[0] * 1000:.0f}@{v[1]}" for k, v in d.items()},
        n=len(pts),
    )


if __name__ == "__main__":
    for spec in sys.argv[1:]:
        v = spec.split(":")
        print(
            json.dumps(
                run(
                    int(v[0]),
                    float(v[1]),
                    float(v[2]),
                    float(v[3]),
                    toeR=float(v[4]) if len(v) > 4 else 0.0,
                )
            ),
            flush=True,
        )
