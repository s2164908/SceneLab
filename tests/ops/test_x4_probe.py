"""The X4 probe under the v2 harness (S3-B07, ``scenelab.ops.x4_probe``): the committed definition is what
``write_definition`` writes, a precompute-only schedule on dev Track R tasks whose every slot has its runner; the
probe's daemon campaign parses; ``live_attempts`` names the run directories without a ledger row; and each verdict
passes on the snapshots X4 allows and fails on each it does not. Nothing touches the worker."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.ops import x4_probe as x
from scenelab.ops.daemon import Campaign
from scenelab.runs_v2 import campaign as h

REPO = Path(__file__).resolve().parents[2]
LIVE, NEW = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
SLOT = "R01-x4/precompute"


# --- the definition ------------------------------------------------------------------------------------------------
def test_the_committed_definition_is_what_write_definition_writes(tmp_path: Path) -> None:
    written = x.write_definition(tmp_path)
    assert sorted(p.name for p in written) == ["config.json", "order.json", "task_set.json"]
    assert sorted(p.name for p in (REPO / x.DEFINITION).iterdir()) == sorted(
        p.name for p in written
    )
    for path in written:
        assert (REPO / x.DEFINITION / path.name).read_bytes() == path.read_bytes(), path.name


def test_the_schedule_is_precompute_only_on_dev_track_r_tasks_and_every_slot_has_its_runner() -> (
    None
):
    from scenelab.runs_v2.campaign_runners import worker_runners

    tasks, config = x.task_set(), x.config()
    slots = h.build_schedule(config, x.order(), tasks)
    assert len(slots) == len(x.TASKS) >= 3  # P1, P2 and P3 each need a live attempt
    assert {s.kind for s in slots} == {"precompute"} and {s.track for s in slots} == {"R"}
    assert all(t.dev and t.track == "R" for t in tasks.tasks)
    assert config.mode == "burn-in" and config.campaign_id == "x4-probe"
    for task in tasks.tasks:  # the inputs the precompute reads are in the repository
        for name in ("goal", "catalogue", "seeded_root"):
            assert (REPO / str(getattr(task, name))).is_file(), (task.task_id, name)
    runners = worker_runners(config, tasks, REPO, REPO / "var" / "x4-probe-test")
    assert all(runners.for_slot(s) is not None for s in slots)


def test_the_probe_campaign_is_a_v2_daemon_campaign_on_the_definition() -> None:
    doc = x.probe_campaign("x4-probe-20261104t1900", "/srv/checkout", "/srv/.env", "/data/x/raw")
    campaign = Campaign.from_json(doc)
    assert campaign.harness == "v2" and campaign.chunk_runs == 1 and campaign.enabled
    assert doc["benchmark_args"] == [
        "--config",
        "deploy/x4-probe/config.json",
        "--out",
        "/data/x/raw",
    ]
    assert "window" not in doc  # the probe runs when it is placed, at the rehearsal


# --- snapshots -----------------------------------------------------------------------------------------------------
def _attempt(raw: Path, run_id: str, slot: str = SLOT, where: str = "runs") -> Path:
    run_dir = raw / where / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "slot.json").write_text(json.dumps({"slot": slot, "attempt": 1}))
    return run_dir


def _rows(raw: Path, *rows: dict[str, Any]) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    with (raw / "ledger.jsonl").open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def test_live_attempts_are_run_directories_with_a_marker_and_no_ledger_row(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    assert x.live_attempts(raw) == [] and x.ledger_rows(raw) == []
    _attempt(raw, LIVE)
    _attempt(raw, NEW)
    (raw / "runs" / "no-marker").mkdir()  # not an attempt: the harness writes slot.json first
    _rows(raw, {"type": "header"}, {"type": "attempt", "run_id": NEW, "status": "completed"})
    assert x.live_attempts(raw) == [LIVE]


def test_a_snapshot_sees_where_the_run_is_its_rows_and_any_write_to_its_aborted_evidence(
    tmp_path: Path,
) -> None:
    raw = tmp_path / "raw"
    _attempt(raw, LIVE)
    before = x.snapshot(raw, LIVE)
    assert before["run_in_runs"] and not before["run_in_aborted"] and before["aborted"] == []
    (raw / "runs" / LIVE).rename(_attempt(raw, NEW, where="aborted").parent / LIVE)
    _rows(raw, {"type": "attempt", "slot": SLOT, "run_id": LIVE, "status": "infra_failed",
                "reason": "worker_fault", "extra": "dropped"})  # fmt: skip
    moved = x.snapshot(raw, LIVE)
    assert not moved["run_in_runs"] and moved["run_in_aborted"]
    assert moved["aborted"] == sorted([LIVE, NEW])
    assert moved["rows"] == [
        {"type": "attempt", "slot": SLOT, "run_id": LIVE, "status": "infra_failed",
         "reason": "worker_fault"}
    ]  # fmt: skip
    (raw / "aborted" / LIVE / "late.json").write_text("{}")  # a write after the move
    assert x.snapshot(raw, LIVE)["aborted_fingerprint"] != moved["aborted_fingerprint"]


# --- P1 live owner -------------------------------------------------------------------------------------------------
def _p1_states() -> tuple[dict[str, Any], dict[str, Any]]:
    before = {"run_in_runs": True, "run_in_aborted": False, "aborted": [], "rows": []}
    return before, dict(before)


REFUSAL = f'{{"error": "/data/x/raw is {x.REFUSED}: pid=1 since 2026-11-04"}}'


def test_p1_passes_when_the_second_run_is_refused_and_changes_nothing() -> None:
    before, after = _p1_states()
    result = x.evaluate_live_owner(LIVE, before, after, 2, REFUSAL, ["Unity -batchmode"])
    assert result["pass"] and result["probe"] == "P1 live owner"


@pytest.mark.parametrize(
    ("change", "failed"),
    [
        ({"editors": []}, "attempt_live_with_its_editor"),
        ({"before": {"run_in_runs": False}}, "attempt_live_with_its_editor"),
        ({"rc": 0}, "second_run_refused"),
        ({"output": '{"runs": 1}'}, "second_run_refused"),
        ({"after": {"run_in_runs": False, "run_in_aborted": True}}, "live_run_left_in_runs"),
        ({"after": {"aborted": [NEW]}}, "aborted_unchanged"),
        (
            {"after": {"rows": [{"run_id": LIVE, "status": "infra_failed"}]}},
            "no_row_for_the_live_run",
        ),
    ],
)
def test_p1_fails_on_each_thing_x4_forbids(change: dict[str, Any], failed: str) -> None:
    before, after = _p1_states()
    before |= change.get("before", {})
    after |= change.get("after", {})
    result = x.evaluate_live_owner(
        LIVE,
        before,
        after,
        change.get("rc", 2),
        change.get("output", REFUSAL),
        change.get("editors", ["Unity -batchmode"]),
    )
    assert not result["pass"] and not result[failed]
    assert [k for k, v in result.items() if v is False] == [failed, "pass"]


# --- P2 and P3 recovery --------------------------------------------------------------------------------------------
FAULT = {"slot": SLOT, "run_id": LIVE, "status": "infra_failed", "reason": "worker_fault"}
RERUN = {"slot": SLOT, "run_id": NEW, "status": "completed", "reason": None}
PRINT = [("slot.json", 40, 1)]


def _recovery(**change: Any) -> dict[str, Any]:
    at_recovery = {"run_in_runs": False, "run_in_aborted": True, "aborted_fingerprint": PRINT}
    later = {"rows": [FAULT, RERUN], "aborted_fingerprint": PRINT}
    at_recovery |= change.pop("at_recovery", {})
    later |= change.pop("later", {})
    kw: dict[str, Any] = {
        "killed_run_id": LIVE,
        "slot": SLOT,
        "editors_after": [],
        "at_recovery": at_recovery,
        "later": later,
    }
    return x.evaluate_recovery("P2 chunk killed", **(kw | change))


def test_p2_passes_when_the_attempt_is_a_worker_fault_moved_aside_and_the_slot_reruns() -> None:
    result = _recovery()
    assert result["pass"] and result["rerun_run_id"] == NEW
    assert "daemon_journalled_boot_recovery" not in result


@pytest.mark.parametrize(
    ("change", "failed"),
    [
        ({"editors_after": ["Unity -batchmode"]}, "no_editor_survived"),
        ({"later": {"rows": [RERUN]}}, "recorded_as_worker_fault"),
        ({"later": {"rows": [FAULT, FAULT, RERUN]}}, "recorded_as_worker_fault"),
        ({"later": {"rows": [{**FAULT, "reason": "unity_crash"}, RERUN]}}, "recorded_as_worker_fault"),
        ({"at_recovery": {"run_in_aborted": False}}, "evidence_moved_to_aborted"),
        ({"at_recovery": {"run_in_runs": True}}, "evidence_moved_to_aborted"),
        ({"later": {"aborted_fingerprint": [("slot.json", 40, 2)]}}, "no_write_after_recovery"),
        ({"later": {"rows": [FAULT]}}, "slot_reran_under_a_new_run"),
        ({"later": {"rows": [FAULT, {**RERUN, "status": "infra_failed"}]}}, "slot_reran_under_a_new_run"),
        ({"later": {"rows": [FAULT, {**RERUN, "slot": "R02-x4/precompute"}]}}, "slot_reran_under_a_new_run"),
    ],
)  # fmt: skip
def test_recovery_fails_on_each_thing_x4_forbids(change: dict[str, Any], failed: str) -> None:
    result = _recovery(**change)
    assert not result["pass"] and not result[failed]
    assert [k for k, v in result.items() if v is False] == [failed, "pass"]


def test_p3_also_needs_the_daemons_boot_recovery_event() -> None:
    kw: dict[str, Any] = {"need_event": "boot_recovery"}
    assert _recovery(journal_events=["chunk_start", "boot_recovery"], **kw)["pass"]
    missed = _recovery(journal_events=["chunk_start", "chunk_end"], **kw)
    assert not missed["pass"] and missed["daemon_journalled_boot_recovery"] is False


# --- the verdict ---------------------------------------------------------------------------------------------------
def test_the_verdict_passes_only_when_every_probe_passed() -> None:
    assert x.verdict([{"pass": True}, {"pass": True}])["pass"]
    assert not x.verdict([{"pass": True}, {"pass": False}])["pass"]
    assert not x.verdict([{"probe": "aborted", "error": "TimeoutError", "pass": False}])["pass"]
    assert not x.verdict([])["pass"]  # nothing probed is not a pass
