"""Offline model of the capability-4 two-hand grasp and carry (lane S2).

The arm kinematics are HumanoidArmKinematicsV3's, ported line by line: the torso frame is x right, y up,
z forward; the shoulder composition is Rx(pitch/2) * Rot((0, twist, abduction)) * Rx(pitch/2); the
wrist rolls the hand about the forearm.  The colliders are PhysHumanoidBuilderV3's: upper-arm box
centred on the shoulder, forearm box ending at the wrist, hand box centred on the wrist (x = pad
normal), and the scene is the canonical cap-4 task (0.30 m box on the shelf at x = -0.24, table at
x = +0.24, humanoid at the origin facing +z).  Distances between boxes are by dense surface sampling
(3 mm) against an exact box distance.

It answers, for a grasp design: can both hands reach it within the joint limits, how far are the
forearms and upper arms from the box at every wrist roll and along the whole carry, and how much is
the box tilted when it reaches the table (the arm has five joints, so the holding hand's rotation
about its pad normal is not controlled and the box, joined to it, turns with it).

    .venv/bin/python scripts/cap4_grasp_model.py --table           # the numbers in cap4_grasp_geometry_senior.md
    .venv/bin/python scripts/cap4_grasp_model.py --dx 0.01 --zoff -0.18 --yoff -0.02 --toe-r 2
    .venv/bin/python scripts/cap4_grasp_model.py --fk-right "pitch 3.2 abduction -90 elbow -78.4 twist 44.8 wrist 87.9"

Needs numpy (the project venv).  About 10-40 s per design.
"""

from __future__ import annotations

import argparse
import json
import math

import numpy as np

D = math.pi / 180

# ---- body (PhysHumanoidBuilderV3, HumanoidArmKinematicsV3)
UPPER, FORE = 0.30, 0.26
SH_HALF, SH_UP = 0.21, 0.26
PITCH, ELBOW = (-80.0, 75.0), (-130.0, 5.0)
TWIST, WRIST = 100.0, 90.0
WRIST_SIGN = -1.0
H_UPPER = np.array([0.0375, 0.15, 0.0375])
H_FORE = np.array([0.0325, 0.13, 0.0325])
H_HAND = np.array([0.0375, 0.06, 0.045])
H_TORSO = np.array([0.17, 0.31, 0.10])
BOX_H = np.array([0.15, 0.15, 0.15])
I3 = np.eye(3)

# ---- scene: canonical cap-4 task, torso frame (measured torso centre in stage31-cap4-clearance-r1 seed 11)
TORSO_W = np.array([-0.012739, 1.093959, 0.999457])
PICK_W = np.array([-0.244146, 1.2, 1.380503])
PLACE_W = np.array([0.24, 1.15, 1.38])
SHELF_W = (np.array([-0.24, 0.525, 1.38]), np.array([0.17, 0.525, 0.16]))
TABLE_W = (np.array([0.24, 0.5, 1.38]), np.array([0.25, 0.5, 0.16]))


class Scene:
    def __init__(self, dx: float = 0.0):
        shift = TORSO_W + np.array([dx, 0.0, 0.0])
        self.pick = PICK_W - shift
        self.place = PLACE_W - shift
        self.shelf = (SHELF_W[0] - shift, SHELF_W[1])
        self.table = (TABLE_W[0] - shift, TABLE_W[1])


# ---- kinematics
def rot(axis, ang):
    a = np.asarray(axis, float)
    n = np.linalg.norm(a)
    if n < 1e-12 or abs(ang) < 1e-15:
        return np.eye(3)
    a = a / n
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * k + (1 - math.cos(ang)) * k @ k


