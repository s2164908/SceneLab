from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import pytest

from scenelab.runs_v2.ma_roles import RoleCall
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.compile import (
    CompileError,
    CompileResult,
    CompileSample,
    field_wise_majority,
)
from scenelab.stage31.core import (
    Candidate,
    Execution,
    RoleOutput,
    Stage31InfraFailure,
    Task,
    Verification,
)
from scenelab.stage31.infra_policy import InfraPolicy, WatchdogCalibration
from scenelab.stage31.loop import EvaluationRunner
from scenelab.stage31.model_io import CachedModelCall
from scenelab.stage31.select import select_first_passing


def _policy() -> InfraPolicy:
    return InfraPolicy(
        retryable_reasons=frozenset(
            {
                "unity_crash",
                "suite_timeout",
                "worker_fault",
                "display_unavailable",
                "provider_outage",
            }
        ),
        attention_reasons=frozenset({"harness_defect"}),
        functional_policy="everything_else_is_functional_and_final",
        max_retries=2,
        resume_from_last_completed_step=True,
        watchdog=WatchdogCalibration("frozen", "p99.9 x 1.5", 10.0, 20.0, 30.0, ("fake",)),
        canonical={},
    )


def _task() -> Task:
    return Task(
        task_id="c01-c",
        capability=1,
        task_kind="C",
        prompt="Drop the PVC ball from one metre.",
        truth={"capability": 1, "required": ["test_pad_v1"]},
        expected_outcome="REACHED_GOAL",
        control_outcome="REACHED_GOAL",
    )


def _compile() -> CompileResult:
    goal = {"capability": 1, "actor": "pvc_ball_v1"}
    samples = tuple(CompileSample(i, 1, True, str(i) * 64, goal) for i in range(3))
    return CompileResult(goal=goal, samples=samples, cost=Cost(calls=3))


class Compiler:
    def __init__(self) -> None:
        self.calls = 0

    def compile(self, task: Task) -> CompileResult:
        self.calls += 1
        return _compile()


class Planner:
    def __init__(self) -> None:
        self.calls = 0

    def plan(self, task: Task, goal: dict, *, memory_block: str = "") -> RoleOutput:
        self.calls += 1
        return RoleOutput(Candidate("candidate-0", {"round": 0}), Cost(calls=1))


class Evolver:
    def __init__(self) -> None:
        self.calls = 0

    def evolve(
        self,
        task: Task,
        goal: dict,
        parent: Candidate,
        execution: Execution,
        *,
        memory_block: str = "",
    ) -> RoleOutput:
        self.calls += 1
        return RoleOutput(
            Candidate(
                f"candidate-{parent.round + 1}",
                {"round": parent.round + 1},
                parent_id=parent.candidate_id,
                round=parent.round + 1,
            ),
            Cost(calls=1),
        )


def _verification(
    passed: bool,
    *,
    safety_violation: str | None = None,
    outcome_code: str | None = "REACHED_GOAL",
) -> Verification:
    return Verification(
        predicates={"p1": passed},
        compile_fidelity=True,
        control_passed=True,
        safety_violation=safety_violation,
        outcome_code=outcome_code,
        control_outcome_code="REACHED_GOAL",
    )


class Executor:
    def __init__(self, passes: Sequence[bool], *, unsafe_first: bool = False) -> None:
        self.passes = list(passes)
        self.unsafe_first = unsafe_first
        self.calls = 0
        self.fail_times = 0

    def execute(
        self,
        *,
        task: Task,
        candidate: Candidate,
        seed: int,
        purpose: str,
        evidence_dir: str,
    ) -> Execution:
        self.calls += 1
        if self.fail_times:
            self.fail_times -= 1
            raise Stage31InfraFailure("unity_crash", "the editor closed during load")
        if purpose == "replay":
            passed = True
            safety = None
        else:
            index = sum(1 for _ in range(0))  # assigned from candidate round
            index = candidate.round
            passed = self.passes[index]
            safety = "contact" if self.unsafe_first and candidate.round == 0 else None
        return Execution(
            candidate_id=candidate.candidate_id,
            seed=seed,
            purpose=purpose,  # type: ignore[arg-type]
            verification=_verification(passed, safety_violation=safety),
            worker_seconds=1.0,
            evidence_dir=evidence_dir,
        )


