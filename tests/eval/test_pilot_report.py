"""The held-out pilot's analysis recomputes every table value from the raw ledger (S3-B43, O8.2/O8.4).

Synthetic ledgers only: these tests were written before any held-out outcome was read, and every
number here is made up to exercise a definition, never taken from a pilot run.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.eval.heldout import HELDOUT_LOCK
from scenelab.eval.mvp import CaseResult
from scenelab.eval.pilot_report import (
    NOT_RUN,
    PilotPlan,
    PilotReportError,
    analyze_pilot,
    read_pilot_ledger,
    render_files,
    target_adherent,
    verify_pilot_report,
    write_pilot_report,
)

REPO = Path(__file__).resolve().parents[2]
LOCK = json.loads(HELDOUT_LOCK.read_text(encoding="utf-8"))
LOCK_SHA = hashlib.sha256(HELDOUT_LOCK.read_bytes()).hexdigest()
ADMISSION_SHA = "a" * 64


def _plan(decision: str = "full") -> PilotPlan:
    return PilotPlan.from_lock(
        LOCK, decision=decision, lock_sha256=LOCK_SHA, admission_sha256=ADMISSION_SHA
    )


def _result(slot: Any, **changes: Any) -> CaseResult:
    """A made-up result: condition and seed decide the numbers, so every value is predictable."""
    index = "ABCDEF".index(slot.condition)
    initial = 3 if slot.condition in "DEF" else 1
    accepted = (index + slot.seed) % 3 != 0
    fields: dict[str, Any] = {
        "defect_id": "none",
        "defect_class": "none",
        "condition": slot.condition,
        "seed": slot.seed,
        "run_id": uuid.uuid5(uuid.NAMESPACE_URL, f"{slot.case_id}|{slot.seed}|{slot.condition}"),
        "status": "ACCEPTED" if accepted else "FAILED",
        "accepted": accepted,
        "repaired": False,
        "designated_metric": "pipe_length_m",
        "before_value": None,
        "after_value": 20.0 if accepted else 18.0,
        "before_source": "none",
        "target_value": 20.0,
        "children": index,
        "case_id": slot.case_id,
        "initial_candidates": initial,
        "initial_hard_pass": 1 if slot.seed == 11 else 0,
        "candidates": initial + index,
        "debug_depth": min(index, 2),
        "exploration_rounds": 2 if slot.condition in "DEF" else 0,
        "winner_score": 0.5 + index / 10,
        "jobs": 4 + index,
        "invocations": 3 * index,
        "inference_usd": 0.01 * (index + 1),
        "input_tokens": 1000 * (index + 1),
        "output_tokens": 500 * (index + 1),
        "worker_seconds": 100.0 * (index + 1),
        "wall_seconds": 150.0 * (index + 1),
        "simulated": False,
        "v_calibrated": True,
    }
    fields.update(changes)
    return CaseResult(**fields)


def _detail(slot: Any) -> dict[str, Any]:
    searched = slot.condition in "EF"
    return {
        "prompt_run": {
            "rankings": 6 if slot.condition in "DEF" else 0,
            "tasks": {"meta_review": 1} if slot.condition == "F" else {},
            "visual_gates": {"pass": 3},
            "goal_fallback": slot.seed == 33,
            "scenes": [{"origin": "model"}] * (3 if slot.condition in "DEF" else 1),
        },
        "retrievals": [
            {
                "question_id": "q1",
                "status": "SUCCEEDED",
                "error_code": None,
                "skip_reason": None,
                "recorded_at": "2026-10-16T00:00:00+00:00",
                "sources": [{"citation_id": "docs_unity3d_com_aaaaaaaa"}],
            }
        ]
        if searched
        else [],
    }


def _write_ledger(
    path: Path, plan: PilotPlan, results: list[CaseResult], details: bool = True, **header: Any
) -> Path:
    slots = {(slot.case_id, slot.seed, slot.condition): slot for slot in plan.slots}
    rows: list[dict[str, Any]] = [
        {
            "type": "header",
            "suite": "heldout_v1",
            "seeds": [11, 22, 33],
            "evaluation_seed": 20261004,
            "conditions": list("ABCDEF"),
            "pilot": {
                "heldout_lock_sha256": LOCK_SHA,
                "admission_sha256": ADMISSION_SHA,
                "decision": plan.decision,
                **header,
            },
        }
    ]
    for result in results:
        slot = slots[(result.case_id, result.seed, result.condition)]
        row: dict[str, Any] = {"type": "slot", "slot": slot.as_dict(), "result": result.as_dict()}
        if details:
            row["detail"] = _detail(slot)
        rows.append(row)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


# --- the plan ------------------------------------------------------------------------------------ #
def test_the_plan_rebuilds_the_frozen_schedule_and_its_fallback_prefix():
    full, fallback = _plan("full"), _plan("fallback_five_prompts")
    assert len(full.slots) == 180 and len(fallback.slots) == 90
    assert full.slots[:90] == fallback.slots, "the fallback is the full schedule's first 90 slots"
    assert full.conditions == tuple("ABCDEF") and full.seeds == (11, 22, 33)
    with pytest.raises(PilotReportError):
        PilotPlan.from_lock(LOCK, decision="not_admitted")


def test_the_plan_refuses_a_lock_whose_schedule_was_not_the_frozen_one():
    edited = json.loads(json.dumps(LOCK))
    edited["evaluation_seed"] = 1
    with pytest.raises(PilotReportError, match="frozen order"):
        PilotPlan.from_lock(edited)


def test_the_plan_comes_from_the_committed_admission_record(tmp_path):  # type: ignore[no-untyped-def]
    admission = tmp_path / "admission.json"
    admission.write_text(
        json.dumps({"heldout_lock_sha256": LOCK_SHA, "decision": "fallback_five_prompts"}),
        encoding="utf-8",
    )
    plan = PilotPlan.from_files(HELDOUT_LOCK, admission)
    assert plan.decision == "fallback_five_prompts" and len(plan.slots) == 90
    assert plan.admission_sha256 == hashlib.sha256(admission.read_bytes()).hexdigest()
    admission.write_text(json.dumps({"heldout_lock_sha256": "0" * 64, "decision": "full"}))
    with pytest.raises(PilotReportError, match="another held-out lock"):
        PilotPlan.from_files(HELDOUT_LOCK, admission)


# --- the definitions ----------------------------------------------------------------------------- #
def test_denominators_keep_every_status_and_count_slots_that_never_ran():
    plan = _plan()
    results = [_result(slot) for slot in plan.slots[:60]]
    results[0] = _result(plan.slots[0], status="STOPPED_BUDGET", accepted=False, after_value=None)
    results[1] = _result(
        plan.slots[1], status="ERROR", accepted=False, error="UNITY_TIMEOUT: x", after_value=None
    )
    report = analyze_pilot(results, plan)
    by_condition = {row["condition"]: row for row in report["conditions"]}
    for condition, row in by_condition.items():
        mine = [r for r in results if r.condition == condition]
        assert row["admitted"] == 30 and row["started"] == len(mine) == 10
        assert row["not_run"] == 20
        accepted = sum(1 for r in mine if r.accepted)
        assert row["accepted"] == accepted
        assert row["accepted_over_started"] == pytest.approx(accepted / 10)
        assert row["accepted_over_admitted"] == pytest.approx(accepted / 30)
        assert sum(row["statuses"].values()) == 10, "every started run keeps its status"
    first, second = results[0], results[1]
    assert by_condition[first.condition]["statuses"]["STOPPED_BUDGET"] == 1
    assert by_condition[second.condition]["statuses"]["ERROR"] == 1
    assert by_condition[second.condition]["errors"] == 1
    not_run = [slot for slot in report["slots"] if slot["status"] == NOT_RUN]
    assert len(not_run) == 120 and len(report["slots"]) == 180
    assert report["coverage"]["admitted"] == {
        "prompts": [f"heldout-{n:02d}" for n in range(1, 11)],
        "admitted_runs": 180,
        "recorded_runs": 60,
        "not_run": 120,
        "blocks": 30,
        "complete_blocks": 10,
        "complete": False,
    }


def test_the_fallback_is_complete_once_the_first_ninety_slots_ran():
    plan = _plan()
    report = analyze_pilot([_result(slot) for slot in plan.slots[:90]], plan)
    assert report["coverage"]["fallback"]["complete"] is True
    assert report["coverage"]["fallback"]["complete_blocks"] == 15
    assert report["coverage"]["admitted"]["complete"] is False


def test_first_pass_is_reported_per_run_and_per_initial_candidate():
    plan = _plan()
    results = [_result(slot) for slot in plan.slots]
    report = analyze_pilot(results, plan)
    d_row = next(row for row in report["conditions"] if row["condition"] == "D")
    # seed 11 runs pass first time: 10 of 30 D runs, 10 of 90 D initial candidates
    assert (d_row["first_pass_runs"], d_row["started"]) == (10, 30)
    assert (d_row["initial_hard_pass"], d_row["initial_candidates"]) == (10, 90)
    assert d_row["first_pass_per_initial_candidate"] == pytest.approx(10 / 90)


def test_target_adherence_uses_the_editmode_tolerance():
    slot = _plan().slots[0]
    assert target_adherent(_result(slot, after_value=20.05))
    assert target_adherent(_result(slot, after_value=19.95))
    assert not target_adherent(_result(slot, after_value=20.06))
    assert not target_adherent(_result(slot, after_value=None))


def test_q_keeps_accepted_and_not_accepted_winners_apart():
    plan = _plan()
    slots = [slot for slot in plan.slots if slot.condition == "A"][:2]
    results = [
        _result(slots[0], accepted=True, status="ACCEPTED", winner_score=0.9),
        _result(slots[1], accepted=False, status="FAILED", winner_score=0.95),
    ]
    row = next(r for r in analyze_pilot(results, plan)["conditions"] if r["condition"] == "A")
    assert row["q_accepted"] == {"runs": 1, "mean": 0.9, "median": 0.9}
    assert row["q_not_accepted"] == {"runs": 1, "mean": 0.95, "median": 0.95}


def test_paired_differences_use_matched_blocks_and_count_the_rest():
    plan = _plan()
    block0 = [slot for slot in plan.slots if slot.block == 0]
    block1 = [slot for slot in plan.slots if slot.block == 1 and slot.condition == "A"]
    results = [_result(slot) for slot in block0 + block1]
    report = analyze_pilot(results, plan)
    pair = next(p for p in report["paired"] if p["pair"] == "B-A")
    assert (pair["admitted_blocks"], pair["matched_blocks"], pair["unmatched_blocks"]) == (
        30,
        1,
        29,
    )
    a, b = (next(r for r in results if r.condition == c and r.seed == 11) for c in "AB")
    assert pair["accepted_delta_mean"] == float(b.accepted) - float(a.accepted)
    assert pair["inference_usd_delta_mean"] == pytest.approx(b.inference_usd - a.inference_usd)
    assert pair["per_block"] == [
        {
            "case_id": "heldout-01",
            "seed": 11,
            "accepted_delta": float(b.accepted) - float(a.accepted),
            "first_pass_delta": 0.0,
            "target_adherent_delta": float(target_adherent(b)) - float(target_adherent(a)),
            "inference_usd_delta": b.inference_usd - a.inference_usd,
            "worker_seconds_delta": b.worker_seconds - a.worker_seconds,
        }
    ]
    assert [p["pair"] for p in report["paired"]] == ["B-A", "C-B", "D-C", "E-D", "F-E"]


def test_the_model_epochs_split_the_report_at_the_declared_pause():
    plan = _plan()
    # the pilot paused after 66 runs, which is eleven whole blocks of six conditions
    assert all(slot.block <= 10 for slot in plan.slots[:66]) and plan.slots[66].block == 11
    assert 11 * len(plan.conditions) == 66
    results = [_result(slot) for slot in plan.slots]
    report = analyze_pilot(results, plan)
    before, after = report["model_epochs"]
    assert (before["first_block"], before["last_block"]) == (0, 10)
    assert (after["first_block"], after["last_block"]) == (11, None)
    assert (before["admitted_runs"], after["admitted_runs"]) == (66, 114)
    assert (before["recorded_runs"], after["recorded_runs"]) == (66, 114)
    for condition in "ABCDEF":
        whole = next(row for row in report["conditions"] if row["condition"] == condition)
        parts = [
            next(row for row in epoch["conditions"] if row["condition"] == condition)
            for epoch in report["model_epochs"]
        ]
        assert sum(part["started"] for part in parts) == whole["started"]
        assert sum(part["accepted"] for part in parts) == whole["accepted"]
        assert sum(part["inference_usd"] for part in parts) == pytest.approx(whole["inference_usd"])
    # a paired difference lives inside one block, so the epochs' matched blocks add up to the whole
    for index, pair in enumerate(report["paired"]):
        assert (
            sum(epoch["paired"][index]["matched_blocks"] for epoch in report["model_epochs"])
            == pair["matched_blocks"]
        )
    assert "## By model epoch" in render_files(report)["report.md"]
    assert "model_epochs" in report["definitions"]


def test_a_partial_ledger_counts_each_epochs_recorded_runs_apart():
    plan = _plan()
    report = analyze_pilot([_result(slot) for slot in plan.slots[:70]], plan)
    before, after = report["model_epochs"]
    assert (before["recorded_runs"], after["recorded_runs"]) == (66, 4)
    assert report["model_epochs"][1]["conditions"][0]["not_run"] >= 0


def test_compute_totals_include_failed_runs_and_divide_by_accepted_ones():
    plan = _plan()
    results = [_result(slot) for slot in plan.slots if slot.condition == "C"]
    row = next(r for r in analyze_pilot(results, plan)["conditions"] if r["condition"] == "C")
    accepted = sum(1 for r in results if r.accepted)
    assert row["inference_usd"] == pytest.approx(30 * 0.03)
    assert row["usd_per_accepted"] == pytest.approx(30 * 0.03 / accepted)
    assert row["worker_minutes"] == pytest.approx(30 * 300.0 / 60.0)
    assert row["accepted_per_worker_hour"] == pytest.approx(accepted / (30 * 300.0 / 3600.0))
    empty = next(r for r in analyze_pilot(results, plan)["conditions"] if r["condition"] == "A")
    assert empty["usd_per_accepted"] is None and empty["accepted_over_started"] is None


def test_interaction_behaviour_comes_from_each_runs_recorded_report(tmp_path):  # type: ignore[no-untyped-def]
    plan = _plan()
    results = [_result(slot) for slot in plan.slots[:18]]  # three complete blocks
    ledger = read_pilot_ledger(_write_ledger(tmp_path / "ledger.jsonl", plan, results))
    report = analyze_pilot(ledger.results, plan, ledger.details)
    rows = {row["condition"]: row["interaction"] for row in report["conditions"]}
    assert rows["F"]["decision_tasks"] == {"meta_review": 3}
    assert rows["D"]["rankings"] == 18 and rows["A"]["rankings"] == 0
    assert rows["E"]["targeted_searches"] == {
        "questions": 3,
        "with_sources": 3,
        "failed": 0,
        "skipped": 0,
        "sources": 3,
    }
    assert rows["A"]["targeted_searches"]["questions"] == 0
    assert rows["B"]["goal_fallbacks"] == 1, "the seed-33 block's goal fell back"
    assert rows["D"]["initial_scene_origins"] == {"model": 9}
    assert rows["C"]["visual_gate_verdicts"] == {"pass": 9}


def test_a_result_outside_the_schedule_or_a_duplicate_is_refused():
    plan = _plan("fallback_five_prompts")
    outside = next(slot for slot in _plan().slots if slot.case_id == "heldout-06")
    with pytest.raises(PilotReportError, match="outside the admitted schedule"):
        analyze_pilot([_result(outside)], plan)
    with pytest.raises(PilotReportError, match="two results"):
        analyze_pilot([_result(plan.slots[0]), _result(plan.slots[0])], plan)


# --- export and recomputation -------------------------------------------------------------------- #
def test_raw_ledger_recomputation_equals_every_exported_value(tmp_path):  # type: ignore[no-untyped-def]
    plan = _plan()
    results = [_result(slot) for slot in plan.slots[:100]]
    ledger = _write_ledger(tmp_path / "ledger.jsonl", plan, results)
    out = tmp_path / "report"
    report = write_pilot_report(ledger, plan, out)
    assert sorted(path.name for path in out.iterdir()) == [
        "paired_blocks.csv",
        "report.json",
        "report.md",
        "slots.csv",
    ]
    assert verify_pilot_report(out, ledger, plan) == []
    assert json.loads((out / "report.json").read_text(encoding="utf-8")) == report
    # an independent recomputation of a few table values straight from the ledger lines
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()][1:]
    for condition in "ABCDEF":
        mine = [row["result"] for row in rows if row["result"]["condition"] == condition]
        stored = next(r for r in report["conditions"] if r["condition"] == condition)
        assert stored["started"] == len(mine)
        assert stored["accepted"] == sum(1 for r in mine if r["accepted"])
        assert stored["inference_usd"] == pytest.approx(sum(r["inference_usd"] for r in mine))
    table = list(csv.DictReader(io.StringIO((out / "slots.csv").read_text(encoding="utf-8"))))
    assert len(table) == 180 and sum(1 for row in table if row["status"] == NOT_RUN) == 80
    recorded = {row["run_id"] for row in table if row["run_id"]}
    assert recorded == {str(r.run_id) for r in results}


@pytest.mark.parametrize("name", ["report.json", "report.md", "slots.csv", "paired_blocks.csv"])
def test_a_hand_edit_or_a_dropped_run_is_reported(tmp_path, name):  # type: ignore[no-untyped-def]
    plan = _plan()
    ledger = _write_ledger(tmp_path / "ledger.jsonl", plan, [_result(s) for s in plan.slots[:36]])
    out = tmp_path / "report"
    write_pilot_report(ledger, plan, out)
    target = out / name
    text = target.read_text(encoding="utf-8")
    target.write_text(text.replace("1", "2", 1), encoding="utf-8")
    assert verify_pilot_report(out, ledger, plan) == [f"{name} does not match the raw ledger"]
    write_pilot_report(ledger, plan, out)
    lines = ledger.read_text(encoding="utf-8").splitlines()
    ledger.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    assert verify_pilot_report(out, ledger, plan), "a run dropped from the ledger is noticed"


def test_a_ledger_from_another_admission_or_lock_is_refused(tmp_path):  # type: ignore[no-untyped-def]
    plan = _plan()
    ledger = _write_ledger(
        tmp_path / "ledger.jsonl", plan, [_result(plan.slots[0])], admission_sha256="b" * 64
    )
    with pytest.raises(PilotReportError, match="another admission record"):
        write_pilot_report(ledger, plan, tmp_path / "out")


def test_the_report_is_labelled_agent_calibrated_and_makes_no_significance_claim(tmp_path):  # type: ignore[no-untyped-def]
    plan = _plan()
    files = render_files(analyze_pilot([_result(slot) for slot in plan.slots], plan))
    text = files["report.md"].lower()
    assert "agent-calibrated" in text
    for phrase in ("significant", "p-value", "p <", "p=", "statistically", "confidence interval"):
        assert phrase not in text, phrase
    assert "None: every admitted run has a recorded result." in files["report.md"]


def test_the_script_exports_and_checks_the_report(tmp_path):  # type: ignore[no-untyped-def]
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "pilot_report_script", REPO / "scripts" / "pilot_report.py"
    )
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    admission = tmp_path / "admission.json"
    admission.write_text(json.dumps({"heldout_lock_sha256": LOCK_SHA, "decision": "full"}))
    plan = PilotPlan.from_files(HELDOUT_LOCK, admission)
    ledger = _write_ledger(tmp_path / "ledger.jsonl", plan, [_result(s) for s in plan.slots[:12]])
    header = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    header["pilot"]["admission_sha256"] = plan.admission_sha256
    rest = ledger.read_text(encoding="utf-8").splitlines()[1:]
    ledger.write_text("\n".join([json.dumps(header), *rest]) + "\n", encoding="utf-8")
    argv = ["--ledger", str(ledger), "--admission", str(admission), "--out", str(tmp_path / "r")]
    assert script.main(argv) == 0
    assert script.main([*argv, "--check"]) == 0
    (tmp_path / "r" / "report.md").write_text("edited\n", encoding="utf-8")
    assert script.main([*argv, "--check"]) == 1
