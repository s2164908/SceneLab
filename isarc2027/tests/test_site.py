import copy
import json
import re
from pathlib import Path

import pytest

from analysis.execution import load_records
from analysis.site import (
    SITE_TASKS,
    _LABEL_MEANINGS,
    failure_legend,
    SiteTableError,
    load_fidelity,
    site_derived,
    fidelity_execution_counts,
    recompute_summary,
    site_details,
    site_summary,
    site_table_tex,
)
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures/site"


@pytest.fixture
def readout() -> dict:
    return json.loads((FIXTURES / "readout.json").read_text(encoding="utf-8"))


@pytest.fixture
def records() -> list[dict]:
    return load_records(FIXTURES / "records")


@pytest.fixture
def fidelity() -> dict:
    return load_fidelity(FIXTURES / "fidelity.json")


def _rows(table: str) -> dict[str, list[str]]:
    """Table body rows (task rows and Total) as label -> cell texts."""
    out = {}
    for line in table.splitlines():
        if line.endswith("\\\\") and " & " in line and not line.startswith(("Capability", " &")):
            label, *cells = (c.strip() for c in line.removesuffix("\\\\").split(" & "))
            out[label] = cells
    return out


def test_site_tasks_order_and_names():
    assert list(SITE_TASKS.items()) == [
        (5, "Slab edge stop"),
        (8, "Haul road: vehicle yields to worker"),
        (2, "Laydown material handling"),
    ]


def test_table_rows_in_site_order_with_exact_counts(readout, records, fidelity):
    rows = _rows(site_table_tex(readout, records, fidelity))
    assert list(rows) == [
        "5 Slab edge stop",
        "8 Haul road: vehicle yields to worker",
        "2 Laydown material handling",
        "Total",
    ]
    assert rows["5 Slab edge stop"] == ["9/9", "7", "2", "0", "---"]
    assert rows["8 Haul road: vehicle yields to worker"] == ["5/9", "4", "1", "4", "2 MR, 1 FS, 1 SV"]
    assert rows["2 Laydown material handling"] == [
        "3/9", "2", "1", "6", r"1 BE, 1 FS, 1 ND, 1 PLACEMENT\_OVERLAP, 1 RF, 1 UC",
    ]
    assert rows["Total"] == [
        "17/27", "13", "4", "10", r"2 FS, 2 MR, 1 BE, 1 ND, 1 PLACEMENT\_OVERLAP, 1 RF, 1 SV, 1 UC",
    ]


def test_table_format_matches_table_31(readout, records, fidelity):
    table = site_table_tex(readout, records, fidelity)
    reference = generated_block(REPO, "table_31")
    for line in (r"\begin{table*}[t]", r"\centering", r"\small", r"\toprule", r"\midrule",
                 r"\bottomrule", r"\end{tabular}", r"\end{table*}"):
        assert line in table and line in reference
    assert table.count(r"\midrule") == 2
    assert table.index(r"\midrule") < table.rindex(r"\midrule") < table.index("\nTotal &") < table.index(r"\bottomrule")
    assert r"\label{tab:site}" in table
    assert "Capability & Passed & First pass & After evolution & Failed & Failure outcomes" in table
    assert r"\begin{tabular}{lrrrrl}" in table
    assert "not a reviewed cause classification" in table
    assert table.endswith("\\end{table*}\n")


def test_caption_explains_abbreviations_and_scope(readout, records, fidelity):
    caption = next(l for l in site_table_tex(readout, records, fidelity).splitlines() if l.startswith(r"\caption"))
    shown = {x for label in site_summary(readout, records, fidelity)["totals"]["failure_outcomes"]
             for x in label.split("+")}
    assert len(shown & set(_LABEL_MEANINGS)) > 3  # the fixture shows many abbreviated labels
    for text in ("3 phrasings", "3 seeds", "3.1", "by outcome code (not a reviewed cause classification)",
                 *(x for x in shown if x in _LABEL_MEANINGS), *("F:x" for x in shown if x.startswith("F:"))):
        assert text in caption


def test_no_names_links_or_nonfinite_text(readout, records, fidelity):
    table = site_table_tex(readout, records, fidelity)
    assert not re.search(r"\b(inf|nan)\b", table, re.IGNORECASE)
    assert "http" not in table and "/data/" not in table


