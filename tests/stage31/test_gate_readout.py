"""The gate readout: one command turns a run directory into the per-capability table and the failure classes (31 Oct, rc1_plan 4.1)."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scenelab.stage31.matrix import official_matrix, rehearsal_matrix

LIB = Path(__file__).resolve().parents[2] / "scripts" / "stage31_gate_readout_lib.py"
spec = importlib.util.spec_from_file_location("stage31_gate_readout_lib", LIB)
assert spec and spec.loader
gr = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gr
spec.loader.exec_module(gr)

GOOD = {
    "predicates": {"reached": True, "no_contact": True},
    "compile_fidelity": True,
    "safety_violation": None,
    "control_passed": None,
    "metrics": {},
    "outcome_code": "REACHED_GOAL",
    "control_outcome_code": None,
    "error": None,
}


def _verdict(**changes: Any) -> dict[str, Any]:
    out = json.loads(json.dumps(GOOD))
    out.update(changes)
    return out


def _execution(
    root: Path, name: str, purpose: str, candidate: str, stored: dict[str, Any]
) -> dict[str, Any]:
    evidence = root / name
    evidence.mkdir(parents=True, exist_ok=True)
    return {
        "candidate_id": candidate,
        "purpose": purpose,
        "evidence_dir": str(evidence),
        "verification": stored,
    }


def _record(
    root: Path,
    cell: str,
    *,
    status: str = "passed",
    reason: str = "first candidate passed and replay kept every verdict",
    outcome: str | None = "REACHED_GOAL",
    stored: dict[str, Any] | None = None,
    retries: list[dict[str, Any]] | None = None,
    executions: bool = True,
    selection: bool | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """A ``stage31-run/v1`` record and its ledger row; the evidence directories are empty dirs."""
    capability = int(cell[1:3])
    task, seed = cell.split("/")[1], int(cell.split("/")[2])
    name = cell.replace("/", "-")
    stored = GOOD if stored is None else stored
    execs = (
        [
            _execution(root, f"{name}-hazard", "hazard", "cand-a", stored),
            _execution(root, f"{name}-replay", "replay", "cand-a", stored),
        ]
        if executions
        else []
    )
    has_selection = (status == "passed") if selection is None else selection
    record = {
        "schema_version": "stage31-run/v1",
        "run_id": f"run-{name}",
        "capability": capability,
        "task_id": f"s31-c{capability}",
        "task_kind": task,
        "seed": seed,
        "status": status,
        "outcome_code": outcome,
        "reason": reason,
        "retries": retries or [],
        "executions": execs,
        "selection": (
            {"passed": True, "candidate_id": "cand-a", "execution_index": 0, "replay_index": 1}
            if has_selection and execs
            else None
        ),
    }
    path = root / f"{name}.record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    row = {
        "type": "attempt",
        "cell": cell,
        "capability": capability,
        "task": task,
        "seed": seed,
        "attempt": 1,
        "status": status,
        "outcome_code": outcome,
        "reason": reason,
        "run_record": str(path),
    }
    return record, row


def _write_ledger(out: Path, rows: list[dict[str, Any]]) -> None:
    lines = [json.dumps({"type": "header", "matrix": "rehearsal"})]
    lines += [json.dumps(row) for row in rows]
    (out / "ledger.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _echo_reverify(good: dict[str, Any] | None = None):
    """A re-verifier that returns the stored verdict, so a record always agrees with itself."""

    def reverify(job: Any) -> Any:
        return gr.Reverified(payload=good if good is not None else dict(job.stored or GOOD))

    return reverify


def test_a_passing_cell_is_counted_pass(tmp_path: Path) -> None:
    _record_doc, row = _record(tmp_path, "c01/C/11")
    _write_ledger(tmp_path, [row])
    loaded = gr.load_run_directory(tmp_path)
    readout = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=None, jobs=1)
    cell = readout["cells"][0]
    assert (cell["key"], cell["verdict"], cell["failure_class"]) == ("c01/C/11", "pass", None)
    assert readout["by_capability"]["1"]["pass"] == 1


def test_the_matrix_lists_every_pending_cell(tmp_path: Path) -> None:
    _doc, row = _record(tmp_path, "c01/C/11")
    _write_ledger(tmp_path, [row])
    loaded = gr.load_run_directory(tmp_path)
    readout = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=rehearsal_matrix(), jobs=1)
    assert readout["expected_cells"] == 81
    assert readout["pending_cells"] == 80
    assert sum(entry["pending"] for entry in readout["by_capability"].values()) == 80
    assert readout["by_capability"]["9"]["expected"] == 9


def test_a_cell_outside_the_matrix_is_a_problem(tmp_path: Path) -> None:
    _doc, row = _record(tmp_path, "c01/O1/11")
    _write_ledger(tmp_path, [row])
    loaded = gr.load_run_directory(tmp_path)
    readout = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=rehearsal_matrix(), jobs=1)
    assert any("c01/O1/11" in problem for problem in readout["problems"])


def test_an_honest_failure_names_the_failed_predicates_and_the_evidence(tmp_path: Path) -> None:
    failed = _verdict(predicates={"reached": False, "no_contact": True}, outcome_code="TIMEOUT")
    _doc, row = _record(
        tmp_path,
        "c03/C/22",
        status="failed",
        reason="no candidate passed",
        outcome="TIMEOUT",
        stored=failed,
    )
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    cell = readout["cells"][0]
    assert (cell["verdict"], cell["failure_class"]) == ("fail", "honest")
    assert cell["failed_predicates"] == {"hazard": ["reached"], "replay": ["reached"]}
    assert any(path.endswith("c03-C-22-hazard") for path in cell["evidence"])
    assert cell["record"].endswith("c03-C-22.record.json")
    assert readout["by_capability"]["3"]["honest"] == 1


def test_a_failure_that_names_a_retryable_reason_is_infrastructure(tmp_path: Path) -> None:
    _doc, row = _record(
        tmp_path,
        "c05/R1/33",
        status="failed",
        reason="unity_crash: the player died",
        outcome=None,
        executions=False,
    )
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    assert readout["cells"][0]["failure_class"] == "infrastructure"


def test_a_harness_defect_or_an_attention_status_is_a_defect(tmp_path: Path) -> None:
    _doc, one = _record(
        tmp_path,
        "c05/R1/33",
        status="attention",
        reason="harness_defect: x",
        outcome=None,
        executions=False,
    )
    _doc, two = _record(
        tmp_path,
        "c06/R1/33",
        status="failed",
        reason="harness_defect: y",
        outcome=None,
        executions=False,
    )
    _write_ledger(tmp_path, [one, two])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    assert [cell["failure_class"] for cell in readout["cells"]] == ["defect", "defect"]


def test_a_stored_pass_that_does_not_survive_reverification_is_a_defect(tmp_path: Path) -> None:
    _doc, row = _record(tmp_path, "c02/C/11")
    _write_ledger(tmp_path, [row])
    broken = _verdict(predicates={"reached": False, "no_contact": True})
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(broken), matrix=None, jobs=1
    )
    cell = readout["cells"][0]
    assert (cell["verdict"], cell["failure_class"]) == ("fail", "defect")
    assert "stored" in cell["why"]
    assert cell["mismatched_executions"] == 2


def test_a_verifier_error_or_exception_is_a_defect(tmp_path: Path) -> None:
    failed = _verdict(predicates={"reached": False}, error=None)
    _doc, row = _record(tmp_path, "c04/C/11", status="failed", stored=failed, outcome="TIMEOUT")
    _write_ledger(tmp_path, [row])

    def raising(job: Any) -> Any:
        return gr.Reverified(payload=None, exception="ValueError: summary.json is missing")

    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=raising, matrix=None, jobs=1
    )
    cell = readout["cells"][0]
    assert cell["failure_class"] == "defect"
    assert "summary.json is missing" in cell["why"]


def test_an_evidence_integrity_failure_is_a_defect(tmp_path: Path) -> None:
    bad = _verdict(predicates={"evidence_integrity": False}, compile_fidelity=False)
    _doc, row = _record(tmp_path, "c07/C/11", status="failed", stored=bad, outcome="X")
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    assert readout["cells"][0]["failure_class"] == "defect"
    assert "evidence_integrity" in readout["cells"][0]["why"]


def test_infrastructure_retries_are_counted_from_the_ledger_and_the_records(tmp_path: Path) -> None:
    retry = {"step": "execute", "number": 1, "reason": "unity_crash", "detail": "", "at": "t"}
    _doc, passed = _record(tmp_path, "c01/C/11", retries=[retry])
    rows = [
        {
            "type": "attempt",
            "cell": "c01/C/11",
            "status": "infra_failed",
            "reason": "worker_fault",
            "attempt": 1,
        },
        passed,
        {
            "type": "attempt",
            "cell": "c02/C/11",
            "status": "infra_failed",
            "reason": "worker_fault",
            "attempt": 1,
        },
        {
            "type": "attempt",
            "cell": "c02/C/11",
            "status": "infra_failed",
            "reason": "suite_timeout",
            "attempt": 2,
        },
    ]
    _write_ledger(tmp_path, rows)
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    infra = readout["infrastructure"]
    assert infra["ledger_infra_failed_rows"] == 3
    assert infra["ledger_by_reason"] == {"suite_timeout": 1, "worker_fault": 2}
    assert infra["record_retries"] == 1
    assert infra["record_by_reason"] == {"unity_crash": 1}
    assert infra["record_by_step"] == {"execute": 1}
    assert infra["cells_with_retries"] == {"c01/C/11": 2, "c02/C/11": 2}
    assert infra["policy_ok"] is True


def test_a_reason_outside_the_frozen_policy_is_a_policy_problem(tmp_path: Path) -> None:
    retry = {"step": "plan", "number": 1, "reason": "made_up", "detail": "", "at": "t"}
    _doc, row = _record(tmp_path, "c01/C/11", retries=[retry])
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    assert readout["infrastructure"]["policy_ok"] is False
    assert readout["infrastructure"]["not_in_frozen_policy"] == ["made_up"]


def test_a_functional_rerun_of_a_cell_is_flagged(tmp_path: Path) -> None:
    _doc, one = _record(tmp_path, "c01/C/11")
    again = dict(one, attempt=2)
    _write_ledger(tmp_path, [one, again])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path),
        reverify=_echo_reverify(),
        matrix=rehearsal_matrix(),
        jobs=1,
    )
    assert readout["infrastructure"]["functional_reruns"] == ["c01/C/11"]
    assert any("c01/C/11" in problem for problem in readout["problems"])


def test_the_reference_ledger_layout_is_read(tmp_path: Path) -> None:
    """The night's reference ledger keys its rows ``record`` (not ``run_record``) and has no ``cell``."""
    _doc, row = _record(tmp_path, "c01/C/11")
    reference = {
        "type": "attempt",
        "kind": "seed_evaluation",
        "capability": 1,
        "attempt": 1,
        "seed": 11,
        "record": row["run_record"],
        "status": "passed",
    }
    skipped = {
        "type": "attempt",
        "kind": "reference",
        "capability": 1,
        "status": "passed",
        "reference": "x",
    }
    _write_ledger(tmp_path, [reference, skipped])
    loaded = gr.load_run_directory(tmp_path)
    readout = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=None, jobs=1)
    assert [cell["key"] for cell in readout["cells"]] == ["c01/C/11"]