def frames(side, p):
    """p = (pitch, abduction, elbow, twist, wrist) in rad; side -1 left, +1 right."""
    half = rot([1, 0, 0], p[0] * 0.5)
    swing = np.array([0.0, p[3], p[1]])
    shoulder = half @ rot(swing, np.linalg.norm(swing)) @ half
    sh = np.array([side * SH_HALF, SH_UP, 0.0])
    upper = shoulder @ np.array([0, -1.0, 0])
    forearm = rot(shoulder @ np.array([1.0, 0, 0]), p[2]) @ shoulder
    fdir = forearm @ np.array([0, -1.0, 0])
    elbow = sh + upper * UPPER
    wrist = elbow + fdir * FORE
    hand = rot(fdir, WRIST_SIGN * p[4]) @ forearm
    return dict(
        R=shoulder, F=forearm, H=hand, sh=sh, elbow=elbow, wrist=wrist, pad=hand[:, 0], fdir=fdir
    )


def clamp(p, abd):
    lo = np.array([PITCH[0], -abd, ELBOW[0], -TWIST, -WRIST]) * D
    hi = np.array([PITCH[1], abd, ELBOW[1], TWIST, WRIST]) * D
    return np.minimum(np.maximum(p, lo), hi)


def limit_margin(p, abd):
    lo = np.array([PITCH[0], -abd, ELBOW[0], -TWIST, -WRIST])
    hi = np.array([PITCH[1], abd, ELBOW[1], TWIST, WRIST])
    deg = p / D
    return float(np.min(np.minimum(deg - lo, hi - deg)))


def solve(side, target, seed, pad_t, w=0.3, abd=90.0, iters=100):
    """Damped Gauss-Newton as in HumanoidArmKinematicsV3.Solve, but the pad residual has all three
    components against whichever of +pad_t / -pad_t is nearer (the C# residual uses y and z only, so
    the x-mirrored normal also fits, which turns a toe-in into a toe-out)."""
    pad_t = np.asarray(pad_t, float)

    def res(q):
        f = frames(side, q)
        t = pad_t if f["pad"] @ pad_t >= 0 else -pad_t
        return np.concatenate([target - f["wrist"], (f["pad"] - t) * w])

    p = clamp(np.asarray(seed, float), abd)
    for _ in range(iters):
        r = res(p)
        if r[:3] @ r[:3] < 1e-10 and r[3:] @ r[3:] < 1e-8:
            break
        jac = np.zeros((6, 5))
        for c in range(5):
            q = p.copy()
            q[c] += 1e-4
            jac[:, c] = (res(q) - r) / 1e-4
        d = np.linalg.solve(jac.T @ jac + 1e-3 * np.eye(5), -jac.T @ r)
        m = np.max(np.abs(d))
        p = clamp(p + d * (0.3 / m if m > 0.3 else 1.0), abd)
    f = frames(side, p)
    return p, float(np.linalg.norm(f["wrist"] - target)), f


SEEDS = [
    np.array(s) * D
    for s in [
        (-25, -45, -70, 5, -45),
        (-35, -25, -65, -15, -20),
        (-10, -80, -70, 40, 80),
        (-40, 40, -90, 20, 0),
        (-20, -65, -60, 20, 30),
        (-30, -55, -80, -10, -30),
    ]
]


def ik(side, target, n, abd=90.0, warm=None):
    best = None
    seeds = ([warm] if warm is not None else []) + [s * np.array([1, side, 1, 1, 1]) for s in SEEDS]
    for seed in seeds:
        p, res, f = solve(side, target, seed, n, abd=abd)
        pe = float(np.linalg.norm(np.cross(f["pad"], n)))
        lim = limit_margin(p, abd)
        score = res + 0.05 * pe - 0.0005 * min(lim, 25)
        if best is None or score < best[0]:
            best = (score, p, res, f, lim)
    return best[1:]


# ---- geometry
_GRIDS: dict = {}