def test_deterministic(readout, records, fidelity):
    shuffled = (copy.deepcopy(readout), list(reversed(records)), dict(reversed(list(fidelity.items()))))
    assert site_table_tex(readout, records, fidelity) == site_table_tex(*shuffled)
    assert json.dumps(site_summary(readout, records, fidelity), sort_keys=True) == json.dumps(
        site_summary(*shuffled), sort_keys=True
    )


def test_summary_structure_and_numbers(readout, records, fidelity):
    summary = site_summary(readout, records, fidelity)
    json.dumps(summary)  # serialisable
    assert summary["totals"] == {
        "cells": 27, "pass": 17, "fail": 10, "first_pass": 13, "after_evolution": 4,
        "failure_outcomes": {"FS": 2, "MR": 2, "BE": 1, "ND": 1, "PLACEMENT_OVERLAP": 1, "RF": 1, "SV": 1, "UC": 1},
        "fidelity_elements": {"shell": 2},
    }
    assert list(summary["by_task"]) == ["5", "8", "2"]
    assert summary["by_task"]["8"] == {
        "name": "Haul road: vehicle yields to worker",
        "pass": 5, "total": 9, "first_pass": 4, "after_evolution": 1, "failed": 4,
        "failure_outcomes": {"MR": 2, "FS": 1, "SV": 1},
        "fidelity_elements": {"shell": 1},
    }
    assert summary["by_task"]["5"]["failure_outcomes"] == {}
    assert summary["by_task"]["5"]["fidelity_elements"] == {}
    assert summary["by_phrasing"] == {
        "W1": {"pass": 6, "total": 9},
        "W2": {"pass": 6, "total": 9},
        "W3": {"pass": 5, "total": 9},
    }
    assert summary["unreferenced_records"] == [{"run_id": "site-stray", "status": "attention"}]


def test_summary_reports_unreferenced_record(readout, records, fidelity):
    stray = {"run_id": "site-stray-2", "capability": 8, "status": "attention", "selection": None}
    summary = site_summary(readout, [*records, stray], fidelity)
    assert summary["unreferenced_records"] == [
        {"run_id": "site-stray", "status": "attention"},
        {"run_id": "site-stray-2", "status": "attention"},
    ]
    assert summary["totals"]["cells"] == 27


def test_fixture_stray_record_is_unreferenced_but_loaded(records):
    assert any(r["run_id"] == "site-stray" for r in records)
    assert len(records) == 28


def test_verdict_record_status_disagreement_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    next(c for c in bad["cells"] if c["key"] == "c05/W1/11")["verdict"] = "fail"
    with pytest.raises(SiteTableError, match="c05/W1/11"):
        site_table_tex(bad, records, fidelity)
    with pytest.raises(SiteTableError, match="c05/W1/11"):
        site_summary(bad, records, fidelity)


def test_task_counts_disagreeing_with_records_raise(readout, records, fidelity):
    bad = copy.deepcopy(records)
    # a passed record without a selection counts as failed in the split
    next(r for r in bad if r["run_id"] == "site-c05-W1-11")["selection"] = None
    with pytest.raises(SiteTableError, match="capability 5"):
        site_table_tex(readout, bad, fidelity)


def test_unknown_capability_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    bad["cells"][0]["capability"] = 4
    with pytest.raises(SiteTableError, match="capability 4"):
        site_table_tex(bad, records, fidelity)


def test_unknown_task_kind_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    bad["cells"][0]["task_kind"] = "O1"
    with pytest.raises(SiteTableError, match="task kind"):
        site_table_tex(bad, records, fidelity)


def test_duplicate_cell_key_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    bad["cells"].append(copy.deepcopy(bad["cells"][0]))
    with pytest.raises(SiteTableError, match="duplicate"):
        site_table_tex(bad, records, fidelity)


def test_site_table_error_is_a_value_error():
    assert issubclass(SiteTableError, ValueError)


def test_foreign_seed_cell_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    cell = next(c for c in bad["cells"] if c["key"] == "c05/W1/11")
    cell["seed"], cell["key"] = 44, "c05/W1/44"
    with pytest.raises(SiteTableError, match=r"unexpected cells: c05/W1/44"):
        site_table_tex(bad, records, fidelity)


def test_key_disagreeing_with_fields_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    next(c for c in bad["cells"] if c["key"] == "c05/W1/11")["seed"] = 22
    with pytest.raises(SiteTableError, match="key disagrees"):
        site_table_tex(bad, records, fidelity)


