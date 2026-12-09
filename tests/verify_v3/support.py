from __future__ import annotations

import json
from pathlib import Path

from scenelab.contracts.common import hash_json
from scenelab.stage31.controls import derive_control_scene
from scenelab.stage31.core import Candidate
from scenelab.verify_v3.rotations import Rotations
from scenelab.verify_v3.telemetry import Telemetry


def write_integrity_bundle(
    directory: Path,
    candidate: Candidate,
    *,
    seed: int = 11,
    goal: dict | None = None,
) -> None:
    """Write the build/job receipts every real V3 evidence directory carries."""
    directory.mkdir(parents=True, exist_ok=True)
    job = {
        "schema_version": "3.0",
        "task_id": candidate.scene["task_id"],
        "capability": candidate.scene["capability"],
        "candidate_id": candidate.candidate_id,
        "scene_sha256": candidate.scene_sha256,
        "scene": candidate.scene,
        "seed": seed,
        "goal": goal,
    }
    control_scene = None
    if candidate.scene.get("capability") in {5, 6, 7, 8, 9}:
        control_scene = derive_control_scene(candidate.scene, int(candidate.scene["capability"]))
        job["control_scene"] = control_scene
    control_spec_sha256 = hash_json(control_scene) if control_scene is not None else None
    control_scene_sha256 = "a" * 64 if control_scene is not None else None
    goal_sha256 = hash_json(goal) if goal is not None else None
    build_manifest = {
        "bodies": _manifest_bodies(candidate.scene),
        "materials": _manifest_materials(candidate.scene),
        "schema_version": "stage31-build-manifest/v1",
        "task_id": candidate.scene["task_id"],
        "capability": candidate.scene["capability"],
        "goal_sha256": goal_sha256,
        "spec_sha256": candidate.scene_sha256,
        "fixed_step_s": 0.02,
        "physics_step_s": 0.005,
        "steps_per_frame": 4,
        "control_scene_path": (
            "Assets/SceneLabV3/Scenes/control.unity" if control_scene is not None else None
        ),
        "control_spec_sha256": control_spec_sha256,
        "control_scene_sha256": control_scene_sha256,
    }
    build_receipt = {
        "schema_version": "3.0",
        "success": True,
        "spec_sha256": candidate.scene_sha256,
        "goal_sha256": goal_sha256,
        "control_spec_sha256": control_spec_sha256,
        "control_scene_sha256": control_scene_sha256,
    }
    episode_receipt = {
        "schema_version": "stage31-episode-receipt/v1",
        "completed": True,
        "seed": seed,
        "steps_per_frame": 4,
        "physics_step_seconds": 0.005,
    }
    for name, value in (
        ("job.json", job),
        ("build_manifest.json", build_manifest),
        ("build_receipt.json", build_receipt),
        ("episode_receipt.json", episode_receipt),
    ):
        (directory / name).write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")


def _manifest_materials(scene: dict) -> dict:
    """The build manifest's material section as a faithful build would write it."""
    declared = scene.get("materials") or {}
    table = [
        {
            "material_id": material_id,
            **{k: v for k, v in sorted(value.items()) if k != "material_id"},
        }
        for material_id, value in sorted(declared.items())
    ]
    pairs = [
        {
            "material_a": pair["material_a"],
            "material_b": pair["material_b"],
            "restitution": pair.get("restitution"),
            "friction": pair.get("friction"),
        }
        for pair in scene.get("material_pairs") or ()
    ]
    return {"materials": table, "pair_overrides": pairs}


