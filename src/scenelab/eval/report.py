"""Reports and pilot admission for the evaluation harness (plan T19, section 6).

Every number in ``summary.json`` is derived from the ledger's raw rows, and :func:`verify_report`
recomputes it from the ledger so a hand-edited or stale summary is detected. Admission follows the
preregistered rule: if the 180-run held-out schedule does not fit the booked worker capacity, the only
allowed reduction is the fixed first-five-prompt, all-six-conditions set; a condition is never dropped.
"""

from __future__ import annotations

import csv
import io
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.runs import BudgetLimits
from scenelab.eval.conditions import all_conditions
from scenelab.eval.harness import (
    GENERATION_SEEDS,
    HELDOUT_SUITE,
    BenchmarkResult,
    BenchmarkSuite,
    read_ledger_results,
)
from scenelab.eval.metrics import EvaluationSummary, summarize_results
from scenelab.eval.mvp import CaseResult

SCHEMA_VERSION = "1.0"
CONTINGENCY = 0.20
SIMULATED_NOTE = (
    "simulated evidence: this report exercises the harness mechanics end to end; it is not a real "
    "A/B result and cannot support a research claim"
)
UNCALIBRATED_NOTE = (
    " V was the uncalibrated interim rule for at least one run, so an acceptance here is a "
    "pipeline outcome, not a calibrated research acceptance."
)
REAL_NOTE = (
    "real executor evidence; descriptive summaries over matched blocks, with no significance claim "
    "and no generalisation beyond the engineering fixtures"
)
HELDOUT_NOTE = (
    "real executor evidence from the held-out A-F pilot (WS8, DEC-24), judged by the frozen "
    "agent-calibrated V (DEC-25); descriptive summaries over matched blocks of ten prompts from one "
    "task family, with no significance claim; the pilot's analysis is S3-B43's"
)


# --- report files -------------------------------------------------------------------------------- #
def _csv_text(slots: Sequence[Any], results: Sequence[CaseResult]) -> str:
    buffer = io.StringIO()
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    for slot, result in zip(slots, results, strict=True):
        row = {"block": slot.block, "position": slot.position, **result.as_dict()}
        row["steps"] = "|".join(row["steps"])
        rows.append(row)
        columns = columns or list(row)
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _percent(value: float) -> str:
    return f"{100.0 * value:.0f}%"


def _optional(value: float | None, fmt: str) -> str:
    return "n/a" if value is None else format(value, fmt)