def test_incomplete_grid_raises(readout, records, fidelity):
    bad = copy.deepcopy(readout)
    del bad["cells"][0]
    with pytest.raises(SiteTableError, match="missing"):
        site_table_tex(bad, records, fidelity)


def test_table_31_unchanged_by_make_all():
    from analysis.make_all import _outputs

    _, blocks = _outputs(REPO)
    assert blocks["table_31"] == generated_block(REPO, "table_31")
    assert [name for name in blocks if "site" in name] == ["table_site"]


def _real_site():
    site = REPO / "data/site"
    readout = json.loads((site / "readout.json").read_text(encoding="utf-8"))
    return readout, load_records(site / "records"), load_fidelity(site / "fidelity.json")


def test_real_site_table_rows():
    rows = _rows(site_table_tex(*_real_site()))
    assert rows == {
        "5 Slab edge stop": ["9/9", "9", "0", "0", "---"],
        "8 Haul road: vehicle yields to worker": ["9/9", "9", "0", "0", "---"],
        "2 Laydown material handling": ["3/9", "3", "0", "6", "3 BE, 3 MR"],
        "Total": ["21/27", "21", "0", "6", "3 BE, 3 MR"],
    }


def test_real_site_failures_by_phrasing():
    readout, records, fidelity = _real_site()
    failed = {(c["task_kind"], c["outcome_code"]) for c in readout["cells"] if c["verdict"] != "pass"}
    assert failed == {("W1", "BUDGET_EXHAUSTED"), ("W3", "MODEL_REFUSAL")}
    assert all(c["capability"] == 2 for c in readout["cells"] if c["verdict"] != "pass")
    # W1's executions all carry a verifier error, so no fidelity element is attributed and BE stays.
    assert site_summary(readout, records, fidelity)["totals"]["fidelity_elements"] == {}