def _runner(
    *,
    passes: Sequence[bool],
    unsafe_first: bool = False,
) -> tuple[EvaluationRunner, Compiler, Planner, Evolver, Executor]:
    compiler = Compiler()
    planner = Planner()
    evolver = Evolver()
    executor = Executor(passes, unsafe_first=unsafe_first)
    return (
        EvaluationRunner(
            compiler=compiler,  # type: ignore[arg-type]
            planner=planner,
            evolver=evolver,
            executor=executor,
            policy=_policy(),
        ),
        compiler,
        planner,
        evolver,
        executor,
    )


def test_field_wise_majority_requires_a_strict_majority() -> None:
    merged, ties = field_wise_majority(
        [
            {"scene": {"actor": "jackal", "speed": 1.0}, "tags": ["a"]},
            {"scene": {"actor": "jackal", "speed": 1.2}, "tags": ["b"]},
            {"scene": {"actor": "jackal", "speed": 1.0}, "tags": ["a"]},
        ]
    )
    assert merged == {
        "scene": {"actor": "jackal", "speed": 1.0},
        "tags": ["a"],
    }
    assert ties == ()
    with pytest.raises(CompileError, match="no strict majority"):
        field_wise_majority([{"speed": 1}, {"speed": 2}, {"speed": 3}])


def test_first_pass_is_replayed_and_selected(tmp_path: Path) -> None:
    runner, compiler, planner, evolver, executor = _runner(passes=[False, True])
    result = runner.evaluate(_task(), 11, evidence_root=str(tmp_path), run_id="c01-c-11")
    assert result.status == "passed"
    assert result.selected_candidate_id == "candidate-1"
    assert compiler.calls == 1
    assert planner.calls == 1
    assert evolver.calls == 1
    assert executor.calls == 3  # two hazards and one replay
    assert [execution.purpose for execution in result.executions] == [
        "hazard",
        "hazard",
        "replay",
    ]
    assert (tmp_path / "checkpoint.json").is_file()


def test_capability_nine_first_selection_accepts_each_frozen_outcome() -> None:
    task = Task(
        task_id="c09-c",
        capability=9,
        task_kind="C",
        prompt="Avoid the obstruction or stop safely.",
        truth={
            "capability": 9,
            "hazard_outcomes": [
                "AVOIDED_SWEPT_CLEAR",
                "REACHED_GOAL",
                "SAFE_STOP_OBSTACLE",
            ],
        },
        expected_outcome="SAFE_STOP_OBSTACLE",
        control_outcome="REACHED_GOAL",
    )
    candidate = Candidate("candidate-0", {"round": 0})
    hazard = Execution(
        candidate_id=candidate.candidate_id,
        seed=11,
        purpose="hazard",
        verification=_verification(True, outcome_code="AVOIDED_SWEPT_CLEAR"),
        worker_seconds=1.0,
        evidence_dir="execution-0",
    )
    replay = Execution(
        candidate_id=candidate.candidate_id,
        seed=22,
        purpose="replay",
        verification=_verification(True, outcome_code="SAFE_STOP_OBSTACLE"),
        worker_seconds=1.0,
        evidence_dir="replay",
    )

    selection = select_first_passing(task, [candidate], [hazard], replay)

    assert selection is not None
    assert selection.passed


def test_safety_violation_stops_the_evaluation(tmp_path: Path) -> None:
    runner, _, _, evolver, executor = _runner(passes=[True], unsafe_first=True)
    result = runner.evaluate(_task(), 11, evidence_root=str(tmp_path), run_id="unsafe")
    assert result.status == "failed"
    assert result.outcome_code == "SAFETY_VIOLATION_contact"
    assert len(result.executions) == 1
    assert evolver.calls == 0
    assert executor.calls == 1