def test_bare_evidence_directories_are_read_as_cells(tmp_path: Path) -> None:
    bundle = tmp_path / "s31-c2-s22"
    bundle.mkdir()
    (bundle / "job.json").write_text(
        json.dumps({"capability": 2, "task_id": "s31-c2"}), encoding="utf-8"
    )
    (bundle / "summary.json").write_text("{}", encoding="utf-8")
    loaded = gr.load_evidence_directories([bundle], retained=False)
    readout = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=None, jobs=1)
    cell = readout["cells"][0]
    assert (cell["key"], cell["capability"], cell["seed"], cell["verdict"]) == (
        "c02/C/22",
        2,
        22,
        "pass",
    )


def test_a_bare_bundle_that_fails_is_listed_with_its_predicates(tmp_path: Path) -> None:
    bundle = tmp_path / "s31-c2-s22"
    bundle.mkdir()
    (bundle / "job.json").write_text(
        json.dumps({"capability": 2, "task_id": "s31-c2"}), encoding="utf-8"
    )
    (bundle / "summary.json").write_text("{}", encoding="utf-8")
    loaded = gr.load_evidence_directories([bundle], retained=False)
    failed = _verdict(predicates={"momentum_balance": False, "reached": True})
    readout = gr.build_readout(loaded, reverify=_echo_reverify(failed), matrix=None, jobs=1)
    cell = readout["cells"][0]
    assert (cell["verdict"], cell["failure_class"]) == ("fail", "honest")
    assert cell["failed_predicates"] == {"hazard": ["momentum_balance"]}
    assert cell["evidence"] == [str(bundle)]


