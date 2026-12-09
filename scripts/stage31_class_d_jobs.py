#!/usr/bin/env python3
"""Write the DEC-82 class-D (detection power) jobs: free boxes of known momentum launched at the parts of an idle actor.

Plan and pass criterion: docs/stage31/contact_detection_plan.md (accepted by the manager, 30 Oct 2026). Every job is a
normal V3 job on the capability-3 calibration scene of the family (stage31_calibration_jobs: the Jackal on a held arm
pose, the humanoid in stand mode, no plates) plus dynamic boxes named in ``job.calibration_projectiles`` (purpose
"calibration" only). A box is held through the pre-roll, launched at t = 0 with gravity off, so its change of momentum
is the impulse the part receives. One sidecar ``<job>.plan.json`` per job lists the boxes (class, part, level k, nominal
impulse, mass, speed, planned arrival) for the reader (``stage31_class_d_read.py``).

Levels: J = k * theta(class), k in {0.3, 1, 2, 3, 10}; the box mass is clip(J / 0.5, 0.05, 10) kg and its speed J / m,
at most 3 m/s (a level above 30 N s is capped at 30).

Usage: stage31_class_d_jobs.py OUT_DIR [--seeds 1..10] [--theta THETA.json]
"""

from __future__ import annotations

import argparse
import json
import math
from copy import deepcopy
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.stage31.plan import candidate_id
from stage31_calibration_jobs import FAMILIES, build_job  # type: ignore[import-not-found]

LEVELS_K = (0.3, 1.0, 2.0, 3.0, 10.0)
MASS_MIN_KG, MASS_MAX_KG, SPEED_MAX_M_S = 0.05, 10.0, 3.0
J_CAP_NS = MASS_MAX_KG * SPEED_MAX_M_S
BOX_MATERIAL = "wood"
MIN_GAP_M, MAX_GAP_M = 0.3, 30.0
# theta (N s per step) per class: calibration r2 / the floor (lane E's r2 page); replaced by --theta once r3 is read.
DEFAULT_THETA = {
    "jackal.wheel": 1.3,
    "jackal.chassis": 0.0196,
    "jackal.arm": 0.0196,
    "jackal.pad": 0.0196,
    "humanoid.foot": 4.8,
    "humanoid.head": 0.0196,
    "humanoid.pelvis": 0.0196,
}
JITTER = {
    "jackal": (0.05, 0.05, 2.0),
    "humanoid": (0.05, 0.05, 2.0),
}  # config/stage31_perturbations.json, cap 3, actor
PLATES = ("under_plate", "head_plate", "pelvis_plate")
# The reference scenes' furniture stands in the boxes' paths (the cap-2 table and counter 0.43 m beside the Jackal, the
# cap-4 table and shelf in front of the humanoid): trial t1 showed boxes hitting it instead of the part.
FURNITURE = ("table", "counter", "shelf", "pick_box")


class Target:
    """One part to hit: where, from which side, how big the box is, when the hit is planned."""

    def __init__(
        self,
        cls: str,
        part: str,
        local: tuple[float, float, float],
        direction: tuple[float, float],
        surface_m: float,
        box: tuple[float, float, float],
        arrival_s: float,
        tag: str,
    ) -> None:
        self.cls, self.part, self.local, self.direction = cls, part, local, direction
        self.surface_m, self.box, self.arrival_s, self.tag = surface_m, box, arrival_s, tag


