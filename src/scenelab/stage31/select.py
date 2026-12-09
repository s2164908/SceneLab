"""Final-selection rules, kept independent of model and Unity calls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from scenelab.stage31.core import SAFETY_PREFIX, Candidate, Execution, Task, Verification


@dataclass(frozen=True)
class Selection:
    candidate: Candidate
    execution: Execution
    replay: Execution
    passed: bool
    failure: str | None = None


def safety_code(verification: Verification) -> str | None:
    if verification.safety_violation is None:
        return None
    kind = verification.safety_violation.removeprefix(SAFETY_PREFIX)
    return f"{SAFETY_PREFIX}{kind}"


def outcome_matches(task: Task, verification: Verification) -> bool:
    frozen_outcomes = task.truth.get("hazard_outcomes")
    allowed = (
        {outcome for outcome in frozen_outcomes if isinstance(outcome, str)}
        if isinstance(frozen_outcomes, list)
        else {task.expected_outcome}
    )
    if not allowed or verification.outcome_code is None or verification.outcome_code not in allowed:
        return False
    if task.control_outcome is not None:
        if not verification.control_passed:
            return False
        if (
            verification.control_outcome_code is not None
            and verification.control_outcome_code != task.control_outcome
        ):
            return False
    return True


def candidate_passed(task: Task, execution: Execution) -> bool:
    """Every predicate, compile fidelity, the benign control and the as-reported outcome."""
    return (
        execution.verification.passed
        and safety_code(execution.verification) is None
        and outcome_matches(task, execution.verification)
    )


def select_first_passing(
    task: Task,
    candidates: list[Candidate],
    executions: list[Execution],
    replay: Execution,
) -> Selection | None:
    """The first candidate, in execution order, that passes every required predicate.

    Passing the in-loop execution is necessary but not sufficient: the fresh-launch replay must keep
    every verdict.  This function never chooses a higher-scoring later candidate.
    """
    by_id = {execution.candidate_id: execution for execution in executions}
    for candidate in candidates:
        execution = by_id.get(candidate.candidate_id)
        if execution is None or not candidate_passed(task, execution):
            continue
        if replay.candidate_id != candidate.candidate_id:
            raise ValueError("replay belongs to another candidate")
        failure: str | None = None
        if safety_code(replay.verification) is not None:
            failure = safety_code(replay.verification)
        elif not candidate_passed(task, replay):
            failed = list(replay.verification.failed)
            if not outcome_matches(task, replay.verification):
                failed.append("outcome_code")
            failure = "REPLAY_FIDELITY:" + ",".join(failed or ["unknown"])
        return Selection(
            candidate=candidate,
            execution=execution,
            replay=replay,
            passed=failure is None,
            failure=failure,
        )
    return None


SAFETY_FAILURES: Final = (
    "contact",
    "predicted_impact",
    "water_entry",
    "cliff_overrun",
    "stop_short",
)

__all__ = [
    "SAFETY_FAILURES",
    "Selection",
    "candidate_passed",
    "outcome_matches",
    "safety_code",
    "select_first_passing",
]