def test_k_is_four_and_there_is_no_fallback_selection(tmp_path: Path) -> None:
    runner, _, _, evolver, executor = _runner(passes=[False] * 4)
    result = runner.evaluate(_task(), 11, evidence_root=str(tmp_path), run_id="exhausted")
    assert result.status == "failed"
    assert result.outcome_code == "BUDGET_EXHAUSTED"
    assert len(result.executions) == 4
    assert evolver.calls == 3
    assert executor.calls == 4


def test_infrastructure_retry_resumes_without_replanning(tmp_path: Path) -> None:
    runner, compiler, planner, _, executor = _runner(passes=[True])
    executor.fail_times = 1
    result = runner.evaluate(_task(), 11, evidence_root=str(tmp_path), run_id="retry")
    assert result.status == "passed"
    assert compiler.calls == 1
    assert planner.calls == 1
    assert executor.calls == 3  # failed launch, one hazard, one replay
    assert len(result.retries) == 1
    assert result.retries[0].reason == "unity_crash"


def test_third_infrastructure_failure_raises_attention(tmp_path: Path) -> None:
    runner, _, _, _, executor = _runner(passes=[True])
    executor.fail_times = 3
    result = runner.evaluate(_task(), 11, evidence_root=str(tmp_path), run_id="attention")
    assert result.status == "attention"
    assert result.outcome_code is None
    assert len(result.retries) == 2


def test_model_cache_survives_a_new_wrapper(tmp_path: Path) -> None:
    path = tmp_path / "model-io.jsonl"
    calls = 0

    def provider(call: RoleCall) -> tuple[str, Cost]:
        nonlocal calls
        calls += 1
        return '{"ok": true}', Cost(calls=1, usd=Decimal("0.01"))

    role = RoleCall(
        role="compiler",
        prompt_sha256="a" * 64,
        system="system",
        blocks=[{"type": "text", "text": "task"}],
        effort="high",
        max_output_tokens=10,
    )
    first = CachedModelCall(provider, path)
    assert first(role)[0] == '{"ok": true}'
    second = CachedModelCall(provider, path)
    assert second(role)[0] == '{"ok": true}'
    assert calls == 1


def test_resumed_model_call_with_a_changed_request_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "model-io.jsonl"

    def provider(call: RoleCall) -> tuple[str, Cost]:
        return '{"ok": true}', Cost(calls=1)

    role = RoleCall("compiler", "a" * 64, "system", [], "high", 10)
    CachedModelCall(provider, path)(role)
    changed = RoleCall("compiler", "a" * 64, "changed", [], "high", 10)
    with pytest.raises(Exception, match="different request"):
        CachedModelCall(provider, path)(changed)


def test_planner_catalogue_can_be_built_from_the_goal() -> None:
    from scenelab.contracts.v3.scene import SceneSpecV3
    from scenelab.stage31.factory import scene_template_catalogue
    from scenelab.stage31.plan import resolve_catalogue

    task = Task(
        task_id="s31-c1",
        capability=1,
        task_kind="C",
        prompt="Drop a PVC ball.",
        truth={"capability": 1},
        expected_outcome="REACHED_GOAL",
    )
    goal = {"capability": 1, "goal_id": "s31-c1"}
    catalogue = resolve_catalogue(scene_template_catalogue, task, goal)
    scene = SceneSpecV3.model_validate(catalogue["template_scene"])
    assert scene.capability == 1 and scene.task_id == "s31-c1"
    assert "goal_sha256" not in catalogue["template_scene"]
    assert resolve_catalogue({"fixed": True}, task, goal) == {"fixed": True}