# Part positions in the actor frame (yaw 0 = forward +z, right +x), fitted on the calibration r1 telemetry (the Jackal
# to 0.1 mm over 10 seeds). Surface = the distance from the part centre to its face along the approach direction.
# box = (along the travel, vertical, across), metres.
_JACKAL = {
    "wheel_lf": Target(
        "jackal.wheel",
        "wheel_lf",
        (-0.1878, 0.098, 0.131),
        (1, 0),
        0.06,
        (0.06, 0.06, 0.10),
        3.0,
        "wheel_lf",
    ),
    "wheel_rf": Target(
        "jackal.wheel",
        "wheel_rf",
        (0.1878, 0.098, 0.131),
        (-1, 0),
        0.06,
        (0.06, 0.06, 0.10),
        7.0,
        "wheel_rf",
    ),
    "wheel_lr": Target(
        "jackal.wheel",
        "wheel_lr",
        (-0.1878, 0.098, -0.131),
        (1, 0),
        0.06,
        (0.06, 0.06, 0.10),
        11.0,
        "wheel_lr",
    ),
    "wheel_rr": Target(
        "jackal.wheel",
        "wheel_rr",
        (0.1878, 0.098, -0.131),
        (-1, 0),
        0.06,
        (0.06, 0.06, 0.10),
        15.0,
        "wheel_rr",
    ),
    # the chassis front and rear faces, between the wheels (their inner faces are at |x| about 0.14)
    "chassis_front": Target(
        "jackal.chassis",
        "jackal_chassis",
        (0.0, 0.15, 0.21),
        (0, -1),
        0.0,
        (0.06, 0.08, 0.20),
        3.0,
        "chassis_front",
    ),
    "chassis_rear": Target(
        "jackal.chassis",
        "jackal_chassis",
        (0.0, 0.15, -0.21),
        (0, 1),
        0.0,
        (0.06, 0.08, 0.20),
        3.0,
        "chassis_rear",
    ),
    # the held arm points forward (+z): link 2 from the sides above the wheels, the pads from the front (positions fitted
    # on the class-D trial telemetry, collider centres: link 2 is 0.12 m ahead of its origin at z 0.26)
    "arm_l": Target(
        "jackal.arm",
        "arm_link_2",
        (0.0, 0.246, 0.38),
        (1, 0),
        0.0225,
        (0.06, 0.04, 0.10),
        3.0,
        "arm_l",
    ),
    "arm_r": Target(
        "jackal.arm",
        "arm_link_2",
        (0.0, 0.246, 0.38),
        (-1, 0),
        0.0225,
        (0.06, 0.04, 0.10),
        3.0,
        "arm_r",
    ),
    "pad_l": Target(
        "jackal.pad",
        "left_pad",
        (-0.11, 0.238, 0.79),
        (0, -1),
        0.04,
        (0.06, 0.04, 0.05),
        3.0,
        "pad_l",
    ),
    "pad_r": Target(
        "jackal.pad",
        "right_pad",
        (0.11, 0.238, 0.79),
        (0, -1),
        0.04,
        (0.06, 0.04, 0.05),
        3.0,
        "pad_r",
    ),
}
_HUMANOID = {
    # the head from the front and the back (class D r1 launched along x and hit the upper arms, 0 of 50 reached the head:
    # the arms hang at |x| 0.21 beside the head link, which is 0.18 m wide and 0.18 m deep)
    "head_f": Target(
        "humanoid.head",
        "head",
        (0.0, 1.4937, 0.0),
        (0, -1),
        0.09,
        (0.06, 0.10, 0.10),
        3.0,
        "head_f",
    ),
    "head_b": Target(
        "humanoid.head", "head", (0.0, 1.4937, 0.0), (0, 1), 0.09, (0.06, 0.10, 0.10), 3.0, "head_b"
    ),
    "pelvis_f": Target(
        "humanoid.pelvis",
        "pelvis",
        (0.0, 0.874, 0.0),
        (0, -1),
        0.17,
        (0.06, 0.08, 0.10),
        3.0,
        "pelvis_f",
    ),
    "pelvis_b": Target(
        "humanoid.pelvis",
        "pelvis",
        (0.0, 0.874, 0.0),
        (0, 1),
        0.17,
        (0.06, 0.08, 0.10),
        3.0,
        "pelvis_b",
    ),
    "foot_l": Target(
        "humanoid.foot",
        "foot_l",
        (-0.075, 0.045, 0.0),
        (1, 0),
        0.095,
        (0.06, 0.04, 0.12),
        8.0,
        "foot_l",
    ),
    "foot_r": Target(
        "humanoid.foot",
        "foot_r",
        (0.075, 0.045, 0.0),
        (-1, 0),
        0.095,
        (0.06, 0.04, 0.12),
        8.0,
        "foot_r",
    ),
}

TARGETS = {"jackal": _JACKAL, "humanoid": _HUMANOID}

