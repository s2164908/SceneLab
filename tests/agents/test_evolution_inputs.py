"""What the evolution role may see: the goal's constraints always, a scene only when a model wrote it.

The first live planner run showed a refinement that moved the robot's final waypoint from z 21 to 20
"to put the robot at the far opening": the role had never been told that the route must end beyond
z 20.5, so the candidate failed the hard gates and a Unity run was wasted.  The role must also never be
shown an injected benchmark defect: a seeded repair has to come from the evidence in the critiques.
"""

from __future__ import annotations

from typing import Any

from scenelab.agents.evolution import EvolutionAgent
from scenelab.contracts.agents import AgentRole
from scenelab.contracts.runs import CandidateKind, CandidateStatus, CandidateView
from scenelab.eval.mvp import run_defect_case
from scenelab.eval.offline_model import OfflineDefectModel
from tests.agents.critic_support import NOW, clean_spec, context, goal
from tests.fakes.models import FakeModelPort


def _proposal(payload: dict[str, Any], _context: Any) -> dict[str, Any]:
    return {
        "parent_candidate_id": payload["input"]["parent_candidate_id"],
        "kind": "refine",
        "hypothesis": "a different entry light changes the exit contrast",
        "predicted_metric": "lighting_contrast",
        "before_value": None,
        "target_value": None,
        "patches": [
            {"op": "replace", "json_pointer": "/lighting/entry_proxy_intensity", "value": 900.0}
        ],
        "evidence_ids": [],
        "search_result_ids": [],
        "reason": "explore the lighting",
    }


def _parent(spec) -> CandidateView:  # type: ignore[no-untyped-def]
    import uuid

    candidate = uuid.uuid4()
    return CandidateView(
        candidate_id=candidate,
        run_id=uuid.uuid4(),
        root_id=candidate,
        kind=CandidateKind.INITIAL,
        round=0,
        status=CandidateStatus.ELIGIBLE,
        spec_sha256=spec.sha256(),
        created_at=NOW,
    )


def test_the_role_receives_the_hard_constraints_and_the_parent_scene_when_given_them():
    spec = clean_spec()
    model = FakeModelPort()
    model.always(AgentRole.EVOLUTION, _proposal)
    EvolutionAgent(model).mutate(
        _parent(spec), [], [], context(AgentRole.EVOLUTION), goal=goal(), spec=spec
    )
    [call] = model.calls_for(AgentRole.EVOLUTION)
    constraints = {item["metric"]: item for item in call.payload["input"]["hard_constraints"]}
    assert constraints["robot_max_z_m"]["operator"] == "gte"
    assert constraints["robot_max_z_m"]["target"] == 20.5
    assert "pipe_length_m" in constraints and "wall_contact_count" in constraints
    assert call.payload["input"]["parent_spec"] == spec.to_jsonable()


def test_the_role_is_told_nothing_extra_when_it_is_given_nothing_extra():
    spec = clean_spec()
    model = FakeModelPort()
    model.always(AgentRole.EVOLUTION, _proposal)
    EvolutionAgent(model).mutate(_parent(spec), [], [], context(AgentRole.EVOLUTION))
    [call] = model.calls_for(AgentRole.EVOLUTION)
    assert "hard_constraints" not in call.payload["input"]
    assert "parent_spec" not in call.payload["input"]


class _Recording(OfflineDefectModel):
    """The offline roles, remembering what the evolution role was shown."""

    def __init__(self) -> None:
        self.evolution_inputs: list[dict[str, Any]] = []

    def generate_text(self, role, payload, context):  # type: ignore[no-untyped-def]
        if AgentRole(role) is AgentRole.EVOLUTION:
            self.evolution_inputs.append(payload["input"])
        return super().generate_text(role, payload, context)


def test_an_injected_benchmark_defect_is_never_shown_to_the_evolution_role(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    model = _Recording()
    result = run_defect_case(
        db_engine,
        model,
        defect_id="geometry_short_pipe",
        condition="F",
        workspace_root=tmp_path / "ws",
    )
    assert result.accepted and result.repaired
    assert model.evolution_inputs, "the repair needed the evolution role"
    for shown in model.evolution_inputs:
        assert "parent_spec" not in shown, "the injected scene's defect would be readable"
        assert {item["metric"] for item in shown["hard_constraints"]} >= {
            "pipe_length_m",
            "robot_max_z_m",
        }
