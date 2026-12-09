"""The held-out A-F pilot's analysis and report (S3-B43; plan section 6, Stage 2 plan O8.2 and O8.4).

Written before any held-out outcome was read, against the preregistration
(``benchmarks/heldout_v1.lock.json``) and the admission record, and tested on synthetic ledgers only.
Every table value is a pure function of the raw ledger: :func:`write_pilot_report` renders the
report from it and :func:`verify_pilot_report` renders it again and compares every file byte for byte,
so a hand edit, a stale export or a dropped run is reported.

What the report holds (definitions fixed here, before outcomes):

* **coverage**: every admitted slot has a recorded result or an explicit ``NOT_RUN`` row; complete
  balanced blocks (one prompt and generation seed with all six conditions) are counted for the
  admitted schedule and for the preregistered five-prompt fallback, which is its first 90 slots;
* **autonomous accepted completion**: accepted runs over started runs, and over admitted runs (a
  run that never started counts against its condition there), with every status kept;
* **first-pass hard success**: run level (any initial candidate passed every hard gate before
  repair) and per initial candidate, so D-F's three initial candidates carry no hidden advantage;
* **target adherence**: the winner's measured pipe length within 0.05 m of the prompts' 20 m (the
  tolerance of the EditMode test ``CentrelineLength_Is20m_Within5cm``), over started runs; a
  structural check independent of V;
* **numeric score Q**: the winner's rank score, summarised over accepted runs and, separately, over
  runs that were not accepted, so an invalid but attractive winner never counts as accepted quality;
* **compute efficiency**: US$, tokens, worker and wall minutes over every run, failed ones
  included, then per accepted run and as accepted runs per US$ and per worker-hour;
* **interaction behaviour**: candidates, children, debug depth, exploration rounds, and from each
  run's recorded report the rankings, decision tasks, visual-gate verdicts, goal-compiler fallbacks,
  where the initial scenes came from and the targeted searches;
* **marginal differences**: B-A, C-B, D-C, E-D and F-E over matched prompt and seed blocks only,
  with unmatched blocks counted, never imputed; the per-block rows are kept.

Nothing here tests a hypothesis: ten prompts of one task family and three seeds support descriptive
summaries only, and every acceptance rests on the frozen agent-calibrated V (DEC-25).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.eval.harness import (
    EVALUATION_SEED,
    HELDOUT_SUITE,
    RunSlot,
    build_schedule,
    load_suite,
)
from scenelab.eval.metrics import SUCCESSIVE_ABLATIONS
from scenelab.eval.mvp import CaseResult

REPORT_SCHEMA = "1.1"
TARGET_LENGTH_M = 20.0
TARGET_TOLERANCE_M = 0.05
NOT_RUN = "NOT_RUN"

# Model epochs, declared on 2026-10-19 before any held-out outcome was read. DeepSeek announced on 17 Oct 2026 that
# the alias ``deepseek-flash`` is served by DeepSeek-V4.1-Flash-1017 (api-docs.deepseek.com/news/news1017). The API
# echoes the alias and reports no per-call version, so the split is by the pilot's own pause: it stopped after block 10
# (66 runs, Sat 17 Oct 06:46 AEDT) and restarted on Sun 18 Oct 14:49 AEDT, and the release most likely landed between
# the two (probable, not provable). A block never straddles the pause, so a paired difference (which lives inside one
# block) always lies inside one epoch. (label, first block, last block or None); block numbers are the schedule's.
MODEL_EPOCHS: tuple[tuple[str, int, int | None], ...] = (
    ("V4.1-Flash (before the 17 Oct pause)", 0, 10),
    ("V4.1-Flash-1017 (after the 18 Oct restart)", 11, None),
)
STATUSES = (
    "ACCEPTED",
    "FAILED",
    "STOPPED_BUDGET",
    "NEEDS_OPERATOR",
    "CANCELLED",
    "ERROR",
)
LABEL = (
    "Held-out A-F pilot (WS8, DEC-24), judged by the frozen agent-calibrated visual gate V "
    "(visual-gate-v1; DEC-17, DEC-25): every acceptance here is agent-calibrated. Descriptive "
    "summaries of ten prompts from one task family and three generation seeds; no hypothesis is "
    "tested and nothing here generalises beyond this task family."
)


class PilotReportError(ValueError):
    """The ledger cannot be analysed against this plan (a foreign or duplicated row)."""


# --- the preregistered plan ---------------------------------------------------------------------- #
@dataclass(frozen=True)
class PilotPlan:
    """The admitted schedule, from the held-out lock and the admission record."""

    pilot_id: str
    decision: str
    prompt_ids: tuple[str, ...]
    fallback_prompt_ids: tuple[str, ...]
    conditions: tuple[str, ...]
    seeds: tuple[int, ...]
    slots: tuple[RunSlot, ...]
    lock_sha256: str
    admission_sha256: str | None = None

    @classmethod
    def from_lock(
        cls,
        lock: dict[str, Any],
        *,
        decision: str = "full",
        lock_sha256: str = "",
        admission_sha256: str | None = None,
    ) -> PilotPlan:
        """The plan the lock preregistered, for the full schedule or the frozen fallback.

        The schedule is rebuilt from the suite and must hash to the lock's schedule record, so a
        plan can never describe another order than the one that was frozen.
        """
        if decision not in {"full", "fallback_five_prompts"}:
            raise PilotReportError(f"no schedule was admitted (decision {decision!r})")
        suite = load_suite(HELDOUT_SUITE)
        ids = [case["case_id"] for case in lock["suite"]["cases"]]
        if [case.case_id for case in suite.cases] != ids:
            raise PilotReportError("the held-out suite's prompt ids differ from the lock's")
        fallback = tuple(lock["fallback"]["case_ids"])
        chosen = suite if decision == "full" else suite.fallback()
        record = lock["schedule"] if decision == "full" else lock["fallback"]["schedule"]
        seeds = tuple(lock["generation_seeds"])
        conditions = tuple(lock["conditions"])
        slots = build_schedule(
            chosen, conditions, replicates=len(seeds), evaluation_seed=lock["evaluation_seed"]
        )
        canonical = json.dumps(
            [slot.as_dict() for slot in slots], sort_keys=True, separators=(",", ":")
        )
        if (
            len(slots) != record["runs"]
            or hashlib.sha256(canonical.encode("utf-8")).hexdigest() != record["sha256"]
        ):
            raise PilotReportError("the rebuilt schedule does not match the lock's frozen order")
        return cls(
            pilot_id="pilot-v1",
            decision=decision,
            prompt_ids=tuple(case.case_id for case in chosen.cases),
            fallback_prompt_ids=fallback,
            conditions=conditions,
            seeds=seeds,
            slots=tuple(slots),
            lock_sha256=lock_sha256,
            admission_sha256=admission_sha256,
        )

    @classmethod
    def from_files(cls, lock_path: Path, admission_path: Path) -> PilotPlan:
        lock_raw = Path(lock_path).read_bytes()
        admission_raw = Path(admission_path).read_bytes()
        admission = json.loads(admission_raw.decode("utf-8"))
        lock_sha = hashlib.sha256(lock_raw).hexdigest()
        if admission.get("heldout_lock_sha256") != lock_sha:
            raise PilotReportError("the admission record names another held-out lock")
        return cls.from_lock(
            json.loads(lock_raw.decode("utf-8")),
            decision=str(admission.get("decision")),
            lock_sha256=lock_sha,
            admission_sha256=hashlib.sha256(admission_raw).hexdigest(),
        )


# --- reading the raw ledger ---------------------------------------------------------------------- #
@dataclass
class PilotLedger:
    header: dict[str, Any]
    results: list[CaseResult]
    details: dict[str, dict[str, Any]]


def read_pilot_ledger(path: Path) -> PilotLedger:
    """Header, every finished slot's result and its recorded detail (keyed by run id)."""
    lines = [line for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    records: list[dict[str, Any]] = []
    for number, line in enumerate(lines, start=1):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            if number == len(lines):
                continue  # a torn final line: that slot did not finish and will rerun
            raise PilotReportError(f"{Path(path).name}:{number}: corrupt ledger line") from exc
    if not records or records[0].get("type") != "header":
        raise PilotReportError(f"{Path(path).name}: the first record is not a header")
    results: list[CaseResult] = []
    details: dict[str, dict[str, Any]] = {}
    for record in records[1:]:
        if record.get("type") != "slot":
            continue
        result = CaseResult.from_dict(record["result"])
        results.append(result)
        if isinstance(record.get("detail"), dict):
            details[str(result.run_id)] = record["detail"]
    return PilotLedger(header=records[0], results=results, details=details)


# --- the analysis -------------------------------------------------------------------------------- #
def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def _mean(values: Sequence[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _median(values: Sequence[float]) -> float | None:
    return float(statistics.median(values)) if values else None


def target_adherent(result: CaseResult) -> bool:
    """The winner's measured pipe length is within the EditMode test's 0.05 m of 20 m."""
    return (
        result.after_value is not None
        # inclusive, with a margin for the float representation of a value such as 20.05
        and abs(result.after_value - TARGET_LENGTH_M) <= TARGET_TOLERANCE_M + 1e-9
    )


def _count(mapping: dict[str, int], key: str, amount: int = 1) -> None:
    mapping[key] = mapping.get(key, 0) + amount


def _interaction(
    results: Sequence[CaseResult], details: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    rankings = 0
    tasks: dict[str, int] = {}
    gates: dict[str, int] = {}
    goal_fallbacks = 0
    scene_origins: dict[str, int] = {}
    searches = {"questions": 0, "with_sources": 0, "failed": 0, "skipped": 0, "sources": 0}
    with_detail = 0
    for result in results:
        detail = details.get(str(result.run_id))
        if not detail:
            continue
        with_detail += 1
        report = detail.get("prompt_run") or {}
        rankings += int(report.get("rankings") or 0)
        for role, number in sorted((report.get("tasks") or {}).items()):
            _count(tasks, str(role), int(number))
        for verdict, number in sorted((report.get("visual_gates") or {}).items()):
            _count(gates, str(verdict), int(number))
        goal_fallbacks += int(bool(report.get("goal_fallback")))
        for scene in report.get("scenes") or []:
            _count(scene_origins, str(scene.get("origin", "unknown")))
        for search in detail.get("retrievals") or []:
            searches["questions"] += 1
            sources = len(search.get("sources") or [])
            searches["sources"] += sources
            if search.get("skip_reason"):
                searches["skipped"] += 1
            elif sources:
                searches["with_sources"] += 1
            else:
                searches["failed"] += 1
    return {
        "runs_with_detail": with_detail,
        "candidates": sum(r.candidates for r in results),
        "initial_candidates": sum(r.initial_candidates for r in results),
        "children": sum(r.children for r in results),
        "max_debug_depth": max((r.debug_depth for r in results), default=0),
        "exploration_rounds": sum(r.exploration_rounds for r in results),
        "rankings": rankings,
        "decision_tasks": dict(sorted(tasks.items())),
        "visual_gate_verdicts": dict(sorted(gates.items())),
        "goal_fallbacks": goal_fallbacks,
        "initial_scene_origins": dict(sorted(scene_origins.items())),
        "targeted_searches": searches,
    }


def _condition_row(
    condition: str,
    admitted: int,
    results: Sequence[CaseResult],
    details: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    started = len(results)
    accepted = sum(1 for r in results if r.accepted)
    statuses = {status: 0 for status in STATUSES}
    for result in results:
        _count(statuses, result.status if result.status in STATUSES else "OTHER")
    first_pass = sum(1 for r in results if r.initial_hard_pass >= 1)
    initial = sum(r.initial_candidates for r in results)
    initial_pass = sum(r.initial_hard_pass for r in results)
    adherent = sum(1 for r in results if target_adherent(r))
    q_accepted = [r.winner_score for r in results if r.accepted and r.winner_score is not None]
    q_other = [r.winner_score for r in results if not r.accepted and r.winner_score is not None]
    usd = sum(r.inference_usd for r in results)
    worker_s = sum(r.worker_seconds for r in results)
    wall_s = sum(r.wall_seconds for r in results)
    return {
        "condition": condition,
        "admitted": admitted,
        "started": started,
        "not_run": admitted - started,
        "statuses": statuses,
        "errors": sum(1 for r in results if r.error is not None),
        "accepted": accepted,
        "accepted_over_started": _ratio(accepted, started),
        "accepted_over_admitted": _ratio(accepted, admitted),
        "first_pass_runs": first_pass,
        "first_pass_over_started": _ratio(first_pass, started),
        "initial_candidates": initial,
        "initial_hard_pass": initial_pass,
        "first_pass_per_initial_candidate": _ratio(initial_pass, initial),
        "target_adherent": adherent,
        "target_adherent_over_started": _ratio(adherent, started),
        "q_accepted": {
            "runs": len(q_accepted),
            "mean": _mean(q_accepted),
            "median": _median(q_accepted),
        },
        "q_not_accepted": {
            "runs": len(q_other),
            "mean": _mean(q_other),
            "median": _median(q_other),
        },
        "inference_usd": usd,
        "input_tokens": sum(r.input_tokens for r in results),
        "output_tokens": sum(r.output_tokens for r in results),
        "worker_minutes": worker_s / 60.0,
        "wall_minutes": wall_s / 60.0,
        "usd_per_run": _ratio(usd, started),
        "usd_per_accepted": _ratio(usd, accepted),
        "worker_minutes_per_accepted": _ratio(worker_s / 60.0, accepted),
        "accepted_per_usd": _ratio(accepted, usd),
        "accepted_per_worker_hour": _ratio(accepted, worker_s / 3600.0),
        "simulated_runs": sum(1 for r in results if r.simulated),
        "uncalibrated_runs": sum(1 for r in results if not r.v_calibrated),
        "interaction": _interaction(results, details),
    }


_DELTAS: tuple[tuple[str, Callable[[CaseResult], float]], ...] = (
    ("accepted", lambda r: float(r.accepted)),
    ("first_pass", lambda r: float(r.initial_hard_pass >= 1)),
    ("target_adherent", lambda r: float(target_adherent(r))),
    ("inference_usd", lambda r: r.inference_usd),
    ("worker_seconds", lambda r: r.worker_seconds),
)


def _paired(
    by_key: dict[tuple[str, int, str], CaseResult],
    blocks: Sequence[tuple[str, int]],
    control: str,
    treatment: str,
) -> dict[str, Any]:
    per_block: list[dict[str, Any]] = []
    for prompt, seed in blocks:
        first, second = by_key.get((prompt, seed, control)), by_key.get((prompt, seed, treatment))
        if first is None or second is None:
            continue
        row: dict[str, Any] = {"case_id": prompt, "seed": seed}
        for name, pick in _DELTAS:
            row[f"{name}_delta"] = pick(second) - pick(first)
        per_block.append(row)
    means = {
        f"{name}_delta_mean": _mean([row[f"{name}_delta"] for row in per_block])
        for name, _ in _DELTAS
    }
    return {
        "pair": f"{treatment}-{control}",
        "control": control,
        "treatment": treatment,
        "admitted_blocks": len(blocks),
        "matched_blocks": len(per_block),
        "unmatched_blocks": len(blocks) - len(per_block),
        **means,
        "per_block": per_block,
    }


def _coverage(
    plan: PilotPlan, by_key: dict[tuple[str, int, str], CaseResult], prompts: Sequence[str]
) -> dict[str, Any]:
    chosen = set(prompts)
    slots = [slot for slot in plan.slots if slot.case_id in chosen]
    blocks = sorted({(slot.case_id, slot.seed) for slot in slots})
    complete = [
        block
        for block in blocks
        if all((block[0], block[1], condition) in by_key for condition in plan.conditions)
    ]
    recorded = sum(1 for slot in slots if (slot.case_id, slot.seed, slot.condition) in by_key)
    return {
        "prompts": list(prompts),
        "admitted_runs": len(slots),
        "recorded_runs": recorded,
        "not_run": len(slots) - recorded,
        "blocks": len(blocks),
        "complete_blocks": len(complete),
        "complete": recorded == len(slots),
    }


def analyze_pilot(
    results: list[CaseResult],
    preregistration: PilotPlan,
    details: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Every table of the pilot report, recomputed from the raw results and their details."""
    plan = preregistration
    details = details or {}
    admitted = {(slot.case_id, slot.seed, slot.condition): slot for slot in plan.slots}
    by_key: dict[tuple[str, int, str], CaseResult] = {}
    for result in results:
        key = (result.case_id, result.seed, result.condition)
        if key not in admitted:
            raise PilotReportError(f"a result outside the admitted schedule: {key}")
        if key in by_key:
            raise PilotReportError(f"two results for one admitted slot: {key}")
        by_key[key] = result
    conditions = [
        _condition_row(
            condition,
            sum(1 for slot in plan.slots if slot.condition == condition),
            [by_key[key] for key in sorted(by_key) if key[2] == condition],
            details,
        )
        for condition in plan.conditions
    ]
    blocks = sorted({(slot.case_id, slot.seed) for slot in plan.slots})
    paired = [
        _paired(by_key, blocks, control, treatment)
        for control, treatment in SUCCESSIVE_ABLATIONS
        if control in plan.conditions and treatment in plan.conditions
    ]
    epochs = []
    for label, first_block, last_block in MODEL_EPOCHS:
        epoch_slots = [
            slot
            for slot in plan.slots
            if slot.block >= first_block and (last_block is None or slot.block <= last_block)
        ]
        epoch_keys = {(slot.case_id, slot.seed, slot.condition) for slot in epoch_slots}
        in_epoch = {key: value for key, value in by_key.items() if key in epoch_keys}
        epoch_blocks = sorted({(slot.case_id, slot.seed) for slot in epoch_slots})
        epochs.append(
            {
                "label": label,
                "first_block": first_block,
                "last_block": last_block,
                "admitted_runs": len(epoch_slots),
                "recorded_runs": len(in_epoch),
                "conditions": [
                    _condition_row(
                        condition,
                        sum(1 for slot in epoch_slots if slot.condition == condition),
                        [in_epoch[key] for key in sorted(in_epoch) if key[2] == condition],
                        details,
                    )
                    for condition in plan.conditions
                ],
                "paired": [
                    _paired(in_epoch, epoch_blocks, control, treatment)
                    for control, treatment in SUCCESSIVE_ABLATIONS
                    if control in plan.conditions and treatment in plan.conditions
                ],
            }
        )
    prompt_table = []
    for prompt in plan.prompt_ids:
        row: dict[str, Any] = {"case_id": prompt}
        for condition in plan.conditions:
            runs = [
                by_key[(prompt, seed, condition)]
                for seed in plan.seeds
                if (prompt, seed, condition) in by_key
            ]
            row[condition] = {"started": len(runs), "accepted": sum(1 for r in runs if r.accepted)}
        prompt_table.append(row)
    slots = []
    for slot in plan.slots:
        found = by_key.get((slot.case_id, slot.seed, slot.condition))
        slots.append(
            {
                "block": slot.block,
                "position": slot.position,
                "case_id": slot.case_id,
                "seed": slot.seed,
                "condition": slot.condition,
                "status": NOT_RUN if found is None else found.status,
                "run_id": None if found is None else str(found.run_id),
                "accepted": None if found is None else found.accepted,
                "first_pass": None if found is None else found.initial_hard_pass >= 1,
                "target_adherent": None if found is None else target_adherent(found),
                "winner_pipe_length_m": None if found is None else found.after_value,
                "winner_score": None if found is None else found.winner_score,
                "inference_usd": None if found is None else found.inference_usd,
                "worker_seconds": None if found is None else found.worker_seconds,
                "wall_seconds": None if found is None else found.wall_seconds,
                "error": None if found is None else found.error,
            }
        )
    return {
        "schema_version": REPORT_SCHEMA,
        "pilot_id": plan.pilot_id,
        "label": LABEL,
        "decision": plan.decision,
        "lock_sha256": plan.lock_sha256,
        "admission_sha256": plan.admission_sha256,
        "definitions": {
            "target_adherence": f"winner pipe_length_m within {TARGET_TOLERANCE_M} m of {TARGET_LENGTH_M} m",
            "q": "the winner's rank score; accepted and not-accepted runs summarised apart",
            "denominators": "started runs, and admitted runs where named; NOT_RUN slots are listed",
            "paired": "treatment minus control over matched prompt and seed blocks only",
            "model_epochs": (
                "declared 2026-10-19 before any outcome was read: blocks 0 to 10 (the first 66 runs, before the "
                "17 Oct pause) ran on DeepSeek-V4.1-Flash and blocks 11 on (after the 18 Oct restart) probably on "
                "DeepSeek-V4.1-Flash-1017, the version DeepSeek announced for the alias on 17 Oct; the provider "
                "reports no per-call version, so the split is probable, not provable"
            ),
        },
        "coverage": {
            "admitted": _coverage(plan, by_key, plan.prompt_ids),
            "fallback": _coverage(
                plan, by_key, [p for p in plan.fallback_prompt_ids if p in set(plan.prompt_ids)]
            ),
        },
        "runs": len(by_key),
        "simulated_runs": sum(1 for r in by_key.values() if r.simulated),
        "uncalibrated_runs": sum(1 for r in by_key.values() if not r.v_calibrated),
        "conditions": conditions,
        "paired": paired,
        "model_epochs": epochs,
        "prompts": prompt_table,
        "slots": slots,
    }


# --- rendering and verification ------------------------------------------------------------------ #
def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{100.0 * value:.1f}%"


def render_markdown(report: dict[str, Any]) -> str:
    coverage = report["coverage"]
    lines = [
        f"# {report['pilot_id']}: held-out A-F pilot report",
        "",
        f"> {report['label']}",
        "",
        f"Admission: **{report['decision']}**. Recorded {coverage['admitted']['recorded_runs']} of "
        f"{coverage['admitted']['admitted_runs']} admitted runs; "
        f"{coverage['admitted']['complete_blocks']} of {coverage['admitted']['blocks']} prompt and seed "
        "blocks hold all six conditions. The preregistered five-prompt fallback: "
        f"{coverage['fallback']['recorded_runs']} of {coverage['fallback']['admitted_runs']} runs, "
        f"{coverage['fallback']['complete_blocks']} of {coverage['fallback']['blocks']} blocks complete. "
        f"Simulated runs: {report['simulated_runs']}; runs not judged by the frozen V: "
        f"{report['uncalibrated_runs']}.",
        "",
        "## Outcomes per condition",
        "",
        "Every started run is in each denominator; a slot that never ran counts against its "
        "condition in the admitted column.",
        "",
        "| Condition | Admitted | Started | Not run | Accepted | Over started | Over admitted | "
        "First-pass (run) | First-pass (candidate) | Target adherence | Q accepted (mean, n) | "
        "Q not accepted (mean, n) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in report["conditions"]:
        lines.append(
            f"| {row['condition']} | {row['admitted']} | {row['started']} | {row['not_run']} | "
            f"{row['accepted']} | {_percent(row['accepted_over_started'])} | "
            f"{_percent(row['accepted_over_admitted'])} | {row['first_pass_runs']}/{row['started']} | "
            f"{row['initial_hard_pass']}/{row['initial_candidates']} | "
            f"{row['target_adherent']}/{row['started']} | "
            f"{_fmt(row['q_accepted']['mean'])}, {row['q_accepted']['runs']} | "
            f"{_fmt(row['q_not_accepted']['mean'])}, {row['q_not_accepted']['runs']} |"
        )
    lines += [
        "",
        "## Statuses",
        "",
        "| Condition | " + " | ".join(STATUSES) + " | Other | Errors |",
        "|---|" + "---|" * (len(STATUSES) + 2),
    ]
    for row in report["conditions"]:
        statuses = row["statuses"]
        lines.append(
            f"| {row['condition']} | "
            + " | ".join(str(statuses.get(status, 0)) for status in STATUSES)
            + f" | {statuses.get('OTHER', 0)} | {row['errors']} |"
        )
    lines += [
        "",
        "## Compute",
        "",
        "Totals include failed, stopped and errored runs.",
        "",
        "| Condition | USD | USD per run | USD per accepted | Input tokens | Output tokens | "
        "Worker min | Wall min | Worker min per accepted | Accepted per USD | Accepted per worker-hour |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in report["conditions"]:
        lines.append(
            f"| {row['condition']} | {_fmt(row['inference_usd'])} | {_fmt(row['usd_per_run'])} | "
            f"{_fmt(row['usd_per_accepted'])} | {row['input_tokens']} | {row['output_tokens']} | "
            f"{_fmt(row['worker_minutes'], 1)} | {_fmt(row['wall_minutes'], 1)} | "
            f"{_fmt(row['worker_minutes_per_accepted'], 1)} | {_fmt(row['accepted_per_usd'], 2)} | "
            f"{_fmt(row['accepted_per_worker_hour'], 2)} |"
        )
    lines += [
        "",
        "## Interaction behaviour",
        "",
        "| Condition | Candidates | Initial | Children | Max debug depth | Exploration rounds | "
        "Rankings | Goal fallbacks | Scene origins | Searches (questions, with sources, failed, "
        "skipped) | Visual-gate verdicts | Decision tasks |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in report["conditions"]:
        act = row["interaction"]
        searches = act["targeted_searches"]
        lines.append(
            f"| {row['condition']} | {act['candidates']} | {act['initial_candidates']} | "
            f"{act['children']} | {act['max_debug_depth']} | {act['exploration_rounds']} | "
            f"{act['rankings']} | {act['goal_fallbacks']} | "
            f"{json.dumps(act['initial_scene_origins'], sort_keys=True)} | "
            f"{searches['questions']}, {searches['with_sources']}, {searches['failed']}, "
            f"{searches['skipped']} | {json.dumps(act['visual_gate_verdicts'], sort_keys=True)} | "
            f"{json.dumps(act['decision_tasks'], sort_keys=True)} |"
        )
    lines += [
        "",
        "## Marginal differences over matched blocks",
        "",
        "Treatment minus control, averaged over the prompt and seed blocks where both ran; the "
        "blocks are correlated runs, shown as blocks rather than independent samples, and a block "
        "missing either condition is counted as unmatched.",
        "",
        "| Pair | Matched | Unmatched | Accepted | First-pass | Target adherence | USD | Worker s |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for pair in report["paired"]:
        lines.append(
            f"| {pair['pair']} | {pair['matched_blocks']} | {pair['unmatched_blocks']} | "
            f"{_fmt(pair['accepted_delta_mean'], 3)} | {_fmt(pair['first_pass_delta_mean'], 3)} | "
            f"{_fmt(pair['target_adherent_delta_mean'], 3)} | {_fmt(pair['inference_usd_delta_mean'])} | "
            f"{_fmt(pair['worker_seconds_delta_mean'], 1)} |"
        )
    lines += [
        "",
        "## By model epoch",
        "",
        "The provider's alias moved to a new model version during the pilot, so the tables above mix two "
        "versions. The split was declared before any outcome was read (see Definitions); a block lies "
        "inside one epoch, so each paired difference below uses blocks of one epoch only.",
    ]
    for epoch in report["model_epochs"]:
        last = "end" if epoch["last_block"] is None else epoch["last_block"]
        lines += [
            "",
            f"### {epoch['label']}: blocks {epoch['first_block']} to {last}",
            "",
            f"Recorded {epoch['recorded_runs']} of {epoch['admitted_runs']} admitted runs.",
            "",
            "| Condition | Admitted | Started | Accepted | Over started | First-pass (run) | "
            "Target adherence | USD |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for row in epoch["conditions"]:
            lines.append(
                f"| {row['condition']} | {row['admitted']} | {row['started']} | {row['accepted']} | "
                f"{_percent(row['accepted_over_started'])} | {row['first_pass_runs']}/{row['started']} | "
                f"{row['target_adherent']}/{row['started']} | {_fmt(row['inference_usd'])} |"
            )
        lines += [
            "",
            "| Pair | Matched | Unmatched | Accepted | First-pass | Target adherence |",
            "|---|---|---|---|---|---|",
        ]
        for pair in epoch["paired"]:
            lines.append(
                f"| {pair['pair']} | {pair['matched_blocks']} | {pair['unmatched_blocks']} | "
                f"{_fmt(pair['accepted_delta_mean'], 3)} | {_fmt(pair['first_pass_delta_mean'], 3)} | "
                f"{_fmt(pair['target_adherent_delta_mean'], 3)} |"
            )
    conditions = [row["condition"] for row in report["conditions"]]
    lines += [
        "",
        "## Accepted runs per prompt (of the runs started for it)",
        "",
        "| Prompt | " + " | ".join(conditions) + " |",
        "|---|" + "---|" * len(conditions),
    ]
    for row in report["prompts"]:
        lines.append(
            f"| {row['case_id']} | "
            + " | ".join(f"{row[c]['accepted']}/{row[c]['started']}" for c in conditions)
            + " |"
        )
    missing = [slot for slot in report["slots"] if slot["status"] == NOT_RUN]
    lines += ["", "## Admitted runs without a result", ""]
    if missing:
        lines += ["| Block | Prompt | Seed | Condition |", "|---|---|---|---|"]
        lines += [
            f"| {slot['block']} | {slot['case_id']} | {slot['seed']} | {slot['condition']} |"
            for slot in missing
        ]
    else:
        lines.append("None: every admitted run has a recorded result.")
    lines += [
        "",
        "## Definitions",
        "",
        *[f"- **{name}**: {text}" for name, text in report["definitions"].items()],
    ]
    return "\n".join(lines) + "\n"


_SLOT_COLUMNS = (
    "block",
    "position",
    "case_id",
    "seed",
    "condition",
    "status",
    "run_id",
    "accepted",
    "first_pass",
    "target_adherent",
    "winner_pipe_length_m",
    "winner_score",
    "inference_usd",
    "worker_seconds",
    "wall_seconds",
    "error",
)


def _csv(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {column: "" if row.get(column) is None else row[column] for column in columns}
        )
    return buffer.getvalue()


def render_files(report: dict[str, Any]) -> dict[str, str]:
    """Every file of the export, as text."""
    paired_rows = [
        {"pair": pair["pair"], **block} for pair in report["paired"] for block in pair["per_block"]
    ]
    delta_columns = ["pair", "case_id", "seed", *[f"{name}_delta" for name, _ in _DELTAS]]
    return {
        "report.json": json.dumps(report, indent=2, sort_keys=True) + "\n",
        "report.md": render_markdown(report),
        "slots.csv": _csv(report["slots"], _SLOT_COLUMNS),
        "paired_blocks.csv": _csv(paired_rows, delta_columns),
    }


def _check_header(header: dict[str, Any], plan: PilotPlan) -> list[str]:
    pilot = header.get("pilot") or {}
    problems = []
    if plan.lock_sha256 and pilot.get("heldout_lock_sha256") != plan.lock_sha256:
        problems.append("the ledger was written under another held-out lock")
    if plan.admission_sha256 and pilot.get("admission_sha256") != plan.admission_sha256:
        problems.append("the ledger was written under another admission record")
    if pilot and pilot.get("decision") != plan.decision:
        problems.append("the ledger's admitted schedule differs from the plan's")
    if (
        list(header.get("seeds", [])) != list(plan.seeds)
        or header.get("evaluation_seed") != EVALUATION_SEED
    ):
        problems.append("the ledger's seeds differ from the preregistered ones")
    return problems


def write_pilot_report(ledger_path: Path, plan: PilotPlan, out_dir: Path) -> dict[str, Any]:
    """Analyse the raw ledger and write report.json, report.md, slots.csv and paired_blocks.csv."""
    ledger = read_pilot_ledger(ledger_path)
    problems = _check_header(ledger.header, plan)
    if problems:
        raise PilotReportError("; ".join(problems))
    report = analyze_pilot(ledger.results, plan, ledger.details)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in render_files(report).items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    return report


def verify_pilot_report(out_dir: Path, ledger_path: Path, plan: PilotPlan) -> list[str]:
    """Recompute every exported file from the raw ledger; each mismatch is returned."""
    ledger = read_pilot_ledger(ledger_path)
    problems = _check_header(ledger.header, plan)
    expected = render_files(analyze_pilot(ledger.results, plan, ledger.details))
    for name, text in expected.items():
        path = Path(out_dir) / name
        try:
            stored = path.read_text(encoding="utf-8")
        except OSError as exc:
            problems.append(f"{name} is unreadable: {exc}")
            continue
        if stored != text:
            problems.append(f"{name} does not match the raw ledger")
    return problems
