#!/usr/bin/env python3
"""Generate the minimal contract-valid scene/job used by the V3 stepping spike."""

from __future__ import annotations

import json

from scenelab.contracts.common import canonical_json_bytes, loads_strict
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.contracts.v3.validate import validate_root
from scenelab.paths import repo_root


def main() -> int:
    repo = repo_root()
    base = loads_strict((repo / "catalogue/apartment_v1/reference/scene.json").read_bytes())
    document = {
        "schema_version": "3.0",
        "scene_id": "v3_step_probe",
        "task_id": "v3-step-probe",
        "capability": 1,
        "base_scene": base,
        "actors": [
            {
                "actor_id": "pvc_ball_v1",
                "actor_kind": "ball",
                "capability": {"actions": ["drop"]},
                "controller": "drop_v1",
            }
        ],
        "ground": [{"ground_id": "pad", "kind": "box", "size_m": [10.0, 0.1, 10.0]}],
        "bodies": [
            {
                "body_id": "pvc_ball_v1",
                "body_kind": "dynamic",
                "mass_kg": 0.72,
                "colliders": [
                    {
                        "kind": "sphere",
                        "size_m": [0.1, 0.1, 0.1],
                        "provides_contacts": True,
                    }
                ],
            }
        ],
        "materials": {
            "concrete": {
                "material_id": "concrete",
                "dynamic_friction": 0.7,
                "static_friction": 0.8,
                "bounciness": 0.0,
            },
            "pvc": {
                "material_id": "pvc",
                "dynamic_friction": 0.4,
                "static_friction": 0.5,
                "bounciness": 0.55,
            },
        },
        "part_materials": [
            {
                "body_id": "pvc_ball_v1",
                "part_id": "ball",
                "material_id": "pvc",
                "mass_kg": 0.72,
            }
        ],
        "part_collisions": [
            {
                "body_id": "pvc_ball_v1",
                "part_id": "ball",
                "material_id": "pvc",
                "detection": "ContinuousDynamic",
                "provides_contacts": True,
            }
        ],
        "hazards": [],
        "initial_gaps_m": {},
        "capture": False,
    }
    scene = validate_root(SceneSpecV3.model_validate(document))
    scene_bytes = canonical_json_bytes(scene)
    fixture_dir = repo / "fixtures" / "stage31"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / "minimal_v3_scene.json").write_bytes(scene_bytes + b"\n")
    job = {
        "schema_version": "3.0",
        "task_id": "v3-step-probe",
        "capability": 1,
        "seed": 11,
        "purpose": "step-probe",
        "purpose_token": "stage31-step-probe",
        "scene": scene.model_dump(mode="json"),
    }
    (fixture_dir / "minimal_v3_job.json").write_text(
        json.dumps(job, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
