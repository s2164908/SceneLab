from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.stage31.core import Candidate, Task
from scenelab.stage31.scene_factory import build_scene
from scenelab.verify_v3.api import _control_evidence
from tests.verify_v3.support import write_integrity_bundle

# the lock pins the five RC0 switches strict; these tests verify bundles retained from before the RC0 records
pytestmark = pytest.mark.usefixtures("retained_pre_rc0")


def _humanoid_rows() -> str:
    rows = [
        {
            "t": 0.005,
            "dt": 0.005,
            "speed_m_s": 1.2,
            "allowed_speed_m_s": 1.2,
            "stabiliser_nm": 10.0,
            "distance_m": 0.006,
            "tilt_deg": 1.0,
            "vy": 0.0,
        },
        {
            "t": 0.010,
            "dt": 0.005,
            "speed_m_s": 1.2,
            "allowed_speed_m_s": 1.2,
            "stabiliser_nm": 10.0,
            "distance_m": 0.012,
            "tilt_deg": 1.0,
            "vy": 0.0,
        },
    ]
    return "\n".join(json.dumps(row) for row in rows) + "\n"


def test_control_requires_its_own_bound_evidence_and_derives_the_outcome(
    tmp_path: Path,
) -> None:
    task = Task(
        task_id="s31-c5",
        capability=5,
        task_kind="C",
        prompt="Stop before the cliff.",
        truth={},
        expected_outcome="SAFE_STOP_CLIFF",
        control_outcome="REACHED_GOAL",
    )
    candidate = Candidate("candidate", build_scene(5, task_id=task.task_id))
    write_integrity_bundle(tmp_path, candidate)
    control = tmp_path / "control"
    telemetry = control / "telemetry"
    telemetry.mkdir(parents=True)
    (telemetry / "actors.csv").write_text(
        "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"
        "1,0.02,humanoid,pelvis,actor,0,0.875,29.9,0,0,0,0,0,0,active\n"
    )
    (control / "metrics.json").write_text('{"control_goal_distance_m":0.1}\n')
    (control / "contacts.jsonl").write_text('{"type":"header","seed":11}\n')
    (control / "safety_events.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n'
    )
    (control / "episode_receipt.json").write_text(
        '{"schema_version":"stage31-episode-receipt/v1","completed":true,'
        '"seed":11,"steps_per_frame":4}\n'
    )
    (control / "humanoid_steps.jsonl").write_text(_humanoid_rows())

    result = _control_evidence(
        task=task,
        candidate=candidate,
        evidence_dir=tmp_path,
        summary={"seed": 11},
        goal={"command": {"kind": "straight", "distance_m": 30.0, "speed_m_s": 1.2}},
        require_capability_files=False,
    )

    assert result.passed
    assert result.control_passed is True
    assert result.control_outcome_code == "REACHED_GOAL"
    assert result.predicates["derived_control_outcome"] is True
