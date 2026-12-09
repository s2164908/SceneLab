"""analysis/export_eval_v4_dev_verdicts.py: synthetic stores (dev run, WP10 run, registration, old-run records and evidence)
and the committed import against the cold store."""

import csv
import hashlib
import io
import json
from pathlib import Path

import pytest

import analysis.export_eval_v4_dev as dev_import
import analysis.export_eval_v4_dev_verdicts as ex
from analysis.export_eval_v4_dev_verdicts import (
    NO_EPISODE_FILE,
    NO_EXECUTION,
    OUTPUT_DIR,
    OUTPUT_NAME,
    WHITELIST,
    ExportError,
    Pins,
    collect,
    main,
)
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
SECRET = "FREE-TEXT-THAT-MUST-NOT-BE-COPIED"
SOURCE_SHA = dev_import.EVAL_V4_SOURCE_SHA256
OLD, A, B, C, D, E = (f"s31-{n:020x}" for n in range(1, 7))  # superseded record, then the five old runs
CHECK_IDS = {
    "layers": {
        "scene": {"W2-SIZE": "x", "INFEASIBLE": "x", "W2-PHYS": "x"},
        "execution": {"MISPLACED": "x", "NOT_LIFTED": "x"},
        "safety": {"S4": "x", "E1": "x"},
    },
    "wp2_membership": {"W2-SIZE": ["W2-SIZE"]},
}
DEVIATIONS = b"# deviations\n## D12 text\n"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, doc, raw=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(doc if raw else (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode())


def _record(run_id, task_id, cap, status, execs, selection=None, seed=11):
    cands = []
    for cid, _ in execs:
        if cid not in [c["candidate_id"] for c in cands]:
            cands.append({"candidate_id": cid, "round": len(cands), "parent_id": None})
    return {
        "run_id": run_id, "task_id": task_id, "capability": cap, "status": status, "seed": seed, "task_kind": "C",
        "outcome_code": "X", "candidates": cands,
        "executions": [{"candidate_id": c, "purpose": p,
                        "verification": {"predicates": {"p": status == "passed"}, "compile_fidelity": True,
                                         "error": None}} for c, p in execs],
        "selection": None if selection is None else {"candidate_id": execs[selection][0], "execution_index": selection},
    }


# run_id -> (matrix, record, [(role, index, overall, failed ids, layers (scene, execution, safety), infeasible)], episode)
def _old_runs():
    ok = ("pass", "pass", "n/a")
    return {
        A: ("stage31", _record(A, "s31-c1", 1, "passed", [("c0", "hazard"), ("c0", "replay")], 0),
            [("gen0", 0, "pass", [], ok, "feasible"), ("selected", 0, "pass", [], ok, "feasible")], True),
        B: ("stage31", _record(B, "o2-c6", 6, "failed", [("c0", "hazard")]),
            [("gen0", 0, "fail", ["MISPLACED"], ("pass", "fail", "n/a"), "unknown")], True),
        C: ("site", _record(C, "i27-s2-w2", 4, "failed", [("c0", "hazard"), ("c1", "hazard")]),
            [("gen0", 0, "fail", ["W2-SIZE", "INFEASIBLE"], ("fail", "pass", "n/a"), "infeasible"),
             ("final", 1, "fail", ["W2-SIZE", "S4@hazard"], ("fail", "pass", "fail"), "unknown")], True),
        D: ("stage31", _record(D, "s31-c4", 4, "failed", []), [], True),
        E: ("site", _record(E, "i27-s2-w1", 4, "failed", [("c0", "hazard"), ("c1", "hazard")]),
            [("gen0", 0, "n/a", [], ("n/a", "n/a", "n/a"), None), ("final", 1, "n/a", [], ("n/a", "n/a", "n/a"), None)],
            False),
    }


def _doc(run_id, task_id, matrix, status, role, index, overall, failed, layers, infeasible, passed):
    return {
        "schema": "eval_v4/run/v1", "eval_v4_version": "1.0.0", "eval_v4_source_sha256": SOURCE_SHA,
        "run_id": run_id, "task_id": task_id, "experiment": matrix,
        "execution": {"role": role, "index": index, "evidence_dir": "/somewhere/" + SECRET},
        "overall": overall, "layers": dict(zip(("scene", "execution", "safety"), layers, strict=True)),
        "scene": {"status": {"pass": "ok", "fail": "fail", "n/a": "not_built"}[layers[0]],
                  "infeasible": None if infeasible is None else {"status": infeasible, "decision": SECRET},
                  "faithfulness": {"reason": SECRET}},
        "execution_layer": {"status": "not_evaluable" if layers[1] == "n/a" else "completed", "detail": SECRET},
        "summary": {"counted_separately": False, "needs_review": False},
        "adjudication": {"status": "confirmed", "reason": SECRET,
                         "verify_v3": {"passed": passed, "run_status": "passed" if passed else "failed",
                                       "source": SECRET}},
        "failed_checks": [{"check_id": f, "layer": _layer_of(f), "value": SECRET, "threshold": 1.0} for f in failed],
        "inputs_sha256": {"check_ids": "0" * 64},
    }


def _layer_of(check_id):
    base = check_id.split("@")[0]
    return next(layer for layer, ids in CHECK_IDS["layers"].items() if base in ids)


def _csv(docs):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    cols = ("run_id", "task_id", "experiment", "role", "exec_index", "overall", "layer_scene", "layer_execution",
            "layer_safety", "scene_status", "execution_status", "infeasible_status", "v3_run_status", "failed_check_ids")
    writer.writerow(cols)
    for d in docs:
        inf = (d["scene"]["infeasible"] or {}).get("status", "")
        writer.writerow([d["run_id"], d["task_id"], d["experiment"], d["execution"]["role"], d["execution"]["index"],
                         d["overall"], d["layers"]["scene"], d["layers"]["execution"], d["layers"]["safety"],
                         d["scene"]["status"], d["execution_layer"]["status"], inf,
                         d["adjudication"]["verify_v3"]["run_status"],
                         json.dumps([f["check_id"] for f in d["failed_checks"]], separators=(",", ":"))])
    return out.getvalue().encode()


def _part(directory: Path, docs, unscored=(), manifest_extra=None):
    """An eval_v4 output (run_manifest.json and runs/) holding ``docs``: name -> document; returns {name: sha}."""
    shas = {}
    for name, doc in sorted(docs.items()):
        _write(directory / "runs" / name, doc)
        shas[name] = _sha((directory / "runs" / name).read_bytes())
    manifest = {"eval_v4_version": "1.0.0", "eval_v4_source_sha256": SOURCE_SHA,
                "files": [{"file": f"runs/{n}", "sha256": s} for n, s in shas.items()],
                "unscored_records": [{"run_id": r, "reason": "no scored execution: the record has no executions"}
                                     for r in unscored]}
    manifest.update(manifest_extra or {})
    _write(directory / "run_manifest.json", manifest)
    return shas


def _build(tmp_path, *, wp10_edit=None, dev_edit=None, csv_edit=None, evidence_edit=None):
    runs = _old_runs()
    data, raw = tmp_path / "root" / "data", tmp_path / "raw"
    cells = {"stage31": [], "site": []}
    docs = {}
    for run_id, (matrix, record, results, episode) in runs.items():
        for i, execution in enumerate(record["executions"]):
            evidence = raw / run_id / f"execution-{i}"
            (evidence).mkdir(parents=True, exist_ok=True)
            if episode or i == 0:
                (evidence / "telemetry").mkdir(exist_ok=True)
                (evidence / "telemetry" / "actors.csv").write_text("t\n")
            execution["evidence_dir"] = str(evidence)
        if run_id == E:  # the scored (final) execution has no episode file
            (raw / E / "execution-1" / "telemetry" / "actors.csv").unlink(missing_ok=True)
        _write(data / matrix / "records" / f"{run_id}.json", record)
        cells[matrix].append({"key": f"{matrix}/{run_id}", "capability": record["capability"],
                              "record": f"/x/runs/{run_id}/record.json",
                              "verdict": "pass" if record["status"] == "passed" else "fail"})
        for role, index, overall, failed, layers, infeasible in results:
            name = f"{run_id}__{role}__{index}.json"
            docs[name] = _doc(run_id, record["task_id"], matrix, record["status"], role, index, overall, failed, layers,
                              infeasible, record["status"] == "passed")
    _write(data / "stage31" / "records" / f"{OLD}.json", _record(OLD, "s31-c1", 1, "failed", []))
    for matrix, cs in cells.items():
        _write(data / matrix / "readout.json", {"cells": cs})
    if dev_edit:
        dev_edit(docs)
    dev = tmp_path / "dev"
    dev_shas = _part(dev, docs, unscored=(D, OLD), manifest_extra={})
    csv_docs = [docs[n] for n in sorted(docs)]
    runs_csv = csv_edit(_csv(csv_docs)) if csv_edit else _csv(csv_docs)
    (dev / "eval_v4_runs.csv").write_bytes(runs_csv)
    counts = {"overall": {}, "scene": {}}
    for d in docs.values():
        counts["overall"][d["overall"]] = counts["overall"].get(d["overall"], 0) + 1
        counts["scene"][d["scene"]["status"]] = counts["scene"].get(d["scene"]["status"], 0) + 1
    manifest = json.loads((dev / "run_manifest.json").read_text())
    manifest.update({"run_set": "dev", "devset": True, "csv": {"eval_v4_runs.csv": _sha(runs_csv)},
                     "runs": len({d["run_id"] for d in docs.values()}), "results": len(docs),
                     "counts": {k: dict(sorted(v.items())) for k, v in counts.items()}})
    _write(dev / "run_manifest.json", manifest)
    # the WP10 run: the same JSONs in two parts, plus a WP1 parent that is not in the dev run
    wp10 = tmp_path / "wp10"
    w_docs = {m: {} for m in ("stage31", "site")}
    for name, doc in docs.items():
        w_docs[doc["experiment"]][name] = json.loads(json.dumps(doc))
    parent = "wp1-parent-s31-c2-s11__gen0__0.json"
    w_docs["stage31"][parent] = _doc("wp1-parent-s31-c2-s11", "s31-c2", "stage31", "passed", "gen0", 0, "pass", [],
                                     ("pass", "pass", "n/a"), "feasible", True)
    if wp10_edit:
        wp10_edit(w_docs)
    sums = []
    for part, files in w_docs.items():
        shas = _part(wp10 / part, files)
        sums += [f"{s}  ./{part}/runs/{n}" for n, s in sorted(shas.items())]
    (wp10 / ex.SUMS_NAME).write_text("\n".join(sums) + "\n")
    reg = tmp_path / "registration"
    reg.mkdir()
    _write(reg / ex.CHECK_IDS_FILE, CHECK_IDS)
    (reg / "WP3-analysis-DEVIATIONS.md").write_bytes(DEVIATIONS)
    (reg / "WP3-analysis-v1.md").write_bytes(b"registration\n")
    pins = Pins(
        run_manifest=_sha((dev / "run_manifest.json").read_bytes()), runs_csv=_sha(runs_csv),
        wp10_sums=_sha((wp10 / ex.SUMS_NAME).read_bytes()), check_ids=_sha((reg / ex.CHECK_IDS_FILE).read_bytes()),
        deviations=(_sha(DEVIATIONS), len(DEVIATIONS)), wp3_analysis=_sha(b"registration\n"), old_runs=5,
        superseded={OLD: A})
    if evidence_edit:
        evidence_edit(raw)
    return dev, wp10, reg, tmp_path / "root", pins, dev_shas


def _collect(tmp_path, **kw):
    dev, wp10, reg, root, pins, _ = _build(tmp_path, **kw)
    return collect(dev, wp10, reg, root, pins=pins)


def test_synthetic_collect_whitelists_rows_and_lists_old_runs(tmp_path):
    doc, facts = _collect(tmp_path)
    assert doc["schema"] == ex.SCHEMA and doc["eval_v4_version"] == "1.0.0"
    assert doc["counts"]["results"] == 7 and doc["counts"]["runs"] == 4
    assert doc["counts"]["overall"] == {"fail": 3, "n_a": 2, "pass": 2}
    assert doc["counts"]["old_runs"] == 5 and doc["counts"]["old_runs_recorded_execution"] == 3
    assert doc["counts"]["old_runs_no_recorded_execution"] == {NO_EPISODE_FILE: 1, NO_EXECUTION: 1}
    assert doc["counts"]["unscored_records"] == 2  # the run without an execution and the superseded record
    rows = {(r["run_id"], r["role"], r["exec_index"]): r for r in doc["rows"]}
    assert list(rows) == [(r["run_id"], r["role"], r["exec_index"]) for r in doc["rows"]]  # run, role order, index
    row = rows[(C, "final", 1)]
    assert (row["overall"], row["failed_check_ids"], row["layer_safety"], row["v3_passed"], row["v3_run_status"]) == (
        "fail", ["W2-SIZE", "S4@hazard"], "fail", False, "failed")
    assert row["infeasible_status"] == "unknown" and row["counted_separately"] is False
    assert rows[(E, "final", 1)]["infeasible_status"] is None and rows[(E, "final", 1)]["scene_status"] == "not_built"
    assert rows[(C, "gen0", 0)]["failed_check_ids"] == ["W2-SIZE", "INFEASIBLE"]
    assert set(rows[(A, "selected", 0)]) == {
        "run_id", "task_id", "experiment", "role", "exec_index", "overall", "layer_scene", "layer_execution",
        "layer_safety", "scene_status", "execution_status", "infeasible_status", "counted_separately", "v3_passed",
        "v3_run_status", "failed_check_ids", "json_sha256"}
    old = {r["run_id"]: r for r in doc["old_runs"]}
    assert [r["run_id"] for r in doc["old_runs"]] == sorted(old) and A in old and OLD not in old
    assert (old[A]["role"], old[A]["exec_index"], old[A]["recorded_execution"]) == ("selected", 0, True)
    assert (old[B]["role"], old[B]["exec_index"]) == ("gen0", 0)
    assert (old[C]["role"], old[C]["exec_index"]) == ("final", 1)
    assert (old[D]["role"], old[D]["exec_index"], old[D]["reason"]) == (None, None, NO_EXECUTION)
    assert (old[E]["role"], old[E]["recorded_execution"], old[E]["reason"]) == ("final", False, NO_EPISODE_FILE)
    assert doc["wp10_cross_check"] == {
        "version_fields_ignored": ["eval_v4_version", "eval_v4_source_sha256"], "dev_results": 7, "wp10_results": 8,
        "in_both": 7, "identical_except_version_fields": 7, "byte_identical": 7, "only_in_dev": 0, "only_in_wp10": 1,
        "only_in_wp10_are_wp1_parents": True}
    assert doc["deviations"]["through"] == "D12" and doc["deviations"]["sha256"] == _sha(DEVIATIONS)
    assert facts["deviations_sha256_at_export"] == _sha(DEVIATIONS)
    text = json.dumps(doc)
    assert SECRET not in text and "evidence" not in text and "threshold" not in text
    assert list(WHITELIST) == doc["whitelist"]


def test_main_writes_manifest_entry_and_is_deterministic(tmp_path, monkeypatch):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    monkeypatch.setattr(ex, "PINS", pins)  # main takes the module's pins (the tests' store is not the real one)
    argv = ["--source", str(dev), "--wp10", str(wp10), "--registration", str(reg), "--root", str(root)]
    assert main(argv) == 0
    out = root / OUTPUT_DIR / OUTPUT_NAME
    first = out.read_bytes()
    assert main(argv) == 0 and out.read_bytes() == first
    entry = json.loads((root / "data/MANIFEST.json").read_text())["files"][f"{OUTPUT_DIR}/{OUTPUT_NAME}"]
    assert entry["sha256"] == sha256_file(out) and entry["original_path"] == str(dev)
    assert entry["eval_v4_version"] == "1.0.0" and entry["eval_v4_source_sha256"] == SOURCE_SHA
    assert entry["wp10_runs_sha256sums"] == pins.wp10_sums and entry["deviations_through"] == "D12"
    assert entry["deviations_sha256_at_export"] == _sha(DEVIATIONS)


def test_a_later_append_to_the_deviations_file_keeps_the_prefix_pin(tmp_path):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    appended = DEVIATIONS + b"## D13 later\n"
    (reg / "WP3-analysis-DEVIATIONS.md").write_bytes(appended)
    doc, facts = collect(dev, wp10, reg, root, pins=pins)
    assert doc["deviations"]["sha256"] == _sha(DEVIATIONS) and doc["deviations"]["sha256_at_export"] == _sha(appended)
    (reg / "WP3-analysis-DEVIATIONS.md").write_bytes(b"# deviations\n## D12 changed\n")
    with pytest.raises(ExportError, match="prefix"):
        collect(dev, wp10, reg, root, pins=pins)


def _reproduced_with_recorded_sha(reexport: dict, committed: dict, prefix_sha: str) -> dict:
    """The re-export with ``deviations.sha256_at_export`` taken from the committed import, which must be the pinned prefix's sha
    (the file as it was at the export) or the live file's (the re-export's): the registration file is append-only, so a later
    append changes that one value and nothing else (the pattern of A33 and A34)."""
    live, recorded = reexport["deviations"]["sha256_at_export"], committed["deviations"]["sha256_at_export"]
    assert recorded in {prefix_sha, live}, "the committed sha256_at_export is neither the pinned prefix's nor the live file's"
    out = json.loads(json.dumps(reexport))
    out["deviations"]["sha256_at_export"] = recorded
    return out


def test_a_later_append_changes_only_the_sha_at_export_and_the_real_test_tolerates_just_that(tmp_path):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    committed, _ = collect(dev, wp10, reg, root, pins=pins)  # the file as it was at the export: the pinned prefix
    (reg / "WP3-analysis-DEVIATIONS.md").write_bytes(DEVIATIONS + b"## D13 appended later\n")
    again, _ = collect(dev, wp10, reg, root, pins=pins)
    assert again != committed
    assert [k for k in again if again[k] != committed[k]] == ["deviations"]
    assert {k for k in again["deviations"] if again["deviations"][k] != committed["deviations"][k]} == {"sha256_at_export"}
    assert _reproduced_with_recorded_sha(again, committed, pins.deviations[0]) == committed
    edited = json.loads(json.dumps(committed))
    edited["deviations"]["sha256_at_export"] = _sha(b"edited")
    with pytest.raises(AssertionError, match="neither the pinned prefix's nor the live file's"):
        _reproduced_with_recorded_sha(again, edited, pins.deviations[0])
    # the live file's sha is accepted as well (a committed import made after the append)
    live = json.loads(json.dumps(again))
    assert _reproduced_with_recorded_sha(again, live, pins.deviations[0]) == live


# ---------- the cross-check against the WP10 run ----------


def test_version_fields_may_differ_but_nothing_else(tmp_path):
    def edit(parts):
        parts["stage31"][f"{A}__gen0__0.json"]["eval_v4_source_sha256"] = "1" * 64

    doc, _ = _collect(tmp_path, wp10_edit=edit)
    assert doc["wp10_cross_check"]["identical_except_version_fields"] == 7
    assert doc["wp10_cross_check"]["byte_identical"] == 6


def test_a_wp10_result_of_another_eval_v4_version_is_refused(tmp_path):
    def edit(parts):
        parts["stage31"][f"{A}__gen0__0.json"]["eval_v4_version"] = "9.9.9"

    with pytest.raises(ExportError, match="eval_v4_version '9.9.9'"):
        _collect(tmp_path, wp10_edit=edit)


def test_the_export_stops_when_a_wp10_result_differs_beyond_the_version_fields(tmp_path):
    def edit(parts):
        parts["stage31"][f"{B}__gen0__0.json"]["layers"]["safety"] = "fail"

    with pytest.raises(ExportError, match=r"1 of 7 dev results differ from the WP10 run.*/layers/safety"):
        _collect(tmp_path, wp10_edit=edit)


def test_the_export_stops_when_a_free_text_field_differs(tmp_path):
    def edit(parts):
        parts["site"][f"{C}__final__1.json"]["adjudication"]["reason"] = "another text"

    with pytest.raises(ExportError, match="differ from the WP10 run"):
        _collect(tmp_path, wp10_edit=edit)


def test_the_export_stops_when_a_dev_result_is_missing_from_wp10(tmp_path):
    def edit(parts):
        del parts["stage31"][f"{A}__selected__0.json"]

    with pytest.raises(ExportError, match="1 dev results are not in the WP10 run"):
        _collect(tmp_path, wp10_edit=edit)


def test_the_export_stops_on_a_wp10_result_that_is_neither_dev_nor_a_parent(tmp_path):
    def edit(parts):
        parts["site"][f"s31-{9:020x}__gen0__0.json"] = parts["site"][f"{E}__gen0__0.json"]

    with pytest.raises(ExportError, match="neither dev results nor WP1 parents"):
        _collect(tmp_path, wp10_edit=edit)


def test_a_wp10_sums_file_that_is_not_the_pinned_one_is_refused(tmp_path):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    (wp10 / ex.SUMS_NAME).write_text((wp10 / ex.SUMS_NAME).read_text() + "\n")
    with pytest.raises(ExportError, match=r"RUNS.SHA256SUMS: sha256 is not the pinned"):
        collect(dev, wp10, reg, root, pins=pins)


# ---------- pins, vocabularies and consistency rules ----------


@pytest.mark.parametrize("which, message", [
    ("run_manifest", r"run_manifest.json: sha256 is not the pinned"),
    ("runs_csv", r"eval_v4_runs.csv: sha256 is not the pinned"),
    ("check_ids", r"eval_v4_check_ids_v2.json: sha256 is not the pinned"),
    ("wp3_analysis", r"WP3-analysis-v1.md: sha256 is not the pinned"),
])
def test_files_that_are_not_the_pinned_ones_are_refused(tmp_path, which, message):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    bad = Pins(**{**pins.__dict__, which: "0" * 64})
    with pytest.raises(ExportError, match=message):
        collect(dev, wp10, reg, root, pins=bad)


def test_an_unregistered_check_id_is_refused(tmp_path):
    def edit(docs):
        docs[f"{B}__gen0__0.json"]["failed_checks"][0]["check_id"] = "NOT_A_CHECK"

    with pytest.raises(ExportError, match="not registered"):
        _collect(tmp_path, dev_edit=edit)


@pytest.mark.parametrize("edit, message", [
    (lambda d: d[f"{A}__gen0__0.json"].update(overall="done"), "overall: not one of the known values"),
    (lambda d: d[f"{A}__gen0__0.json"]["layers"].update(scene="fail"), "overall pass with a failed layer"),
    (lambda d: d[f"{B}__gen0__0.json"].update(failed_checks=[]), "overall fail without a failed check id"),
    (lambda d: d[f"{C}__gen0__0.json"]["scene"]["infeasible"].update(status="feasible"),
     "INFEASIBLE check and scene.infeasible.status disagree"),
    (lambda d: d[f"{A}__gen0__0.json"]["adjudication"]["verify_v3"].update(passed=False),
     "run_status disagrees with verify_v3.passed"),
    (lambda d: d[f"{A}__gen0__0.json"]["execution"].update(index=True), "execution.index"),
    (lambda d: d[f"{A}__gen0__0.json"].update(run_id=B), "not the file name's"),
    (lambda d: d[f"{A}__gen0__0.json"].update(schema="eval_v4/run/v2"), "schema"),
    (lambda d: d[f"{A}__gen0__0.json"].update(eval_v4_source_sha256="1" * 64), "pinned eval_v4 source"),
])
def test_malformed_or_inconsistent_results_are_refused(tmp_path, edit, message):
    with pytest.raises(ExportError, match=message):
        _collect(tmp_path, dev_edit=edit)


def test_a_csv_that_disagrees_with_its_json_is_refused(tmp_path):
    def edit(raw):
        return raw.replace(b",pass,pass,pass,n/a,ok", b",pass,pass,fail,n/a,ok", 1)

    with pytest.raises(ExportError, match=r"differs from its run JSON in \['layer_execution'\]"):
        _collect(tmp_path, csv_edit=edit)


# ---------- the old runs ----------


def test_a_scored_execution_without_an_episode_file_must_have_overall_n_a(tmp_path):
    def edit(docs):
        d = docs[f"{E}__final__1.json"]
        d["overall"], d["layers"] = "pass", {"scene": "pass", "execution": "pass", "safety": "n/a"}
        d["scene"]["status"], d["execution_layer"]["status"], d["scene"]["infeasible"] = "ok", "completed", None

    with pytest.raises(ExportError, match="no episode file, but eval_v4 overall is 'pass'"):
        _collect(tmp_path, dev_edit=edit)


def test_the_adjudicated_verify_v3_must_be_the_records_status(tmp_path):
    def edit(docs):
        d = docs[f"{B}__gen0__0.json"]
        d["adjudication"]["verify_v3"].update(passed=True, run_status="passed")

    with pytest.raises(ExportError, match="adjudication.verify_v3 is not the record's status"):
        _collect(tmp_path, dev_edit=edit)


def test_a_record_without_an_execution_must_be_in_the_manifests_unscored_list(tmp_path):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    manifest = json.loads((dev / "run_manifest.json").read_text())
    manifest["unscored_records"] = [e for e in manifest["unscored_records"] if e["run_id"] != D]
    _write(dev / "run_manifest.json", manifest)
    pins = Pins(**{**pins.__dict__, "run_manifest": _sha((dev / "run_manifest.json").read_bytes())})
    with pytest.raises(ExportError, match="no execution in the record, but a dev result or no unscored entry"):
        collect(dev, wp10, reg, root, pins=pins)


def test_the_number_of_counted_old_runs_is_checked(tmp_path):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    with pytest.raises(ExportError, match="5 counted old runs, expected 108"):
        collect(dev, wp10, reg, root, pins=Pins(**{**pins.__dict__, "old_runs": 108}))


def test_an_unmounted_evidence_directory_is_refused(tmp_path):
    import shutil

    def gone(raw):
        shutil.rmtree(raw / A / "execution-0")

    with pytest.raises(ExportError, match="does not exist"):
        _collect(tmp_path, evidence_edit=gone)


def test_a_sealed_path_is_refused_and_a_failed_export_writes_nothing(tmp_path, capsys, monkeypatch):
    dev, wp10, reg, root, pins, _ = _build(tmp_path)
    monkeypatch.setattr(ex, "PINS", pins)
    sealed = tmp_path / "pm-sealed" / "dev"
    sealed.parent.mkdir()
    dev.rename(sealed)
    with pytest.raises(ExportError, match="sealed path"):
        collect(sealed, wp10, reg, root, pins=pins)
    assert main(["--source", str(sealed), "--wp10", str(wp10), "--registration", str(reg), "--root", str(root)]) == 1
    assert "sealed path" in capsys.readouterr().err
    assert not (root / OUTPUT_DIR).exists() and not (root / "data/MANIFEST.json").exists()


# ---------- the committed import ----------


def test_committed_import_has_the_pinned_provenance_and_counts():
    path = REPO / OUTPUT_DIR / OUTPUT_NAME
    doc = json.loads(path.read_text())
    entry = json.loads((REPO / "data/MANIFEST.json").read_text())["files"][f"{OUTPUT_DIR}/{OUTPUT_NAME}"]
    assert sha256_file(path) == entry["sha256"]
    pins = Pins()
    assert entry["source_run_manifest_sha256"] == pins.run_manifest == doc["run_manifest_sha256"]
    assert entry["source_runs_csv_sha256"] == pins.runs_csv == doc["runs_csv_sha256"]
    assert pins.run_manifest.startswith("04affcb1") and pins.runs_csv.startswith("b9559882")
    assert pins.wp10_sums.startswith("c21ead0d") and doc["wp10_runs_sha256sums"] == pins.wp10_sums
    assert doc["eval_v4_version"] == "1.0.0" and doc["eval_v4_source_sha256"].startswith("7f73178c")
    assert doc["check_ids_sha256"].startswith("fbe02961")
    assert doc["deviations"]["sha256"].startswith("13c5580c") and doc["deviations"]["bytes"] == 34745
    assert doc["deviations"]["through"] == "D12" and entry["deviations_through"] == "D12"
    assert (doc["deviations"]["sha256"], doc["deviations"]["bytes"]) == (ex.DEVIATIONS_SHA256, ex.DEVIATIONS_BYTES) == pins.deviations
    # the sha256 at export is the pinned prefix's (the file as it was at the export) or a later live file's
    assert entry["deviations_sha256_at_export"] == entry["wp3_deviations_sha256"] == doc["deviations"]["sha256_at_export"]
    live_file = ex.REGISTRATION_DEFAULT / "WP3-analysis-DEVIATIONS.md"
    allowed = {ex.DEVIATIONS_SHA256} | ({_sha(live_file.read_bytes())} if live_file.is_file() else set())
    assert doc["deviations"]["sha256_at_export"] in allowed
    c = doc["counts"]
    assert (c["results"], c["runs"], c["old_runs"], c["old_runs_recorded_execution"]) == (187, 97, 108, 94)
    assert c["old_runs_no_recorded_execution"] == {NO_EPISODE_FILE: 3, NO_EXECUTION: 11}
    assert c["overall"] == {"fail": 137, "n_a": 6, "pass": 44}
    assert doc["wp10_cross_check"]["identical_except_version_fields"] == 187 == doc["wp10_cross_check"]["in_both"]
    assert doc["wp10_cross_check"]["only_in_dev"] == 0 and doc["wp10_cross_check"]["only_in_wp10"] == 8
    assert len(doc["rows"]) == 187 and len(doc["old_runs"]) == 108
    # the whitelisted rows are exactly those of the older edge-gap import (same results, same order of identity)
    gap = list(csv.DictReader(io.StringIO((REPO / OUTPUT_DIR / "eval_v4_runs_edge_gap.csv").read_text())))
    assert sorted((r["run_id"], r["role"], r["exec_index"]) for r in gap) == sorted(
        (r["run_id"], r["role"], str(r["exec_index"])) for r in doc["rows"])


@pytest.mark.skipif(not (ex.SOURCE_DEFAULT / "eval_v4_runs.csv").is_file() or not (ex.WP10_DEFAULT / ex.SUMS_NAME).is_file()
                    or not (ex.REGISTRATION_DEFAULT / ex.CHECK_IDS_FILE).is_file(), reason="cold store not mounted")
def test_committed_import_is_what_the_exporter_makes_from_the_cold_store():
    try:
        doc, facts = collect(ex.SOURCE_DEFAULT, ex.WP10_DEFAULT, ex.REGISTRATION_DEFAULT, REPO)
    except ExportError as error:
        if "does not exist" in str(error):  # an old run's evidence directory is not mounted here
            pytest.skip(str(error))
        raise
    committed = json.loads((REPO / OUTPUT_DIR / OUTPUT_NAME).read_text())
    # the whole file's sha256 of the append-only deviations file moves when a later entry is appended; nothing else may differ,
    # and the committed value must be the pinned prefix's or the live file's
    assert _reproduced_with_recorded_sha(doc, committed, ex.DEVIATIONS_SHA256) == committed
    assert doc["wp10_cross_check"]["byte_identical"] == 187
