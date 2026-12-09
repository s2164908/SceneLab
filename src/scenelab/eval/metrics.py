"""Outcome definitions and recomputation (plan section 6).

Every metric is computed from the raw :class:`~scenelab.eval.mvp.CaseResult` records (which carry
their own before/after measurements, run ids and observed usage), so a table value can always be
re-derived from the stored ledger instead of a summary that drifted from it. Denominators are all
started runs: failures, budget stops and operator-required outcomes stay in them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from scenelab.eval.mvp import CaseResult

SUCCESSIVE_ABLATIONS: tuple[tuple[str, str], ...] = (
    ("A", "B"),
    ("B", "C"),
    ("C", "D"),
    ("D", "E"),
    ("E", "F"),
)


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


@dataclass
class ConditionMetrics:
    condition: str
    started: int = 0
    accepted: int = 0
    repaired: int = 0
    defect_started: int = 0
    failed: int = 0
    budget_stopped: int = 0
    operator_required: int = 0
    cancelled: int = 0
    errors: int = 0
    first_pass_hard_success: int = 0
    initial_candidates: int = 0
    initial_hard_pass: int = 0
    repair_deltas: dict[str, list[float]] = field(default_factory=dict)
    children: int = 0
    candidates: int = 0
    max_debug_depth: int = 0
    exploration_rounds: int = 0
    inference_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    worker_seconds: float = 0.0
    wall_seconds: float = 0.0
    simulated_runs: int = 0

    @property
    def autonomous_acceptance_rate(self) -> float:
        """Accepted runs over every started run (failures and budget stops included)."""
        return _ratio(self.accepted, self.started)

    @property
    def repair_efficacy(self) -> float:
        """Repaired runs over seeded-defect runs; clean controls are not in the denominator."""
        return _ratio(self.repaired, self.defect_started)

    @property
    def first_pass_run_rate(self) -> float:
        """Runs whose any initial candidate passed every hard gate before repair."""
        return _ratio(self.first_pass_hard_success, self.started)

    @property
    def first_pass_candidate_rate(self) -> float:
        """Initial candidates that passed every hard gate (no hidden multi-try advantage)."""
        return _ratio(self.initial_hard_pass, self.initial_candidates)

    @property
    def usd_per_accepted(self) -> float | None:
        """All observed spend (failed runs included) per accepted run; None when none accepted."""
        return self.inference_usd / self.accepted if self.accepted else None

    @property
    def worker_minutes_per_accepted(self) -> float | None:
        return self.worker_seconds / 60.0 / self.accepted if self.accepted else None

    @property
    def wall_minutes_per_accepted(self) -> float | None:
        return self.wall_seconds / 60.0 / self.accepted if self.accepted else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "condition": self.condition,
            "started": self.started,
            "accepted": self.accepted,
            "repaired": self.repaired,
            "defect_started": self.defect_started,
            "failed": self.failed,
            "budget_stopped": self.budget_stopped,
            "operator_required": self.operator_required,
            "cancelled": self.cancelled,
            "errors": self.errors,
            "first_pass_hard_success": self.first_pass_hard_success,
            "initial_candidates": self.initial_candidates,
            "initial_hard_pass": self.initial_hard_pass,
            "autonomous_acceptance_rate": self.autonomous_acceptance_rate,
            "repair_efficacy": self.repair_efficacy,
            "first_pass_run_rate": self.first_pass_run_rate,
            "first_pass_candidate_rate": self.first_pass_candidate_rate,
            "repair_deltas": {key: list(values) for key, values in self.repair_deltas.items()},
            "children": self.children,
            "candidates": self.candidates,
            "max_debug_depth": self.max_debug_depth,
            "exploration_rounds": self.exploration_rounds,
            "inference_usd": self.inference_usd,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "worker_seconds": self.worker_seconds,
            "wall_seconds": self.wall_seconds,
            "usd_per_accepted": self.usd_per_accepted,
            "worker_minutes_per_accepted": self.worker_minutes_per_accepted,
            "wall_minutes_per_accepted": self.wall_minutes_per_accepted,
            "simulated_runs": self.simulated_runs,
        }


def condition_metrics(results: list[CaseResult]) -> list[ConditionMetrics]:
    """One row per condition with numerators and denominators, never a dropped case."""
    grouped: dict[str, ConditionMetrics] = {}
    for result in results:
        row = grouped.setdefault(result.condition, ConditionMetrics(condition=result.condition))
        row.started += 1
        row.accepted += int(result.accepted)
        row.repaired += int(result.repaired)
        if result.defect_class != "none":
            row.defect_started += 1
        if result.status in {"FAILED", "ERROR"}:
            row.failed += 1
        row.budget_stopped += int(result.status == "STOPPED_BUDGET")
        row.operator_required += int(result.status == "NEEDS_OPERATOR")
        row.cancelled += int(result.status == "CANCELLED")
        row.errors += int(result.error is not None)
        row.first_pass_hard_success += int(result.initial_hard_pass >= 1)
        row.initial_candidates += result.initial_candidates
        row.initial_hard_pass += result.initial_hard_pass
        if result.before_value is not None and result.after_value is not None:
            row.repair_deltas.setdefault(result.defect_id, []).append(
                result.after_value - result.before_value
            )
        row.children += result.children
        row.candidates += result.candidates
        row.max_debug_depth = max(row.max_debug_depth, result.debug_depth)
        row.exploration_rounds += result.exploration_rounds
        row.inference_usd += result.inference_usd
        row.input_tokens += result.input_tokens
        row.output_tokens += result.output_tokens
        row.worker_seconds += result.worker_seconds
        row.wall_seconds += result.wall_seconds
        row.simulated_runs += int(result.simulated)
    return sorted(grouped.values(), key=lambda row: row.condition)


@dataclass
class PairedDifference:
    """Treatment minus control over matched (case, generation seed) blocks only."""

    control: str
    treatment: str
    blocks: int
    unmatched_blocks: int
    accepted_delta: float
    repaired_delta: float
    inference_usd_delta: float
    worker_seconds_delta: float
    per_block: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "control": self.control,
            "treatment": self.treatment,
            "blocks": self.blocks,
            "unmatched_blocks": self.unmatched_blocks,
            "accepted_delta": self.accepted_delta,
            "repaired_delta": self.repaired_delta,
            "inference_usd_delta": self.inference_usd_delta,
            "worker_seconds_delta": self.worker_seconds_delta,
            "per_block": [dict(block) for block in self.per_block],
        }


def paired_differences(
    results: list[CaseResult], *, control: str, treatment: str
) -> PairedDifference:
    """Pair the two conditions by prompt block and generation seed.

    Correlated runs are never treated as independent samples: a block present for only one of the
    two conditions is counted as unmatched instead of being silently dropped or imputed.
    """
    by_block: dict[tuple[str, int], dict[str, CaseResult]] = {}
    for result in results:
        if result.condition not in {control, treatment}:
            continue
        slot = by_block.setdefault((result.case_id or result.defect_id, result.seed), {})
        if result.condition in slot:
            raise ValueError(
                f"two runs for {result.condition} in block {(result.case_id, result.seed)}"
            )
        slot[result.condition] = result
    matched = {key: pair for key, pair in sorted(by_block.items()) if len(pair) == 2}
    per_block = [
        {
            "case_id": key[0],
            "seed": key[1],
            "control_accepted": pair[control].accepted,
            "treatment_accepted": pair[treatment].accepted,
            "control_repaired": pair[control].repaired,
            "treatment_repaired": pair[treatment].repaired,
        }
        for key, pair in matched.items()
    ]

    def mean_delta(pick: Any) -> float:
        deltas = [pick(pair[treatment]) - pick(pair[control]) for pair in matched.values()]
        return sum(deltas) / len(deltas) if deltas else 0.0

    return PairedDifference(
        control=control,
        treatment=treatment,
        blocks=len(matched),
        unmatched_blocks=len(by_block) - len(matched),
        accepted_delta=mean_delta(lambda r: float(r.accepted)),
        repaired_delta=mean_delta(lambda r: float(r.repaired)),
        inference_usd_delta=mean_delta(lambda r: r.inference_usd),
        worker_seconds_delta=mean_delta(lambda r: r.worker_seconds),
        per_block=per_block,
    )


@dataclass
class EvaluationSummary:
    runs: int
    simulated_runs: int
    uncalibrated_runs: int
    conditions: list[ConditionMetrics]
    paired: list[PairedDifference]
    per_case: list[dict[str, Any]]

    def as_dict(self) -> dict[str, Any]:
        return {
            "runs": self.runs,
            "simulated_runs": self.simulated_runs,
            "uncalibrated_runs": self.uncalibrated_runs,
            "conditions": [row.as_dict() for row in self.conditions],
            "paired": [pair.as_dict() for pair in self.paired],
            "per_case": [dict(row) for row in self.per_case],
        }


def summarize_results(results: list[CaseResult]) -> EvaluationSummary:
    """Per-condition rows, successive-ablation paired differences and a per-case breakdown."""
    rows = condition_metrics(results)
    present = {row.condition for row in rows}
    paired = [
        paired_differences(results, control=control, treatment=treatment)
        for control, treatment in SUCCESSIVE_ABLATIONS
        if control in present and treatment in present
    ]
    per_case: dict[tuple[str, str], dict[str, Any]] = {}
    for result in results:
        key = (result.case_id or result.defect_id, result.condition)
        row = per_case.setdefault(
            key,
            {
                "case_id": key[0],
                "condition": key[1],
                "started": 0,
                "accepted": 0,
                "repaired": 0,
            },
        )
        row["started"] += 1
        row["accepted"] += int(result.accepted)
        row["repaired"] += int(result.repaired)
    return EvaluationSummary(
        runs=len(results),
        simulated_runs=sum(1 for result in results if result.simulated),
        uncalibrated_runs=sum(1 for result in results if not result.v_calibrated),
        conditions=rows,
        paired=paired,
        per_case=[per_case[key] for key in sorted(per_case)],
    )


def recompute_from_raw(records: list[dict[str, Any]]) -> list[ConditionMetrics]:
    """Rebuild every metric from the serialized ledger (the report's recomputation check)."""
    return condition_metrics([CaseResult.from_dict(record) for record in records])


def encode_raw(results: list[CaseResult]) -> list[dict[str, Any]]:
    return [result.as_dict() for result in results]
