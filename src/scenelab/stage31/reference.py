"""Opus reference validation: three eval seeds, one final selection, five fresh launches."""

from __future__ import annotations

import inspect
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from scenelab.stage31.core import Execution, Executor, Task
from scenelab.stage31.loop import EvaluationResult
from scenelab.stage31.select import candidate_passed, safety_code
from scenelab.verify_v3.determinism import (
    derive_tau,
    floor_for,
    tau_launches_share_one_draw,
)

REFERENCE_SEEDS: Final = (11, 22, 33)
FRESH_LAUNCHES: Final = 5


@dataclass(frozen=True)
class ReferenceValidation:
    passed: bool
    reason: str
    selected_candidate_id: str | None
    fresh_launches: tuple[Execution, ...]
    tau: dict[str, float]

    def as_json(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "reason": self.reason,
            "selected_candidate_id": self.selected_candidate_id,
            "fresh_launches": [
                {
                    "seed": execution.seed,
                    "worker_seconds": execution.worker_seconds,
                    "verification": {
                        "predicates": dict(execution.verification.predicates),
                        "compile_fidelity": execution.verification.compile_fidelity,
                        "control_passed": execution.verification.control_passed,
                        "metrics": dict(execution.verification.metrics),
                        "outcome_code": execution.verification.outcome_code,
                        "control_outcome_code": execution.verification.control_outcome_code,
                        "safety_violation": execution.verification.safety_violation,
                    },
                    "evidence_dir": execution.evidence_dir,
                }
                for execution in self.fresh_launches
            ],
            "tau": dict(sorted(self.tau.items())),
        }


def validate_reference(
    *,
    task: Task,
    evaluations: Mapping[int, EvaluationResult],
    executor: Executor,
    evidence_root: Path,
) -> ReferenceValidation:
    """Validate the reference from the three independent evaluations.

    The seed-11 final selection is used for the five fresh launches.  All three seed
    evaluations must pass, the selected launch and every fresh launch must keep every predicate,
    and τ is the maximum spread-derived tolerance over the five launches for each metric.
    """
    if tuple(sorted(evaluations)) != REFERENCE_SEEDS:
        raise ValueError(f"reference evaluations must cover seeds {REFERENCE_SEEDS}")
    failures = [
        f"seed {seed}: {result.reason}"
        for seed, result in sorted(evaluations.items())
        if not result.passed or result.selection is None or not result.selection.passed
    ]
    if failures:
        return ReferenceValidation(False, "; ".join(failures), None, (), {})
    selected = evaluations[REFERENCE_SEEDS[0]].selection
    if selected is None:
        return ReferenceValidation(False, "seed 11 has no final selection", None, (), {})
    candidate = selected.candidate
    goal = evaluations[REFERENCE_SEEDS[0]].goal
    identifier = candidate.candidate_id
    # DEC-69: the five tau launches repeat ONE draw, the selected execution's, so the spread they
    # show is launch nondeterminism only; seeds 11/22/33 keep their own draws.
    launch_seed = selected.execution.seed
    fresh: list[Execution] = []
    launches: list[dict[str, float]] = []
    reasons: list[str] = []
    for index in range(FRESH_LAUNCHES):
        arguments: dict[str, Any] = {
            "task": task,
            "candidate": candidate,
            "seed": launch_seed,
            "purpose": "replay",
            "evidence_dir": str(evidence_root / f"fresh-{index + 1}"),
        }
        if "goal" in inspect.signature(executor.execute).parameters:
            arguments["goal"] = goal
        execution = executor.execute(**arguments)
        fresh.append(execution)
        violation = safety_code(execution.verification)
        if violation is not None:
            reasons.append(f"fresh {index + 1}: {violation}")
        elif not candidate_passed(task, execution):
            failed = list(execution.verification.failed)
            reasons.append(f"fresh {index + 1}: {','.join(failed or ['verdict'])}")
        metrics = {key: float(value) for key, value in execution.verification.metrics.items()}
        if metrics:
            launches.append(metrics)
    shared, shared_reason = tau_launches_share_one_draw(
        [Path(execution.evidence_dir) for execution in fresh]
    )
    if not shared:
        reasons.append(f"tau: the five launches must repeat one draw: {shared_reason}")
    tau: dict[str, float] = {}
    if len(launches) == FRESH_LAUNCHES:
        try:
            # the a-priori floor of each metric's unit (never the 1e-09 default: five identical
            # launches would otherwise leave every tau at it)
            names = set().union(*(set(launch) for launch in launches))
            tau = derive_tau(launches, floors={name: floor_for(name) for name in names})
        except ValueError as exc:
            reasons.append(f"tau: {exc}")
    else:
        reasons.append("tau: every fresh launch must report at least one metric")
    return ReferenceValidation(
        passed=not reasons,
        reason="; ".join(reasons) if reasons else "all seeds and five fresh launches pass",
        selected_candidate_id=identifier,
        fresh_launches=tuple(fresh),
        tau=tau,
    )


__all__ = [
    "FRESH_LAUNCHES",
    "REFERENCE_SEEDS",
    "ReferenceValidation",
    "validate_reference",
]