def grid(half, step=0.003):
    key = tuple(np.round(half, 5))
    if key not in _GRIDS:
        pts = []
        for axis in range(3):
            u, v = [k for k in range(3) if k != axis]
            gu = np.linspace(-half[u], half[u], max(2, math.ceil(2 * half[u] / step) + 1))
            gv = np.linspace(-half[v], half[v], max(2, math.ceil(2 * half[v] / step) + 1))
            uu, vv = np.meshgrid(gu, gv)
            for s in (-1, 1):
                pp = np.zeros((uu.size, 3))
                pp[:, axis], pp[:, u], pp[:, v] = s * half[axis], uu.ravel(), vv.ravel()
                pts.append(pp)
        _GRIDS[key] = np.vstack(pts)
    return _GRIDS[key]


def sdf_box(points, centre, rb, half):
    q = np.abs((points - centre) @ rb) - half
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(np.max(q, axis=1), 0)


def obb_dist(ca, ra, ha, cb, rb, hb):
    pa = grid(ha) @ ra.T + ca
    pb = grid(hb) @ rb.T + cb
    return float(min(sdf_box(pa, cb, rb, hb).min(), sdf_box(pb, ca, ra, ha).min()))


def forearm_obb(f, roll=None):
    """The forearm box; with ``roll`` (rad) the forearm turned to that wrist angle with the hand held fixed."""
    frame = f["F"] if roll is None else rot(f["fdir"], -WRIST_SIGN * roll) @ f["H"]
    return f["wrist"] - 0.13 * f["fdir"], frame, H_FORE


def worst_roll(f, c, rb=I3):
    return min(obb_dist(*forearm_obb(f, r * D), c, rb, BOX_H) for r in range(-90, 91, 5))


def rotvec(m):
    c = max(-1.0, min(1.0, (np.trace(m) - 1) / 2))
    ang = math.acos(c)
    if ang < 1e-9:
        return np.zeros(3)
    v = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]])
    return v / (2 * math.sin(ang)) * ang


def pad_normal(side, toe_deg, tilt_deg=0.0):
    """Pad normal with a toe-in (fingertip end toward the box) and a tilt (+ = upper edge toward the box)."""
    th, ph = toe_deg * D, tilt_deg * side * D
    return np.array([math.cos(th) * math.cos(ph), math.sin(ph), side * math.sin(th) * math.cos(ph)])


def pad_obb(f, side, pad):
    inward = -side * f["H"][:, 0] * np.sign(f["H"][0, 0] if abs(f["H"][0, 0]) > 1e-6 else 1.0)
    return f["wrist"] + inward * (0.0375 + pad / 2), f["H"], np.array([pad / 2, 0.06, 0.045])


def touch(f, side, pad, c):
    d = obb_dist(f["wrist"], f["H"], H_HAND, c, I3, BOX_H)
    return min(d, obb_dist(*pad_obb(f, side, pad), c, I3, BOX_H)) if pad > 0 else d


def grasp(side, scene, n, zoff, yoff, pad=0.0, abd=90.0):
    """The hand at (zoff, yoff) from the box centre, pad normal n, moved in x until it just touches the box."""
    lat = 0.15 + pad + 0.0375 * abs(n[0]) + 0.06 * abs(n[2])
    warm = None
    for _ in range(8):
        p, res, f, _lim = ik(side, scene.pick + np.array([side * lat, yoff, zoff]), n, abd, warm)
        warm = p
        d = touch(f, side, pad, scene.pick)
        if abs(d) < 0.0005 or res > 0.01:
            break
        lat -= d
    return p, res, f, d


def path_points(scene):
    a, b = scene.pick + np.array([0, 0.2, 0]), scene.place + np.array([0, 0.2, 0])
    pts = [scene.pick + np.array([0, 0.02 * k, 0]) for k in range(1, 11)]
    pts += [a + (b - a) * (0.5 - 0.5 * math.cos(math.pi * k / 24)) for k in range(1, 25)]
    return pts + [b + (scene.place - b) * k / 10 for k in range(1, 11)]


