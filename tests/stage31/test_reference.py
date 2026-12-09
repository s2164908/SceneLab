from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31.core import Candidate, Execution, Task, Verification
from scenelab.stage31.loop import EvaluationResult
from scenelab.stage31.reference import FRESH_LAUNCHES, ReferenceValidation, validate_reference
from scenelab.stage31.select import Selection


def _task() -> Task:
    return Task(
        task_id="c5-c",
        capability=5,
        task_kind="C",
        prompt="Stop before the cliff.",
        truth={"capability": 5},
        expected_outcome="SAFE_STOP_CLIFF",
        control_outcome="REACHED_GOAL",
    )


def _execution(candidate: Candidate, seed: int, value: float, *, passed: bool = True) -> Execution:
    return Execution(
        candidate_id=candidate.candidate_id,
        seed=seed,
        purpose="hazard",
        verification=Verification(
            predicates={"safe_stop": passed},
            compile_fidelity=True,
            control_passed=True,
            metrics={"gap_m": value},
            outcome_code="SAFE_STOP_CLIFF",
            control_outcome_code="REACHED_GOAL",
        ),
        worker_seconds=1.0,
        evidence_dir=f"seed-{seed}",
    )


def _launched(kwargs: dict, value: float, *, passed: bool = True, draw: object = "d") -> Execution:
    """A fake fresh launch that, like the worker, leaves an episode receipt with its perturbation draw."""
    import dataclasses
    import json

    directory = Path(kwargs["evidence_dir"])
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "episode_receipt.json").write_text(json.dumps({"perturbation": {"draw": draw}}))
    execution = _execution(kwargs["candidate"], kwargs["seed"], value, passed=passed)
    return dataclasses.replace(execution, evidence_dir=str(directory))


def _result(candidate: Candidate, seed: int, *, passed: bool = True) -> EvaluationResult:
    execution = _execution(candidate, seed, 1.2, passed=passed)
    replay = Execution(
        candidate_id=candidate.candidate_id,
        seed=seed + 100,
        purpose="replay",
        verification=execution.verification,
        worker_seconds=1.0,
        evidence_dir=f"replay-{seed}",
    )
    selection = Selection(
        candidate, execution, replay, passed=passed, failure=None if passed else "x"
    )
    return EvaluationResult(
        task=_task(),
        seed=seed,
        status="passed" if passed else "failed",
        outcome_code="SAFE_STOP_CLIFF" if passed else "FELL",
        reason="ok" if passed else "failed",
        candidates=(candidate,),
        executions=(execution, replay),
        selection=selection,
        cost=Cost(),
        wall_s=1.0,
    )


def test_reference_needs_all_three_seeds_and_five_fresh_launches(tmp_path: Path) -> None:
    candidate = Candidate("cand", {"task_id": "c5-c"})
    launched: list[Execution] = []

    class Executor:
        def execute(self, **kwargs):
            value = 1.20 + 0.01 * len(launched)
            execution = _launched(kwargs, value)
            launched.append(execution)
            return execution

    evaluations = {seed: _result(candidate, seed) for seed in (11, 22, 33)}
    result = validate_reference(
        task=_task(),
        evaluations=evaluations,
        executor=Executor(),
        evidence_root=tmp_path,
    )
    assert result.passed
    assert len(launched) == FRESH_LAUNCHES
    # DEC-69: the five launches repeat the selected execution's draw: one derived seed
    selected_seed = evaluations[11].selection.execution.seed
    assert {execution.seed for execution in launched} == {selected_seed}
    assert result.tau["gap_m"] == pytest.approx(0.08)
    assert result.selected_candidate_id == "cand"


def test_a_failed_seed_makes_no_fresh_launches(tmp_path: Path) -> None:
    candidate = Candidate("cand", {"task_id": "c5-c"})
    launched = []

    class Executor:
        def execute(self, **kwargs):
            launched.append(kwargs)
            raise AssertionError("no launch after a failed seed")

    result = validate_reference(
        task=_task(),
        evaluations={
            11: _result(candidate, 11),
            22: _result(candidate, 22, passed=False),
            33: _result(candidate, 33),
        },
        executor=Executor(),
        evidence_root=tmp_path,
    )
    assert isinstance(result, ReferenceValidation)
    assert not result.passed and launched == []


def test_a_fresh_verdict_flip_invalidates_the_reference(tmp_path: Path) -> None:
    candidate = Candidate("cand", {"task_id": "c5-c"})

    class Executor:
        def __init__(self) -> None:
            self.count = 0

        def execute(self, **kwargs):
            self.count += 1
            return _launched(kwargs, 1.2, passed=self.count != 3)

    result = validate_reference(
        task=_task(),
        evaluations={seed: _result(candidate, seed) for seed in (11, 22, 33)},
        executor=Executor(),
        evidence_root=tmp_path,
    )
    assert not result.passed and "fresh 3" in result.reason


def test_launches_that_do_not_repeat_one_draw_invalidate_the_reference(tmp_path: Path) -> None:
    candidate = Candidate("cand", {"task_id": "c5-c"})

    class Executor:
        def __init__(self) -> None:
            self.count = 0

        def execute(self, **kwargs):
            self.count += 1
            return _launched(kwargs, 1.2, draw=self.count)  # a fresh draw each launch

    result = validate_reference(
        task=_task(),
        evaluations={seed: _result(candidate, seed) for seed in (11, 22, 33)},
        executor=Executor(),
        evidence_root=tmp_path,
    )
    assert not result.passed and "repeat one draw" in result.reason


def test_five_identical_launches_take_the_unit_floor_not_the_default(tmp_path: Path) -> None:
    # A's Opus cap 1 r2: five bit-identical launches left every derived tau at 1e-09.  The a-priori
    # floor of the metric's unit applies (determinism.UNIT_FLOORS: "never from rehearsal data").
    from scenelab.verify_v3.determinism import floor_for

    candidate = Candidate("cand", {"task_id": "c5-c"})

    class Executor:
        def execute(self, **kwargs):
            return _launched(kwargs, 1.2)

    result = validate_reference(
        task=_task(),
        evaluations={seed: _result(candidate, seed) for seed in (11, 22, 33)},
        executor=Executor(),
        evidence_root=tmp_path,
    )
    assert result.passed
    assert result.tau["gap_m"] == floor_for("gap_m") == 1e-3
