"""Joint-torque reconstruction for counted humanoid bundles (lane S2 audit, read-only).

From 50 Hz link telemetry (pose, COM velocity, world angular velocity, rotation) and foot contact
intervals, it estimates per bundle:
  - the swing-hip pitch torque by Newton-Euler inverse dynamics of the swing leg (thigh, shin, foot;
    no external contact in swing), about the hip joint, projected on the pelvis lateral axis;
  - the swing-knee torque (shin + foot about the knee) as a plausibility check (drive only, <= 240);
  - the hip and ankle relative joint rates, which bound the damping-only stance drives
    (stance hip kd 15, stance ankle kd 6, GaitParamsV3 defaults).
Then it bounds the stance sums from the code (HumanoidGaitV3.Walk, default params):
  stance hip  <= 15 |w_hip| + min(260, |swing hip| + 40)
  stance ankle <= min(160, 6 |w_ankle|) + 60
Usage: python3 -I scripts/stage31_joint_torque_recon.py BUNDLE_DIR [BUNDLE_DIR ...]
(one JSON line per bundle; see docs/stage31/joint_torque_audit.md for the inputs and caveats)
"""

import csv
import json
import sys

G = (0.0, -9.81, 0.0)
# Builder (PhysHumanoidBuilderV3): mass, box size, COM offset in the link frame (collider centre).
LINKS = {
    "thigh": (7.5, (0.12, 0.37, 0.12), (0.0, 0.0, 0.0)),
    "shin": (3.1, (0.095, 0.35, 0.095), (0.0, -0.175, 0.0)),
    "foot": (0.9, (0.19, 0.075, 0.28), (0.0, -0.0375, 0.045)),
    "torso": (19.0, (0.34, 0.62, 0.20), (0.0, 0.0, 0.0)),
    "head": (4.5, (0.18, 0.22, 0.18), (0.0, 0.0, 0.0)),
    "upper": (1.8, (0.075, 0.30, 0.075), (0.0, 0.0, 0.0)),
    "forearm": (1.2, (0.065, 0.26, 0.065), (0.0, -0.13, 0.0)),
    "hand": (0.45, (0.075, 0.12, 0.09), (0.0, 0.0, 0.0)),
}
UPPER = [
    "pelvis",
    "torso",
    "head",
    "upper_arm_l",
    "upper_arm_r",
    "forearm_l",
    "forearm_r",
    "hand_l",
    "hand_r",
]
PELVIS_I = 0.4 * 25.0 * 0.17 * 0.17  # capsule of height 2r = a sphere, 25 kg
SWING_MARGIN_S = 0.02


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def qrot(q, v):
    x, y, z, w = q
    u = (x, y, z)
    t = scale(cross(u, v), 2.0)
    return add(add(v, scale(t, w)), cross(u, t))


def box_inertia(m, s):
    x, y, z = s
    return (m / 12 * (y * y + z * z), m / 12 * (x * x + z * z), m / 12 * (x * x + y * y))


def world_inertia_apply(q, diag, v):
    # I_w v = R diag(I) R^T v
    x, y, z, w = q
    qi = (-x, -y, -z, w)
    local = qrot(qi, v)
    return qrot(q, (local[0] * diag[0], local[1] * diag[1], local[2] * diag[2]))


def _rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def _jsonl(path):
    with open(path) as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load(bundle):
    act = {}
    for r in _rows(bundle + "/telemetry/actors.csv"):
        if r["actor_id"] != "humanoid":
            continue
        act.setdefault(r["part_id"], {})[round(float(r["t"]), 4)] = (
            (float(r["pose_x"]), float(r["pose_y"]), float(r["pose_z"])),
            (float(r["vx"]), float(r["vy"]), float(r["vz"])),
            (float(r["wx"]), float(r["wy"]), float(r["wz"])),
        )
    rot = {}
    for r in _rows(bundle + "/telemetry/rotations.csv"):
        if r["actor_id"] != "humanoid":
            continue
        rot.setdefault(r["part_id"], {})[round(float(r["t"]), 4)] = (
            float(r["qx"]),
            float(r["qy"]),
            float(r["qz"]),
            float(r["qw"]),
        )
    contacts = {"foot_l": [], "foot_r": []}
    open_at = {}
    for e in _jsonl(bundle + "/contacts.jsonl"):
        if e.get("type") != "contact":
            continue
        for side in ("a", "b"):
            if e.get("actor_" + side) == "humanoid" and e.get("part_" + side) in contacts:
                other = "b" if side == "a" else "a"
                if e.get("actor_" + other) == "humanoid":
                    continue
                key = (e["part_" + side], e.get("actor_" + other), e.get("part_" + other))
                if e["event"] == "begin":
                    open_at.setdefault(key, []).append(e["t"])
                elif e["event"] == "end" and open_at.get(key):
                    contacts[key[0]].append((open_at[key].pop(0), e["t"]))
    for key, starts in open_at.items():
        for t0 in starts:
            contacts[key[0]].append((t0, 1e9))
    return act, rot, contacts


def in_contact(intervals, t):
    return any(a - SWING_MARGIN_S <= t <= b + SWING_MARGIN_S for a, b in intervals)


def com(act, rot, part, t):
    if part == "pelvis":
        return act[part][t][0]
    name = part.split("_")[0]
    pose = act[part][t][0]
    return add(pose, qrot(rot[part][t], LINKS[name][2]))