def _manifest_bodies(scene: dict) -> list[dict]:
    """Built bodies from the declared per-part tables; empty when the scene declares none."""
    collisions = {item["body_id"]: item for item in scene.get("part_collisions") or ()}
    parts = {item["body_id"]: item for item in scene.get("part_materials") or ()}
    bodies = []
    for body_id in sorted(set(collisions) | set(parts)):
        collision = collisions.get(body_id, {})
        part = parts.get(body_id, {})
        bodies.append(
            {
                "id": body_id,
                "collision_detection": collision.get("detection"),
                "provides_contacts": collision.get("provides_contacts"),
                "material_id": collision.get("material_id") or part.get("material_id"),
                "mass_kg": part.get("mass_kg", 0.0),
                "placeholder": False,
            }
        )
    for index, hazard in enumerate(scene.get("hazards") or ()):
        if hazard.get("kind") in {"cliff", "water", "bridge", "hurdle"}:
            bodies.append(
                {
                    "id": f"hazard_{index}",
                    "role": hazard["kind"],
                    "collision_detection": "none" if hazard["kind"] == "water" else "Discrete",
                    "provides_contacts": hazard["kind"] != "water",
                    "mass_kg": 0.0,
                    "placeholder": False,
                }
            )
    return bodies


def identity_rotations(directory: Path, telemetry: Telemetry) -> Rotations:
    """A rotations.csv with the identity for every telemetry row (nothing in the scene turns)."""
    directory.mkdir(parents=True, exist_ok=True)
    rows = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    rows.extend(
        f"{sample.frame},{sample.t:.6f},{sample.actor_id},{sample.part_id},0,0,0,1"
        for sample in telemetry.samples
    )
    path = directory / "rotations.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return Rotations.parse(path)


def geometry_manifest(
    *,
    car_size: tuple[float, float, float] = (1.8, 1.4, 4.2),
    pedestrian_radius: float = 0.225,
    pedestrian_height: float = 1.75,
    protected_path: list[list[float]] | None = None,
    obstruction_bounds: tuple[list[float], list[float]] | None = None,
) -> dict:
    """The build manifest for a car and an upright pedestrian: ``bodies[].parts`` (collider geometry) and
    the ``as_built`` hazards the lane preconditions read (the pedestrian's declared path, by default
    crossing the car's lane at z = 50, and optionally the obstruction's bounds)."""
    hazards: list[dict] = [
        {
            "kind": "protected_actor",
            "declared_path": protected_path
            if protected_path is not None
            else [[-4.0, 50.0], [4.0, 50.0]],
        }
    ]
    if obstruction_bounds is not None:
        hazards.append(
            {
                "kind": "obstruction",
                "bounds_min": obstruction_bounds[0],
                "bounds_max": obstruction_bounds[1],
            }
        )
    car_body = {
        "id": "car",
        "initial_root_position": [0.0, 0.7, 0.0],
        "initial_yaw_deg": 0.0,
        "collider_size_m": list(car_size),
    }
    return {
        "as_built": {"hazards": hazards},
        # the benign control's own build: the pedestrian on the sidewalk, the car where it started
        "control_as_built": {
            "hazards": [{"kind": "protected_actor", "declared_path": [[5.0, 50.0], [5.0, 50.0]]}]
        },
        "control_bodies": [car_body],
        "bodies": [
            {
                "id": "ground",
                "collection": "shell",
                "role": "support",
                "initial_position": [0.0, -0.05, 0.0],
                "collider_size_m": [80.0, 0.1, 140.0],
            },
            {
                "id": "car",
                "initial_root_position": [0.0, 0.7, 0.0],
                "initial_yaw_deg": 0.0,
                "collider_size_m": list(car_size),
                "parts": [
                    {
                        "part_id": "chassis",
                        "collider_type": "BoxCollider",
                        "size_m": list(car_size),
                        "offset_m": [0.0, 0.0, 0.0],
                        "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
                        "provides_contacts": True,
                    }
                ],
            },
            {
                "id": "pedestrian",
                "parts": [
                    {
                        "part_id": "pelvis",
                        "collider_type": "CapsuleCollider",
                        "radius_m": pedestrian_radius,
                        "height_m": pedestrian_height,
                        "axis": 1,
                        "offset_m": [0.0, 0.0, 0.0],
                        "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
                        "provides_contacts": True,
                    }
                ],
            },
        ],
    }