def _markdown(summary: EvaluationSummary, header: dict[str, Any], note: str) -> str:
    lines = [
        f"# Benchmark report: {header['suite']}",
        "",
        f"> {note}",
        "",
        f"Suite hash `{header['suite_sha256'][:16]}`, evaluation seed {header['evaluation_seed']}, "
        f"conditions {', '.join(header['conditions'])}, generation seeds {header['seeds']}. "
        f"{summary.runs} runs are recorded; every started run is in each denominator.",
        "",
        "| Condition | Started | Accepted | Rate | Repaired | Repair efficacy | First-pass (run) | "
        "First-pass (candidate) | Failed | Budget stops | Errors | USD | Worker min | USD per accepted |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in summary.conditions:
        lines.append(
            f"| {row.condition} | {row.started} | {row.accepted} | "
            f"{_percent(row.autonomous_acceptance_rate)} | "
            f"{row.repaired}/{row.defect_started} | {_percent(row.repair_efficacy)} | "
            f"{row.first_pass_hard_success}/{row.started} | "
            f"{row.initial_hard_pass}/{row.initial_candidates} | {row.failed} | "
            f"{row.budget_stopped} | {row.errors} | {row.inference_usd:.4f} | "
            f"{row.worker_seconds / 60.0:.1f} | {_optional(row.usd_per_accepted, '.4f')} |"
        )
    if summary.paired:
        lines += [
            "",
            "Paired differences (treatment minus control) over matched case and seed blocks; "
            "correlated runs are shown as blocks, not as independent samples.",
            "",
            "| Pair | Matched blocks | Unmatched | Accepted delta | Repaired delta | USD delta | "
            "Worker s delta |",
            "|---|---|---|---|---|---|---|",
        ]
        for pair in summary.paired:
            lines.append(
                f"| {pair.treatment} - {pair.control} | {pair.blocks} | {pair.unmatched_blocks} | "
                f"{pair.accepted_delta:+.2f} | {pair.repaired_delta:+.2f} | "
                f"{pair.inference_usd_delta:+.4f} | {pair.worker_seconds_delta:+.1f} |"
            )
    lines += ["", "| Case | Condition | Started | Accepted | Repaired |", "|---|---|---|---|---|"]
    lines += [
        f"| {row['case_id']} | {row['condition']} | {row['started']} | {row['accepted']} | "
        f"{row['repaired']} |"
        for row in summary.per_case
    ]
    return "\n".join(lines) + "\n"


def _summary_payload(
    summary: EvaluationSummary, header: dict[str, Any], *, scheduled: int, note: str
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "suite": header["suite"],
        "suite_sha256": header["suite_sha256"],
        "evaluation_seed": header["evaluation_seed"],
        "seeds": header["seeds"],
        "frozen": header["frozen"],
        "executor": header["executor"],
        "live": header["live"],
        "scheduled": scheduled,
        "simulated": summary.simulated_runs > 0,
        "v_calibrated": summary.runs > 0 and summary.uncalibrated_runs == 0,
        "note": note,
        **summary.as_dict(),
    }


def write_report(
    out_dir: Path, outcome: BenchmarkResult, *, suite: BenchmarkSuite
) -> dict[str, Any]:
    """Write runs.csv, summary.json and summary.md next to the ledger and return the summary."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    done_slots = [slot for slot in outcome.schedule if slot not in outcome.remaining]
    summary = summarize_results(outcome.results)
    real_note = HELDOUT_NOTE if any(case.split == "heldout" for case in suite.cases) else REAL_NOTE
    note = SIMULATED_NOTE if summary.simulated_runs else real_note
    if summary.uncalibrated_runs:
        note += UNCALIBRATED_NOTE
    payload = _summary_payload(summary, outcome.header, scheduled=len(outcome.schedule), note=note)
    payload["remaining"] = len(outcome.remaining)
    payload["suite_cases"] = [case.case_id for case in suite.cases]
    (out_dir / "runs.csv").write_text(
        _csv_text(done_slots, outcome.results), encoding="utf-8", newline="\n"
    )
    (out_dir / "summary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    (out_dir / "summary.md").write_text(
        _markdown(summary, outcome.header, note), encoding="utf-8", newline="\n"
    )
    return payload


def verify_report(out_dir: Path, ledger_path: Path) -> list[str]:
    """Recompute the report from the raw ledger; every discrepancy is returned (empty = verified)."""
    out_dir = Path(out_dir)
    header, results = read_ledger_results(ledger_path)
    problems: list[str] = []
    expected = summarize_results(results).as_dict()
    try:
        stored = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"summary.json is unreadable: {exc}"]
    for key in ("runs", "simulated_runs", "uncalibrated_runs", "conditions", "paired", "per_case"):
        if stored.get(key) != expected[key]:
            problems.append(f"summary.json {key} does not match the ledger")
    if stored.get("suite_sha256") != header.get("suite_sha256"):
        problems.append("summary.json names a different suite than the ledger")
    try:
        rows = list(csv.DictReader(io.StringIO((out_dir / "runs.csv").read_text(encoding="utf-8"))))
    except OSError as exc:
        return [*problems, f"runs.csv is unreadable: {exc}"]
    if sorted(row["run_id"] for row in rows) != sorted(str(r.run_id) for r in results):
        problems.append("runs.csv does not list the ledger's runs")
    return problems


# --- pilot admission ----------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AdmissionReport:
    decision: str  # "full" | "fallback_five_prompts" | "not_admitted"
    reason: str
    runs: int
    prompt_ids: tuple[str, ...]
    conditions: tuple[str, ...]
    measured_runs: int
    p90_worker_s: float
    p90_wall_s: float
    contingency: float
    demand_worker_hours: float
    demand_full_worker_hours: float
    demand_fallback_worker_hours: float
    available_worker_hours: float
    model_envelope_usd: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "reason": self.reason,
            "runs": self.runs,
            "prompt_ids": list(self.prompt_ids),
            "conditions": list(self.conditions),
            "measured_runs": self.measured_runs,
            "p90_worker_s": self.p90_worker_s,
            "p90_wall_s": self.p90_wall_s,
            "contingency": self.contingency,
            "demand_worker_hours": self.demand_worker_hours,
            "demand_full_worker_hours": self.demand_full_worker_hours,
            "demand_fallback_worker_hours": self.demand_fallback_worker_hours,
            "available_worker_hours": self.available_worker_hours,
            "model_envelope_usd": self.model_envelope_usd,
        }


def nearest_rank(values: Sequence[float], fraction: float) -> float:
    """Nearest-rank percentile: the value at rank ceil(fraction * n) of the sorted sample."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return float(ordered[max(1, math.ceil(fraction * len(ordered))) - 1])


def estimate_pilot_capacity(
    engineering_results: Sequence[CaseResult],
    available_worker_hours: float,
    *,
    contingency: float = CONTINGENCY,
    heldout: BenchmarkSuite | None = None,
) -> AdmissionReport:
    """Choose the full 180-run held-out schedule, the frozen 90-run fallback, or neither.

    Demand is runs x p90 worker seconds x (1 + contingency); the p90 is taken over every engineering
    run, failures included, so an expensive or unsuccessful run can never be left out of the estimate.
    """
    from scenelab.eval.harness import load_suite

    suite = heldout or load_suite(HELDOUT_SUITE)
    conditions = tuple(all_conditions())
    per_prompt_runs = len(GENERATION_SEEDS) * len(conditions)
    full_runs = len(suite.cases) * per_prompt_runs
    fallback = suite.fallback()
    fallback_runs = len(fallback.cases) * per_prompt_runs
    worker_s = [result.worker_seconds for result in engineering_results]
    wall_s = [result.wall_seconds for result in engineering_results]
    p90_worker, p90_wall = nearest_rank(worker_s, 0.9), nearest_rank(wall_s, 0.9)

    def hours(runs: int) -> float:
        return runs * p90_worker * (1.0 + contingency) / 3600.0

    demand_full, demand_fallback = hours(full_runs), hours(fallback_runs)
    measured = sum(1 for value in worker_s if value > 0)
    envelope = float(BudgetLimits().inference_usd)

    def report(
        decision: str, reason: str, runs: int, ids: tuple[str, ...], demand: float
    ) -> AdmissionReport:
        return AdmissionReport(
            decision=decision,
            reason=reason,
            runs=runs,
            prompt_ids=ids,
            conditions=conditions,
            measured_runs=measured,
            p90_worker_s=p90_worker,
            p90_wall_s=p90_wall,
            contingency=contingency,
            demand_worker_hours=demand,
            demand_full_worker_hours=demand_full,
            demand_fallback_worker_hours=demand_fallback,
            available_worker_hours=available_worker_hours,
            model_envelope_usd=runs * envelope,
        )

    if measured == 0:
        return report(
            "not_admitted",
            "no engineering run has measured worker time, so demand cannot be estimated; "
            "run the engineering comparison on the real executor first",
            0,
            (),
            0.0,
        )
    if demand_full <= available_worker_hours:
        return report(
            "full",
            f"the {full_runs}-run schedule needs {demand_full:.2f} worker-hours of "
            f"{available_worker_hours:.2f} available",
            full_runs,
            tuple(case.case_id for case in suite.cases),
            demand_full,
        )
    if demand_fallback <= available_worker_hours:
        return report(
            "fallback_five_prompts",
            f"the {full_runs}-run schedule needs {demand_full:.2f} worker-hours of "
            f"{available_worker_hours:.2f} available; the preregistered {fallback_runs}-run "
            f"five-prompt set needs {demand_fallback:.2f} (all six conditions kept)",
            fallback_runs,
            tuple(case.case_id for case in fallback.cases),
            demand_fallback,
        )
    return report(
        "not_admitted",
        f"even the preregistered {fallback_runs}-run five-prompt fallback needs "
        f"{demand_fallback:.2f} worker-hours of {available_worker_hours:.2f} available; reserve "
        "more capacity rather than dropping a condition",
        0,
        (),
        0.0,
    )
