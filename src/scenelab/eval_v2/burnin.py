"""Burn-in to Prereg-1 (07 §5.3): the design size from timing and capacity, and C1's status from burn-in's outcomes.

* :func:`size_from_burnin` is outcome-blind by construction (06 §2.4, KD10): it reads the burn-in ledger (whose fields
  carry no outcome, ``campaign.ROW_FIELDS``), the runs' call logs (``calls.jsonl``: latencies only) and the worker's
  usage log, and never a run record.  The job time is the p50 of the in-loop jobs (each completed run attempt's
  ``job_seconds[:executions]``; precompute, derived and replay jobs excluded); u is the worker log's busy union in the
  saturated window; demand is the frozen ladder at that job time; the measured call and turn medians stand beside it.
* :func:`status_from_burnin` reads the burn-in runs' records (06 §8.4: burn-in outcomes are visible to the people
  setting s, g, r and p01) and refuses a campaign ledger.  ``family`` gives 4 Dec's provisional estimate from the
  apartment burn-in; ``hardening`` takes the planner-only builds of a hardening pass, which re-estimate s and g (the
  pre-hardening g is reported beside them).
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.eval_v2.estimands import c1_status, p01, repair_rate, s_and_g
from scenelab.eval_v2.ladder import WINDOW, Interval, capacity, duty_factor, size_rule
from scenelab.runs_v2.record import RunRecordV2, load_record

LEDGER: Final = "ledger.jsonl"
TURN_CELLS: Final = frozenset(
    {"S*", "S*-struct"}
)  # the spine's 55 s turns; every other cell's calls are 50 s


def _ledger(raw: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lines = [
        json.loads(line)
        for line in (raw / LEDGER).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not lines or lines[0].get("type") != "header":
        raise ValueError(f"{raw / LEDGER}: the first record is not a header")
    if lines[0].get("mode") != "burn-in":
        raise ValueError(
            f"{raw / LEDGER} is a {lines[0].get('mode')!r} ledger: only burn-in sets s, g, r, p01 and the size"
        )
    return lines[0], lines[1:]


def _runs(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [
        r
        for r in rows
        if r.get("type") == "attempt" and r.get("status") == "completed" and r.get("kind") == "run"
    ]


def size_from_burnin(
    raw: Path,
    worker_log: Iterable[str],
    *,
    window: Interval = WINDOW,
    excluded: Sequence[Interval] = (),
    scenario: str = "on-time",
    maintenance_h: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    header, rows = _ledger(raw)
    runs = _runs(rows)
    jobs = [
        float(s)
        for r in runs
        for s in (r.get("job_seconds") or [])[: int(r.get("executions") or 0)]
    ]
    if not jobs:
        raise ValueError("the burn-in ledger has no completed run with an in-loop job")
    latencies: dict[str, list[float]] = {"call": [], "turn": []}
    for r in runs:
        calls = raw / Path(str(r["record"]["path"])).parent / "calls.jsonl"
        if not calls.is_file():
            continue
        key = "turn" if r.get("cell") in TURN_CELLS else "call"
        for line in calls.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ms = json.loads(line).get("latency_ms")
                if isinstance(ms, int | float):
                    latencies[key].append(float(ms) / 1000)
    p50 = statistics.median(jobs)
    u = duty_factor(worker_log, window, excluded)
    if u["u"] is None:
        raise ValueError("the saturated window has no hours left after the exclusions")
    cap = capacity(float(u["u"]), scenario, maintenance_h)
    return {
        "campaign_id": header.get("campaign_id"),
        "job_time": {"p50_s": p50, "in_loop_jobs": len(jobs), "runs": len(runs)},
        "measured_beside": {
            "call_s_median": statistics.median(latencies["call"]) if latencies["call"] else None,
            "turn_s_median": statistics.median(latencies["turn"]) if latencies["turn"] else None,
            "note": "the spine's frozen 50 s call and 55 s turn are used; these medians are reported only",
        },
        "duty_factor": u,
        "capacity": cap,
        "size_rule": size_rule(p50, float(cap["C"])),
    }


def _records(raw: Path, runs: Sequence[Mapping[str, Any]]) -> list[RunRecordV2]:
    return [load_record(raw / str(r["record"]["path"])) for r in runs]


def status_from_burnin(
    raw: Path, *, family: str | None = None, hardening: Sequence[RunRecordV2] = ()
) -> dict[str, Any]:
    header, rows = _ledger(raw)
    runs = [r for r in _runs(rows) if family is None or r.get("family") == family]
    records = _records(raw, runs)
    burn = s_and_g(records)
    s, g = burn["s"], burn["g"]
    after = s_and_g(hardening) if hardening else None
    if after is not None:
        s, g = after["s"], after["g"]
    r = repair_rate(records)
    p_c1, p_c2 = p01(records, "MA-static"), p01(records, "S*-struct")
    return {
        "campaign_id": header.get("campaign_id"),
        "family": family or "both",
        "runs": len(records),
        "s": s,
        "g": g,
        "pre_hardening": burn if after is not None else None,
        "r": r,
        "r_gap_conditioned": repair_rate(records, gap_conditioned=True),
        "p01": {"C1 (MA-static)": p_c1, "C2 (S*-struct)": p_c2},
        "status": c1_status(s, g, r, p_c1, p_c2),
        "definitions": "06 §5.2 (design judgments; OP confirms them at OD-14): s over executed round-0 roots; r as "
        "written primary, the gap-conditioned r beside it",
    }
