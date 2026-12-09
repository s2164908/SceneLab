"""The held-out A-F pilot: its preregistration lock, its opt-in gate and its admission record.

Three records stand between the frozen held-out set and a real held-out run (WS8, DEC-24):

* the preregistration lock ``benchmarks/heldout_v1.lock.json`` (WS4 item 3), which pins the ten
  prompts, the 180-run schedule and its 90-run fallback, the seeds, the conditions, the admission rule
  and every input a run depends on. :func:`lock_bytes` is the lock as the repository defines it now,
  and ``scripts/freeze_heldout.py --check`` compares the two;
* the opt-in record ``config/pilot_v1.json``, the operator's DEC-24 decision pinned to that lock's
  bytes. :func:`check_pilot_gate` passes only when the record is valid and the lock still matches the
  repository, so a run cannot start against a changed prompt, policy, model lock, runtime lock, prompt
  template or visual gate;
* the admission record (``scripts/admit_pilot.py``), written before any held-out outcome exists: the
  preregistered rule (:func:`scenelab.eval.report.estimate_pilot_capacity`) applied to measured
  engineering runs and the booked worker hours. It selects the full schedule or the frozen fallback,
  never a condition-specific reduction, and the run path executes only what it selected.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.eval.harness import (
    CONDITIONS,
    EVALUATION_SEED,
    GENERATION_SEEDS,
    HELDOUT_SUITE,
    REPO,
    BenchmarkSuite,
    build_schedule,
    frozen_inputs,
    load_suite,
)

HELDOUT_LOCK = REPO / "benchmarks" / "heldout_v1.lock.json"
PILOT_OPT_IN = REPO / "config" / "pilot_v1.json"
PILOT_ID = "pilot-v1"
OPT_IN_DECISION = "DEC-24"
RECORD_SCHEMA = "1.0"
ADMITTED = {"full", "fallback_five_prompts"}
# The policy ceiling of US$10 per run is DEC-24's spend envelope.
MAX_BUDGET_USD_PER_RUN = 10.0


class PilotGateError(ValueError):
    """The held-out pilot may not run: the opt-in, the lock or the admission does not hold."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- the preregistration lock -------------------------------------------------------------------- #
def _schedule_record(suite: BenchmarkSuite) -> dict[str, Any]:
    slots = build_schedule(
        suite, sorted(CONDITIONS), replicates=len(GENERATION_SEEDS), evaluation_seed=EVALUATION_SEED
    )
    canonical = json.dumps(
        [slot.as_dict() for slot in slots], sort_keys=True, separators=(",", ":")
    )
    return {"runs": len(slots), "sha256": _sha256(canonical.encode("utf-8"))}


def heldout_lock() -> dict[str, Any]:
    """The lock as the repository defines it now."""
    from scenelab.agents.visual_gate import (
        FROZEN_CALIBRATION_SHA256,
        FROZEN_RUBRIC_SHA256,
        RULE_FILE,
        file_sha256,
    )
    from scenelab.models.registry import load_models_lock, pinned_models_lock_path
    from scenelab.policy import load_policy

    suite = load_suite(HELDOUT_SUITE)
    fallback = suite.fallback()
    frozen = frozen_inputs(policy=load_policy())
    # The pilot's own models lock and V, which DEC-43 left pinned when new runs moved to Claude
    # Haiku 5.5 (models_v2; V uncalibrated for that critic): the files must still be the pinned ones.
    frozen["models_lock_sha256"] = load_models_lock(pinned_models_lock_path()).table_sha256
    assert file_sha256(RULE_FILE) == FROZEN_RUBRIC_SHA256
    frozen["visual_gate_rubric_sha256"] = FROZEN_RUBRIC_SHA256
    frozen["visual_gate_calibration_sha256"] = FROZEN_CALIBRATION_SHA256
    return {
        "schema_version": "1.0",
        "lock_id": "heldout-v1",
        "suite": {
            "path": str(HELDOUT_SUITE.relative_to(REPO)),
            "sha256": _sha256(HELDOUT_SUITE.read_bytes().replace(b"\r\n", b"\n")),
            "cases": [
                {"case_id": case.case_id, "prompt_sha256": _sha256(case.prompt.encode("utf-8"))}
                for case in suite.cases
            ],
        },
        "conditions": sorted(CONDITIONS),
        "generation_seeds": list(GENERATION_SEEDS),
        "evaluation_seed": EVALUATION_SEED,
        "schedule": _schedule_record(suite),
        "fallback": {
            "case_ids": [case.case_id for case in fallback.cases],
            "schedule": _schedule_record(fallback),
        },
        "admission_rule": (
            "eval.report.estimate_pilot_capacity: demand = runs x p90 worker seconds over every engineering "
            "run x 1.20; the full schedule if it fits the booked worker hours, otherwise the preregistered "
            "fallback above, never a condition-specific reduction"
        ),
        "frozen_inputs": frozen,
        "note": (
            "a preregistration freeze, not an opt-in: the pilot needs its own operator decision, "
            "capacity and budget (DEC-10)"
        ),
    }


