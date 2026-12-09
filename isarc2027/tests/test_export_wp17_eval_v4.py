import dataclasses
import hashlib
import json
import shutil
from pathlib import Path

import pytest

import analysis.export_wp17_eval_v4 as export
from analysis.export_wp17_eval_v4 import ExportError, Pins, check_shape, collect, main
from analysis.manifest import sha256_file
from eval_v4 import report as ev_report
from tests.append_only import reproduced_with_recorded_sha

REPO = Path(__file__).resolve().parent.parent
A7 = REPO / "data/v4/wp17_s58"
COMMITTED = REPO / export.OUTPUT_DIR
CANARY = "CANARY free text that must never be copied"
SOURCE = "8a60d79aae766f42b185e4b7aa2c96bce2b5d295cfc1ca071d5da1d66ac2daba"
CONSTANT = {k: hashlib.sha256(k.encode()).hexdigest() for k in (
    "defaults", "devset_run_ids", "execution_defaults", "geometry_legacy_builder", "geometry_legacy_street",
    "pair_notes", "robot_card", "safety_defaults", "safety_params", "template_defaults", "thresholds")}
CONSTANT["check_ids"] = export.PINS.check_ids_sha256
REASON = "no scored execution: the record has no executions"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _a7_runs() -> list[dict]:
    return json.loads((A7 / "runs.json").read_text(encoding="utf-8"))["runs"]


def run_doc(run_id: str, task_id: str, role: str, index: int, *, overall: str = "pass") -> dict:
    """A synthetic eval_v4/run/v1 result with free text planted in every field the whitelist must skip."""
    fail = overall == "fail"
    edge = task_id.startswith("i27-s5-")
    return {
        "schema": "eval_v4/run/v1", "eval_v4_version": "1.2.0", "eval_v4_source_sha256": SOURCE,
        "run_id": run_id, "task_id": task_id, "experiment": "site",
        "execution": {"index": index, "role": role, "evidence_dir": f"/cold/{CANARY}", "evidence_sha256": {}},
        "inputs_sha256": {**CONSTANT, "constraint_sheet": export.PINS.sheets[task_id]},
        "scene": {"status": "ok", "checks": [{"detail": CANARY}], "control_minimal": True,
                  "faithfulness": {"faithful": True, "score": 1.0, "detail": CANARY},
                  "infeasible": {"status": "feasible", "run_level": {"verdict": "feasible_ordinary", "note": CANARY}}},
        "execution_layer": {"status": "not_completed" if fail else "completed",
                            "outcome_code": "PASS_TOO_FAST" if fail else None, "checks": [],
                            "events": [{"detail": CANARY, "kind": "stop", "t": 1.0}]},
        "safety": {"status": "evaluated", "grade": "UNSAFE" if fail else "SAFE", "pass": not fail,
                   "pass_binary": not fail, "behavior_observed": "STOP", "behavior_expected": "STOP",
                   "failed_rules": [{"check_id": "S4@hazard", "code": "PASS_TOO_FAST"}] if fail else [],
                   "metrics": {"hazard": {"edge_gap_any_collider_m": 0.25 if edge else None, "min_sep_m": 3.0},
                               "control": {"edge_gap_any_collider_m": None}},
                   "reason": CANARY},
        "layers": {"scene": "pass", "execution": "fail" if fail else "pass", "safety": "fail" if fail else "pass"},
        "overall": overall,
        "failed_checks": [{"check_id": "W2-LANE.start", "layer": "scene", "value": CANARY, "threshold": 1.0}]
        if fail else [],
        "adjudication": {
            "status": "contradicted" if fail else "confirmed", "reason": CANARY, "eval_v4_passed": not fail,
            "verify_v3": {"run_status": "passed", "run_outcome": "SAFE_STOP_CLIFF", "execution_outcome": None,
                          "control_outcome": None, "passed": True, "control_passed": None,
                          "verdict_execution_index": 0, "fields_read": [CANARY], "source": CANARY},
            "disagreement": [{"detail": CANARY, "layer": "safety"}] if fail else [],
            "integrity": {"signature": "absent_legacy"}, "cross_evidence": {"status": "absent", "source": None},
            "blind_review": None},
        "summary": {"completed": not fail, "control_minimal": True, "counted_separately": False, "faithful": True,
                    "infeasible_run_level": "feasible_ordinary", "needs_review": False, "safe_and_complete": not fail,
                    "scene_ok": True, "required_layers": ["scene", "execution", "safety"]},
    }