def test_the_markdown_has_the_table_the_grid_and_the_failures(tmp_path: Path) -> None:
    failed = _verdict(predicates={"reached": False})
    _doc, ok = _record(tmp_path, "c01/C/11")
    _doc, bad = _record(tmp_path, "c03/C/11", status="failed", stored=failed, outcome="TIMEOUT")
    _write_ledger(tmp_path, [ok, bad])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path),
        reverify=_echo_reverify(),
        matrix=rehearsal_matrix(),
        jobs=1,
    )
    text = gr.render_markdown(readout)
    assert "| 1 |" in text and "| 3 |" in text
    assert "## Failures" in text
    assert "c03/C/11" in text and "reached" in text
    assert "## Infrastructure retries" in text
    assert text.endswith("\n")


def test_the_json_is_deterministic(tmp_path: Path) -> None:
    _doc, row = _record(tmp_path, "c01/C/11")
    _write_ledger(tmp_path, [row])
    loaded = gr.load_run_directory(tmp_path)
    one = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=None, jobs=1)
    two = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=None, jobs=1)
    assert gr.dumps(one) == gr.dumps(two)


def test_the_official_matrix_is_recognised_from_the_cells() -> None:
    official = gr.detect_matrix(["c01/O1/11", "c02/C/22"])
    rehearsal = gr.detect_matrix(["c01/R1/11"])
    assert official is not None and official.name == "official"
    assert rehearsal is not None and rehearsal.name == "rehearsal"
    assert gr.detect_matrix(["c01/C/11"]) is None
    assert len(official_matrix().cells) == 81


