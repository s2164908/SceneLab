#!/usr/bin/env python3
"""Write the DEC-82 calibration jobs (classes A and B) from the reference scenes of capabilities 2 and 4.

Not counted runs. Each job is a normal V3 job (so it goes through ``unity_v3_suite.py`` and the real
episode pipeline), capability 3 (no manipulation driver; the perturbation moves only the actor) with
the actor idle: a Jackal on a held arm pose, a humanoid in stand mode.

* class A, declared resting: the Jackal's wheels on the ground and the humanoid's feet on the floor.
  Dynamic props (0.4 kg boxes) fall asleep in built scenes and then report nothing (Unity's default
  sleep threshold, DEC-82 finding), so a box at rest is not measured per step: its floor is
  m g dt = 0.0196 N s, as the t = 0 rows show.
* class B, near touch, on awake bodies with an exact vertical gap (2 -> 13.7 mm over seeds 1..10): a
  plate under the Jackal chassis, a plate above the humanoid's head. A kinematic body inside the
  contact offset of an awake one makes a speculative pair with no load. The actor's horizontal
  jitter does not change a vertical gap; the real gap is read from the telemetry afterwards. Humanoid
  scene v2 (r2): a block behind the pelvis at the horizontal gap of the seed's own start jitter, and the
  furniture moved 0.8 m back (r1's pelvis rested on the table in 7 of 10 seeds). Seeds 11..20 repeat the
  gap sweep of 1..10.

Usage: stage31_calibration_jobs.py OUT_DIR [--seeds 1..10]
"""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.plan import candidate_id
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.task_sets import load_task_set

FAMILIES = {"jackal": "s31-c2", "humanoid": "s31-c4"}
BOX_KG = 0.4


def _task(task_id: str):
    for name in ("C", "D"):
        task_set = load_task_set(repo_root() / "benchmarks" / "stage31" / f"{name}.json")
        for spec in task_set.tasks:
            if spec.task_id == task_id:
                return spec.to_task()
    raise KeyError(task_id)


def _add(
    scene: dict[str, Any],
    body_id: str,
    kind: str,
    centre: tuple[float, float, float],
    size: tuple[float, float, float],
    mass: float,
    part_id: str,
) -> None:
    scene["bodies"].append(
        {
            "body_id": body_id,
            "body_kind": kind,
            "colliders": [
                {
                    "is_trigger": False,
                    "kind": "box",
                    "provides_contacts": True,
                    "size_m": list(size),
                }
            ],
            "mass_kg": mass,
            "pose": {"position": {"x": centre[0], "y": centre[1], "z": centre[2]}, "yaw_deg": 0.0},
            "switches_to_kinematic": False,
            "transform_written_after_start": False,
        }
    )
    scene["part_collisions"].append(
        {
            "body_id": body_id,
            "detection": "Discrete",
            "material_id": "wood",
            "part_id": part_id,
            "provides_contacts": True,
        }
    )
    scene["part_materials"].append(
        {"body_id": body_id, "mass_kg": mass, "material_id": "wood", "part_id": part_id}
    )


def _gap_m(seed: int) -> float:
    """The near-touch gap of this seed: 2 -> 13.7 mm over seeds 1..10, sweeping the 0.01 m contact
    offset; seeds 11..20 repeat the sweep (n = 20, E's ask of 30 Oct: fresh actor jitter each time). The gap is vertical, so the horizontal jitter of the actor (capability 3: up to 5 cm)
    does not change it."""
    return 0.002 + 0.0013 * ((seed - 1) % 10)


# The Jackal chassis box bottom is at y = 0.0635 m (link origin height, build manifest
# chassis_collider_centre_above_origin_m 0.092 and half height 0.092), its wheels stand on the ground
# at |x| = 0.17 m. A plate 0.12 m wide under the chassis, top at 0.0635 - gap: a no-load speculative
# pair chassis x plate for the awake articulation (class B).
CHASSIS_BOTTOM_Y = 0.0635
# The humanoid's head box top when it stands settled: head pose y 1.4937 m + half height 0.11 m
# (build manifest and telemetry of the stand-mode trial run). A plate above it at head top + gap (class B).
HEAD_TOP_Y = 1.6037
# config/stage31_perturbations.json, capability 3: the actor only (props and fixtures 0).
ACTOR_LATERAL_M = 0.05
ACTOR_ALONG_M = 0.05


def _jackal(scene: dict[str, Any], seed: int) -> None:
    top = CHASSIS_BOTTOM_Y - _gap_m(seed)
    _add(
        scene,
        "under_plate",
        "static",
        (0.0, top / 2, 0.0),
        (0.12, top, 0.30),
        20.0,
        "furniture_top",
    )