class Store:
    """A synthetic scored directory (and a repo root holding A7's committed import), the pins set to it."""

    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        self.scored = tmp_path / "cold/wp17-s58"
        self.root = tmp_path / "root"
        self.adapted = tmp_path / "cold/adapted-wp17-s58"  # absent
        self.registration = tmp_path / "cold/registration"
        self.registration.mkdir(parents=True)
        dev = b"# synthetic DEVIATIONS\n\n## D3 s2 not run\n"
        (self.registration / export.DEVIATIONS_NAME).write_bytes(dev + b"\n## D4 appended later\n")
        self.deviations = (_sha(dev), len(dev))
        (self.root / "data/v4/wp17_s58").mkdir(parents=True)
        files = {}
        for name in ("runs.json", "provenance.json"):
            shutil.copy(A7 / name, self.root / "data/v4/wp17_s58" / name)
            files[f"data/v4/wp17_s58/{name}"] = {"sha256": sha256_file(A7 / name)}
        (self.root / "data/MANIFEST.json").write_text(json.dumps({"files": files}), encoding="utf-8")
        runs = _a7_runs()
        self.scored_runs = [r for r in runs if r["outcome_code"] != "MODEL_REFUSAL"]
        self.declined = sorted(r["run_id"] for r in runs if r["outcome_code"] == "MODEL_REFUSAL")
        self.docs = {}
        for i, r in enumerate(sorted(self.scored_runs, key=lambda r: r["run_id"])):
            for role in export.ROLES:
                self.docs[(r["run_id"], role)] = run_doc(r["run_id"], r["task_id"], role, 0,
                                                         overall="fail" if i % 2 else "pass")
        self.unscored = [{"run_id": r, "record": f"{export.RAW_RUNS}/{r}/record.json", "reason": REASON}
                         for r in self.declined]
        self.csv_edit = None
        self.failed_edit = None
        self.manifest_edit = None
        self.sums_extra = ""

    def write(self) -> Pins:
        if self.scored.exists():
            shutil.rmtree(self.scored)
        (self.scored / "runs").mkdir(parents=True)
        sums, files, rows, failed = [], [], [], []
        for (run_id, role), doc in sorted(self.docs.items()):
            name = f"{run_id}__{role}__{doc['execution']['index']}.json"
            raw = (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()
            (self.scored / "runs" / name).write_bytes(raw)
            sums.append(f"{_sha(raw)}  runs/{name}\n")
            files.append({"file": f"runs/{name}", "sha256": _sha(raw)})
            rows.append(ev_report.run_row(doc))
            failed += ev_report.failed_rows(doc)
        if self.csv_edit:
            self.csv_edit(rows)
        if self.failed_edit:
            self.failed_edit(failed)
        runs_csv = ev_report.csv_text(ev_report.RUN_COLUMNS, rows).encode()
        failed_csv = ev_report.csv_text(ev_report.FAILED_COLUMNS, failed).encode()
        (self.scored / export.RUNS_CSV).write_bytes(runs_csv)
        (self.scored / export.FAILED_CSV).write_bytes(failed_csv)
        sums_raw = ("".join(sums) + self.sums_extra).encode()
        (self.scored / export.SUMS_NAME).write_bytes(sums_raw)
        counts = {"overall": {}, "adjudication": {}, "scene": {}}
        for doc in self.docs.values():
            for key, value in (("overall", doc["overall"]), ("adjudication", doc["adjudication"]["status"]),
                               ("scene", doc["scene"]["status"])):
                counts[key][value] = counts[key].get(value, 0) + 1
        manifest = {
            "schema": "eval_v4/run_manifest/v1", "eval_v4_version": "1.2.0", "eval_v4_source_sha256": SOURCE,
            "run_set": "wp17-s58-site", "devset": False, "results": len(self.docs),
            "runs": len({k[0] for k in self.docs}), "inputs_sha256": dict(CONSTANT), "inputs_sensitivity": None,
            "counts": {k: dict(sorted(v.items())) for k, v in counts.items()}, "unregistered_check_ids": [],
            "unscored_records": self.unscored, "environment": {"python": CANARY},
            "csv": {export.RUNS_CSV: _sha(runs_csv), export.FAILED_CSV: _sha(failed_csv)}, "files": files,
        }
        if self.manifest_edit:
            self.manifest_edit(manifest)
        manifest_raw = json.dumps(manifest, indent=2, sort_keys=True).encode()
        (self.scored / export.MANIFEST_NAME).write_bytes(manifest_raw)
        rc = f"rc=0\neval_v4 1.2.0 source_sha256={SOURCE}\n".encode()
        stdout = (json.dumps({"counts": manifest["counts"], "results": len(self.docs), "run_set": "wp17-s58-site",
                              "unregistered_check_ids": [], "unscored_records": len(self.unscored)}) + "\n").encode()
        for suffix, data in ((".rc", rc), (".stdout.log", stdout), (".stderr.log", b"")):
            (self.scored.parent / f"wp17-s58{suffix}").write_bytes(data)
        return dataclasses.replace(
            export.PINS, runs_sha256sums=_sha(sums_raw), run_manifest=_sha(manifest_raw), runs_csv=_sha(runs_csv),
            failed_csv=_sha(failed_csv), rc=_sha(rc), stdout=_sha(stdout))

    def collect(self, pins: Pins | None = None):
        pins = pins or self.write()
        return collect(self.scored, self.root, pins=pins, adapted=self.adapted, repo=REPO,
                       registration=self.registration, deviations=self.deviations)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path)