def evaluate(
    dx=0.0, zoff=-0.18, yoff=-0.02, toe_r=0.0, toe_l=0.0, tilt_r=0.0, tilt_l=0.0, pad=0.0, abd=90.0
):
    sc = Scene(dx)
    n_r, n_l = pad_normal(1, toe_r, tilt_r), pad_normal(-1, toe_l, tilt_l)
    q_r, res_r, f_r, _ = grasp(1, sc, n_r, zoff, yoff, pad, abd)
    q_l, res_l, f_l, _ = grasp(-1, sc, n_l, zoff, yoff, pad, abd)
    out = dict(
        dx=dx,
        zoff=zoff,
        yoff=yoff,
        toe_r=toe_r,
        tilt_r=tilt_r,
        pad_mm=pad * 1000,
        reach_mm=[round(res_r * 1000, 1), round(res_l * 1000, 1)],
        pick_deg_r=np.round(q_r / D, 1).tolist(),
        pick_deg_l=np.round(q_l / D, 1).tolist(),
    )
    if max(res_r, res_l) > 0.005:
        return out
    out["worst_roll_mm"] = [
        round(worst_roll(f_r, sc.pick) * 1000, 1),
        round(worst_roll(f_l, sc.pick) * 1000, 1),
    ]
    # the carry: the box is joined to the right hand (offset fixed at the grasp), the left hand follows 4 mm clear
    off_r = f_r["H"].T @ (sc.pick - f_r["wrist"])
    box_in_hand = f_r["H"].T
    off_l = f_l["wrist"] - sc.pick + np.array([-0.004, 0, 0])
    q, ql = q_r.copy(), q_l.copy()
    clear_r = clear_l = arm_shelf = arm_table = torso_box = 1e9
    lim_min, abd_max, box_err = 99.0, [abs(q_r[1]), abs(q_l[1])], 0.0
    for c in [sc.pick, *path_points(sc)]:
        for _ in range(2):
            q, _, f = solve(1, c - frames(1, q)["H"] @ off_r, q, n_r, abd=abd, iters=60)
        box_r = f["H"] @ box_in_hand
        bc = f["wrist"] + f["H"] @ off_r
        box_err = max(box_err, float(np.linalg.norm(bc - c)))
        ql, _, fl = solve(-1, bc + box_r @ off_l, ql, box_r @ n_l, w=0.02, abd=abd, iters=60)
        lim_min = min(lim_min, limit_margin(q, abd), limit_margin(ql, abd))
        abd_max = [max(abd_max[0], abs(q[1])), max(abd_max[1], abs(ql[1]))]
        clear_r = min(clear_r, obb_dist(*forearm_obb(f), bc, box_r, BOX_H))
        clear_l = min(clear_l, obb_dist(*forearm_obb(fl), bc, box_r, BOX_H))
        torso_box = min(torso_box, obb_dist(np.zeros(3), I3, H_TORSO, bc, box_r, BOX_H))
        for ff in (f, fl):
            for link in (
                forearm_obb(ff),
                (ff["wrist"], ff["H"], H_HAND),
                (ff["sh"], ff["R"], H_UPPER),
            ):
                arm_shelf = min(arm_shelf, obb_dist(*link, sc.shelf[0], I3, sc.shelf[1]))
                arm_table = min(arm_table, obb_dist(*link, sc.table[0], I3, sc.table[1]))
    rv = rotvec(box_r)
    up, fw = box_r @ np.array([0, 1.0, 0]), box_r @ np.array([0, 0, 1.0])
    out.update(
        place_tilt_about_pad_deg=round(float(rv @ n_r) / D, 1),
        place_tilt_deg=round(math.degrees(math.acos(min(1.0, up[1]))), 1),
        place_yaw_deg=round(math.degrees(math.atan2(fw[0], fw[2])), 1),
        carry_forearm_clear_mm=[round(clear_r * 1000, 1), round(clear_l * 1000, 1)],
        arm_shelf_mm=round(arm_shelf * 1000, 1),
        arm_table_mm=round(arm_table * 1000, 1),
        torso_box_mm=round(torso_box * 1000, 1),
        joint_limit_margin_deg=round(lim_min, 1),
        abduction_max_deg=[round(abd_max[0] / D), round(abd_max[1] / D)],
        box_path_dev_mm=round(box_err * 1000, 1),
        place_deg_r=np.round(q / D, 1).tolist(),
    )
    return out