def lock_bytes(lock: dict[str, Any] | None = None) -> bytes:
    return (
        json.dumps(heldout_lock() if lock is None else lock, indent=2, sort_keys=True) + "\n"
    ).encode()


def lock_matches(path: Path | None = None) -> bool:
    """``freeze_heldout.py --check``: the committed lock equals the repository as it is now."""
    lock = HELDOUT_LOCK if path is None else Path(path)
    return lock.exists() and lock.read_bytes() == lock_bytes()


# --- the opt-in gate ----------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PilotGate:
    """Proof that the opt-in gate passed: the opt-in record and the lock, by their bytes."""

    opt_in_sha256: str
    lock_sha256: str
    budget_usd_per_run: float


def _read_json(path: Path, what: str) -> tuple[dict[str, Any], bytes]:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise PilotGateError(f"{what} {path} cannot be read: {exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotGateError(f"{what} {path} is not JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise PilotGateError(f"{what} {path} is not a JSON object")
    return payload, raw


def check_pilot_gate(opt_in: Path | None = None, lock: Path | None = None) -> PilotGate:
    """Pass only when DEC-24's opt-in is recorded for this lock and the lock matches the repository.

    The opt-in names the lock by the sha256 of its bytes, so a re-frozen lock (a new
    preregistration) needs a new opt-in; and the lock must still equal what the repository defines
    now (``scripts/freeze_heldout.py --check``).
    """
    opt_in_path = PILOT_OPT_IN if opt_in is None else Path(opt_in)
    lock_path = HELDOUT_LOCK if lock is None else Path(lock)
    if not opt_in_path.exists():
        raise PilotGateError(
            f"no pilot opt-in is recorded ({opt_in_path.name} is missing): the held-out suite runs "
            "only after the operator's decision (DEC-24)"
        )
    record, raw = _read_json(opt_in_path, "the pilot opt-in")
    expected = {
        "schema_version": RECORD_SCHEMA,
        "pilot_id": PILOT_ID,
        "decision": OPT_IN_DECISION,
        "conditions": sorted(CONDITIONS),
        "replicates": len(GENERATION_SEEDS),
        "evaluation_seed": EVALUATION_SEED,
    }
    wrong = {key: record.get(key) for key, value in expected.items() if record.get(key) != value}
    if wrong:
        raise PilotGateError(f"the pilot opt-in does not record DEC-24's pilot: {wrong}")
    budget = record.get("budget_usd_per_run")
    if (
        isinstance(budget, bool)
        or not isinstance(budget, int | float)
        or not 0 < budget <= MAX_BUDGET_USD_PER_RUN
    ):
        raise PilotGateError(
            f"the pilot opt-in's budget_usd_per_run must be in (0, {MAX_BUDGET_USD_PER_RUN:g}]"
        )
    if not lock_path.exists():
        raise PilotGateError(f"the held-out lock {lock_path.name} is missing")
    lock_sha = _sha256(lock_path.read_bytes())
    pinned = record.get("heldout_lock")
    if not isinstance(pinned, dict) or pinned.get("sha256") != lock_sha:
        raise PilotGateError(
            "the pilot opt-in names another held-out lock than the committed one: a re-frozen lock "
            "is a new preregistration and needs its own opt-in"
        )
    if not lock_matches(lock_path):
        raise PilotGateError(
            "scripts/freeze_heldout.py --check fails: the held-out lock and the repository have "
            "parted (a prompt, the policy, a lock, a prompt template or V changed)"
        )
    return PilotGate(
        opt_in_sha256=_sha256(raw), lock_sha256=lock_sha, budget_usd_per_run=float(budget)
    )


# --- booked hours and admission ------------------------------------------------------------------ #
def _instant(value: Any, where: str) -> datetime:
    if not isinstance(value, str):
        raise PilotGateError(f"{where} must be an ISO 8601 time with its UTC offset")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise PilotGateError(f"{where} is not an ISO 8601 time: {value!r}") from exc
    if moment.tzinfo is None:
        raise PilotGateError(f"{where} needs its UTC offset: {value!r}")
    return moment


def _ranges(rows: Any, name: str) -> list[tuple[datetime, datetime]]:
    if not isinstance(rows, list):
        raise PilotGateError(f"the booking's {name} must be a list")
    ranges: list[tuple[datetime, datetime]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise PilotGateError(f"{name}[{index}] must be an object")
        start = _instant(row.get("start"), f"{name}[{index}].start")
        end = _instant(row.get("end"), f"{name}[{index}].end")
        if end <= start:
            raise PilotGateError(f"{name}[{index}] ends before it starts")
        ranges.append((start, end))
    return ranges


def booked_worker_hours(booking: dict[str, Any]) -> float:
    """The worker hours a booking offers: its intervals, less any overlap with its exclusions.

    Overlapping intervals count once, so a night listed twice is not booked twice.
    """

    def merged(ranges: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
        out: list[tuple[datetime, datetime]] = []
        for start, end in sorted(ranges):
            if out and start <= out[-1][1]:
                out[-1] = (out[-1][0], max(out[-1][1], end))
            else:
                out.append((start, end))
        return out

    intervals = merged(_ranges(booking.get("intervals"), "intervals"))
    excluded = merged(_ranges(booking.get("excluded", []), "excluded"))
    seconds = 0.0
    for start, end in intervals:
        seconds += (end - start).total_seconds()
        for cut_start, cut_end in excluded:
            overlap = (min(end, cut_end) - max(start, cut_start)).total_seconds()
            seconds -= max(0.0, overlap)
    return seconds / 3600.0


def admission_record(
    gate: PilotGate,
    ledgers: Sequence[Path],
    booking: dict[str, Any],
    *,
    root: Path | None = None,
) -> dict[str, Any]:
    """Apply the preregistered admission rule to measured engineering runs and the booked hours.

    Every ledger must be an engineering ledger: the admission is fixed before any held-out outcome
    exists, so a held-out ledger is refused. Every run in each ledger counts, failures included.
    """
    from scenelab.eval.harness import read_ledger_results
    from scenelab.eval.report import estimate_pilot_capacity

    if not ledgers:
        raise PilotGateError("admission needs at least one engineering ledger")
    base = REPO if root is None else Path(root)
    results = []
    sources: list[dict[str, Any]] = []
    for ledger in ledgers:
        path = Path(ledger)
        header, rows = read_ledger_results(path)
        if not str(header.get("suite", "")).startswith("engineering"):
            raise PilotGateError(
                f"{path.name} is not an engineering ledger (suite {header.get('suite')!r}); "
                "admission uses engineering runs only, before any held-out outcome exists"
            )
        try:
            shown = path.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            shown = path.name
        sources.append(
            {
                "path": shown,
                "sha256": _sha256(path.read_bytes()),
                "suite": header.get("suite"),
                "executor": header.get("executor"),
                "live": header.get("live"),
                "runtime_lock_sha256": (header.get("frozen") or {}).get("runtime_lock_sha256"),
                "runs": len(rows),
            }
        )
        results.extend(rows)
    hours = booked_worker_hours(booking)
    report = estimate_pilot_capacity(results, hours)
    return {
        "schema_version": RECORD_SCHEMA,
        "pilot_id": PILOT_ID,
        "opt_in_sha256": gate.opt_in_sha256,
        "heldout_lock_sha256": gate.lock_sha256,
        "engineering_ledgers": sources,
        "booking": booking,
        "available_worker_hours": hours,
        "decision": report.decision,
        "admission": report.as_dict(),
        "note": (
            "fixed before any held-out outcome exists; the run path executes only the schedule "
            "this record admits, and every started run stays in the denominators"
        ),
    }


@dataclass(frozen=True)
class PilotAdmission:
    decision: str
    suite: BenchmarkSuite
    sha256: str


def load_admission(path: Path, gate: PilotGate, heldout: BenchmarkSuite) -> PilotAdmission:
    """The suite an admission record admits (the full held-out suite or its frozen fallback)."""
    record, raw = _read_json(path, "the pilot admission")
    if record.get("schema_version") != RECORD_SCHEMA or record.get("pilot_id") != PILOT_ID:
        raise PilotGateError(f"{Path(path).name} is not an admission record for {PILOT_ID}")
    if record.get("heldout_lock_sha256") != gate.lock_sha256:
        raise PilotGateError("the admission was made for another held-out lock")
    if record.get("opt_in_sha256") != gate.opt_in_sha256:
        raise PilotGateError("the admission was made under another opt-in record")
    decision = record.get("decision")
    admission = record.get("admission")
    if decision not in ADMITTED or not isinstance(admission, dict):
        raise PilotGateError(
            f"the admission record admits nothing (decision {decision!r}); reserve more capacity "
            "rather than dropping a condition"
        )
    suite = heldout if decision == "full" else heldout.fallback()
    runs = len(suite.cases) * len(GENERATION_SEEDS) * len(CONDITIONS)
    if (
        admission.get("decision") != decision
        or admission.get("prompt_ids") != [case.case_id for case in suite.cases]
        or admission.get("runs") != runs
        or admission.get("conditions") != sorted(CONDITIONS)
    ):
        raise PilotGateError(
            "the admission record is inconsistent: its decision, prompt ids, run count and "
            "conditions must name the full schedule or the preregistered fallback exactly"
        )
    return PilotAdmission(decision=str(decision), suite=suite, sha256=_sha256(raw))