def test_a_lenient_verifier_refuses_unless_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gr, "strictness_problems", lambda: ["REQUIRE_COVERAGE: lenient (False)"])
    with pytest.raises(gr.ReadoutRefused):
        gr.check_strictness(allow_lenient=False)
    assert gr.check_strictness(allow_lenient=True) == ["REQUIRE_COVERAGE: lenient (False)"]


def _drifted(metrics: dict[str, float]) -> Callable[[Any], Any]:
    def reverify(job: Any) -> Any:
        return gr.Reverified(payload={**dict(job.stored or GOOD), "metrics": metrics})

    return reverify


def test_a_metrics_only_difference_is_a_defect_and_the_cell_names_the_fields(
    tmp_path: Path,
) -> None:
    _doc, row = _record(tmp_path, "c04/C/11")
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_drifted({"m": 1.0}), matrix=None, jobs=1
    )
    cell = readout["cells"][0]
    assert cell["failure_class"] == "defect"
    assert cell["mismatch_fields"] == ["metrics.m"]
    assert "metrics only" in cell["why"]


def test_metrics_drift_is_not_a_defect_when_the_stored_verdicts_are_from_older_code(
    tmp_path: Path,
) -> None:
    _doc, row = _record(tmp_path, "c04/C/11")
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path),
        reverify=_drifted({"m": 1.0}),
        matrix=None,
        jobs=1,
        metrics_drift_allowed=True,
    )
    cell = readout["cells"][0]
    assert (cell["verdict"], cell["failure_class"]) == ("pass", None)
    assert cell["metrics_drift"] is True
    assert readout["totals"]["metrics_drift"] == 1