def test_real_site_records_named_by_run_id():
    for path in sorted((REPO / "data/site/records").glob("*.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == path.stem


@pytest.mark.parametrize("field, value", [("seed", 33), ("task_kind", "W2"), ("task_id", "i27-s2-w2")])
def test_record_disagreeing_with_its_cell_raises(field, value):
    readout, records, fidelity = _real_site()
    cell = next(c for c in readout["cells"] if c["key"] == "c02/W1/11")
    run_id = Path(cell["record"]).parent.name
    next(r for r in records if r["run_id"] == run_id)[field] = value
    with pytest.raises(SiteTableError, match=f"c02/W1/11: record {run_id} {field}"):
        site_table_tex(readout, records, fidelity)


def test_site_derived_adds_results_and_pass_count():
    readout, records, fidelity = _real_site()
    results = site_summary(readout, records, fidelity)
    design = {"n_runs": 27, "n_tasks": 3, "n_phrasings": 3, "n_seeds": 3}
    doc = site_derived(design, results, {"d": 1}, {"x": 2.0}, {"executions": 12})
    assert doc == {
        **design,
        "results": results,
        "n_pass": 21,
        "runs_per_task": 9,
        "details": {"d": 1, "w1_fidelity_recompute": {"executions": 12}},
        "drops": {"x": 2.0},
    }
    with pytest.raises(SiteTableError, match="design has 26 runs but the readout 27 cells"):
        site_derived({**design, "n_runs": 26}, results, {}, {}, {})
    with pytest.raises(SiteTableError, match="tasks without 6 cells"):
        site_derived({**design, "n_seeds": 2}, results, {}, {}, {})


def test_real_site_details():
    details = site_details(*_real_site())
    assert details["build_failed_executions"] == {"2": {"W1": 12}}
    assert details["fidelity_executions"] == {"attributed": 0, "by_element": {"shell": 0, "slab_drop": 0}}
    assert details["distinct_goals"]["max_per_phrasing"] == 1
    gaps = details["stop_gap_m"]
    assert (round(gaps["5"]["min"], 2), round(gaps["5"]["max"], 2)) == (3.26, 3.99)
    assert (round(gaps["8"]["min"], 2), round(gaps["8"]["max"], 2)) == (2.99, 3.00)


def test_stop_gaps_are_the_verifiers_not_the_runtime_metric():
    readout, records, fidelity = _real_site()
    for record in records:
        if record["capability"] == 8:
            for execution in record["executions"]:
                execution["verification"]["metrics"]["stop_gap_m"] = 99.0
    assert site_details(readout, records, fidelity)["stop_gap_m"]["8"]["max"] < 3.1


def test_stop_gaps_use_the_selected_execution():
    readout, records, fidelity = _real_site()
    cell = next(c for c in readout["cells"] if c["key"] == "c05/W3/33")
    record = next(r for r in records if r["run_id"] == Path(cell["record"]).parent.name)
    assert record["selection"]["execution_index"] == 0
    record["executions"][1]["verification"]["metrics"]["derived_stop_gap_m"] = 0.5  # the replay
    assert site_details(readout, records, fidelity)["stop_gap_m"]["5"]["min"] > 3.2


def test_stop_gap_missing_raises():
    readout, records, fidelity = _real_site()
    record = next(r for r in records if r["capability"] == 5)
    del record["executions"][record["selection"]["execution_index"]]["verification"]["metrics"]["derived_stop_gap_m"]
    with pytest.raises(SiteTableError, match="no verifier derived_stop_gap_m"):
        site_details(readout, records, fidelity)


def test_stop_gaps_need_every_cell_to_pass():
    readout, records, fidelity = _real_site()
    cell = next(c for c in readout["cells"] if c["capability"] == 8)
    cell["verdict"] = "fail"
    record = next(r for r in records if r["run_id"] == Path(cell["record"]).parent.name)
    record["status"] = "failed"
    with pytest.raises(SiteTableError, match="stop gaps need every cell to pass"):
        site_details(readout, records, fidelity)


def test_fidelity_execution_counts():
    runs = {"r1": [["shell"], [], ["shell", "slab_drop"]], "r2": [["object_target"]]}
    assert fidelity_execution_counts(runs) == {
        "attributed": 3, "by_element": {"object_target": 1, "shell": 2, "slab_drop": 1},
    }
    assert fidelity_execution_counts({}) == {"attributed": 0, "by_element": {"shell": 0, "slab_drop": 0}}


def test_site_details_without_metrics_raises_site_table_error(readout, records, fidelity):
    with pytest.raises(SiteTableError, match="selected execution's metrics"):
        site_details(readout, records, fidelity)


def _fail_on_fidelity(readout, records, fidelity, key, entries):
    """Copies in which cell ``key`` failed after one hazard execution per ``entries`` item (an empty
    item passed compile fidelity), the budget then running out."""
    readout, records, fidelity = copy.deepcopy(readout), copy.deepcopy(records), copy.deepcopy(fidelity)
    cell = next(c for c in readout["cells"] if c["key"] == key)
    cell["verdict"], cell["outcome_code"] = "fail", "BUDGET_EXHAUSTED"
    record = next(r for r in records if r["run_id"] == "site-" + key.replace("/", "-"))
    record["status"], record["selection"] = "failed", None
    record["executions"] = [
        {"purpose": "hazard", "verification": {"compile_fidelity": not e, "error": None}} for e in entries
    ]
    fidelity[record["run_id"]] = entries
    return readout, records, fidelity


def test_fidelity_failure_without_sidecar_raises_instead_of_showing_be(readout, records):
    with pytest.raises(SiteTableError, match=r"site-c02-W1-22 execution 0: compile fidelity failed"):
        site_table_tex(readout, records)
    with pytest.raises(SiteTableError, match="site-c02-W1-22"):
        site_summary(readout, records)


def test_slab_drop_shell_and_other_elements_are_told_apart(readout, records, fidelity):
    data = (readout, records, fidelity)
    data = _fail_on_fidelity(*data, "c05/W1/11", [["slab_drop"]])
    data = _fail_on_fidelity(*data, "c05/W1/22", [["slab_drop", "shell"], ["shell"]])
    data = _fail_on_fidelity(*data, "c05/W1/33", [["cliff_edge"], []])
    rows = _rows(site_table_tex(*data))
    assert rows["5 Slab edge stop"][3:] == ["3", r"1 F:cliff\_edge, 1 FD, 1 FD+FS"]
    summary = site_summary(*data)
    assert summary["by_task"]["5"]["failure_outcomes"] == {"F:cliff_edge": 1, "FD": 1, "FD+FS": 1}
    assert summary["by_task"]["5"]["fidelity_elements"] == {"slab_drop": 2, "cliff_edge": 1, "shell": 1}
    assert summary["totals"]["fidelity_elements"] == {"shell": 3, "slab_drop": 2, "cliff_edge": 1}


def test_verifier_error_is_not_a_fidelity_failure(readout, records, fidelity):
    # c02/W3/11's only execution has compile_fidelity false with a verifier error: not used for fidelity
    record = next(r for r in records if r["run_id"] == "site-c02-W3-11")
    assert record["executions"][0]["verification"] == {"compile_fidelity": False, "error": "evidence integrity: receipt missing"}
    assert "site-c02-W3-11" not in fidelity
    assert site_summary(readout, records, fidelity)["by_task"]["2"]["failure_outcomes"]["ND"] == 1


def test_replay_lost_takes_precedence_over_fidelity(readout, records, fidelity):
    records, fidelity = copy.deepcopy(records), copy.deepcopy(fidelity)
    record = next(r for r in records if r["run_id"] == "site-c02-W3-22")  # failed, has a selection
    record["executions"][0]["verification"]["compile_fidelity"] = False
    fidelity["site-c02-W3-22"] = [["shell"]] + [[] for _ in record["executions"][1:]]
    summary = site_summary(readout, records, fidelity)
    assert summary["by_task"]["2"]["failure_outcomes"]["RF"] == 1
    assert summary["by_task"]["2"]["fidelity_elements"] == {"shell": 1}  # c02/W1/22 only


@pytest.mark.parametrize(
    ("run_id", "entries", "message"),
    [
        ("site-c02-W1-22", [["shell"]], r"one entry per execution \(2 in the record\)"),
        ("site-c02-W1-22", ["shell", "shell"], "must be a list of element names"),
        ("site-c02-W3-11", [["shell"]], "verifier error .* but lists failures"),
        ("site-c08-W2-11", [["shell"], ["shell"]], "passed compile fidelity but lists failures"),
        ("site-c08-W2-11", [[""], []], "must be a list of element names"),
        ("site-nowhere", [], "not readout cells: site-nowhere"),
        ("site-stray", [], "not readout cells: site-stray"),
    ],
)
def test_fidelity_sidecar_disagreeing_with_records_raises(readout, records, fidelity, run_id, entries, message):
    bad = {**fidelity, run_id: entries}
    with pytest.raises(SiteTableError, match=message):
        site_table_tex(readout, records, bad)


def test_load_fidelity_checks_schema(tmp_path, fidelity):
    assert fidelity == {"site-c02-W1-22": [["shell"], ["shell"]], "site-c08-W2-11": [["shell"], []]}
    path = tmp_path / "fidelity.json"
    path.write_text(json.dumps({"schema": "other/v1", "runs": {}}), encoding="utf-8")
    with pytest.raises(SiteTableError, match="schema"):
        load_fidelity(path)


def test_fidelity_label_never_hides_a_recorded_outcome(readout, records, fidelity):
    data = _fail_on_fidelity(readout, records, fidelity, "c05/W1/11", [["slab_drop"], []])
    next(c for c in data[0]["cells"] if c["key"] == "c05/W1/11")["outcome_code"] = "SAFETY_VIOLATION_fall"
    summary = site_summary(*data)
    assert summary["by_task"]["5"]["failure_outcomes"] == {"SV": 1}
    assert summary["by_task"]["5"]["fidelity_elements"] == {"slab_drop": 1}


def test_no_outcome_cell_with_fidelity_failure_gets_the_elements(readout, records, fidelity):
    data = _fail_on_fidelity(readout, records, fidelity, "c05/W1/11", [["slab_drop"]])
    next(c for c in data[0]["cells"] if c["key"] == "c05/W1/11")["outcome_code"] = None
    assert site_summary(*data)["by_task"]["5"]["failure_outcomes"] == {"FD": 1}


def test_replay_fidelity_failure_is_checked_but_not_counted(readout, records, fidelity):
    records, fidelity = copy.deepcopy(records), copy.deepcopy(fidelity)
    record = next(r for r in records if r["run_id"] == "site-c02-W3-22")  # failed, has a selection
    assert record["executions"][-1]["purpose"] == "replay"
    record["executions"][-1]["verification"]["compile_fidelity"] = False
    with pytest.raises(SiteTableError, match="site-c02-W3-22 execution 1: compile fidelity failed"):
        site_summary(readout, records, fidelity)
    fidelity["site-c02-W3-22"] = [[], ["slab_drop"]]
    summary = site_summary(readout, records, fidelity)
    assert summary["totals"]["fidelity_elements"] == {"shell": 2}


def test_record_without_executions_raises_site_table_error(readout, records, fidelity):
    records = copy.deepcopy(records)
    del next(r for r in records if r["run_id"] == "site-c05-W1-11")["executions"]
    with pytest.raises(SiteTableError, match="site-c05-W1-11"):
        site_table_tex(readout, records, fidelity)


@pytest.mark.parametrize("content", [[], {"schema": "site-compile-fidelity/v1"}, {"schema": "site-compile-fidelity/v1", "runs": []}])
def test_load_fidelity_rejects_malformed_files(tmp_path, content):
    path = tmp_path / "fidelity.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(SiteTableError):
        load_fidelity(path)


def _recompute():
    return json.loads((REPO / "data/site/w1-fidelity-recompute.json").read_text(encoding="utf-8"))


def test_real_w1_recompute():
    readout, records, _ = _real_site()
    assert recompute_summary(_recompute(), readout, records) == {
        "executions": 12, "failed": 12, "failures_by_set": {"object_target+target_relation": 12},
    }


def _tamper_first(field, value):
    def edit(doc):
        doc["executions"][0][field] = value
    return edit


@pytest.mark.parametrize(
    "edit, match",
    [
        (lambda d: d.update(schema="x"), "schema 'x'"),
        (lambda d: d["provenance"].update(ledger_sha256="0" * 64), "not of this run's ledger"),
        (lambda d: d["provenance"].update(git_dirty_tracked=["a.py"]), "dirty tree"),
        (lambda d: d["executions"].pop(), "not each execution of the W1 cells once"),
        (lambda d: d["executions"].append(dict(d["executions"][0])), "not each execution"),
        (_tamper_first("candidate_id", "cand-x"), "differs from the record's execution"),
        (_tamper_first("verification_error", None), "differs from the record's execution"),
        (_tamper_first("record_goal_sha256", "0" * 64), "run, task or goal differs"),
        (_tamper_first("goal_sha256", "0" * 64), "run, task or goal differs"),
        (_tamper_first("task_id", "i27-s2-w2"), "run, task or goal differs"),
        (_tamper_first("recomputed", {"passed": True, "failures": ["shell"]}), "passed disagrees"),
        (lambda d: d["summary"].update(failed=11), "summary .* disagrees"),
        (lambda d: d.pop("provenance"), "malformed"),
    ],
)
def test_w1_recompute_checks(edit, match):
    readout, records, _ = _real_site()
    doc = _recompute()
    edit(doc)
    with pytest.raises(SiteTableError, match=match):
        recompute_summary(doc, readout, records)


def test_w1_recompute_is_registered_at_its_git_head():
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    entry = files["data/site/w1-fidelity-recompute.json"]
    assert entry["ref"] == _recompute()["provenance"]["git_head"] == "002a0e581220112ee14cf29c18e9beaf13871b2d"
    assert entry["original_path"] == "/mnt/cold/scenelab-isarc27/site/w1-fidelity-recompute.json"



def test_real_site_caption_keeps_r15_and_explains_only_shown_codes():
    table = site_table_tex(*_real_site())
    caption = table[table.index("\\caption{") : table.index("\\label")]
    assert "Failed cells by outcome code (not a reviewed cause classification)" in caption
    assert "BE no candidate passed within the budget, MR model refusal" in caption
    assert "a compile-fidelity failure would be listed by element (FS site shell, FD slab drop)" in caption
    assert "SV" not in caption and "UC" not in caption


def test_caption_legend_follows_the_shown_labels():
    assert failure_legend({}) == "a compile-fidelity failure would be listed by element (FS site shell, FD slab drop)"
    assert failure_legend({"SV": 2, "RF": 1}) == (
        "SV safety violation, RF replay lost its verdict; "
        "a compile-fidelity failure would be listed by element (FS site shell, FD slab drop)"
    )
    assert failure_legend({"FD+FS": 1, "F:object_target": 1, "BE": 1}) == (
        "FD slab drop, FS site shell, BE no candidate passed within the budget, F:x other element x; "
        "compile-fidelity labels replace BE or ND, joined by + if several"
    )


def test_stage31_caption_is_short_and_self_contained():
    table = generated_block(REPO, "table_31")
    caption = next(line for line in table.splitlines() if line.startswith(r"\caption"))
    assert "First pass / after evolution: the passing candidate was the first executed / a later, evolved one" in caption
    assert "Failed cells by cause: honest, verifier false positive" in caption
    assert r"\ref{" not in caption  # the float order is not final
