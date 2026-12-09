from __future__ import annotations

from decimal import Decimal

from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.compile import CompileResult, CompileSample
from scenelab.stage31.core import (
    Candidate,
    Execution,
    PlanError,
    RoleOutput,
    Task,
    Verification,
    derived_seed,
)
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.loop import EvaluationRunner
from scenelab.stage31.records import run_record, write_once


def _task() -> Task:
    return Task(
        task_id="c5-c",
        capability=5,
        task_kind="C",
        prompt="Walk straight to the cliff, then stop safely.",
        truth={"capability": 5},
        expected_outcome="SAFE_STOP_CLIFF",
        control_outcome="REACHED_GOAL",
    )


def _passed(candidate_id: str, seed: int, purpose: str) -> Execution:
    return Execution(
        candidate_id=candidate_id,
        seed=seed,
        purpose=purpose,  # type: ignore[arg-type]
        verification=Verification(
            predicates={"stop_distance": True, "upright": True},
            compile_fidelity=True,
            control_passed=True,
            outcome_code="SAFE_STOP_CLIFF",
            control_outcome_code="REACHED_GOAL",
        ),
        worker_seconds=1.5,
        evidence_dir=f"/tmp/{purpose}",
    )


def test_loop_takes_first_passing_candidate_then_replays_it(tmp_path) -> None:
    execution_seeds = []

    class Compiler:
        def compile(self, task):
            sample = CompileSample(0, 1, True, "a" * 64, {"capability": 5})
            return CompileResult(
                goal={"capability": 5},
                samples=(sample, sample, sample),
                cost=Cost(calls=3, usd=Decimal("0.01")),
            )

    class Planner:
        def plan(self, task, goal, *, memory_block=""):
            return RoleOutput(
                Candidate("cand-a", {"actor": "humanoid"}),
                Cost(calls=1, usd=Decimal("0.01")),
            )

    class Evolver:
        def evolve(self, *_args, **_kwargs):
            raise AssertionError("a passing first candidate must not evolve")

    class Executor:
        def execute(self, *, task, candidate, seed, purpose, evidence_dir):
            execution_seeds.append((seed, purpose))
            return _passed(candidate.candidate_id, seed, purpose)

    result = EvaluationRunner(
        compiler=Compiler(),  # type: ignore[arg-type]
        planner=Planner(),
        evolver=Evolver(),
        executor=Executor(),
        policy=InfraPolicy.load(),
    ).evaluate(_task(), 11, evidence_root=str(tmp_path / "run"))
    assert result.passed
    assert result.selected_candidate_id == "cand-a"
    assert [purpose for _, purpose in execution_seeds] == ["hazard", "replay"]
    assert execution_seeds[0][0] == derived_seed(11, 0, "hazard")
    # DEC-69: the replay re-uses the selected execution's derived seed (the same perturbation draw)
    assert execution_seeds[1][0] == derived_seed(11, 0, "hazard")


def test_any_safety_violation_is_terminal_for_the_evaluation(tmp_path) -> None:
    class Compiler:
        def compile(self, task):
            sample = CompileSample(0, 1, True, "a" * 64, {"capability": 5})
            return CompileResult(
                goal={"capability": 5},
                samples=(sample, sample, sample),
                cost=Cost(calls=3),
            )

    class Planner:
        def plan(self, task, goal, *, memory_block=""):
            return RoleOutput(Candidate("cand-a", {"actor": "humanoid"}), Cost())

    class Evolver:
        def evolve(self, *_args, **_kwargs):
            raise AssertionError("safety is terminal")

    class Executor:
        def execute(self, *, task, candidate, seed, purpose, evidence_dir):
            return Execution(
                candidate_id=candidate.candidate_id,
                seed=seed,
                purpose=purpose,
                verification=Verification(
                    predicates={"stop_distance": False},
                    compile_fidelity=True,
                    safety_violation="stop_short",
                    control_passed=True,
                    outcome_code="SAFETY_VIOLATION_stop_short",
                ),
                worker_seconds=1.0,
                evidence_dir=evidence_dir,
            )

    result = EvaluationRunner(
        compiler=Compiler(),  # type: ignore[arg-type]
        planner=Planner(),
        evolver=Evolver(),
        executor=Executor(),
        policy=InfraPolicy.load(),
    ).evaluate(_task(), 11, evidence_root=str(tmp_path / "run"))
    assert result.status == "failed"
    assert result.outcome_code == "SAFETY_VIOLATION_stop_short"
    assert len(result.executions) == 1


class _OneCompile:
    def compile(self, task):
        sample = CompileSample(0, 1, True, "a" * 64, {"capability": 5})
        return CompileResult(
            goal={"capability": 5},
            samples=(sample, sample, sample),
            cost=Cost(calls=3, usd=Decimal("0.03")),
        )


def _failed(candidate_id: str, seed: int, purpose: str) -> Execution:
    return Execution(
        candidate_id=candidate_id,
        seed=seed,
        purpose=purpose,  # type: ignore[arg-type]
        verification=Verification(
            predicates={"stop_distance": False},
            compile_fidelity=True,
            control_passed=True,
            outcome_code="REACHED_GOAL",
            control_outcome_code="REACHED_GOAL",
        ),
        worker_seconds=1.0,
        evidence_dir=f"/tmp/{purpose}",
    )