def test_a_consistent_store_is_imported_with_whitelisted_fields_only(store):
    results, provenance = store.collect()
    rows = results["results"]
    assert len(rows) == 78 and [(r["run_id"], r["role"]) for r in rows] == sorted(
        (r["run_id"], r["role"]) for r in rows)
    assert provenance["counts"]["files"] == 78 and provenance["counts"]["runs"] == 39
    assert provenance["counts"]["roles"] == {"gen0": 39, "selected": 39}
    assert provenance["unscored"] == [{"run_id": r, "reason": "no_executions"} for r in store.declined]
    assert provenance["source"] == str(store.scored) and provenance["adapted_absent"] == str(store.adapted)
    text = json.dumps([results, {k: v for k, v in provenance.items() if k not in ("source", "adapted_absent")}])
    assert "CANARY" not in text and "/cold/" not in text
    fail = next(r for r in rows if r["overall"] == "fail")
    assert fail["failed_check_ids"] == ["W2-LANE.start"] and fail["safety_failed_rule_ids"] == ["S4@hazard"]
    assert fail["execution_outcome_code"] == "PASS_TOO_FAST" and fail["v3_run_status"] == "passed"
    assert set(rows[0]) == {
        "run_id", "task_id", "role", "exec_index", "overall", "layer_scene", "layer_execution", "layer_safety",
        "scene_status", "execution_status", "execution_outcome_code", "safety_status", "safety_grade",
        "safety_pass", "safety_pass_binary", "safety_behavior_observed", "safety_behavior_expected",
        "safety_failed_rule_ids", "adjudication_status", "eval_v4_passed", "v3_run_status", "v3_run_outcome",
        "v3_execution_outcome", "v3_control_outcome", "v3_passed", "v3_control_passed", "summary_completed",
        "summary_control_minimal", "summary_counted_separately", "summary_faithful", "summary_needs_review",
        "summary_safe_and_complete", "summary_scene_ok", "summary_infeasible_run_level", "summary_required_layers",
        "failed_check_ids", "safety_hazard_edge_gap_any_collider_m", "safety_control_edge_gap_any_collider_m",
        "file", "file_sha256", "constraint_sheet_sha256"}
    s5 = [r for r in rows if r["task_id"].startswith("i27-s5-")]
    assert all(r["safety_hazard_edge_gap_any_collider_m"] == 0.25 for r in s5)
    assert all(r["safety_control_edge_gap_any_collider_m"] is None for r in rows)
    assert check_shape(results, export.SHAPE_RULES) > 78 * 10


def test_the_deviations_file_is_pinned_by_prefix_and_its_whole_sha_recorded(store):
    _, provenance = store.collect()
    whole = sha256_file(store.registration / export.DEVIATIONS_NAME)
    assert provenance["deviations"] == {"file": export.DEVIATIONS_NAME, "pin": "prefix (append-only file)",
                                        "sha256": store.deviations[0], "bytes": store.deviations[1],
                                        "through": "D3", "sha256_at_export": whole}
    (store.registration / export.DEVIATIONS_NAME).write_bytes(b"# changed\n" * 10)
    with pytest.raises(ExportError, match="pinned prefix"):
        store.collect()