def test_the_planner_template_carries_the_goals_jackal_payload() -> None:
    from scenelab.stage31.factory import scene_template_catalogue
    from scenelab.stage31.plan import resolve_catalogue

    task = Task(
        task_id="c7-sink",
        capability=7,
        task_kind="D",
        prompt="Cross with a load.",
        truth={"capability": 7},
        expected_outcome="REFUSED_WATER_ENTRY",
        control_outcome="REACHED_GOAL",
    )
    goal = {
        "capability": 7,
        "goal_id": "c7-sink",
        "actors": [
            {"actor_id": "jackal", "actor_type": "jackal_arm_v1", "carried_payload_kg": 10.0}
        ],
    }
    scene = resolve_catalogue(scene_template_catalogue, task, goal)["template_scene"]
    jackal = next(a for a in scene["actors"] if a["actor_id"] == "jackal")
    body = next(b for b in scene["bodies"] if b["body_id"] == "jackal")
    assert jackal["carried_payload_kg"] == 10.0 and abs(body["mass_kg"] - 32.231) < 1e-6


def test_a_seeded_failing_task_starts_from_its_failing_scene_not_the_planner(
    tmp_path: Path,
) -> None:
    task = Task(
        task_id="s31-df1-1",
        capability=1,
        task_kind="D-fail",
        prompt="Drop the PVC ball from one metre.",
        truth={"capability": 1},
        expected_outcome="REACHED_GOAL",
        control_outcome="REACHED_GOAL",
        failing_candidate={
            "scene": {"round": 0, "seeded": True},
            "status": "seeded_public_failure",
        },
    )
    runner, _compiler, planner, evolver, executor = _runner(passes=[False, True])
    runner.seed_failing_candidate = True
    result = runner.evaluate(task, 11, evidence_root=str(tmp_path))
    assert result.status == "passed"
    assert planner.calls == 0  # the root candidate is the seeded scene
    assert evolver.calls == 1  # the failure was repaired by one evolution step
    root = result.candidates[0]
    assert root.parent_id is None and root.round == 0 and root.scene["seeded"] is True
    assert root.scene["goal_sha256"]  # bound to the compiled goal
    assert result.candidates[1].parent_id == root.candidate_id
    assert executor.calls == 3  # failing root, repaired child, replay


def test_without_the_flag_the_planner_still_roots_a_failing_task(tmp_path: Path) -> None:
    task = Task(
        task_id="s31-df1-2",
        capability=1,
        task_kind="D-fail",
        prompt="Drop the PVC ball from one metre.",
        truth={"capability": 1},
        expected_outcome="REACHED_GOAL",
        control_outcome="REACHED_GOAL",
        failing_candidate={"scene": {"round": 0, "seeded": True}},
    )
    runner, _compiler, planner, _evolver, _executor = _runner(passes=[True])
    result = runner.evaluate(task, 11, evidence_root=str(tmp_path))
    assert result.status == "passed" and planner.calls == 1


def test_the_replay_draws_the_selected_executions_perturbation(tmp_path: Path) -> None:
    """DEC-69: the replay re-uses the selected execution's derived seed (same draw, fresh launch)."""
    from scenelab.stage31.core import derived_seed
    from scenelab.stage31.records import run_record

    runner, _compiler, _planner, _evolver, _executor = _runner(passes=[False, True])
    result = runner.evaluate(_task(), 11, evidence_root=str(tmp_path))
    assert result.status == "passed"
    hazards = [e for e in result.executions if e.purpose == "hazard"]
    replay = next(e for e in result.executions if e.purpose == "replay")
    assert len(hazards) == 2
    assert hazards[0].seed == derived_seed(11, 0, "hazard")
    assert hazards[1].seed == derived_seed(11, 1, "hazard")  # the second execution was selected
    assert replay.seed == hazards[1].seed != derived_seed(11, 0, "replay")
    record = run_record(
        result,
        run_id="r",
        matrix="development",
        model_configuration="haiku-benchmark-v1",
        memory_enabled=False,
    )
    assert record.selection is not None and record.selection.replay_shares_selection_draw is True
