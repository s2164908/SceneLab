"""The held-out pilot runs only through its opt-in gate (WS8, S3-B42 (a); DEC-24).

The run path accepts ``benchmarks/heldout_v1.jsonl`` only while the operator's opt-in is recorded for
the committed held-out lock, that lock still matches the repository (``freeze_heldout.py --check``) and
an admission record, fixed before any held-out outcome, names the full schedule or the frozen
fallback. Everything here is offline: the CLI run uses the simulated executor and disposable
PostgreSQL, and its reference goal raises no question, so ``--search`` reaches no network.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from scenelab import cli
from scenelab.eval import heldout
from scenelab.eval.harness import (
    HELDOUT_SUITE,
    PipelineRunner,
    RunSlot,
    SuiteError,
    load_suite,
)
from scenelab.eval.heldout import (
    HELDOUT_LOCK,
    PILOT_OPT_IN,
    PilotGateError,
    admission_record,
    booked_worker_hours,
    check_pilot_gate,
    load_admission,
)
from scenelab.eval.mvp import CaseResult


def _engineering_ledger(
    path: Path, worker_seconds: list[float], suite: str = "engineering_v1"
) -> Path:
    rows: list[dict[str, Any]] = [{"type": "header", "suite": suite, "frozen": {}}]
    for index, seconds in enumerate(worker_seconds):
        result = CaseResult(
            defect_id="clean_reference",
            defect_class="none",
            condition="A",
            seed=11,
            run_id=uuid.uuid4(),
            status="FAILED" if index % 2 else "ACCEPTED",
            accepted=not index % 2,
            repaired=False,
            designated_metric="pipe_length_m",
            before_value=20.0,
            after_value=20.0,
            target_value=20.0,
            case_id=f"eng-{index}",
            worker_seconds=seconds,
            wall_seconds=seconds * 1.2,
        )
        rows.append(
            {"type": "slot", "slot": {"case_id": f"eng-{index}"}, "result": result.as_dict()}
        )
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def _booking(hours: float) -> dict[str, Any]:
    start = datetime(2026, 10, 17, tzinfo=timezone(timedelta(hours=11)))
    end = start + timedelta(hours=hours)
    return {
        "schema_version": "1.0",
        "intervals": [{"start": start.isoformat(), "end": end.isoformat()}],
        "excluded": [],
    }


def _admission(tmp_path: Path, hours: float, name: str = "admission.json") -> Path:
    ledger = _engineering_ledger(tmp_path / f"eng-{name}.jsonl", [900.0] * 10)
    record = admission_record(check_pilot_gate(), [ledger], _booking(hours), root=tmp_path)
    path = tmp_path / name
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


# --- the opt-in gate ----------------------------------------------------------------------------- #
def test_the_committed_opt_in_records_dec24_for_the_committed_lock():
    record = json.loads(PILOT_OPT_IN.read_text(encoding="utf-8"))
    assert record["decision"] == "DEC-24" and record["pilot_id"] == "pilot-v1"
    gate = check_pilot_gate()
    assert gate.lock_sha256 == hashlib.sha256(HELDOUT_LOCK.read_bytes()).hexdigest()
    assert gate.opt_in_sha256 == hashlib.sha256(PILOT_OPT_IN.read_bytes()).hexdigest()
    assert gate.budget_usd_per_run == 10.0


def test_without_a_recorded_opt_in_the_gate_stays_shut(tmp_path):  # type: ignore[no-untyped-def]
    with pytest.raises(PilotGateError, match="DEC-24"):
        check_pilot_gate(opt_in=tmp_path / "pilot_v1.json")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("decision", "DEC-10"),
        ("pilot_id", "pilot-v2"),
        ("conditions", ["A", "B", "C", "D", "E"]),
        ("replicates", 2),
        ("budget_usd_per_run", 20.0),
        ("heldout_lock", {"path": "benchmarks/heldout_v1.lock.json", "sha256": "0" * 64}),
    ],
)
def test_an_opt_in_for_another_pilot_lock_or_cap_is_refused(tmp_path, field, value):  # type: ignore[no-untyped-def]
    record = json.loads(PILOT_OPT_IN.read_text(encoding="utf-8"))
    record[field] = value
    edited = tmp_path / "pilot_v1.json"
    edited.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(PilotGateError):
        check_pilot_gate(opt_in=edited)


def test_a_lock_that_parted_from_the_repository_shuts_the_gate(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    edited = tmp_path / "heldout_v1.jsonl"
    rows = HELDOUT_SUITE.read_text(encoding="utf-8").splitlines()
    first = json.loads(rows[0])
    first["prompt"] += " Make the robot red."
    edited.write_text("\n".join([json.dumps(first), *rows[1:]]) + "\n", encoding="utf-8")
    monkeypatch.setattr(heldout, "HELDOUT_SUITE", edited)
    monkeypatch.setattr(heldout, "REPO", tmp_path)
    with pytest.raises(PilotGateError, match=r"freeze_heldout\.py --check"):
        check_pilot_gate()


# --- booked hours and admission ------------------------------------------------------------------ #
def test_booked_hours_count_each_interval_once_less_the_excluded_nights():
    booking = {
        "intervals": [
            {"start": "2026-10-26T19:00:00+11:00", "end": "2026-10-27T07:00:00+11:00"},
            {"start": "2026-10-26T19:00:00+11:00", "end": "2026-10-27T07:00:00+11:00"},
            {"start": "2026-11-12T19:00:00+11:00", "end": "2026-11-13T07:00:00+11:00"},
            {"start": "2026-11-13T19:00:00+11:00", "end": "2026-11-14T07:00:00+11:00"},
        ],
        "excluded": [{"start": "2026-11-12T19:00:00+11:00", "end": "2026-11-13T07:00:00+11:00"}],
    }
    assert booked_worker_hours(booking) == pytest.approx(24.0)
    with pytest.raises(PilotGateError, match="UTC offset"):
        booked_worker_hours({"intervals": [{"start": "2026-10-26T19:00:00", "end": "x"}]})


def test_the_admission_selects_the_full_schedule_or_the_frozen_fallback_never_a_subset(tmp_path):  # type: ignore[no-untyped-def]
    gate, suite = check_pilot_gate(), load_suite(HELDOUT_SUITE)
    # 900 s x 1.2 = 0.3 h per run: 180 runs need 54 h, the 90-run fallback 27 h.
    full = load_admission(_admission(tmp_path, 60, "a.json"), gate, suite)
    assert full.decision == "full" and len(full.suite.cases) == 10
    fallback = load_admission(_admission(tmp_path, 30, "b.json"), gate, suite)
    assert fallback.decision == "fallback_five_prompts"
    assert [case.case_id for case in fallback.suite.cases] == [f"heldout-0{n}" for n in range(1, 6)]
    shut = _admission(tmp_path, 1, "c.json")
    assert json.loads(shut.read_text(encoding="utf-8"))["decision"] == "not_admitted"
    with pytest.raises(PilotGateError, match="admits nothing"):
        load_admission(shut, gate, suite)


def test_the_booking_hours_are_recorded_with_the_engineering_ledgers_they_used(tmp_path):  # type: ignore[no-untyped-def]
    ledger = _engineering_ledger(tmp_path / "ledger.jsonl", [100.0, 900.0, 300.0])
    record = admission_record(check_pilot_gate(), [ledger], _booking(10), root=tmp_path)
    assert record["available_worker_hours"] == pytest.approx(10.0)
    assert record["engineering_ledgers"] == [
        {
            "path": "ledger.jsonl",
            "sha256": hashlib.sha256(ledger.read_bytes()).hexdigest(),
            "suite": "engineering_v1",
            "executor": None,
            "live": None,
            "runtime_lock_sha256": None,
            "runs": 3,
        }
    ]
    assert record["admission"]["p90_worker_s"] == 900.0, "failures stay in the p90"


def test_admission_never_reads_a_heldout_ledger(tmp_path):  # type: ignore[no-untyped-def]
    ledger = _engineering_ledger(tmp_path / "pilot.jsonl", [100.0], suite="heldout_v1")
    with pytest.raises(PilotGateError, match="before any held-out outcome"):
        admission_record(check_pilot_gate(), [ledger], _booking(10))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("heldout_lock_sha256", "0" * 64),
        ("opt_in_sha256", "0" * 64),
        ("decision", "fallback_five_prompts"),  # the embedded report still says full
        ("pilot_id", "pilot-v2"),
    ],
)
def test_an_admission_for_another_lock_or_an_edited_one_is_refused(tmp_path, field, value):  # type: ignore[no-untyped-def]
    path = _admission(tmp_path, 100)
    record = json.loads(path.read_text(encoding="utf-8"))
    record[field] = value
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(PilotGateError):
        load_admission(path, check_pilot_gate(), load_suite(HELDOUT_SUITE))


# --- the run path -------------------------------------------------------------------------------- #
def test_the_runner_refuses_a_heldout_case_without_the_gate():
    case = load_suite(HELDOUT_SUITE).cases[0]
    runner = PipelineRunner(None, None)
    with pytest.raises(SuiteError, match="opt-in gate"):
        runner(case, RunSlot(case.case_id, 11, "A", 0, 0))


def _pilot_argv(out: Path, admission: Path | None, *extra: str) -> list[str]:
    argv = [
        "benchmark",
        "--suite",
        str(HELDOUT_SUITE),
        "--conditions",
        "A,B,C,D,E,F",
        "--search",
        "--budget-usd",
        "10",
        "--out",
        str(out),
    ]
    if admission is not None:
        argv += ["--pilot-admission", str(admission)]
    return [*argv, *extra]


@pytest.mark.parametrize(
    "change",
    [
        "no admission",
        "two conditions",
        "one prompt",
        "two seeds",
        "no search",
        "no cap",
        "no opt-in",
    ],
)
def test_the_cli_refuses_the_heldout_suite_unless_the_gate_passes(tmp_path, monkeypatch, change):  # type: ignore[no-untyped-def]
    admission = _admission(tmp_path, 100)
    argv = _pilot_argv(tmp_path / "out", admission)
    if change == "no admission":
        argv = _pilot_argv(tmp_path / "out", None)
    elif change == "two conditions":
        argv[argv.index("A,B,C,D,E,F")] = "A,B"
    elif change == "one prompt":
        argv += ["--cases", "heldout-01"]
    elif change == "two seeds":
        argv += ["--replicates", "2"]
    elif change == "no search":
        argv.remove("--search")
    elif change == "no cap":
        index = argv.index("--budget-usd")
        del argv[index : index + 2]
    else:
        monkeypatch.setattr(heldout, "PILOT_OPT_IN", tmp_path / "missing.json")
    assert cli.main(argv) == 2
    assert not (tmp_path / "out" / "ledger.jsonl").exists(), "nothing was started"


def test_an_opted_in_pilot_runs_its_admitted_schedule_and_freezes_the_admission(  # type: ignore[no-untyped-def]
    db_engine, tmp_path, monkeypatch
):
    monkeypatch.delenv("SCENELAB_SEARXNG_URL", raising=False)
    out = tmp_path / "pilot"
    fallback = _admission(tmp_path, 30, "fallback.json")
    database = ["--database-url", db_engine.test_database_url]
    argv = _pilot_argv(out, fallback, "--max-runs", "2", *database)
    assert cli.main(argv) == 1, "an incomplete schedule exits 1 and resumes"
    lines = [json.loads(line) for line in (out / "ledger.jsonl").read_text("utf-8").splitlines()]
    header, rows = lines[0], lines[1:]
    assert header["suite"] == "heldout_v1-fallback5"
    assert header["conditions"] == ["A", "B", "C", "D", "E", "F"] and header["seeds"] == [
        11,
        22,
        33,
    ]
    pilot = header["pilot"]
    assert pilot["decision"] == "fallback_five_prompts"
    assert pilot["admission_sha256"] == hashlib.sha256(fallback.read_bytes()).hexdigest()
    assert pilot["heldout_lock_sha256"] == hashlib.sha256(HELDOUT_LOCK.read_bytes()).hexdigest()
    assert pilot["budget_usd"] == 10.0 and "search" in header
    assert pilot["search_cache"] == "cleared_per_run"
    assert len(rows) == 2
    for row in rows:
        result, report = row["result"], row["detail"]["prompt_run"]
        assert result["case_id"] == "heldout-01" and result["seed"] == 11
        assert result["defect_id"] == "none" and result["defect_class"] == "none"
        assert result["simulated"] is True and result["run_id"] == report["run_id"]
        assert report["condition"] == result["condition"] and report["fixture"] == "pipe20"
        assert report["scenes"], "the planner's initial scenes are recorded with their origin"
        assert row["detail"]["retrievals"] == [], "the reference goal raises no question"
    assert (out / "store").is_dir(), "a pilot keeps its evidence store for bundle export"
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["remaining"] == 88 and "not a real" in summary["note"]
    full = _admission(tmp_path, 100, "full.json")
    resumed_elsewhere = _pilot_argv(out, full, "--max-runs", "1", *database)
    assert cli.main(resumed_elsewhere) == 2, "another admission cannot continue this ledger"
    lower_cap = _pilot_argv(out, fallback, "--max-runs", "1", *database)
    lower_cap[lower_cap.index("10")] = "5"
    assert cli.main(lower_cap) == 2, "the per-run cap is frozen too"
    assert cli.main(_pilot_argv(out, fallback, "--max-runs", "1", *database)) == 1
    assert len((out / "ledger.jsonl").read_text("utf-8").splitlines()) == 4


class _ScriptedFetcher:
    """One allowlisted page for every query, counting the discoveries; no network."""

    URL = "https://docs.unity3d.com/Manual/urp.html"

    def __init__(self) -> None:
        self.searches = 0

    def search(self, query: Any) -> list[Any]:
        from scenelab.agents.search import RawHit

        self.searches += 1
        return [RawHit(url=self.URL, title="URP", publisher="docs.unity3d.com")]

    def fetch(self, url: str) -> tuple[str, bytes]:
        return url, b"<html>Use the camera's targetTexture.</html>"


def test_consecutive_heldout_runs_never_share_cached_search_results(db_engine, monkeypatch):  # type: ignore[no-untyped-def]
    """Plan section 6 clears search caches between matched blocks: each held-out run starts cold,
    so whether an E or F run finds a warm cache never depends on the chunk it ran in."""
    from scenelab.agents.search import SearchAgent
    from scenelab.contracts.agents import AgentRole, InvocationContext
    from scenelab.contracts.goals import Question
    from scenelab.eval import prompt_run

    fetcher = _ScriptedFetcher()
    search = SearchAgent(None, fetcher)
    retrieved: list[str] = []

    def fake_run(engine, model, **kwargs):  # type: ignore[no-untyped-def]
        context = InvocationContext(
            run_id=uuid.uuid4(),
            agent_role=AgentRole.SEARCH,
            idempotency_key="search-1",
            policy_version="policy_v1",
            max_output_tokens=1024,
            deadline_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        question = Question(question_id="q_urp", text="Which URP API captures a camera frame?")
        results = kwargs["search"].resolve(question, context)
        retrieved.append(results[0].retrieved_at.isoformat())
        return prompt_run.PromptRunReport(
            run_id=uuid.uuid4(),
            prompt_sha256="0" * 64,
            fixture=kwargs["fixture"],
            condition=kwargs["condition"],
            seed=kwargs["seed"],
            status="FAILED",
            accepted=False,
            terminal_reason=None,
            goal_fallback=False,
            scenes=[],
            initial_candidates=0,
            initial_hard_pass=0,
            candidates=0,
            children=0,
            debug_depth=0,
            exploration_rounds=0,
            rankings=0,
            tasks={},
            winner_candidate_id=None,
            winner_score=None,
            winner_metrics=None,
            visual_gates={},
            jobs=0,
            invocations=0,
            inference_usd=0.0,
            input_tokens=0,
            output_tokens=0,
            worker_seconds=0.0,
            wall_seconds=0.0,
            simulated=True,
            v_calibrated=False,
        )

    monkeypatch.setattr(prompt_run, "run_prompt_case", fake_run)
    runner = PipelineRunner(db_engine, None, search=search, pilot=check_pilot_gate())
    case = load_suite(HELDOUT_SUITE).cases[0]
    for position, condition in enumerate(["E", "F"]):
        runner(case, RunSlot(case.case_id, 11, condition, 0, position))
        detail = runner.detail(RunSlot(case.case_id, 11, condition, 0, position))
        assert detail is not None and detail["retrievals"] == []
    assert fetcher.searches == 2, (
        "the second run searched afresh instead of reading the first's cache"
    )
    assert len(retrieved) == 2