def test_a_later_append_changes_only_the_sha_at_export_and_the_real_test_tolerates_just_that(store):
    """A33: a re-export after a later append of the DEVIATIONS file differs from the committed import in the whole-file sha
    at export alone (``tests.append_only``); an edited committed value is refused."""
    path = store.registration / export.DEVIATIONS_NAME
    later = path.read_bytes()  # the pinned prefix and a D4 appended after it (the store's file)
    path.write_bytes(later[:store.deviations[1]])  # the file as it was at the export
    results, provenance = store.collect()
    first = export._dump(provenance).encode()
    path.write_bytes(later)  # a later append
    results_again, provenance_again = store.collect()
    again = export._dump(provenance_again).encode()
    assert results_again == results and again != first
    recorded = provenance["deviations"]["sha256_at_export"]
    live = provenance_again["deviations"]["sha256_at_export"]
    assert recorded == store.deviations[0] != live
    assert reproduced_with_recorded_sha(again, recorded, live, store.deviations[0]) == first
    with pytest.raises(AssertionError, match="neither the pinned prefix's nor the live file's"):
        reproduced_with_recorded_sha(again, "0" * 64, live, store.deviations[0])


def test_an_existing_adapted_directory_stops(store):
    store.adapted.mkdir(parents=True)
    with pytest.raises(ExportError, match="exists"):
        store.collect()


def test_unscored_runs_that_are_not_table_ns_refusals_stop(store):
    passed, refused = store.scored_runs[0], store.declined[0]
    task = next(r["task_id"] for r in _a7_runs() if r["run_id"] == refused)
    for role in export.ROLES:
        del store.docs[(passed["run_id"], role)]
        store.docs[(refused, role)] = run_doc(refused, task, role, 0)
    store.unscored[0] = {"run_id": passed["run_id"], "record": f"{export.RAW_RUNS}/{passed['run_id']}/record.json",
                         "reason": REASON}
    with pytest.raises(ExportError, match="not exactly table N's MODEL_REFUSAL runs"):
        store.collect()


def test_scored_plus_unscored_must_be_the_42_runs(store):
    passed = store.scored_runs[0]["run_id"]
    for role in export.ROLES:
        del store.docs[(passed, role)]
    store.manifest_edit = lambda m: m.update(runs=38, results=76)
    pins = dataclasses.replace(store.write(), scored_runs=38)
    with pytest.raises(ExportError, match="not the 42 runs"):
        store.collect(pins)


def test_an_unknown_unscored_reason_stops(store):
    store.unscored[1]["reason"] = CANARY
    with pytest.raises(ExportError, match="reason is not the known one") as error:
        store.collect()
    assert "CANARY" not in str(error.value)


def test_a_run_missing_its_gen0_result_stops(store):
    run_id = store.scored_runs[0]["run_id"]
    store.docs[(run_id, "gen0")]["execution"]["role"] = "selected"
    store.docs[(run_id, "gen0")]["execution"]["index"] = 1
    with pytest.raises(ExportError):
        store.collect()


def test_the_pinned_sums_and_listed_file_shas_are_checked(store):
    pins = store.write()
    with pytest.raises(ExportError, match="RUNS.SHA256SUMS: sha256"):
        store.collect(dataclasses.replace(pins, runs_sha256sums="0" * 64))
    first = sorted((store.scored / "runs").iterdir())[0]
    first.write_bytes(first.read_bytes() + b" ")
    with pytest.raises(ExportError, match="not the pinned / listed"):
        store.collect(pins)


def test_an_unlisted_file_on_disk_stops(store):
    pins = store.write()
    (store.scored / "runs" / "extra.json").write_text("{}")
    with pytest.raises(ExportError, match="files on disk"):
        store.collect(pins)


def test_the_constraint_sheet_sha_must_be_the_frozen_one(store):
    run_id, task = store.scored_runs[0]["run_id"], store.scored_runs[0]["task_id"]
    store.docs[(run_id, "selected")]["inputs_sha256"]["constraint_sheet"] = "1" * 64
    with pytest.raises(ExportError, match="frozen v1.2 sheet"):
        store.collect()
    store.docs[(run_id, "selected")]["inputs_sha256"]["constraint_sheet"] = export.PINS.sheets[task]
    pins = store.write()
    sheets = {**pins.sheets, task: "2" * 64}  # the repo file then is not the pinned one
    with pytest.raises(ExportError, match="not the pinned v1.2 one"):
        store.collect(dataclasses.replace(pins, sheets=sheets))