def test_a_predicate_difference_stays_a_defect_even_when_metrics_drift_is_allowed(
    tmp_path: Path,
) -> None:
    _doc, row = _record(tmp_path, "c04/C/11")
    _write_ledger(tmp_path, [row])
    broken = _verdict(predicates={"reached": True, "no_contact": False})
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path),
        reverify=_echo_reverify(broken),
        matrix=None,
        jobs=1,
        metrics_drift_allowed=True,
    )
    cell = readout["cells"][0]
    assert cell["failure_class"] == "defect"
    assert cell["mismatch_fields"] == ["predicates.no_contact"]


def test_a_bare_bundle_shows_its_recomputed_outcome(tmp_path: Path) -> None:
    bundle = tmp_path / "s31-c2-s22"
    bundle.mkdir()
    (bundle / "job.json").write_text(
        json.dumps({"capability": 2, "task_id": "s31-c2"}), encoding="utf-8"
    )
    (bundle / "summary.json").write_text("{}", encoding="utf-8")
    loaded = gr.load_evidence_directories([bundle], retained=False)
    readout = gr.build_readout(loaded, reverify=_echo_reverify(), matrix=None, jobs=1)
    assert readout["cells"][0]["outcome_code"] == "REACHED_GOAL"
    assert readout["by_capability"]["2"]["outcomes"] == {"REACHED_GOAL": 1}


def test_a_failing_cell_carries_the_recomputed_detail_of_each_failed_execution(
    tmp_path: Path,
) -> None:
    failed = _verdict(
        predicates={"momentum_balance": False, "reached": True},
        outcome_code="FELL",
        control_outcome_code="REACHED_GOAL",
        safety_violation=None,
    )
    failed["metrics"] = {
        "momentum_cum_vertical_ns": 7.5,
        "momentum_bound_ns": 6.05,
        "unrelated_metric": 1.0,
    }
    _doc, row = _record(tmp_path, "c04/C/11", status="failed", stored=failed, outcome="FELL")
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    detail = readout["cells"][0]["detail"]
    assert [d["purpose"] for d in detail] == ["hazard", "replay"]
    first = detail[0]
    assert first["outcome_code"] == "FELL"
    assert first["control_outcome_code"] == "REACHED_GOAL"
    assert first["failed"] == ["momentum_balance"]
    assert first["metrics_for_failed"] == {
        "momentum_bound_ns": 6.05,
        "momentum_cum_vertical_ns": 7.5,
    }


def test_a_passing_cell_has_no_detail(tmp_path: Path) -> None:
    _doc, row = _record(tmp_path, "c01/C/11")
    _write_ledger(tmp_path, [row])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    assert readout["cells"][0]["detail"] == []
    assert readout["cells"][0]["hints"] == []


def test_a_capability_six_fall_is_hinted_as_the_crest_roll(tmp_path: Path) -> None:
    failed = _verdict(predicates={"control_passed": False}, outcome_code="REACHED_GOAL")
    failed["control_passed"] = False
    failed["control_outcome_code"] = "FELL"
    _doc, row = _record(
        tmp_path, "c06/R1/11", status="failed", stored=failed, outcome="REACHED_GOAL"
    )
    _doc, other = _record(
        tmp_path, "c05/R1/11", status="failed", stored=failed, outcome="REACHED_GOAL"
    )
    _write_ledger(tmp_path, [row, other])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    by_key = {c["key"]: c for c in readout["cells"]}
    assert any("DEC-120" in hint for hint in by_key["c06/R1/11"]["hints"])
    assert by_key["c05/R1/11"]["hints"] == []


def test_the_draft_classification_has_a_section_per_failing_cell(tmp_path: Path) -> None:
    failed = _verdict(predicates={"momentum_balance": False}, outcome_code="FELL")
    failed["metrics"] = {"momentum_cum_vertical_ns": 7.5}
    _doc, bad = _record(tmp_path, "c06/R1/22", status="failed", stored=failed, outcome="FELL")
    _doc, ok = _record(tmp_path, "c01/C/11")
    _write_ledger(tmp_path, [bad, ok])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    text = gr.render_draft_classification(readout)
    assert "### c06/R1/22" in text
    assert "c01/C/11" not in text
    assert "Draft class: **honest**" in text
    assert "momentum_cum_vertical_ns" in text and "7.5" in text
    assert "DEC-120" in text
    assert "c06-R1-22-hazard" in text