# Which targets carry which levels in each launch of a seed. Floor classes are tiny impulses, so several targets share
# a launch; the large hits (wheel k = 10, foot k >= 2) come last or alone.
# An entry is (target, k) or (target, k, planned arrival in s) when the target's default does not fit the launch.
LAUNCHES: dict[str, list[list[tuple[Any, ...]]]] = {
    "jackal": [
        [
            ("wheel_lf", 0.3),
            ("wheel_rf", 1.0),
            ("wheel_lr", 2.0),
            ("wheel_rr", 3.0),
            ("chassis_front", 0.3),
            ("chassis_rear", 1.0),
            ("arm_l", 0.3),
            ("arm_r", 1.0),
            ("pad_l", 0.3),
            ("pad_r", 1.0),
        ],
        [
            ("wheel_lf", 10.0, 10.0),
            ("chassis_front", 2.0),
            ("chassis_rear", 3.0),
            ("arm_l", 2.0),
            ("arm_r", 3.0),
            ("pad_l", 2.0),
            ("pad_r", 3.0),
        ],
        [("chassis_front", 10.0), ("arm_l", 10.0), ("pad_l", 10.0)],
    ],
    "humanoid": [
        [
            ("head_f", 0.3),
            ("head_b", 1.0),
            ("pelvis_f", 0.3),
            ("pelvis_b", 1.0),
            ("foot_l", 0.3),
            ("foot_r", 1.0),
        ],
        [
            ("head_f", 2.0),
            ("head_b", 3.0),
            ("pelvis_f", 2.0),
            ("pelvis_b", 3.0),
            ("foot_l", 2.0),
            ("foot_r", 3.0),
        ],
        [("head_f", 10.0), ("pelvis_f", 10.0), ("foot_l", 10.0)],
    ],
}


def box_mass_speed(impulse_ns: float) -> tuple[float, float, float]:
    """(mass, speed, nominal impulse) for a requested impulse, within the mass and speed limits."""
    impulse = min(impulse_ns, J_CAP_NS)
    mass = min(max(impulse / 0.5, MASS_MIN_KG), MASS_MAX_KG)
    speed = min(impulse / mass, SPEED_MAX_M_S)
    return mass, speed, mass * speed


def actor_world(
    scene: dict[str, Any], family: str, seed: int, local: tuple[float, float, float]
) -> tuple[float, float, float]:
    """World position of a point fixed in the actor frame after the seed's start jitter (yaw about the root)."""
    actor = scene["actors"][0]["pose"]
    lateral_max, along_max, yaw_max = JITTER[family]
    lateral, along, yaw = (
        d * m
        for d, m in zip(
            _splitmix_draws3(seed, actor_id(scene)), (lateral_max, along_max, yaw_max), strict=True
        )
    )
    theta = math.radians(yaw)
    x = actor["position"]["x"] + lateral + local[0] * math.cos(theta) + local[2] * math.sin(theta)
    z = actor["position"]["z"] + along - local[0] * math.sin(theta) + local[2] * math.cos(theta)
    return x, actor["position"]["y"] - FAMILY_ROOT_Y[family] + local[1], z


# Parts' local heights are above the ground; the root pose y is the articulation root's height.
FAMILY_ROOT_Y = {"jackal": 0.1555, "humanoid": 0.875}


def actor_id(scene: dict[str, Any]) -> str:
    return str(scene["actors"][0]["actor_id"])


def _splitmix_draws3(seed: int, label: str) -> tuple[float, float, float]:
    """The three unit draws (lateral, along, yaw) of EpisodePerturbationV3 for an entity (see _splitmix_draws)."""
    mask = (1 << 64) - 1
    state = (seed & mask) ^ 0x9E3779B97F4A7C15
    fnv = 14695981039346656037
    for character in label:
        fnv = ((fnv ^ ord(character)) * 1099511628211) & mask
    state ^= fnv
    out = []
    for _ in range(3):
        state = (state + 0x9E3779B97F4A7C15) & mask
        value = state
        value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & mask
        value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & mask
        value ^= value >> 31
        out.append((value >> 11) * (1.0 / 9007199254740992.0) * 2.0 - 1.0)
    return out[0], out[1], out[2]


def _strip_plates(scene: dict[str, Any]) -> None:
    removed = PLATES + FURNITURE
    scene["bodies"] = [b for b in scene["bodies"] if b["body_id"] not in removed]
    for key in ("part_collisions", "part_materials"):
        scene[key] = [row for row in scene[key] if row["body_id"] not in removed]


def _add_box(
    scene: dict[str, Any],
    body_id: str,
    centre: tuple[float, float, float],
    size: tuple[float, float, float],
    mass: float,
) -> None:
    scene["bodies"].append(
        {
            "body_id": body_id,
            "body_kind": "dynamic",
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
            "material_id": BOX_MATERIAL,
            "part_id": "projectile",
            "provides_contacts": True,
        }
    )
    scene["part_materials"].append(
        {"body_id": body_id, "mass_kg": mass, "material_id": BOX_MATERIAL, "part_id": "projectile"}
    )


