"""Shared operator policy and the seeded-defect fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.contracts.runs import BudgetLimits
from scenelab.contracts.scene import ScenePatch, apply_scene_patch, centreline_length_m
from scenelab.policy import load_policy

DEFECTS = Path(__file__).resolve().parents[2] / "fixtures" / "defects"


def test_policy_loads_and_matches_the_plans_per_run_defaults():
    policy = load_policy()
    assert policy.budget_defaults == BudgetLimits()
    assert policy.budget_ceiling == BudgetLimits()
    assert BudgetLimits(candidate_cap=3).exceeded_by(policy.budget_ceiling) == []
    assert (policy.leases.job_lease_s, policy.leases.heartbeat_s) == (30, 5)
    assert policy.execution.replay_reserved_worker_s_each == 180 == 165 + 15
    assert policy.execution.job_timeout_s == 165
    assert policy.replay.seeds == [11, 22, 33]
    assert policy.exploration.initial_candidates == {"A": 1, "B": 1, "C": 1, "D": 3, "E": 3, "F": 3}
    assert policy.security.extensions_enabled is False
    assert policy.security.allow_simulated_evidence is False
    assert len(policy.policy_sha256) == 64


@pytest.mark.parametrize(
    ("defect_id", "check"),
    [
        ("geometry_short_pipe", lambda s: centreline_length_m(s) == pytest.approx(18.0)),
        ("motion_short_route", lambda s: s.robot.waypoints[-1].z == 18),
        ("lighting_no_entry", lambda s: s.lighting.entry_proxy_intensity == 0),
    ],
)
def test_defect_fixtures_apply_to_the_reference_scene(pipe20, defect_id, check):
    data = loads_strict((DEFECTS / f"{defect_id}.json").read_text())
    assert data["defect_id"] == defect_id and data["hidden_from_agents"] is True
    patches = [ScenePatch.model_validate(p) for p in data["patches"]]
    defective = apply_scene_patch(pipe20, patches)
    assert check(defective)
    assert defective.sha256() != pipe20.sha256()
    json.dumps(data)  # plain JSON