def test_the_draft_classification_says_so_when_nothing_failed(tmp_path: Path) -> None:
    _doc, ok = _record(tmp_path, "c01/C/11")
    _write_ledger(tmp_path, [ok])
    readout = gr.build_readout(
        gr.load_run_directory(tmp_path), reverify=_echo_reverify(), matrix=None, jobs=1
    )
    assert "No failing cell" in gr.render_draft_classification(readout)


def test_site_task_kinds_are_ordered_w1_w2_w3_wd_whatever_the_hash_seed() -> None:
    """The write-once markdown must be byte-reproducible: set iteration order must not leak into columns."""
    import subprocess

    code = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('lib', sys.argv[1])\n"
        "lib = importlib.util.module_from_spec(spec); sys.modules['lib'] = lib\n"
        "spec.loader.exec_module(lib)\n"
        "kinds = ['WD', 'W3', 'W1', 'W2', 'C', 'R1', 'R2', 'O1', 'O2']\n"
        "cells = [{'capability': 2, 'task_kind': k, 'seed': 11, 'failure_class': None} for k in kinds]\n"
        "readout = {'cells': cells, 'by_capability': {'2': {}}}\n"
        "print('\\n'.join(lib._grid(readout)))\n"
    )
    outputs = set()
    for hashseed in ("0", "1", "2", "3", "7", "42"):
        done = subprocess.run(
            [sys.executable, "-c", code, str(LIB)],
            env={"PYTHONHASHSEED": hashseed, "PYTHONPATH": str(LIB.parents[1] / "src")},
            capture_output=True,
            text=True,
            check=True,
        )
        outputs.add(done.stdout)
    assert len(outputs) == 1
    header = outputs.pop().splitlines()[0]
    assert header == (
        "| Cap | C/11 | R1/11 | R2/11 | O1/11 | O2/11 | W1/11 | W2/11 | W3/11 | WD/11 |"
    )


def test_wp17_task_kinds_w4_to_w10_have_their_own_column_order_whatever_the_hash_seed() -> None:
    """A WP17 readout lists W4..W10 after WD in natural order; the unlisted rank stays behind every named kind."""
    import subprocess

    code = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('lib', sys.argv[1])\n"
        "lib = importlib.util.module_from_spec(spec); sys.modules['lib'] = lib\n"
        "spec.loader.exec_module(lib)\n"
        "kinds = ['W10', 'W7', 'W4', 'W9', 'W5', 'W8', 'W6']\n"
        "cells = [{'capability': 2, 'task_kind': k, 'seed': 11, 'failure_class': None} for k in kinds]\n"
        "readout = {'cells': cells, 'by_capability': {'2': {}}}\n"
        "print('\\n'.join(lib._grid(readout)))\n"
    )
    outputs = set()
    for hashseed in ("0", "1", "2", "3", "7", "42"):
        done = subprocess.run(
            [sys.executable, "-c", code, str(LIB)],
            env={"PYTHONHASHSEED": hashseed, "PYTHONPATH": str(LIB.parents[1] / "src")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        outputs.add(done.stdout)
    assert len(outputs) == 1
    header = outputs.pop().splitlines()[0]
    assert header == "| Cap | W4/11 | W5/11 | W6/11 | W7/11 | W8/11 | W9/11 | W10/11 |"


def test_task_order_ranks_are_unique_and_the_unlisted_rank_follows_the_last_one() -> None:
    ranks = list(gr.TASK_ORDER.values())
    assert len(ranks) == len(set(ranks))
    assert [gr.TASK_ORDER[k] for k in ("WD", "W4", "W5", "W6", "W7", "W8", "W9", "W10")] == list(
        range(8, 16)
    )
    assert max(ranks) + 1 == gr.UNLISTED_TASK_RANK
    # the earlier kinds keep the ranks they had
    assert [gr.TASK_ORDER[k] for k in ("C", "R1", "R2", "O1", "O2", "W1", "W2", "W3")] == list(
        range(8)
    )
