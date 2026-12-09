"""Forearm and hand clearance to the held box in a capability-4 run, from the telemetry (lane S1).

Standard library only.  Reads ``<run>/telemetry/actors.csv`` and ``rotations.csv`` and prints, per
sampled frame, the smallest signed distance (mm, negative = overlap) from each forearm and each hand
collider to the box, and the forearm's roll about its own axis relative to the box's x axis.  Then,
for the right (holding) side, the quantities that fix the clearance for the whole carry: the wrist
in the box frame, the forearm's tilt toward the face, and the predicted worst clearance over every
roll, ``(x_wrist - h) - k * s_exit - r_d`` (docs/stage31/cap4_forearm_clearance.md).

Collider geometry is the builder's (PhysHumanoidBuilderV3): forearm box 0.065 x 0.26 x 0.065 m
hanging 0.13 m below its elbow origin, hand box 0.075 x 0.12 x 0.09 m centred on the wrist; the box
is a cube (``--box-half``, default 0.15 m).

Run:  python3 scripts/cap4_forearm_clearance.py <run dir> [--from 10.5] [--to 23.5] [--every 25]
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

Vec = tuple[float, float, float]
Quat = tuple[float, float, float, float]

HALF: dict[str, Vec] = {"forearm": (0.0325, 0.13, 0.0325), "hand": (0.0375, 0.06, 0.045)}
CENTRE: dict[str, Vec] = {"forearm": (0.0, -0.13, 0.0), "hand": (0.0, 0.0, 0.0)}
FOREARM_HALF_DIAGONAL = math.hypot(0.0325, 0.0325)


def rotate(q: Quat, v: Vec) -> Vec:
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (
        v[0] + w * tx + (y * tz - z * ty),
        v[1] + w * ty + (z * tx - x * tz),
        v[2] + w * tz + (x * ty - y * tx),
    )


def inverse(q: Quat) -> Quat:
    return (-q[0], -q[1], -q[2], q[3])


def box_sdf(p: Vec, half: float) -> float:
    q = [abs(c) - half for c in p]
    outside = math.sqrt(sum(max(c, 0.0) ** 2 for c in q))
    return outside + min(max(q), 0.0)


def surface_points(half: Vec, n: int = 13) -> list[Vec]:
    grid = [i / (n - 1) * 2 - 1 for i in range(n)]
    points: list[Vec] = []
    for axis in range(3):
        u, v = (k for k in range(3) if k != axis)
        for sign in (-1.0, 1.0):
            for a in grid:
                for b in grid:
                    p = [0.0, 0.0, 0.0]
                    p[axis], p[u], p[v] = sign * half[axis], a * half[u], b * half[v]
                    points.append((p[0], p[1], p[2]))
    return points


POINTS = {kind: surface_points(half) for kind, half in HALF.items()}


def in_box_frame(point: Vec, box_pos: Vec, box_rot: Quat) -> Vec:
    return rotate(
        inverse(box_rot), (point[0] - box_pos[0], point[1] - box_pos[1], point[2] - box_pos[2])
    )


def min_distance(
    kind: str, pos: Vec, rot: Quat, box_pos: Vec, box_rot: Quat, box_half: float
) -> float:
    best = math.inf
    cx, cy, cz = CENTRE[kind]
    for px, py, pz in POINTS[kind]:
        w = rotate(rot, (px + cx, py + cy, pz + cz))
        local = in_box_frame((pos[0] + w[0], pos[1] + w[1], pos[2] + w[2]), box_pos, box_rot)
        best = min(best, box_sdf(local, box_half))
    return best


def load(
    run: Path, t0: float, t1: float
) -> tuple[dict[float, dict[str, Vec]], dict[float, dict[str, Quat]]]:
    pos: dict[float, dict[str, Vec]] = defaultdict(dict)
    rot: dict[float, dict[str, Quat]] = defaultdict(dict)
    with open(run / "telemetry" / "actors.csv", newline="") as handle:
        for row in csv.DictReader(handle):
            t = float(row["t"])
            if t0 <= t <= t1:
                pos[t][f"{row['actor_id']}.{row['part_id']}"] = (
                    float(row["pose_x"]),
                    float(row["pose_y"]),
                    float(row["pose_z"]),
                )
    with open(run / "telemetry" / "rotations.csv", newline="") as handle:
        for row in csv.DictReader(handle):
            t = float(row["t"])
            if t0 <= t <= t1:
                rot[t][f"{row['actor_id']}.{row['part_id']}"] = (
                    float(row["qx"]),
                    float(row["qy"]),
                    float(row["qz"]),
                    float(row["qw"]),
                )
    return pos, rot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--from", dest="t0", type=float, default=10.5)
    parser.add_argument("--to", dest="t1", type=float, default=23.5)
    parser.add_argument("--every", type=int, default=25)
    parser.add_argument("--box", default="pick_box.body")
    parser.add_argument("--box-half", type=float, default=0.15)
    args = parser.parse_args()
    pos, rot = load(args.run, args.t0, args.t1)
    print("t (s) | forearm_r hand_r roll_r | forearm_l hand_l roll_l   (mm, mm, deg)")
    lowest = {"r": math.inf, "l": math.inf}
    for t in sorted(pos)[:: args.every]:
        if args.box not in pos[t]:
            continue
        box_pos, box_rot = pos[t][args.box], rot[t][args.box]
        cells = [f"{t:6.2f}"]
        for side in ("r", "l"):
            fore_pos, fore_rot = (
                pos[t][f"humanoid.forearm_{side}"],
                rot[t][f"humanoid.forearm_{side}"],
            )
            hand_pos, hand_rot = pos[t][f"humanoid.hand_{side}"], rot[t][f"humanoid.hand_{side}"]
            forearm = (
                min_distance("forearm", fore_pos, fore_rot, box_pos, box_rot, args.box_half) * 1000
            )
            hand = min_distance("hand", hand_pos, hand_rot, box_pos, box_rot, args.box_half) * 1000
            fx = rotate(inverse(box_rot), rotate(fore_rot, (1.0, 0.0, 0.0)))
            roll = (
                math.degrees(math.atan2(fx[2], fx[0]))
                if abs(fx[1]) < 0.9
                else math.degrees(math.atan2(fx[1], fx[0]))
            )
            lowest[side] = min(lowest[side], forearm)
            cells.append(f"{forearm:9.1f} {hand:6.1f} {roll:6.1f}")
        print(" | ".join(cells))
    print(
        f"smallest forearm clearance sampled: right {lowest['r']:.1f} mm, left {lowest['l']:.1f} mm"
    )
    # Right (holding) side: the box is rigid to the right hand, so wrist offset and tilt are fixed.
    t_mid = sorted(pos)[len(pos) // 2]
    box_pos, box_rot = pos[t_mid][args.box], rot[t_mid][args.box]
    wrist = in_box_frame(pos[t_mid]["humanoid.hand_r"], box_pos, box_rot)
    axis = rotate(inverse(box_rot), rotate(rot[t_mid]["humanoid.forearm_r"], (0.0, 1.0, 0.0)))
    k = -axis[0] / math.hypot(axis[1], axis[2]) if math.hypot(axis[1], axis[2]) > 1e-6 else 0.0
    s_exit = max(
        0.0, (args.box_half - wrist[2] * math.copysign(1.0, axis[2])) / max(abs(axis[2]), 1e-6)
    )
    predicted = (wrist[0] - args.box_half) - max(k, 0.0) * s_exit - FOREARM_HALF_DIAGONAL
    print(
        f"right wrist in the box frame at t = {t_mid:.2f}: ({wrist[0]:+.3f}, {wrist[1]:+.3f}, {wrist[2]:+.3f}) m; "
        f"forearm tilt toward the face k = {k:+.3f}; run along the face to the exit edge {s_exit:.3f} m; "
        f"predicted worst-roll clearance {predicted * 1000:+.1f} mm"
    )


if __name__ == "__main__":
    main()
