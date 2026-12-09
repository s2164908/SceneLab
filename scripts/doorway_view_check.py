"""Predict a fixed camera's seen share from geometry alone (lane B, 23 Oct 2026; operator item 5).

The required-view rule's RV-1 measures, on the label mask, the share of a fixed camera's aimed-at region that the camera
sees (``docs/stage3/required_view_gate_proposal.md``). This script predicts that share without Unity: it places the camera
with the capture profile's own rule (``contracts.v2.capture.capture_profile``, from the GoalSpec alone), samples the aimed-at
region on a grid, and casts a ray from the camera to each sample through the shell's walls (every room edge, minus its
openings' spans between sill and head). Furniture is not modelled, so the prediction is an upper bound on the measured share;
on the reference apartment it reproduces the measured 0.500 of ``doorway_fixed`` exactly.

    uv run --frozen python scripts/doorway_view_check.py [--goal GOAL.json] [--scene SCENE.json] [--door-width M]
        [--door-offset M] [--door-height M] [--goal-dz M] [--camera doorway_fixed|room_fixed|heldout]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from scenelab.contracts.v2.capture import FixedCamera, capture_profile
from scenelab.contracts.v2.goal import GoalSpec

REFERENCE = Path("catalogue/apartment_v1/reference")


def walls(
    scene: dict[str, Any],
) -> list[tuple[np.ndarray, np.ndarray, list[tuple[float, float, float, float]]]]:
    """Every room edge once: (a, b, openings as (centre offset along a->b, width, sill, head))."""
    shell = scene["shell"]
    edges: dict[
        tuple[tuple[float, float], tuple[float, float]], list[tuple[float, float, float, float]]
    ] = {}
    ends: dict[tuple[tuple[float, float], tuple[float, float]], tuple[np.ndarray, np.ndarray]] = {}
    for room_id, room in shell["rooms"].items():
        poly = [(p["x"], p["z"]) for p in room["polygon"]]
        for i, a in enumerate(poly):
            b = poly[(i + 1) % len(poly)]
            key = (min(a, b), max(a, b))
            ends.setdefault(key, (np.array(a, float), np.array(b, float)))
            edges.setdefault(key, [])
            for op in shell.get("openings", {}).values():
                ref = op["wall_ref"]
                if ref["room_id"] == room_id and ref["edge"] == i:
                    # offset is measured from this room's edge start; re-express it along the stored a->b direction
                    length = float(np.hypot(b[0] - a[0], b[1] - a[1]))
                    off = (
                        ref["offset_m"]
                        if np.allclose(ends[key][0], a)
                        else length - ref["offset_m"]
                    )
                    edges[key].append(
                        (
                            off,
                            op["width_m"],
                            op.get("sill_m", 0.0),
                            op["height_m"] + op.get("sill_m", 0.0),
                        )
                    )
    return [(ends[k][0], ends[k][1], ops) for k, ops in edges.items()]


def seen_share(
    goal: GoalSpec, scene: dict[str, Any], camera: str, wall_h: float = 2.6, n: int = 41
) -> float:
    profile = capture_profile(goal)
    cam = (
        profile.heldout_camera if camera == "heldout" else profile.cameras[camera]
    )  # heldout: the stream-B camera's mirror
    assert isinstance(cam, FixedCamera)
    eye = np.array([cam.position.x, cam.position.y, cam.position.z], float)
    robot = goal.robot_obligation().params
    look = np.array([cam.look_at.x, cam.look_at.z])
    regions = {"start": robot.start_region, "goal": robot.goal_region}
    name = min(
        regions,
        key=lambda k: float(
            np.hypot(
                *(
                    np.array(
                        [
                            (regions[k].min_x + regions[k].max_x) / 2,
                            (regions[k].min_z + regions[k].max_z) / 2,
                        ]
                    )
                    - look
                )
            )
        ),
    )
    r = regions[name]
    xs, zs = np.linspace(r.min_x, r.max_x, n), np.linspace(r.min_z, r.max_z, n)
    blocked = 0
    total = 0
    ws = walls(scene)
    for x in xs:
        for z in zs:
            total += 1
            p = np.array([x, 0.0, z])
            for a, b, ops in ws:
                hit = _crossing(eye, p, a, b)
                if hit is None:
                    continue
                s, along = hit  # s: fraction along eye->p; along: metres from a along the wall
                y = eye[1] + s * (p[1] - eye[1])
                if y >= wall_h:
                    continue
                open_here = any(
                    abs(along - off) <= w / 2 and sill <= y <= head for off, w, sill, head in ops
                )
                if not open_here:
                    blocked += 1
                    break
    return 1 - blocked / total


def _crossing(
    eye: np.ndarray, p: np.ndarray, a: np.ndarray, b: np.ndarray
) -> tuple[float, float] | None:
    """Where the top-view segment eye->p crosses wall a->b (strictly inside both), as (fraction along eye->p, metres
    along the wall from a)."""
    e, q = eye[[0, 2]], p[[0, 2]]
    d1, d2 = q - e, b - a
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-12:
        return None
    w = a - e
    s = (w[0] * d2[1] - w[1] * d2[0]) / den
    t = (w[0] * d1[1] - w[1] * d1[0]) / den
    if 1e-9 < s < 1 - 1e-9 and -1e-9 <= t <= 1 + 1e-9:
        return float(s), float(t * np.hypot(*d2))
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--goal", type=Path, default=REFERENCE / "goal.json")
    parser.add_argument("--scene", type=Path, default=REFERENCE / "scene.json")
    parser.add_argument("--camera", default="doorway_fixed")
    parser.add_argument("--door", default="door_living")
    parser.add_argument("--door-width", type=float)
    parser.add_argument("--door-offset", type=float)
    parser.add_argument("--door-height", type=float, help="the opening's head height (m)")
    parser.add_argument(
        "--goal-dz", type=float, default=0.0, help="shift the goal region along z (m)"
    )
    args = parser.parse_args(argv)
    goal_doc = json.loads(args.goal.read_text(encoding="utf-8"))
    scene = json.loads(args.scene.read_text(encoding="utf-8"))
    if args.door_width is not None:
        scene["shell"]["openings"][args.door]["width_m"] = args.door_width
    if args.door_height is not None:
        scene["shell"]["openings"][args.door]["height_m"] = args.door_height
    if args.door_offset is not None:
        scene["shell"]["openings"][args.door]["wall_ref"]["offset_m"] = args.door_offset
    if args.goal_dz:
        for ob in goal_doc["obligations"]:
            if ob["id"] == "OB-ROBOT":
                ob["params"]["goal_region"]["min_z"] += args.goal_dz
                ob["params"]["goal_region"]["max_z"] += args.goal_dz
    goal = GoalSpec.model_validate(goal_doc)
    print(f"{args.camera}: predicted seen share {seen_share(goal, scene, args.camera):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
