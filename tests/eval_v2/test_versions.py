"""Study versions in ``analyze_stage3()`` (06 §8.4; checklist §6 (s), the manager's rulings of 23 Oct; gap 8's analysis
side, ``eval_v2.versions``): records grouped by (study, version) and never pooled; version 1 primary; a reopened block's
version 1 outcome kept or excluded by its deviation's disposition; later versions in their own tables; a pooled
sensitivity only for a pair Prereg-1 names; the deviation log for Supp. 1."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.deviation import Deviation
from scenelab.eval_v2.analyze import analyze_stage3
from scenelab.eval_v2.versions import load_study_versions, partition, pool_versions
from scenelab.runs_v2.campaign import CampaignLedger
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import GATES, LINT, NO_CHECK, G, R, c1, campaign
from tests.runs_v2.test_record import edit

OLD, NEW = "a" * 64, "b" * 64


def deviation(**kw: Any) -> Deviation:
    doc: dict[str, Any] = {
        "deviation_id": "DEV-001",
        "filed_at": "2026-12-20T09:00:00+11:00",
        "decided_by": "DEC-60",
        "study": "S1",
        "kind": "model_drift",
        "description": "The served model changed; the operator kept it.",
        "header_changes": {"frozen.models_v2_lock_sha256": {"from": OLD, "to": NEW}},
    }
    return Deviation.model_validate(doc | kw)


def ledger(tmp_path: Path, *deviations: Deviation) -> CampaignLedger:
    """A ledger as the campaign writes it: its header, then each deviation record."""
    path = tmp_path / "ledger.jsonl"
    lines = [{"type": "header", "frozen": {"models_v2_lock_sha256": OLD}}]
    for i, d in enumerate(deviations, start=2):
        lines.append(
            {
                "type": "deviation",
                "at": d.filed_at,
                **d.model_dump(mode="json", by_alias=True),
                "study_versions_after": {"S1": i, "S2": 1, "S3b": 1},
            }
        )
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    return CampaignLedger.read(path)


def rerun(runs: list[RunRecordV2], blocks: set[str], **change: Any) -> list[RunRecordV2]:
    """Fresh runs of ``blocks``' slots, as a reopened block's re-run under the new version."""
    return [edit(r, run_id=str(uuid.uuid4()), **change) for r in runs if r.task_id in blocks]


def run(
    records: list[RunRecordV2], v2: list[RunRecordV2], deviations: list[Deviation], **kw: Any
) -> dict[str, Any]:
    versions = {str(r.run_id): ("S1", 1) for r in records} | {str(r.run_id): ("S1", 2) for r in v2}
    return analyze_stage3(
        records + v2,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        derived=c1(records) + c1(v2),
        study_versions=versions,
        deviations=deviations,
        **GATES,
        **NO_CHECK,
        **kw,
    )


def test_a_two_version_ledger_keeps_a_reopened_block_in_version_1_and_reports_the_rerun_apart(
    tmp_path: Path,
) -> None:
    kept = ledger(tmp_path, deviation(reopen=[G[0]], v1_disposition="keep"))
    assert kept.study_version("S1") == 2 and [d.deviation_id for d in kept.deviations()] == [
        "DEV-001"
    ]
    v1 = campaign()
    failed = {"valid": False, "per_seed": {"11": False, "22": False, "33": False}}
    v2 = rerun(v1, {G[0]}, dvc=failed)  # the re-run: MA fails this time
    out = run(v1, v2, kept.deviations())
    assert out["confirmatory"]["c1"]["n"] == len(G) and out["confirmatory"]["c1"]["delta"] == 1.0
    rows = {r["cell"]: r for r in out["table1"]}
    assert rows["MA"]["dvc"]["k"] == len(
        G + R
    )  # version 1 only: the re-run's failure is not in Table 1
    later = out["later_versions"]["S1 v2"]
    assert (
        later["blocks"] == {"G": 1, "R": 0}
        and later["c1"]["n"] == 1
        and later["c1"]["delta"] == 0.0
    )
    assert "reported separately" in later["reading"]
    assert out["study_versions"]["present"] == {"S1 v1": len(v1), "S1 v2": len(v2)}
    assert out["study_versions"]["v1_excluded_blocks"] == {}
    (entry,) = out["deviation_log"]
    assert entry == {
        "id": "DEV-001",
        "filed_at": "2026-12-20T09:00:00+11:00",
        "decided_by": "DEC-60",
        "kind": "model_drift",
        "study": "S1",
        "description": "The served model changed; the operator kept it.",
        "changes": {"frozen.models_v2_lock_sha256": {"from": OLD, "to": NEW}},
        "reopen": [G[0]],
        "disposition": "keep",
        "creates_version": {"S1": 2},
    }


def test_an_exclude_reopening_takes_the_block_out_of_version_1(tmp_path: Path) -> None:
    dev = ledger(
        tmp_path, deviation(kind="harness_change", reopen=[G[1]], v1_disposition="exclude")
    )
    v1 = campaign()
    out = run(v1, rerun(v1, {G[1]}), dev.deviations())
    assert (
        out["confirmatory"]["c1"]["n"] == len(G) - 1
    )  # every cell's version 1 run of the block left
    assert out["study_versions"]["v1_excluded_blocks"] == {"S1": {G[1]: "DEV-001"}}
    assert out["later_versions"]["S1 v2"]["c1"]["n"] == 1
    assert out["records"] == len(v1) - sum(r.task_id == G[1] for r in v1)


def test_a_block_split_across_versions_is_complete_in_neither_and_listed() -> None:
    v1 = campaign()
    first = [r for r in v1 if not (r.task_id == G[2] and r.cell in ("S*-struct", "S*"))]
    second = [
        edit(r, run_id=str(uuid.uuid4()))
        for r in v1
        if r.task_id == G[2] and r.cell in ("S*-struct", "S*")
    ]
    out = run(first, second, [deviation()])  # a bump between two of the block's slots, no reopening
    assert out["study_versions"]["split_blocks"] == {"S1 v1": [G[2]], "S1 v2": [G[2]]}
    assert (
        out["confirmatory"]["c1"]["n"] == len(G) - 1
        and out["later_versions"]["S1 v2"]["c2"]["n"] == 0
    )


def test_versions_pool_only_where_prereg_1_names_the_pair(tmp_path: Path) -> None:
    v1 = campaign()
    v2 = rerun(
        v1, {G[0]}, dvc={"valid": False, "per_seed": {"11": False, "22": False, "33": False}}
    )
    devs = ledger(tmp_path, deviation(reopen=[G[0]], v1_disposition="keep")).deviations()
    assert run(v1, v2, devs)["pooled_sensitivity"] == {}  # empty by default
    versions = {str(r.run_id): ("S1", 1) for r in v1} | {str(r.run_id): ("S1", 2) for r in v2}
    with pytest.raises(ValueError, match="not a pooled sensitivity Prereg-1 names"):
        pool_versions(partition(v1 + v2, versions), "S1", (1, 2), [], {})
    pooled = run(v1, v2, devs, pooled_versions=[(2, 1)])["pooled_sensitivity"]["S1 v1+v2"]
    # the block run under both versions takes the re-run: MA no longer ahead there
    assert pooled["c1"]["n"] == len(G) and pooled["c1"]["discordant"]["a_only"] == len(G) - 1


def test_versions_come_from_the_slot_json_beside_each_record(tmp_path: Path) -> None:
    for run_id, slot, version in (("r-1", "S1/apt-g-0/MA", 1), ("r-2", "S2/q2-n5-a/Q2-Hy", 2)):
        (tmp_path / "runs" / run_id).mkdir(parents=True)
        (tmp_path / "runs" / run_id / "slot.json").write_text(
            json.dumps({"slot": slot, "attempt": 1, "study_version": version}), encoding="utf-8"
        )
    assert load_study_versions(tmp_path) == {
        "r-1": ("S1", 1, "apt-g-0"),
        "r-2": ("S2", 2, "q2-n5-a"),
    }
    plain = campaign()
    out = analyze_stage3(
        plain,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        derived=c1(plain),
        **GATES,
        **NO_CHECK,
    )
    assert out["study_versions"]["present"] == {"S1 v1": len(plain)} and out["deviation_log"] == []


def test_a_deviation_names_schedule_blocks_and_their_slots_map_them_to_tasks(
    tmp_path: Path,
) -> None:
    """The campaign's block ids (a slot key's middle part, ``G01-...``) are not task ids: the slot each record ran in
    maps an exclude reopening to its task (the dry run on the real smoke ledgers found the mismatch)."""
    dev = ledger(
        tmp_path, deviation(kind="harness_change", reopen=["G01-apt"], v1_disposition="exclude")
    )
    v1 = campaign()
    v2 = rerun(v1, {G[1]})
    versions = {
        str(r.run_id): ("S1", 1, f"G{G.index(r.task_id):02d}-apt") for r in v1 if r.task_id in G
    }
    versions |= {
        str(r.run_id): ("S1", 1, f"R{r.task_id[-1]}-apt") for r in v1 if r.task_id not in G
    }
    versions |= {str(r.run_id): ("S1", 2, "G01-apt") for r in v2}
    out = analyze_stage3(
        v1 + v2,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        derived=c1(v1) + c1(v2),
        study_versions=versions,
        deviations=dev.deviations(),
        **GATES,
        **NO_CHECK,
    )
    assert out["confirmatory"]["c1"]["n"] == len(G) - 1
    assert out["study_versions"]["v1_excluded_blocks"] == {"S1": {G[1]: "DEV-001"}}


def test_study_2_and_3_records_never_enter_study_1s_analysis_at_any_version(tmp_path: Path) -> None:
    """A mixed-study campaign: Study 2 runs (one version 1, one version 2 after a Study 2 bump, one with no slot
    record whose Q2 cell places it) and a Study 3b run sit beside Study 1's. Study 1's tables, tests and later
    versions read Study 1 only; the others are counted apart."""
    v1 = campaign()
    q2 = [
        edit(v1[0], run_id=str(uuid.uuid4()), cell="Q2-Hy", task_id="q2-n5-a"),
        edit(v1[0], run_id=str(uuid.uuid4()), cell="Q2-Hi", task_id="q2-n30-a"),
        edit(v1[0], run_id=str(uuid.uuid4()), cell="Q2-SC", task_id="q2-n5-b"),
    ]
    s3b = edit(v1[0], run_id=str(uuid.uuid4()), cell="MA", task_id="ex-ret-g-01")
    versions = {str(r.run_id): ("S1", 1) for r in v1}
    versions |= {
        str(q2[0].run_id): ("S2", 1),
        str(q2[1].run_id): ("S2", 2),
        str(s3b.run_id): ("S3b", 1),
    }
    # q2[2] has no slot record: its Q2 cell places it in Study 2
    out = analyze_stage3(
        v1 + q2 + [s3b],
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        derived=c1(v1),
        study_versions=versions,
        deviations=[deviation(study="S2")],
        **GATES,
        **NO_CHECK,
    )
    assert out["records"] == len(v1)
    cells = {r["cell"] for r in out["table1"]}
    assert not any(c.startswith("Q2-") for c in cells)
    assert len(out["run_metrics"]) == len(v1) and out["blocks"] == {"G": len(G), "R": len(R)}
    rows = {r["cell"]: r for r in out["table1"]}
    assert rows["MA"]["dvc"]["n"] == len(G + R)  # Study 3b's MA run is not Study 1's
    sv = out["study_versions"]
    assert sv["other_studies"] == {"S2 v1": 2, "S2 v2": 1, "S3b v1": 1}
    assert out["later_versions"] == {}  # S2's version 2 is not a Study 1 version
    assert out["deviation_log"][0]["creates_version"] == {"S2": 2}