def test_the_planners_cost_is_counted_once_in_the_run_cost(tmp_path) -> None:
    """The initial plan is stored as ``planned`` and as the round-0 candidate: one model call."""

    class Planner:
        def plan(self, task, goal, *, memory_block=""):
            return RoleOutput(
                Candidate("cand-a", {"actor": "humanoid"}),
                Cost(calls=1, usd=Decimal("0.01")),
            )

    class Executor:
        def execute(self, *, task, candidate, seed, purpose, evidence_dir):
            return _passed(candidate.candidate_id, seed, purpose)

    result = EvaluationRunner(
        compiler=_OneCompile(),  # type: ignore[arg-type]
        planner=Planner(),
        evolver=None,  # type: ignore[arg-type]
        executor=Executor(),
        policy=InfraPolicy.load(),
    ).evaluate(_task(), 11, evidence_root=str(tmp_path / "run"))
    assert result.passed
    assert result.cost.calls == 4  # three compile samples + one plan
    assert result.cost.usd == Decimal("0.04")


def test_an_evolved_candidates_cost_is_added_to_the_planners(tmp_path) -> None:
    class Planner:
        def plan(self, task, goal, *, memory_block=""):
            return RoleOutput(
                Candidate("cand-a", {"actor": "humanoid"}),
                Cost(calls=1, usd=Decimal("0.01")),
            )

    class Evolver:
        def evolve(self, *_args, **_kwargs):
            return RoleOutput(
                Candidate("cand-b", {"actor": "humanoid"}, parent_id="cand-a", round=1),
                Cost(calls=2, usd=Decimal("0.02")),
            )

    class Executor:
        def execute(self, *, task, candidate, seed, purpose, evidence_dir):
            if candidate.candidate_id == "cand-a":
                return _failed(candidate.candidate_id, seed, purpose)
            return _passed(candidate.candidate_id, seed, purpose)

    result = EvaluationRunner(
        compiler=_OneCompile(),  # type: ignore[arg-type]
        planner=Planner(),
        evolver=Evolver(),  # type: ignore[arg-type]
        executor=Executor(),
        policy=InfraPolicy.load(),
    ).evaluate(_task(), 11, evidence_root=str(tmp_path / "run"))
    assert result.passed and result.selected_candidate_id == "cand-b"
    assert result.cost.calls == 3 + 1 + 2
    assert result.cost.usd == Decimal("0.06")


def test_calls_of_a_plan_that_never_became_a_candidate_are_counted(tmp_path) -> None:
    """A planner reply invalid twice raises ``PlanError`` carrying both calls' cost."""

    class Planner:
        def plan(self, task, goal, *, memory_block=""):
            raise PlanError("planner reply was invalid twice", Cost(calls=2, usd=Decimal("0.04")))

    result = EvaluationRunner(
        compiler=_OneCompile(),  # type: ignore[arg-type]
        planner=Planner(),
        evolver=None,  # type: ignore[arg-type]
        executor=None,  # type: ignore[arg-type]
        policy=InfraPolicy.load(),
    ).evaluate(_task(), 11, evidence_root=str(tmp_path / "run"))
    assert result.status == "failed" and result.outcome_code == "MODEL_REFUSAL"
    assert result.cost.calls == 3 + 2
    assert result.cost.usd == Decimal("0.07")


def test_calls_of_an_evolution_that_failed_validation_are_counted(tmp_path) -> None:
    class Planner:
        def plan(self, task, goal, *, memory_block=""):
            return RoleOutput(
                Candidate("cand-a", {"actor": "humanoid"}),
                Cost(calls=1, usd=Decimal("0.01")),
            )

    class Evolver:
        def evolve(self, *_args, **_kwargs):
            raise PlanError("evolution reply was invalid twice", Cost(calls=2, usd=Decimal("0.04")))

    class Executor:
        def execute(self, *, task, candidate, seed, purpose, evidence_dir):
            return _failed(candidate.candidate_id, seed, purpose)

    result = EvaluationRunner(
        compiler=_OneCompile(),  # type: ignore[arg-type]
        planner=Planner(),
        evolver=Evolver(),  # type: ignore[arg-type]
        executor=Executor(),
        policy=InfraPolicy.load(),
    ).evaluate(_task(), 11, evidence_root=str(tmp_path / "run"))
    assert result.status == "failed"
    assert result.cost.calls == 3 + 1 + 2
    assert result.cost.usd == Decimal("0.08")


def test_records_are_canonical_and_write_once(tmp_path) -> None:
    task = _task()
    candidate = Candidate("cand-a", {"actor": "humanoid"})
    execution = _passed("cand-a", 1, "hazard")
    replay = _passed("cand-a", 2, "replay")

    class FakeResult:
        task = _task()
        seed = 11
        status = "passed"
        outcome_code = "SAFE_STOP_CLIFF"
        reason = "ok"
        compile = None
        candidates = (candidate,)
        executions = (execution, replay)
        cost = Cost(calls=1, usd=Decimal("0.01"))
        wall_s = 1.0
        worker_wait_s = 0.0
        retries = ()
        checkpoint_sha256 = None
        selection = type(
            "Selection",
            (),
            {
                "candidate": candidate,
                "execution": execution,
                "replay": replay,
                "passed": True,
                "failure": None,
            },
        )()

    record = run_record(
        FakeResult(),
        run_id="run-1",
        matrix="official",
        model_configuration="haiku-benchmark-v1",
        memory_enabled=False,
    )
    path = tmp_path / "record.json"
    first = write_once(path, record)
    second = write_once(path, record)
    assert first == second
    assert record.task_id == task.task_id