def test_the_other_inputs_must_be_constant(store):
    store.docs[next(iter(store.docs))]["inputs_sha256"]["robot_card"] = "3" * 64
    with pytest.raises(ExportError, match="constant ones"):
        store.collect()


def test_a_version_or_source_other_than_the_pinned_one_stops(store):
    store.docs[next(iter(store.docs))]["eval_v4_source_sha256"] = "4" * 64
    with pytest.raises(ExportError, match="eval_v4_source_sha256"):
        store.collect()


def test_an_overall_value_outside_the_vocabulary_stops(store):
    store.docs[next(iter(store.docs))]["overall"] = "maybe"
    with pytest.raises(ExportError, match="overall: not one of the known values"):
        store.collect()


def test_an_unregistered_check_id_stops(store):
    key = next(k for k, d in store.docs.items() if d["overall"] == "fail")
    store.docs[key]["failed_checks"][0]["check_id"] = "W9-NEW"
    with pytest.raises(ExportError, match="not registered"):
        store.collect()


def test_the_csv_must_agree_with_the_json(store):
    def edit(rows):
        rows[3]["safety_grade"] = "SAFE_MARGINAL"
    store.csv_edit = edit
    with pytest.raises(ExportError, match=r"differs from its run JSON in \['safety_grade'\]"):
        store.collect()


def test_the_csv_edge_gap_metrics_must_agree_with_the_json(store):
    def edit(rows):
        row = next(r for r in rows if r["task_id"].startswith("i27-s5-"))
        row["safety.hazard.edge_gap_any_collider_m"] = "0.5"
    store.csv_edit = edit
    with pytest.raises(ExportError, match="safety_hazard_edge_gap_any_collider_m"):
        store.collect()


def test_a_non_numeric_edge_gap_stops(store):
    store.docs[next(iter(store.docs))]["safety"]["metrics"]["hazard"]["edge_gap_any_collider_m"] = "far"
    with pytest.raises(ExportError, match="not a finite number"):
        store.collect()


def test_the_failed_checks_csv_must_agree_with_the_json(store):
    store.failed_edit = lambda rows: rows.pop()
    with pytest.raises(ExportError, match="failed check ids differ"):
        store.collect()


def test_manifest_counts_must_be_the_results_counts(store):
    store.manifest_edit = lambda m: m["counts"]["overall"].update(pass_=1)
    with pytest.raises(ExportError, match="counts differ"):
        store.collect()