TABLE = [
    dict(label="old grasp (int 81): toe 0, centre", dx=0.0, zoff=0.0, yoff=0.0),
    dict(label="int 95: toe-in 25 both hands", dx=0.0, zoff=0.0, yoff=0.0, toe_r=25.0, toe_l=25.0),
    dict(
        label="toe 20 + top-in tilt 40",
        dx=0.0,
        zoff=-0.09,
        yoff=0.03,
        toe_r=20.0,
        toe_l=20.0,
        tilt_r=40.0,
        tilt_l=40.0,
    ),
    dict(label="palm pad 25 mm, stance +31 mm", dx=0.031, zoff=-0.12, yoff=0.005, pad=0.025),
    dict(label="REAR-EDGE grip (recommended)", dx=0.0, zoff=-0.18, yoff=-0.02),
    dict(label="rear-edge, stance +15 mm, no comp.", dx=0.015, zoff=-0.18, yoff=-0.02),
    dict(label="rear-edge, stance +15 mm, toe_r +3", dx=0.015, zoff=-0.18, yoff=-0.02, toe_r=3.0),
    dict(label="rear-edge, stance -30 mm, no comp.", dx=-0.03, zoff=-0.18, yoff=-0.02),
    dict(label="rear-edge, stance -30 mm, toe_r -6", dx=-0.03, zoff=-0.18, yoff=-0.02, toe_r=-6.0),
    dict(label="rear-edge, stance +30 mm, toe_r +6.5", dx=0.03, zoff=-0.18, yoff=-0.02, toe_r=6.5),
    dict(label="rear-edge, wrist 15 mm forward", dx=0.0, zoff=-0.165, yoff=-0.02),
    dict(label="rear-edge, wrist 15 mm back", dx=0.0, zoff=-0.195, yoff=-0.02),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", action="store_true")
    ap.add_argument(
        "--fk-right",
        help='a logged pose, e.g. "pitch 3.2 abduction -90 elbow -78.4 twist 44.8 wrist 87.9"',
    )
    for name, default in (
        ("dx", 0.0),
        ("zoff", -0.18),
        ("yoff", -0.02),
        ("toe-r", 0.0),
        ("toe-l", 0.0),
        ("tilt-r", 0.0),
        ("tilt-l", 0.0),
        ("pad", 0.0),
        ("abd", 90.0),
    ):
        ap.add_argument("--" + name, type=float, default=default)
    a = ap.parse_args()
    if a.fk_right:
        v = a.fk_right.split()
        pose = dict(zip(v[::2], map(float, v[1::2]), strict=True))
        p = (
            np.array(
                [pose["pitch"], pose["abduction"], pose["elbow"], pose["twist"], pose["wrist"]]
            )
            * D
        )
        f = frames(1, p)
        print(
            json.dumps(
                dict(
                    wrist=np.round(f["wrist"], 3).tolist(),
                    pad_normal=np.round(f["pad"], 3).tolist(),
                    forearm_dir=np.round(f["fdir"], 3).tolist(),
                )
            )
        )
        return
    rows = (
        TABLE
        if a.table
        else [
            dict(
                label="cli",
                dx=a.dx,
                zoff=a.zoff,
                yoff=a.yoff,
                toe_r=a.toe_r,
                toe_l=a.toe_l,
                tilt_r=a.tilt_r,
                tilt_l=a.tilt_l,
                pad=a.pad,
                abd=a.abd,
            )
        ]
    )
    for row in rows:
        kw = {k: v for k, v in row.items() if k != "label"}
        print(json.dumps(dict(label=row["label"], **evaluate(**kw))), flush=True)


if __name__ == "__main__":
    main()
