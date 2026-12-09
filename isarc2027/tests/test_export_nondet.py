"""A3 (rewrite v5): the export of the rebuild root-cause investigation (analysis/export_nondet.py ->
data/v4/nondet/launches.json).

The export is recomputed from the store when it is there (skipped otherwise) and must equal the committed file; the
hand-written conditions table refuses rows that disagree with the results; the committed file is registered in the
MANIFEST with the pinned source sha256 and carries no absolute path, decision number, lane or person."""

import copy
import json
import re
from pathlib import Path

import pytest

import analysis.export_nondet as ex
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
STORE = ex.STORE_DEFAULT
needs_store = pytest.mark.skipif(not all((STORE / rel).is_file() for rel, _ in ex.SOURCES.values()),
                                 reason="the investigation store is not here")


@pytest.fixture(scope="module")
def doc():
    return json.loads((REPO / ex.OUTPUT).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sources():
    results = json.loads((STORE / ex.SOURCES["results"][0]).read_text(encoding="utf-8"))
    report = (STORE / ex.SOURCES["report"][0]).read_text(encoding="utf-8")
    return results, report


# ---------- the export ----------

@needs_store
def test_the_export_equals_the_committed_file():
    assert (REPO / ex.OUTPUT).read_text(encoding="utf-8") == ex.dump(ex.collect(STORE))


@needs_store
def test_check_mode_finds_no_difference(capsys):
    assert ex.main(["--check"]) == 0
    assert "0 differences" in capsys.readouterr().out


@needs_store
def test_a_source_that_is_not_the_pinned_one_is_refused(tmp_path):
    store = tmp_path / "store"
    for rel, _ in ex.SOURCES.values():
        (store / rel).parent.mkdir(parents=True, exist_ok=True)
        (store / rel).write_bytes((STORE / rel).read_bytes())
    ex.collect(store)  # the copies are the pinned files
    (store / ex.SOURCES["report"][0]).write_text("changed", encoding="utf-8")
    with pytest.raises(ex.ExportError, match="is not the pinned"):
        ex.collect(store)


@needs_store
@pytest.mark.parametrize(("label", "field", "value", "message"), [
    ("L1-C1", "rerun_of", None, "L1-C1: results.json reads the scene of None, CONDITIONS 'L1'"),
    ("A3", "index_permutation", None, "A3: a joint order is measured exactly on the diagnostic runtime"),
    ("L1", "index_permutation", "pelvis[T,L,R] torso[aR,H,aL]", "L1: a joint order is measured exactly"),
    ("A2", "index_measured_pass1_equal", False, "A2: the joint order measured after loading and after the run differ"),
    ("A6", "outcome_code", "PLACED", "A6: passed False with outcome code 'PLACED'"),
    ("D0", "scene_sha256", "f" * 64, "D0: a reread must read the saved file of L1 unchanged"),
    ("D1", "scene_sha256", None, "D1: scene_sha256 None is not a hex hash"),
])
def test_a_row_that_disagrees_with_the_conditions_is_refused(sources, label, field, value, message):
    results, report = sources
    results = copy.deepcopy(results)
    results[label][field] = value
    with pytest.raises(ex.ExportError, match=re.escape(message)):
        ex.build(results, report)


@needs_store
def test_a_label_missing_or_extra_or_a_changed_report_is_refused(sources):
    results, report = sources
    fewer = {k: v for k, v in results.items() if k != "D6"}
    with pytest.raises(ex.ExportError, match="are not the CONDITIONS labels"):
        ex.build(fewer, report)
    with pytest.raises(ex.ExportError, match="words of sections 2.1-2.6 not found"):
        ex.build(results, report.replace("完整启动（diag）", "完整启动"))


# ---------- the committed file ----------

def test_the_rows_are_the_report_s_eighteen_labels_in_order(doc):
    assert [r["label"] for r in doc["launches"]] == list(ex.CONDITIONS)
    assert len(doc["launches"]) == 18
    kinds = {k: [r["label"] for r in doc["launches"] if r["kind"] == k] for k in ex.KINDS}
    assert kinds == {
        "rebuild": ["archive", "basea", "baseb", "V-L1", "V-L2", "V-L3", "L1", "A1", "A2", "A3", "A4", "A5", "A6"],
        "reread": ["L1-C1", "L1-C2", "D0", "D6"],
        "variant": ["D1"],
    }
    assert {r["label"] for r in doc["launches"] if r["joint_order"]} == {
        "A1", "A2", "A3", "A4", "A5", "A6", "D0", "D1", "D6"}
    assert set(doc["launches"][0]) == set(ex.FIELDS)


def test_the_committed_file_is_registered_with_the_pinned_sources(doc):
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][ex.OUTPUT]
    assert entry["sha256"] == sha256_file(REPO / ex.OUTPUT)
    assert entry["exporter"] == ex.EXPORTER
    assert (entry["results_sha256"], entry["report_sha256"]) == (ex.SOURCES["results"][1], ex.SOURCES["report"][1])
    assert {k: v["sha256"] for k, v in doc["sources"].items()} == {k: sha for k, (_, sha) in ex.SOURCES.items()}


def test_no_absolute_path_decision_number_lane_or_person_in_the_file():
    text = (REPO / ex.OUTPUT).read_text(encoding="utf-8")
    entry = json.dumps(json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][ex.OUTPUT])
    for blob in (text, entry):
        for pattern in (r"/mnt/", r"/data/", r"/home/", r"\bU\d+\b", r"\bR\d+\b", r"\bLane\b", r"\bPM\b", "U41",
                        "R42", "Video", "nondet #", "yvaro", "Yvaro"):
            assert not re.search(pattern, blob), pattern
