from __future__ import annotations

import json
from pathlib import Path

from scripts.make_stage31_scene_jobs import build_jobs

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.goal import GoalSpecV3
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.stage31.controls import derive_control_scene


def test_generated_scene_jobs_cover_all_capabilities_and_match_scene_factory() -> None:
    jobs = build_jobs()
    assert set(jobs) == {f"capability-{capability}.json" for capability in range(1, 10)}
    for capability, (name, job) in enumerate(sorted(jobs.items()), start=1):
        assert name == f"capability-{capability}.json"
        assert job["capability"] == capability
        assert job["task_id"] == f"s31-c{capability}"
        goal = GoalSpecV3.model_validate(job["goal"])
        scene = SceneSpecV3.model_validate(job["scene"])
        assert scene.capability == capability
        assert scene.goal_sha256 == hash_json(goal)
        assert job["scene_sha256"] == hash_json(job["scene"])
        assert job["candidate_id"].startswith("cand-")
        if capability >= 5:
            assert job["control_scene"] == derive_control_scene(
                scene.model_dump(mode="json"), capability
            )
        else:
            assert "control_scene" not in job
        json.dumps(job, allow_nan=False)


def test_checked_in_scene_jobs_are_current() -> None:
    from scenelab.paths import repo_root

    directory = repo_root() / "fixtures" / "stage31" / "capability-jobs"
    jobs = build_jobs()
    for name, job in jobs.items():
        path: Path = directory / name
        assert path.is_file(), path
        assert json.loads(path.read_text(encoding="utf-8")) == job
