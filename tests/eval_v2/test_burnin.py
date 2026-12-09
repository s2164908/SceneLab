"""Burn-in to Prereg-1 (``eval_v2.burnin``, ``eval_v2.estimands``, ``scripts/prereg1_burnin.py``): the size from timing and
capacity without opening a run record, and s, g, r, p01 and C1's status from burn-in records."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from scenelab.eval_v2 import burnin
from scenelab.eval_v2.estimands import c1_status, p01, rate, repair_rate, s_and_g
from scenelab.runs_v2.record import RunRecordV2, write_record
from tests.runs_v2.test_record import edit, ma_record, replayed

T0 = datetime.fromisoformat("2026-12-04T18:00:00+11:00")
BASE = ma_record("G")  # three roots static-valid and stuck (dynamic), then the carving repair


def _gate(rec: RunRecordV2, root: int, gate_kind: str, passed: bool) -> RunRecordV2:
    """``rec`` with the first hard gate of ``gate_kind`` on its ``root``-th round-0 root set to ``passed``."""
    doc: dict[str, Any] = rec.model_dump(mode="json")
    roots = [c for c in doc["candidates"] if c["kind"] == "root" and c["round"] == 0]
    for g in roots[root]["report"]["results"]:
        if g["hard"] and g["kind"] == gate_kind:
            g["passed"] = passed
            break
    return RunRecordV2.model_validate(doc)


def _run(cell: str, block: str, *, dvc_ok: bool) -> RunRecordV2:
    rec = replayed(BASE, (11, 22, 33), stuck=() if dvc_ok else (22,))
    return edit(rec, run_id=str(uuid.uuid4()), cell=cell, task_id=block)


def burn_in_records() -> list[RunRecordV2]:
    """Two dev Track G blocks.  MA-static: block 1's three roots static-valid and stuck; block 2's first root fails a
    static gate and its second passes the dynamic one (s = 5/6, g = 4/5).  MA repairs block 1, not block 2 (r = 1/2);
    MA-static and S*-struct pass where MA fails once each (p01 = 1/2 for C1 and C2)."""
    b2 = _gate(
        _gate(_run("MA-static", "dev-g-2", dvc_ok=True), 0, "static", False), 1, "dynamic", True
    )
    return [
        _run("MA-static", "dev-g-1", dvc_ok=False),
        b2,
        _run("MA", "dev-g-1", dvc_ok=True),
        _run("MA", "dev-g-2", dvc_ok=False),
        _run("S*-struct", "dev-g-1", dvc_ok=False),
        _run("S*-struct", "dev-g-2", dvc_ok=True),
    ]


def test_s_g_r_and_p01_follow_06s_definitions() -> None:
    recs = burn_in_records()
    sg = s_and_g(recs)
    assert (sg["s"]["k"], sg["s"]["n"], sg["g"]["k"], sg["g"]["n"]) == (5, 6, 4, 5)
    r = repair_rate(recs)
    assert (r["k"], r["n"]) == (1, 2)
    assert (
        (repair_rate(recs, gap_conditioned=True)["n"]) == 2
    )  # every failing root is also static-valid here
    c1, c2 = p01(recs, "MA-static"), p01(recs, "S*-struct")
    assert (c1["k"], c1["n"], c2["k"], c2["n"]) == (1, 2, 1, 2)
    assert c1["observed_delta"] == 0.0
    # a Track R run, a prevalence run and an unexecuted root are not s's
    prev = recs[0].model_copy(update={"arm": "prevalence"})
    track_r = edit(recs[0], track="R")
    assert s_and_g([*recs, prev, track_r])["s"]["n"] == 6


def test_the_gap_conditioned_r_drops_runs_whose_failing_roots_fail_statically_too() -> None:
    ma = _gate(_run("MA", "dev-g-3", dvc_ok=True), 0, "static", False)
    only_static_fail = _gate(_gate(ma, 1, "dynamic", True), 2, "dynamic", True)
    assert repair_rate([only_static_fail])["n"] == 1  # root 0 still fails dynamically
    assert repair_rate([only_static_fail], gap_conditioned=True)["n"] == 0


def test_c1s_status_rules_and_power() -> None:
    s, g, r = rate(15, 20), rate(6, 12), rate(4, 6)
    status = c1_status(s, g, r, rate(1, 6), rate(1, 6))
    assert status["delta1"] == pytest.approx(0.75 * 0.5 * 4 / 6)
    assert status["manipulation_check"]["passed"] and status["c1_confirmatory"]
    lo, hi = status["delta1_band"]
    assert lo < status["delta1"] < hi
    full = status["power"]["C1 n 32 / C2 n 48"]
    assert set(full) == {"measured", "0.05", "0.10", "0.15"}
    c1, c2 = full["0.05"]["holm"]["point"]["0.25"]
    assert 0 < c1 < 1 and 0 < c2 < 1
    assert full["0.05"]["c2_alone"]["0.25"] == pytest.approx(
        0.84, abs=0.01
    )  # 06 §6.2: C2 alone, n 48
    weak = c1_status(rate(15, 20), rate(3, 20), rate(4, 6), rate(1, 6), rate(1, 6))
    assert not weak["manipulation_check"]["passed"] and not weak["c1_confirmatory"]


def _raw(tmp_path: Path, mode: str = "burn-in") -> Path:
    raw = tmp_path / "raw"
    rows: list[dict[str, Any]] = [{"type": "header", "mode": mode, "campaign_id": "burn"}]
    for i, rec in enumerate(burn_in_records()):
        rel = f"runs/{rec.run_id}/run_record.json"
        write_record(raw / rel, rec)
        calls = [{"seq": 0, "latency_ms": 40_000 + 1000 * i}, {"seq": 1, "latency_ms": 60_000}]
        (raw / rel).parent.joinpath("calls.jsonl").write_text(
            "".join(json.dumps(c) + "\n" for c in calls), encoding="utf-8"
        )
        rows.append(
            {
                "type": "attempt",
                "status": "completed",
                "kind": "run",
                "cell": rec.cell,
                "family": "apartment_v1" if i % 2 == 0 else "street_yard_v1",
                "track": "G",
                "executions": 3,
                "job_seconds": [100.0 + 10 * i, 110.0, 120.0, 60.0, 60.0, 60.0],
                "record": {"path": rel, "sha256": "0" * 64},
            }
        )
    rows += [
        {
            "type": "attempt",
            "status": "completed",
            "kind": "derived",
            "executions": 0,
            "job_seconds": [500.0],
        },
        {
            "type": "attempt",
            "status": "infra_failed",
            "kind": "run",
            "executions": 1,
            "job_seconds": [900.0],
        },
    ]
    raw.joinpath("ledger.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    return raw


def _log(hours_busy: float) -> list[str]:
    end = T0 + timedelta(hours=hours_busy)
    return [
        f"{T0.isoformat()} START s3-campaign burn",
        f"{end.isoformat()} END s3-campaign burn rc=0",
    ]


def test_size_reads_timing_and_capacity_only_never_a_run_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _raw(tmp_path)
    for path in raw.rglob("run_record.json"):
        path.write_text("not a record", encoding="utf-8")  # unreadable: the size must not need it

    def refuse(*_: Any, **__: Any) -> None:
        raise AssertionError("size opened a run record")

    monkeypatch.setattr(burnin, "load_record", refuse)
    out = burnin.size_from_burnin(raw, _log(62 * 0.5))
    jobs = sorted([100.0 + 10 * i for i in range(6)] + [110.0, 120.0] * 6)
    assert out["job_time"]["in_loop_jobs"] == 18 and out["job_time"]["p50_s"] == pytest.approx(
        (jobs[8] + jobs[9]) / 2
    )
    assert out["duty_factor"]["u"] == pytest.approx(0.5) and out["capacity"]["C"] == pytest.approx(
        390
    )
    # 0.8 x 390 = 312 h: S-plus needs more at about 110 s (310 h at 100 s), S-full fits
    assert out["size_rule"]["size"] == "S-full"
    beside = out["measured_beside"]
    assert beside["turn_s_median"] is not None and beside["call_s_median"] is not None


def test_status_reads_the_burn_in_records_and_refuses_a_campaign(tmp_path: Path) -> None:
    raw = _raw(tmp_path)
    out = burnin.status_from_burnin(raw)
    assert (out["s"]["k"], out["s"]["n"], out["r"]["k"], out["r"]["n"]) == (5, 6, 1, 2)
    assert out["status"]["delta1"] == pytest.approx(5 / 6 * 4 / 5 * 1 / 2)
    one = burnin.status_from_burnin(raw, family="apartment_v1")
    assert one["family"] == "apartment_v1" and one["runs"] == 3
    after = burnin.status_from_burnin(raw, hardening=[burn_in_records()[0]])
    assert after["pre_hardening"]["g"]["n"] == 5 and after["g"]["n"] == 3
    with pytest.raises(ValueError, match="only burn-in"):
        burnin.status_from_burnin(_raw(tmp_path / "c", mode="campaign"))
    with pytest.raises(ValueError, match="only burn-in"):
        burnin.size_from_burnin(_raw(tmp_path / "d", mode="campaign"), _log(10))


def test_the_cli_writes_both_reports(tmp_path: Path) -> None:
    import runpy
    import sys

    raw = _raw(tmp_path)
    log = tmp_path / "worker-usage.log"
    log.write_text("\n".join(_log(31)) + "\n", encoding="utf-8")
    script = str(Path(__file__).resolve().parents[2] / "scripts" / "prereg1_burnin.py")
    for argv in (
        [
            "size",
            "--burnin",
            str(raw),
            "--worker-log",
            str(log),
            "--maintenance",
            "W10=4",
            "--out",
            str(tmp_path / "s.json"),
        ],
        ["status", "--burnin", str(raw), "--out", str(tmp_path / "t.json")],
    ):
        sys.argv = [script, *argv]
        with pytest.raises(SystemExit) as done:
            runpy.run_path(script, run_name="__main__")
        assert done.value.code == 0
    size = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert size["capacity"]["weeks"]["W10"]["H"] == 154 and size["size_rule"]["size"]
    status = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert status["status"]["manipulation_check"]["passed"] is True