def build_class_d_job(
    family: str,
    seed: int,
    launch_index: int,
    theta: dict[str, float],
    classes: set[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """(job, plan) of one launch: the family's calibration scene without plates, plus the launch's boxes.

    ``classes`` keeps only the boxes of those classes (a rerun of one class); None keeps all."""
    job = build_job(family, seed)
    scene = deepcopy(job["scene"])
    _strip_plates(scene)
    targets = TARGETS[family]
    projectiles: list[dict[str, Any]] = []
    boxes: list[dict[str, Any]] = []
    for target_key, k, *rest in LAUNCHES[family][launch_index]:
        target = targets[target_key]
        if classes is not None and target.cls not in classes:
            continue
        arrival = float(rest[0]) if rest else target.arrival_s
        impulse = k * theta[target.cls]
        mass, speed, nominal = box_mass_speed(impulse)
        centre_x, centre_y, centre_z = actor_world(scene, family, seed, target.local)
        # a deterministic small aim error: across the travel and in height (+-1 cm)
        aim = _splitmix_draws3(seed * 1000 + int(k * 10), "aim:" + target_key)
        dx, dz = target.direction
        gap = min(max(speed * arrival, MIN_GAP_M), MAX_GAP_M)
        along, vertical, across = target.box
        size = (along, vertical, across) if dx != 0 else (across, vertical, along)
        offset = target.surface_m + gap + along / 2.0
        across_shift = aim[0] * 0.01
        start = (
            centre_x - dx * offset + (across_shift if dx == 0 else 0.0),
            centre_y + aim[1] * 0.01,
            centre_z - dz * offset + (across_shift if dz == 0 else 0.0),
        )
        body_id = f"cd_{target_key}_k{k:g}".replace(".", "p")
        _add_box(scene, body_id, start, size, mass)
        velocity = [dx * speed, 0.0, dz * speed]
        projectiles.append({"body_id": body_id, "velocity_m_s": velocity})
        boxes.append(
            {
                "body_id": body_id,
                "class": target.cls,
                "part": target.part,
                "target": target_key,
                "k": k,
                "theta_ns": theta[target.cls],
                "impulse_requested_ns": impulse,
                "impulse_nominal_ns": nominal,
                "mass_kg": mass,
                "speed_m_s": speed,
                "direction": [dx, 0.0, dz],
                "start_m": list(start),
                "gap_m": gap,
                "planned_arrival_s": gap / speed,
            }
        )
    job["scene"] = scene
    job["scene_sha256"] = hash_json(scene)
    job["candidate_id"] = candidate_id(scene)
    job["purpose"] = "calibration"
    job["purpose_token"] = f"class-d-{family}-s{seed}-l{launch_index}"
    job["calibration_projectiles"] = projectiles
    plan = {"family": family, "seed": seed, "launch": launch_index, "boxes": boxes}
    return job, plan


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--seeds", default="1..10")
    parser.add_argument(
        "--theta",
        type=Path,
        default=None,
        help="JSON {class: theta_ns}; default calibration r2 values",
    )
    parser.add_argument("--families", default="jackal,humanoid")
    parser.add_argument(
        "--classes", default=None, help="comma list of classes to build, e.g. humanoid.head"
    )
    args = parser.parse_args()
    classes = set(args.classes.split(",")) if args.classes else None
    theta = dict(DEFAULT_THETA)
    if args.theta is not None:
        theta.update(json.loads(args.theta.read_text()))
    first, _, last = args.seeds.partition("..")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "theta.json").write_text(json.dumps(theta, indent=2, sort_keys=True) + "\n")
    for family in args.families.split(","):
        assert family in FAMILIES
        for seed in range(int(first), int(last or first) + 1):
            for launch in range(len(LAUNCHES[family])):
                job, plan = build_class_d_job(family, seed, launch, theta, classes)
                if not plan["boxes"]:
                    continue
                stem = f"{family}-s{seed}-l{launch}"
                (args.out_dir / f"{stem}.json").write_text(
                    json.dumps(job, indent=2, sort_keys=True) + "\n"
                )
                (args.out_dir / f"{stem}.plan.json").write_text(
                    json.dumps(plan, indent=2, sort_keys=True) + "\n"
                )
                print(args.out_dir / f"{stem}.json")


if __name__ == "__main__":
    main()