def link_term(act, rot, p, t, t0, t1, about):
    """(c - about) x m (a - g) + I alpha + w x I w for one link (world frame)."""
    if p == "pelvis":
        m, diag = 25.0, (PELVIS_I, PELVIS_I, PELVIS_I)
    else:
        m, size, _ = LINKS[p.split("_")[0]]
        diag = box_inertia(m, size)
    c = com(act, rot, p, t)
    a = scale(sub(act[p][t1][1], act[p][t0][1]), 1.0 / (t1 - t0))
    w = act[p][t][2]
    alpha = scale(sub(act[p][t1][2], act[p][t0][2]), 1.0 / (t1 - t0))
    q = rot[p][t]
    ang = add(world_inertia_apply(q, diag, alpha), cross(w, world_inertia_apply(q, diag, w)))
    return add(cross(sub(c, about), scale(sub(a, G), m)), ang)


def analyse(bundle):
    act, rot, contacts = load(bundle)
    times = sorted(act["pelvis"].keys())
    times = [t for t in times if t >= 0.0]
    dt = 0.02
    steps = _jsonl(bundle + "/humanoid_steps.jsonl")
    moving = {round(s["t"], 2) for s in steps if s["speed_m_s"] > 0.2}
    stab = {}
    for s_ in steps:
        k = round(round(s_["t"] / 0.02) * 0.02, 2)
        stab[k] = max(stab.get(k, 0.0), s_["stabiliser_nm"])
    out = {"bundle": bundle, "swing_samples": 0, "moving_frames": 0, "stance_estimate_frames": 0}
    best = {
        "swing_hip": (0.0, None),
        "swing_knee": (0.0, None),
        "w_hip_stance": (0.0, None),
        "w_ankle_stance": (0.0, None),
        "w_hip_any": (0.0, None),
        "w_ankle_any": (0.0, None),
        "stance_hip_upper_est": (0.0, None),
    }
    out["stance_hip_upper_max_incl_stab"] = (0.0, None)

    def keep(key, val, t):
        if abs(val) > abs(best[key][0]):
            best[key] = (val, t)

    for i in range(1, len(times) - 1):
        t0, t, t1 = times[i - 1], times[i], times[i + 1]
        if abs((t1 - t0) - 2 * dt) > 1e-3:
            continue
        right = qrot(rot["pelvis"][t], (1.0, 0.0, 0.0))
        if round(t, 2) in moving:
            out["moving_frames"] += 1
        for leg in ("l", "r"):
            parts = ["thigh_" + leg, "shin_" + leg, "foot_" + leg]
            if any(t0 not in act[p] or t1 not in act[p] for p in parts):
                continue
            # joint rates (relative angular velocity on the joint axis)
            w_hip = dot(sub(act["thigh_" + leg][t][2], act["pelvis"][t][2]), right)
            shin_x = qrot(rot["shin_" + leg][t], (1.0, 0.0, 0.0))
            w_ank = dot(sub(act["foot_" + leg][t][2], act["shin_" + leg][t][2]), shin_x)
            keep("w_hip_any", w_hip, t)
            keep("w_ankle_any", w_ank, t)
            stance_now = in_contact(contacts["foot_" + leg], t)
            if stance_now:
                keep("w_hip_stance", w_hip, t)
                keep("w_ankle_stance", w_ank, t)
                continue
            if round(t, 2) not in moving:
                continue
            out["swing_samples"] += 1
            hip = act["thigh_" + leg][t][0]
            knee = act["shin_" + leg][t][0]
            tau_hip = (0.0, 0.0, 0.0)
            tau_knee = (0.0, 0.0, 0.0)
            for p in parts:
                name = p.split("_")[0]
                m, size, _ = LINKS[name]
                c = com(act, rot, p, t)
                a = scale(sub(act[p][t1][1], act[p][t0][1]), 1.0 / (t1 - t0))
                w = act[p][t][2]
                alpha = scale(sub(act[p][t1][2], act[p][t0][2]), 1.0 / (t1 - t0))
                diag = box_inertia(m, size)
                q = rot[p][t]
                ang = add(
                    world_inertia_apply(q, diag, alpha), cross(w, world_inertia_apply(q, diag, w))
                )
                f = scale(sub(a, G), m)
                tau_hip = add(tau_hip, add(cross(sub(c, hip), f), ang))
                if name != "thigh":
                    tau_knee = add(tau_knee, add(cross(sub(c, knee), f), ang))
            keep("swing_hip", dot(tau_hip, right), t)
            keep("swing_knee", dot(tau_knee, shin_x), t)
            other = "r" if leg == "l" else "l"
            if not in_contact(contacts["foot_" + other], t):
                continue
            if any(t0 not in act[p] or t1 not in act[p] for p in UPPER):
                continue
            mid = scale(add(act["thigh_l"][t][0], act["thigh_r"][t][0]), 0.5)
            up = (0.0, 0.0, 0.0)
            for p in UPPER:
                up = add(up, link_term(act, rot, p, t, t0, t1, mid))
            # thighs' torque on the pelvis about the hip axis = U - stabiliser; swing part = -S
            stance_on_pelvis = dot(up, right) + dot(tau_hip, right)
            out["stance_estimate_frames"] += 1
            keep("stance_hip_upper_est", stance_on_pelvis, t)
            hi = abs(stance_on_pelvis) + stab.get(round(t, 2), 80.0)
            if hi > out["stance_hip_upper_max_incl_stab"][0]:
                out["stance_hip_upper_max_incl_stab"] = (round(hi, 1), t)
    for k, (v, t) in best.items():
        out[k] = (round(v, 1), t)
    sh = abs(best["swing_hip"][0])
    out["stance_hip_bound_nm"] = round(15 * abs(best["w_hip_stance"][0]) + min(260.0, sh + 40.0), 1)
    out["stance_ankle_bound_nm"] = round(min(160.0, 6 * abs(best["w_ankle_stance"][0])) + 60.0, 1)
    return out


if __name__ == "__main__":
    for b in sys.argv[1:]:
        print(json.dumps(analyse(b)))