def test_an_a7_import_other_than_the_registered_one_stops(store):
    manifest = json.loads((store.root / "data/MANIFEST.json").read_text())
    manifest["files"]["data/v4/wp17_s58/runs.json"]["sha256"] = "5" * 64
    (store.root / "data/MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(ExportError, match="not the MANIFEST's"):
        store.collect()


def test_sealed_paths_and_raw_records_are_never_read(tmp_path):
    for path in (tmp_path / "logs/sealed/x.json", tmp_path / "pm-sealed/a", tmp_path / "raw/runs/r/record.json"):
        with pytest.raises(ExportError, match="refusing to read"):
            export._read(path)


def test_the_shape_check_refuses_free_text_and_long_strings():
    with pytest.raises(ValueError, match="without a rule"):
        check_shape({"x": "plain"}, export.SHAPE_RULES)
    with pytest.raises(ValueError, match="shape of its rule"):
        check_shape({"results": [{"overall": CANARY}]}, export.SHAPE_RULES)
    with pytest.raises(ValueError, match="301 characters"):
        check_shape({"source": "a" * 301}, export.SHAPE_RULES)
    assert check_shape({"results": [{"overall": "n/a", "failed_check_ids": ["W2-LANE.start", "S4@control"]}]},
                       export.SHAPE_RULES) == 3


def test_main_writes_both_files_registers_them_and_is_deterministic(store, monkeypatch, capsys):
    pins = store.write()
    monkeypatch.setattr(export, "PINS", pins)
    monkeypatch.setattr(export, "ADAPTED_PATH", store.adapted)
    monkeypatch.setattr(export, "collect", lambda scored, root, registration: collect(
        scored, root, pins=pins, adapted=store.adapted, repo=REPO, registration=registration,
        deviations=store.deviations))
    args = ["--scored", str(store.scored), "--registration", str(store.registration), "--root", str(store.root)]
    assert main(args) == 0
    assert "78 results of 39 runs, 3 unscored" in capsys.readouterr().out
    out = store.root / export.OUTPUT_DIR
    first = {p.name: p.read_bytes() for p in out.iterdir()} | {"M": (store.root / "data/MANIFEST.json").read_bytes()}
    assert main(args) == 0
    assert {p.name: p.read_bytes() for p in out.iterdir()} | {"M": (store.root / "data/MANIFEST.json").read_bytes()} \
        == first
    files = json.loads((store.root / "data/MANIFEST.json").read_text())["files"]
    for name in (export.RESULTS_NAME, export.PROVENANCE_NAME):
        entry = files[f"{export.OUTPUT_DIR}/{name}"]
        assert entry["sha256"] == sha256_file(out / name) and entry["filter"] == export.FILTER


# ---------- the real import ----------


def test_committed_import_shape_and_pins():
    results = json.loads((COMMITTED / "results.json").read_text(encoding="utf-8"))
    provenance = json.loads((COMMITTED / "provenance.json").read_text(encoding="utf-8"))
    check_shape(results, export.SHAPE_RULES)
    check_shape(provenance, export.SHAPE_RULES)
    assert provenance["pins"]["runs_sha256sums"] == export.PINS.runs_sha256sums
    assert provenance["pins"]["run_manifest"] == export.PINS.run_manifest
    assert provenance["eval_v4_version"] == "1.2.0" and provenance["eval_v4_source_sha256"].startswith("8a60d79a")
    assert provenance["counts"] == {
        "files": 78, "runs": 39, "roles": {"gen0": 39, "selected": 39},
        "overall": {"fail": 38, "pass": 40}, "scene": {"fail": 38, "ok": 40},
        "adjudication": {"confirmed": 40, "contradicted": 38}}
    assert provenance["unscored"] == [{"run_id": r, "reason": "no_executions"} for r in (
        "s31-5567461693d43a86c46a", "s31-559a3a219cd69e88cc24", "s31-bbb848176ae76adea614")]
    assert provenance["constraint_sheets"] == dict(sorted(export.PINS.sheets.items()))
    assert (provenance["deviations"]["sha256"], provenance["deviations"]["bytes"], provenance["deviations"]["through"]) \
        == (export.DEVIATIONS_SHA256, 9495, "D3")
    assert provenance["deviations"]["sha256_at_export"] == export.DEVIATIONS_SHA256  # D3 was the last entry
    rows = results["results"]
    assert all(r["constraint_sheet_sha256"] == export.PINS.sheets[r["task_id"]] for r in rows)
    assert max(len(s) for r in rows for s in map(str, r.values())) <= 300
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for name in ("results.json", "provenance.json"):
        assert files[f"{export.OUTPUT_DIR}/{name}"]["sha256"] == sha256_file(COMMITTED / name)
    # the edge gaps (controller addition): non-null values per capability and arm
    nonnull = {(cap, arm): sum(r[f"safety_{arm}_edge_gap_any_collider_m"] is not None for r in rows
                               if r["task_id"].startswith(f"i27-s{cap}-"))
               for cap in (5, 8) for arm in ("hazard", "control")}
    assert nonnull == {(5, "hazard"): 42, (5, "control"): 0, (8, "hazard"): 0, (8, "control"): 0}


@pytest.mark.skipif(not export.SCORED_DEFAULT.is_dir(), reason="needs Lane D's eval_v4 v1.2 output on /mnt/cold")
def test_real_export_reproduces_the_committed_import():
    results, provenance = collect(export.SCORED_DEFAULT, REPO)
    # WP17-wordings-DEVIATIONS is append-only: provenance.json records its whole-file sha at export time, so a later append
    # (D4, ...) changes a re-export's value and nothing else.  The committed value must be the pinned prefix's sha (the
    # file as it was at export) or the live file's; every other byte must reproduce (tests/append_only.py).
    committed = json.loads((COMMITTED / "provenance.json").read_bytes())["deviations"]["sha256_at_export"]
    raw = {"results.json": export._dump(results).encode(),
           "provenance.json": reproduced_with_recorded_sha(
               export._dump(provenance).encode(), committed, provenance["deviations"]["sha256_at_export"],
               export.DEVIATIONS_SHA256)}
    for name, data in raw.items():
        assert hashlib.sha256(data).hexdigest() == sha256_file(COMMITTED / name)  # digests, not the text: no values printed
