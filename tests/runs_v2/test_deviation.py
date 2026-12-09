"""Typed deviations and study versions (06 §8.4; the manager's rulings of 23 Oct, Prereg-1 checklist §6): the contract's
rules, the ledger's effective header (a changed input resumes only once a deviation names it), the study version on
every attempt, reopened blocks running again, the re-run count per version, and the command that files them."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from scenelab.contracts.v2.deviation import (
    BUMPING_KINDS,
    Deviation,
    deviation_policy,
    deviation_policy_sha256,
)
from scenelab.runs_v2 import campaign as h
from tests.runs_v2.test_campaign import Fake, _cli, _config, _go, _tasks

OLD, NEW = "a" * 64, "b" * 64


def _deviation(**kw: Any) -> Deviation:
    doc: dict[str, Any] = {
        "deviation_id": "DEV-001",
        "filed_at": "2026-12-20T09:00:00+11:00",
        "decided_by": "DEC-60",
        "study": "S1",
        "kind": "model_drift",
        "description": "The served model changed its alias; the operator kept it.",
        "header_changes": {"frozen.models_v2_lock_sha256": {"from": OLD, "to": NEW}},
    }
    doc.update(kw)
    return Deviation.model_validate(doc)


# --- the contract -------------------------------------------------------------------------------------------------
def test_a_bumping_kind_names_its_changes_and_an_event_changes_nothing() -> None:
    assert _deviation().bumps and "model_drift" in BUMPING_KINDS
    with pytest.raises(ValidationError, match="name each header change"):
        _deviation(header_changes={})
    event = _deviation(kind="unblinding", header_changes={})
    assert not event.bumps
    with pytest.raises(ValidationError, match="logged event"):
        _deviation(kind="unblinding")
    dumped = _deviation().model_dump(mode="json", by_alias=True)
    assert dumped["header_changes"]["frozen.models_v2_lock_sha256"] == {"from": OLD, "to": NEW}


def test_a_reopen_carries_its_v1_disposition_set_at_filing() -> None:
    with pytest.raises(ValidationError, match="v1_disposition"):
        _deviation(reopen=["G00-x"])
    assert _deviation(reopen="all", v1_disposition="exclude").v1_disposition == "exclude"
    with pytest.raises(ValidationError, match="belongs to a deviation that reopens"):
        _deviation(v1_disposition="keep")
    with pytest.raises(ValidationError, match="only a deviation that bumps"):
        _deviation(kind="leakage", header_changes={}, reopen="all", v1_disposition="exclude")


def test_a_catalogue_admission_never_enters_study_1() -> None:
    for study in ("S1", "all"):
        with pytest.raises(ValidationError, match="never enters Study 1"):
            _deviation(kind="catalogue_change", study=study)
    assert _deviation(kind="catalogue_change", study="S2").bumps


def test_the_policy_is_hashed_for_prereg_1() -> None:
    policy = deviation_policy()
    assert set(policy["bumping"]) <= set(policy["kinds"]) and len(deviation_policy_sha256()) == 64


# --- the ledger ---------------------------------------------------------------------------------------------------
def _campaign(tmp_path: Path) -> tuple[Any, list[h.Slot], dict[str, Any], dict[str, Any]]:
    config = _config(expected_models=["claude-haiku-5-5"])
    tasks = _tasks()
    slots = h.build_schedule(
        config, h.build_order(tasks.tasks, seed=20261004, track_g_super_blocks=1), tasks
    )
    before = h.ledger_header(config, {"models_v2_lock_sha256": OLD}, slots)
    after = h.ledger_header(config, {"models_v2_lock_sha256": NEW}, slots)
    return config, slots, before, after


def test_a_changed_input_resumes_only_once_a_deviation_names_it(tmp_path: Path) -> None:
    config, slots, before, after = _campaign(tmp_path)
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", before)
    fake = Fake(raw)
    _go(config, slots, ledger, fake, raw, max_runs=2)
    with pytest.raises(h.LedgerMismatch, match=r"frozen\.models_v2_lock_sha256.*deviation"):
        h.CampaignLedger.open(raw / "ledger.jsonl", after)
    result = h.file_deviation(
        ledger, after, _deviation(), mode="campaign", slots=slots, root=tmp_path
    )
    assert result["study_versions"] == {"S1": 2, "S2": 1, "S3b": 1}
    resumed = h.CampaignLedger.open(raw / "ledger.jsonl", after)  # the effective header now matches
    assert resumed.study_version("S1") == 2 and resumed.study_version("S2") == 1
    _go(config, slots, resumed, fake, raw, max_runs=1)
    rows = [r for r in resumed.records if r.get("type") == "attempt"]
    assert [h._version(r) for r in rows] == [1, 1, 2]  # completed slots keep their version 1 rows
    run_dir = raw / "runs" / rows[-1]["run_id"]
    assert json.loads((run_dir / "slot.json").read_text())["study_version"] == 2


def test_a_reopened_block_runs_again_under_the_new_version(tmp_path: Path) -> None:
    config, slots, before, after = _campaign(tmp_path)
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", before)
    fake = Fake(raw)
    _go(config, slots, ledger, fake, raw, max_runs=4)
    done = [s for s in slots if ledger.completed(s.key)]
    reopened = done[0].block_id
    others = [s for s in done if s.block_id != reopened]
    h.file_deviation(
        ledger,
        after,
        _deviation(reopen=[reopened], v1_disposition="exclude"),
        mode="campaign",
        slots=slots,
        root=tmp_path,
    )
    assert not any(ledger.completed(s.key) for s in done if s.block_id == reopened)
    assert all(ledger.completed(s.key) for s in others)
    assert (
        h.next_slot(slots, ledger, config, __import__("datetime").date(2026, 12, 14)).block_id
        == reopened
    )


def test_a_bump_that_would_split_an_in_progress_block_warns_and_suggests_a_reopen(
    tmp_path: Path,
) -> None:
    config, slots, before, after = _campaign(tmp_path)
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", before)
    _go(config, slots, ledger, Fake(raw), raw, max_runs=2)
    first = slots[0].block_id
    flags = [ledger.completed(s.key) for s in slots if s.block_id == first]
    assert flags.count(True) == 2 and not all(flags)  # in progress: 2 of its slots done
    assert not any(ledger.completed(s.key) for s in slots if s.block_id != first)

    def file(deviation: Any) -> dict[str, Any]:
        return h.file_deviation(
            ledger, after, deviation, mode="campaign", slots=slots, root=tmp_path, dry_run=True
        )

    warned = file(_deviation())
    assert warned["split_warning"]["blocks"] == {"S1": [first]}
    assert "complete in no version" in warned["split_warning"]["reading"]
    assert "reopen" in warned["split_warning"]["reading"]
    assert "split_warning" not in file(_deviation(reopen=[first], v1_disposition="keep"))
    assert "split_warning" not in file(_deviation(reopen="all", v1_disposition="exclude"))
    assert "split_warning" not in file(
        _deviation(kind="unblinding", header_changes={})
    )  # an event bumps nothing
    assert "split_warning" not in file(_deviation(study="S2"))  # Study 1's block is not S2's
    filed = h.file_deviation(
        ledger, after, _deviation(), mode="campaign", slots=slots, root=tmp_path
    )
    assert filed["filed"] and filed["split_warning"]["blocks"] == {
        "S1": [first]
    }  # shown on filing too
    # a block not yet started, or complete, is not split
    assert h.split_blocks(ledger, [s for s in slots if s.block_id != first], _deviation()) == {}
    whole = h.CampaignLedger.open(tmp_path / "whole.jsonl", before)
    for slot in (s for s in slots if s.block_id == first):
        whole.append({"type": "attempt", "slot": slot.key, "status": "completed", "study": "S1"})
    assert h.split_blocks(whole, slots, _deviation()) == {}


def test_the_re_run_count_starts_afresh_under_a_new_version(tmp_path: Path) -> None:
    _, slots, before, after = _campaign(tmp_path)
    raw = tmp_path / "raw"
    ledger = h.CampaignLedger.open(raw / "ledger.jsonl", before)
    key = slots[0].key
    for attempt in (1, 2):
        ledger.append(
            {
                "type": "attempt",
                "slot": key,
                "status": "infra_failed",
                "attempt": attempt,
                "study": "S1",
            }
        )
    assert ledger.failures(key) == 2
    h.file_deviation(
        ledger,
        after,
        _deviation(kind="harness_change"),
        mode="campaign",
        slots=slots,
        root=tmp_path,
    )
    assert ledger.failures(key) == 0  # a harness fix gets its own two re-runs


@pytest.mark.parametrize(
    ("deviation", "mode", "message"),
    [
        (_deviation(), "burn-in", "files no deviation"),
        (_deviation(header_changes={"frozen.models_v2_lock_sha256": {"from": NEW, "to": NEW}}), "campaign", "the same value"),
        (_deviation(header_changes={"frozen.models_v2_lock_sha256": {"from": "c" * 64, "to": NEW}}), "campaign", "'from' is not"),
        (_deviation(header_changes={"frozen.models_v2_lock_sha256": {"from": OLD, "to": "c" * 64}}), "campaign", "'to' is not"),
        (_deviation(reopen=["no-such-block"], v1_disposition="keep"), "campaign", "outside the schedule"),
        (_deviation(evidence=[{"path": "memo.md", "file_sha256": "0" * 64}]), "campaign", "evidence memo.md"),
    ],
)  # fmt: skip
def test_a_deviation_that_does_not_match_the_ledger_is_refused(
    tmp_path: Path, deviation: Deviation, mode: str, message: str
) -> None:
    _, slots, before, after = _campaign(tmp_path)
    ledger = h.CampaignLedger.open(tmp_path / "ledger.jsonl", before)
    (tmp_path / "memo.md").write_text("the decision")
    with pytest.raises(ValueError, match=message):
        h.file_deviation(
            ledger,
            after,
            deviation,
            mode=mode,
            slots=slots,
            root=tmp_path,
        )


def test_a_bump_names_every_changed_input_and_an_id_is_filed_once(tmp_path: Path) -> None:
    _, slots, before, after = _campaign(tmp_path)
    ledger = h.CampaignLedger.open(tmp_path / "ledger.jsonl", before)
    also = {**after, "infra_policy_sha256": "d" * 64}
    with pytest.raises(ValueError, match=r"also changed \['infra_policy_sha256'\]"):
        h.file_deviation(ledger, also, _deviation(), mode="campaign", slots=slots, root=tmp_path)
    memo = tmp_path / "memo.md"
    memo.write_text("the decision")
    evidence = [{"path": "memo.md", "file_sha256": hashlib.sha256(memo.read_bytes()).hexdigest()}]
    h.file_deviation(
        ledger, after, _deviation(evidence=evidence), mode="campaign", slots=slots, root=tmp_path
    )
    with pytest.raises(ValueError, match="filed already"):
        h.file_deviation(ledger, after, _deviation(), mode="campaign", slots=slots, root=tmp_path)


# --- the command --------------------------------------------------------------------------------------------------
def test_the_command_files_a_deviation_and_lists_the_log(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks_path, order_path = tmp_path / "tasks.json", tmp_path / "order.json"
    tasks_path.write_text(_tasks().model_dump_json())
    _cli(
        ["order", "--task-set", str(tasks_path), "--write", str(order_path), "--super-blocks", "1"],
        capsys,
    )
    config_path = tmp_path / "campaign.json"
    config_path.write_text(
        _config(task_set=str(tasks_path), order=str(order_path)).model_dump_json()
    )
    raw = tmp_path / "raw"
    code, _ = _cli(
        ["status", "--config", str(config_path), "--out", str(raw)], capsys
    )  # starts the ledger
    assert code == 0
    event = _deviation(
        kind="unblinding",
        header_changes={},
        description="One per-cell table was opened by mistake.",
    )
    dev_path = tmp_path / "DEV-001.json"
    dev_path.write_text(json.dumps(event.model_dump(mode="json", by_alias=True)))
    code, out = _cli(
        [
            "deviation",
            "--config",
            str(config_path),
            "--out",
            str(raw),
            "--file",
            str(dev_path),
            "--dry-run",
        ],
        capsys,
    )
    assert code == 0 and out["filed"] is False
    code, out = _cli(
        ["deviation", "--config", str(config_path), "--out", str(raw), "--file", str(dev_path)],
        capsys,
    )
    assert (
        code == 0 and out["filed"] is True and out["study_versions"]["S1"] == 1
    )  # an event bumps nothing
    code, out = _cli(["deviations", "--config", str(config_path), "--out", str(raw)], capsys)
    assert code == 0 and [d["deviation_id"] for d in out["deviations"]] == ["DEV-001"]
    catalogue = {
        **event.model_dump(mode="json", by_alias=True),
        "deviation_id": "DEV-002",
        "kind": "catalogue_change",
    }
    dev_path.write_text(json.dumps(catalogue))
    code, out = _cli(
        ["deviation", "--config", str(config_path), "--out", str(raw), "--file", str(dev_path)],
        capsys,
    )
    assert code == 2 and "never enters Study 1" in out["error"]


@pytest.mark.skipif(sys.platform == "win32", reason="the owner lock is a flock (the Linux worker)")
def test_a_deviation_is_filed_only_under_the_owner_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks_path, order_path = tmp_path / "tasks.json", tmp_path / "order.json"
    tasks_path.write_text(_tasks().model_dump_json())
    _cli(
        ["order", "--task-set", str(tasks_path), "--write", str(order_path), "--super-blocks", "1"],
        capsys,
    )
    config_path = tmp_path / "campaign.json"
    config_path.write_text(
        _config(task_set=str(tasks_path), order=str(order_path)).model_dump_json()
    )
    raw = tmp_path / "raw"
    _cli(["status", "--config", str(config_path), "--out", str(raw)], capsys)  # starts the ledger
    event = _deviation(kind="unblinding", header_changes={}, description="A table was opened.")
    dev_path = tmp_path / "DEV-001.json"
    dev_path.write_text(json.dumps(event.model_dump(mode="json", by_alias=True)))
    file = ["deviation", "--config", str(config_path), "--out", str(raw), "--file", str(dev_path)]
    ledger = (raw / "ledger.jsonl").read_bytes()
    with h.campaign_owner(raw):  # a chunk is running
        code, out = _cli(file, capsys)
        assert code == 2 and "owned by another campaign-v2 run" in out["error"]
        assert (raw / "ledger.jsonl").read_bytes() == ledger
        code, out = _cli(
            [*file, "--dry-run"], capsys
        )  # a dry run writes nothing, so it needs no lock
        assert code == 0 and out["filed"] is False
        code, out = _cli(["deviations", "--config", str(config_path), "--out", str(raw)], capsys)
        assert code == 0 and out["deviations"] == []
    code, out = _cli(file, capsys)
    assert code == 0 and out["filed"] is True