def _splitmix_draws(seed: int, label: str) -> tuple[float, float]:
    """The (lateral, along) unit draws in [-1, 1] that EpisodePerturbationV3 makes for entity `label`
    (SplitMix64 on the seed xor the FNV-1a hash of the id), so the actor's start offset is known here.
    Checked against the receipts of calibration r1 (humanoid seeds 1..4, to 1e-8 m)."""
    mask = (1 << 64) - 1
    state = (seed & mask) ^ 0x9E3779B97F4A7C15
    fnv = 14695981039346656037
    for character in label:
        fnv = ((fnv ^ ord(character)) * 1099511628211) & mask
    state ^= fnv
    draws = []
    for _ in range(2):
        state = (state + 0x9E3779B97F4A7C15) & mask
        value = state
        value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & mask
        value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & mask
        value ^= value >> 31
        draws.append((value >> 11) * (1.0 / 9007199254740992.0) * 2.0 - 1.0)
    return draws[0], draws[1]


# The humanoid's pelvis is a sphere (capsule of height 0.34 m = two radii, radius 0.17 m) centred at
# y 0.874 m; it creeps forward (+z) by 3-5 cm over the 30 s of stand mode, away from a wall behind it.
PELVIS_RADIUS_M = 0.17
PELVIS_CENTRE_Y = 0.874
# The reference scene's table, shelf and pick box stand 0.2 m in front of the humanoid: its pelvis (r1
# seeds 3, 4, 5, 7, 9, 10) and feet (begin rows at t = 0) touched them. They move back by this much, as a
# group (the box keeps resting on its shelf), so the only near-touch partners are the two plates.
FURNITURE_SHIFT_Z_M = 0.8


def _humanoid(scene: dict[str, Any], seed: int) -> None:
    # +2 mm: with the plate 1.7 mm over the computed top the head's tilt (about 1 degree over 30 s) raised
    # a corner into the plate and the contact carried 0.9 N s per step (seed-1 trial): a pinned head is
    # not a no-load pair.
    bottom = HEAD_TOP_Y + 0.002 + _gap_m(seed)
    _add(
        scene,
        "head_plate",
        "static",
        (0.0, bottom + 0.01, 1.0),
        (0.80, 0.02, 0.80),
        20.0,
        "furniture_top",
    )
    for body in scene["bodies"]:
        if body["body_id"] in ("table", "shelf", "pick_box"):
            body["pose"]["position"]["z"] += FURNITURE_SHIFT_Z_M
    # The pelvis plate: a wall behind the pelvis (the pelvis creeps away from it, the gap only grows),
    # at the exact horizontal gap of the pelvis start, whose jitter is the seed's own draw. A thin block
    # at pelvis height only, so no other link is near it (torso back face is 0.07 m in front of the
    # pelvis back, the thighs are narrower).
    lateral, along = _splitmix_draws(seed, "humanoid")
    start_x = 0.0 + lateral * ACTOR_LATERAL_M
    start_z = 1.0 + along * ACTOR_ALONG_M
    wall_front_z = start_z - PELVIS_RADIUS_M - _gap_m(seed)
    thickness = 0.04
    _add(
        scene,
        "pelvis_plate",
        "static",
        (start_x, PELVIS_CENTRE_Y, wall_front_z - thickness / 2),
        (0.24, 0.10, thickness),
        20.0,
        "furniture_top",
    )


def build_job(family: str, seed: int) -> dict[str, Any]:
    task = _task(FAMILIES[family])
    ref = build_reference(task)
    scene = deepcopy(ref["scene"])
    goal = deepcopy(ref["goal"])
    goal["interactions"] = []  # the actor stays idle: only resting and near-touch contacts exist
    if family == "humanoid":
        # A negative commanded speed is the stand mode (PhysHumanoidV3.AllowedSpeed returns 0): without
        # it the capability-3 gait walks.
        goal["command"] = {"kind": "stand", "speed_m_s": -1.0}
    # Capability 3 attaches no manipulation driver (2 would add the pick-and-place driver, 4 the
    # standing reach), and its perturbation profile moves only the actor (props and fixtures: 0), so
    # the near-touch gaps below are exact. The actor stays at rest: a Jackal on a held arm pose, a
    # humanoid commanded to stand.
    scene["capability"] = 3
    goal["capability"] = 3
    (_jackal if family == "jackal" else _humanoid)(scene, seed)
    purpose = f"calibration-{family}-s{seed}"
    return {
        "schema_version": "3.0",
        "task_id": task.task_id,
        "capability": 3,
        "prompt_sha256": task.prompt_sha256,
        "truth_sha256": task.truth_sha256,
        "candidate_id": candidate_id(scene),
        "scene_sha256": hash_json(scene),
        "seed": seed,
        "purpose": "calibration",
        "purpose_token": purpose,
        "goal": goal,
        "scene": scene,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--seeds", default="1..10")
    args = parser.parse_args()
    first, _, last = args.seeds.partition("..")
    seeds = range(int(first), int(last or first) + 1)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for family in FAMILIES:
        for seed in seeds:
            path = args.out_dir / f"{family}-s{seed}.json"
            path.write_text(json.dumps(build_job(family, seed), indent=2, sort_keys=True) + "\n")
            print(path)


if __name__ == "__main__":
    main()
