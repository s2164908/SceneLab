"""The exporter of Lane D's eval_v4 v1.2 scoring of WP1 mutation batch 1 (A23): a synthetic cold store, then the real one."""

import csv
import dataclasses
import hashlib
import io
import json
from pathlib import Path

import pytest

import analysis.export_wp1_eval_v4 as export
from analysis.export_wp1_eval_v4 import ExportError, Pins, SubPins, check_shape, collect, main
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / export.OUTPUT_DIR
CANARY = "CANARY free text that must never be copied"
SOURCE = export.PINS.eval_v4_source_sha256
CONSTANT = {k: hashlib.sha256(k.encode()).hexdigest() for k in (
    "defaults", "devset_run_ids", "execution_defaults", "geometry_legacy_builder", "geometry_legacy_street",
    "pair_notes", "robot_card", "safety_defaults", "safety_params", "template_defaults", "thresholds")}
CHECK_IDS = {"schema": "eval_v4/check_ids/v1", "layers": {
    "scene": {"W2-LANE.start": "x", "INFEASIBLE": "x", "FAITH.class": "x", "W2-MINIMAL": "x"},
    "execution": {"MISPLACED": "x"}, "safety": {"S2": "x", "S4": "x", "E1": "x"}}}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dumps(doc) -> bytes:
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()


CONSTANT["check_ids"] = _sha(_dumps(CHECK_IDS))


# the synthetic batch: (batch, experiment, task) -> items; a mutant executed on seeds (11, 22) and errored on 33
TASKS = {"stage31": "s31-c5", "site": "i27-s5-w1"}
MUTANT = "op_a__{task}__scene_only"
BLOCKED = "op_b__s31-c5__scene_only"
SEEDS = (11, 22)


def run_doc(run_id: str, task: str, experiment: str, *, overall: str = "pass", failed=(), v3_passed: bool = True,
            infeasible: bool = False, declared: bool = False, execution: str = "completed") -> dict:
    """A synthetic eval_v4/run/v1 result with free text planted in every field the whitelist must skip."""
    ids = list(failed) + (["INFEASIBLE"] if infeasible else [])
    layer = {"INFEASIBLE": "scene", "W2-LANE.start": "scene", "FAITH.class": "scene", "W2-MINIMAL": "scene",
             "MISPLACED": "execution", "S2@hazard": "safety", "E1@hazard": "safety"}
    return {
        "schema": "eval_v4/run/v1", "eval_v4_version": "1.2.0", "eval_v4_source_sha256": SOURCE, "run_id": run_id,
        "task_id": task, "experiment": experiment,
        "execution": {"index": 0, "role": "gen0", "evidence_dir": f"/cold/{CANARY}", "evidence_sha256": {}},
        "inputs_sha256": {**CONSTANT, "constraint_sheet": _sha(task.encode())},
        "scene": {"status": "fail" if overall == "fail" else "ok", "checks": [{"detail": CANARY}],
                  "infeasible": {"status": "infeasible" if infeasible else "unknown", "pipeline_declared": declared,
                                 "reasons": [CANARY]}},
        "execution_layer": {"status": execution, "outcome_code": None, "events": [{"detail": CANARY}]},
        "safety": {"grade": "SAFE", "metrics": {"hazard": {"min_sep_m": 3.0}}, "reason": CANARY},
        "layers": {"scene": "fail" if overall == "fail" else "pass", "execution": "pass", "safety": "n/a"},
        "overall": overall,
        "failed_checks": [{"check_id": i, "layer": layer[i], "value": CANARY, "threshold": 1.0} for i in ids],
        "adjudication": {"status": "confirmed", "reason": CANARY,
                         "verify_v3": {"run_status": "passed" if v3_passed else "failed", "passed": v3_passed,
                                       "fields_read": [CANARY], "source": CANARY}},
        "summary": {"infeasible_run_level": "unknown_scored_normally", "counted_separately": False,
                    "required_layers": ["scene", "execution"], "note": CANARY},
    }


class Store:
    """A synthetic cold store (scored, adapted, comparison, registration) and a repo root holding the verify_v3 copies."""

    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        self.scored = tmp_path / "cold/v1.2"
        self.adapted = tmp_path / "cold/adapted"
        self.compare = tmp_path / "cold/compare"
        self.registration = tmp_path / "cold/registration"
        self.root = tmp_path / "root"
        for d in (self.scored, self.adapted, self.compare, self.registration, self.root / "data/v4/wp1_batch1"):
            d.mkdir(parents=True)
        self.docs: dict[str, dict] = {}  # run_id -> doc
        self.layout = {}  # run_id -> (batch, experiment, item_id, seed, task)
        for experiment, task in TASKS.items():
            item = MUTANT.format(task=task)
            for seed in SEEDS:
                self._add("mutants", experiment, task, item, seed, f"wp1-{item}-s{seed}", overall="fail" if seed == 11 else "pass",
                          failed=["FAITH.class"] if seed == 11 else (), v3_passed=seed != 11)
            for seed in SEEDS:
                self._add("parents", experiment, task, f"parent__{task}", seed, f"wp1-parent-{task}-s{seed}")
        self._add("parents", "stage31", "s31-c5", "parent__s31-c5", 33, "wp1-parent-s31-c5-s33", overall="fail",
                  failed=["W2-MINIMAL", "S2@hazard", "S2@hazard"])
        self.hooks = {}

    def _add(self, batch, experiment, task, item, seed, run_id, **kw):
        self.docs[run_id] = run_doc(run_id, task, experiment, **kw)
        self.layout[run_id] = (batch, experiment, item, seed, task)

    # ----- the pieces
    def v3_files(self) -> dict:
        mutant_rows, parent_rows, items = [], [], []
        for run_id, (batch, experiment, item, seed, task) in sorted(self.layout.items()):
            doc = self.docs[run_id]
            row = {"item_id": item, "seed": seed, "launch": 1, "errored": False, "passed": doc["adjudication"]["verify_v3"]["passed"],
                   "task_id": task}
            (mutant_rows if batch == "mutants" else parent_rows).append(row)
        err = MUTANT.format(task="s31-c5")
        mutant_rows.append({"item_id": err, "seed": 33, "launch": 1, "errored": True, "passed": None, "task_id": "s31-c5"})
        mutant_rows.sort(key=lambda r: (r["item_id"], r["seed"]))
        parent_rows.sort(key=lambda r: (r["item_id"], r["seed"]))
        manifest = [{"mutant_id": MUTANT.format(task=t), "base_task_id": t, "contract": {"rejected": False}}
                    for t in TASKS.values()]
        manifest.append({"mutant_id": BLOCKED, "base_task_id": "s31-c5", "contract": {"rejected": True}})
        items = [{"item_id": m["mutant_id"]} for m in manifest if not m["contract"]["rejected"]]
        return {"mutants_results.json": {"rows": mutant_rows, "items": items}, "parents_results.json": {"rows": parent_rows},
                "mutants_manifest.json": {"rows": manifest}}

    def write(self) -> Pins:
        files = {}
        v3 = self.v3_files()
        if "v3" in self.hooks:
            self.hooks["v3"](v3)
        for name, doc in v3.items():
            (self.root / "data/v4/wp1_batch1" / name).write_bytes(_dumps(doc))
            files[f"data/v4/wp1_batch1/{name}"] = {"sha256": _sha(_dumps(doc))}
        (self.root / "data/MANIFEST.json").write_text(json.dumps({"files": files}), encoding="utf-8")
        # registration
        ids_raw = _dumps(CHECK_IDS)
        (self.registration / export.CHECK_IDS_FILE).write_bytes(ids_raw)
        mapping = {"check_ids_file": {"sha256": _sha(ids_raw)}, "rows": []}
        mapping_raw = _dumps(mapping)
        (self.registration / export.MAPPING_FILE).write_bytes(mapping_raw)
        dev = b"# synthetic DEVIATIONS\n\n## D9 last\n"
        (self.registration / export.DEVIATIONS_NAME).write_bytes(dev + b"\n## D10 appended later\n")
        (self.registration / export.WP3_ANALYSIS_NAME).write_bytes(b"# synthetic registration\n")
        # scored
        subs, batch_sums, rcs, adapted_manifests = {}, {}, {}, {}
        for batch in export.BATCHES:
            bdir = self.scored / f"wp1-batch1-{batch}"
            bdir.mkdir()
            sums, records = [], []
            for experiment in export.EXPERIMENTS:
                edir = bdir / experiment
                (edir / "runs").mkdir(parents=True)
                mine = {r: d for r, d in self.docs.items() if self.layout[r][:2] == (batch, experiment)}
                files_list, rows, failed_rows = [], [], []
                for run_id, doc in sorted(mine.items()):
                    name = f"{run_id}__gen0__0.json"
                    raw = _dumps(doc)
                    (edir / "runs" / name).write_bytes(raw)
                    sums.append(f"{_sha(raw)}  {experiment}/runs/{name}\n")
                    files_list.append({"file": f"runs/{name}", "sha256": _sha(raw)})
                    rows.append(self.csv_row(doc))
                    failed_rows += [{"run_id": run_id, "exec_index": "0", "role": "gen0", "check_id": f["check_id"],
                                     "layer": f["layer"], "value": "1", "threshold": "1"} for f in doc["failed_checks"]]
                    _, _, item, seed, task = self.layout[run_id]
                    records.append({"run_id": run_id, "file": f"records/{run_id}/record.json", "sha256": _sha(run_id.encode()),
                                    "experiment": experiment, "task_id": task,
                                    "source": {"results": "x", "row": self.row_index(v3, batch, item, seed),
                                               "item_id": item, "seed": seed}})
                if "csv" in self.hooks:
                    self.hooks["csv"](batch, experiment, rows, failed_rows)
                runs_csv = self.csv_text(list(self.CSV_COLUMNS), rows)
                failed_csv = self.csv_text(["run_id", "exec_index", "role", "check_id", "layer", "value", "threshold"], failed_rows)
                (edir / export.RUNS_CSV).write_bytes(runs_csv)
                (edir / export.FAILED_CSV).write_bytes(failed_csv)
                counts = {"adjudication": {"confirmed": len(mine)},
                          "overall": dict(sorted({o: sum(d["overall"] == o for d in mine.values()) for o in
                                                  ("pass", "fail") if any(d["overall"] == o for d in mine.values())}.items())),
                          "scene": dict(sorted({o: sum(d["scene"]["status"] == o for d in mine.values()) for o in
                                                ("ok", "fail") if any(d["scene"]["status"] == o for d in mine.values())}.items()))}
                manifest = {"schema": "eval_v4/run_manifest/v1", "eval_v4_version": "1.2.0", "eval_v4_source_sha256": SOURCE,
                            "run_set": f"wp1-batch1-{batch}-{experiment}", "devset": False, "results": len(mine),
                            "runs": len(mine), "inputs_sha256": dict(CONSTANT) | {}, "inputs_sensitivity": None,
                            "counts": counts, "unregistered_check_ids": [], "unscored_records": [],
                            "csv": {export.RUNS_CSV: _sha(runs_csv), export.FAILED_CSV: _sha(failed_csv)},
                            "files": files_list, "environment": {"python": CANARY}}
                manifest["inputs_sha256"]["check_ids"] = CONSTANT["check_ids"]
                if "manifest" in self.hooks:
                    self.hooks["manifest"](batch, experiment, manifest)
                manifest_raw = _dumps(manifest)
                (edir / export.MANIFEST_NAME).write_bytes(manifest_raw)
                stdout = (json.dumps({"counts": counts, "results": len(mine), "run_set": f"wp1-batch1-{batch}-{experiment}",
                                      "unregistered_check_ids": [], "unscored_records": 0}) + "\n").encode()
                (bdir / f"{experiment}.stdout.log").write_bytes(stdout)
                (bdir / f"{experiment}.stderr.log").write_bytes(b"")
                subs[(batch, experiment)] = SubPins(_sha(manifest_raw), _sha(runs_csv), _sha(failed_csv), _sha(stdout), len(mine))
            sums_raw = "".join(sums).encode()
            (bdir / export.SUMS_NAME).write_bytes(sums_raw)
            batch_sums[batch] = _sha(sums_raw)
            rc = (f"stage31 rc=0 06:57:57\nsite rc=0 06:58:39\neval_v4 1.2.0 source_sha256={SOURCE}\n").encode()
            (bdir / export.RC_NAME).write_bytes(rc)
            rcs[batch] = _sha(rc)
            # adapted
            adir = self.adapted / f"wp1-batch1-{batch}"
            adir.mkdir()
            excluded = []
            if batch == "mutants":
                err = MUTANT.format(task="s31-c5")
                excluded = [{"run_id": f"wp1-{err}-s33", "source": {"results": "x", "row": self.row_index(v3, "mutants", err, 33),
                                                                    "item_id": err, "seed": 33}, "reason": CANARY}]
            amanifest = {"schema": "eval_v4_adapters/manifest/v1", "batch": f"wp1-batch1-{batch}",
                         "kind": "wp1-mutant" if batch == "mutants" else "wp1-parent",
                         "converter": {"commit": "3" * 40, "dirty": False, "source_sha256": "6" * 64},
                         "counts": {"records": len(records), "excluded": len(excluded)}, "records": records,
                         "excluded": excluded}
            if "adapted" in self.hooks:
                self.hooks["adapted"](batch, amanifest)
            (adir / "MANIFEST.json").write_bytes(_dumps(amanifest))
            adapted_manifests[batch] = _sha(_dumps(amanifest))
            (adir / "PROVENANCE.md").write_text("# provenance\n")
        # comparison: SHA256SUMS lists the v1.0 and v1.2 sums and the two comparison files
        lines = []
        for batch in export.BATCHES:
            old = self.tmp / f"cold/v1.0-{batch}.RUNS.SHA256SUMS"
            old.write_bytes(b"old\n")
            lines.append(f"{_sha(b'old' + chr(10).encode())}  {old}")
            lines.append(f"{batch_sums[batch]}  {self.scored / f'wp1-batch1-{batch}' / export.SUMS_NAME}")
        compare = {}
        counts = {"compare-parents.json": 0, "compare-mutants.json": 0}
        for batch, name in (("parents", "compare-parents.json"), ("mutants", "compare-mutants.json")):
            n = sum(1 for v in self.layout.values() if v[0] == batch)
            counts[name] = n
            doc = {"files": n, "identical_except_version": n, "differ": {}, "only_in": [],
                   "stage31/eval_v4_runs.csv": "byte-identical", "stage31/run_manifest_core": "identical"}
            if "compare" in self.hooks:
                self.hooks["compare"](name, doc)
            raw = _dumps(doc)
            (self.compare / name).write_bytes(raw)
            compare[name] = _sha(raw)
            lines.append(f"{_sha(raw)}  {name}")
        sums_raw = ("\n".join(lines) + "\n").encode()
        (self.compare / export.COMPARE_SUMS).write_bytes(sums_raw)
        return Pins(
            batch_sums=batch_sums, rc=rcs, sub=subs, check_ids_sha256=_sha(ids_raw), mapping_sha256=_sha(mapping_raw),
            adapted_manifest=adapted_manifests, adapted_provenance=_sha(b"# provenance\n"),
            adapted_records={b: sum(1 for v in self.layout.values() if v[0] == b) for b in export.BATCHES},
            adapted_excluded={"parents": 0, "mutants": 1}, converter_commit="3" * 40, converter_source_sha256="6" * 64,
            compare_sums=_sha(sums_raw), compare=compare, compare_files=counts,
            deviations=(_sha(dev), len(dev)), wp3_analysis_sha256=_sha(b"# synthetic registration\n"), excluded_item=MUTANT.format(task="s31-c5"), excluded_seed=33)

    CSV_COLUMNS = ("run_id", "task_id", "item_id", "experiment", "role", "exec_index", "overall", "layer_scene",
                   "layer_execution", "layer_safety", "scene_status", "execution_status", "infeasible_status",
                   "infeasible_run_level", "v3_run_status", "failed_check_ids")

    def csv_row(self, doc: dict) -> dict:
        cell = export.cell
        return {"run_id": doc["run_id"], "task_id": doc["task_id"], "item_id": "", "experiment": doc["experiment"],
                "role": "gen0", "exec_index": "0", "overall": doc["overall"],
                **{f"layer_{k}": v for k, v in doc["layers"].items()}, "scene_status": doc["scene"]["status"],
                "execution_status": doc["execution_layer"]["status"],
                "infeasible_status": doc["scene"]["infeasible"]["status"],
                "infeasible_run_level": doc["summary"]["infeasible_run_level"],
                "v3_run_status": doc["adjudication"]["verify_v3"]["run_status"],
                "failed_check_ids": cell([f["check_id"] for f in doc["failed_checks"]])}

    @staticmethod
    def csv_text(columns, rows) -> bytes:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue().encode()

    @staticmethod
    def row_index(v3, batch, item, seed):
        """The index of the launch row in the file as written (the adapted record's ``source.row``)."""
        rows = v3["mutants_results.json" if batch == "mutants" else "parents_results.json"]["rows"]
        return next(i for i, r in enumerate(rows) if (r["item_id"], r["seed"]) == (item, seed))

    def collect(self, pins: Pins | None = None):
        pins = pins or self.write()
        return collect(self.scored, self.root, pins=pins, adapted=self.adapted, compare=self.compare,
                       registration=self.registration)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "one")


@pytest.fixture
def other(tmp_path):
    """A second, independent store (for the tests that break two things in turn)."""
    return Store(tmp_path / "two")


def test_a_consistent_store_is_imported_with_whitelisted_fields_only(store):
    results, provenance, copies = store.collect()
    rows = results["results"]
    order = [(export.BATCHES.index(r["batch"]), r["item_id"], r["seed"]) for r in rows]
    assert len(rows) == 9 and order == sorted(order)
    assert provenance["counts"]["by_batch"] == {"mutants": 4, "parents": 5} and provenance["counts"]["unscored"] == 0
    assert provenance["join"] == {"counted_verify_v3_launches": 9, "eval_v4_results": 9, "blocked_mutants_without_launch": 1}
    assert provenance["adapted"]["excluded"] == [{"batch": "mutants", "item_id": MUTANT.format(task="s31-c5"), "row": 4, "seed": 33}]
    assert provenance["adapted"]["scoring_contract"] == "absent"
    text = json.dumps([results, {k: v for k, v in provenance.items() if k != "source"}])
    assert "CANARY" not in text and "/cold/" not in text
    fail = next(r for r in rows if r["failed_check_ids"] == ["FAITH.class"])
    assert (fail["batch"], fail["seed"], fail["v3_passed"], fail["overall"]) == ("mutants", 11, False, "fail")
    dup = next(r for r in rows if r["run_id"] == "wp1-parent-s31-c5-s33")
    assert dup["failed_check_ids"] == ["W2-MINIMAL", "S2@hazard", "S2@hazard"]  # as emitted, duplicates kept
    assert set(rows[0]) == {
        "run_id", "task_id", "experiment", "role", "exec_index", "overall", "layer_scene", "layer_execution",
        "layer_safety", "scene_status", "execution_status", "infeasible_status", "infeasible_pipeline_declared",
        "infeasible_run_level", "counted_separately", "v3_passed", "v3_run_status", "failed_check_ids", "file",
        "file_sha256", "constraint_sheet_sha256", "batch", "item_id", "seed"}
    assert set(copies) == {export.MAPPING_FILE, export.CHECK_IDS_FILE, *export.COMPARE_FILES}
    assert check_shape(results, export.SHAPE_RULES) > 9 * 10


def test_the_import_is_deterministic(store):
    pins = store.write()
    first, second = store.collect(pins), store.collect(pins)
    assert [export._dump(d) for d in first[:2]] == [export._dump(d) for d in second[:2]] and first[2] == second[2]


def test_the_deviations_file_is_pinned_by_prefix_and_its_whole_sha_recorded(store):
    pins = store.write()
    _, provenance, _ = store.collect(pins)
    whole = sha256_file(store.registration / export.DEVIATIONS_NAME)
    assert provenance["deviations"]["sha256_at_export"] == whole and provenance["deviations"]["pin"].startswith("prefix")
    (store.registration / export.DEVIATIONS_NAME).write_bytes(b"# changed\n" * 10)
    with pytest.raises(ExportError, match="pinned prefix"):
        store.collect(pins)


def test_the_registration_wp3_analysis_v1_is_pinned(store):
    pins = store.write()
    store.collect(pins)
    (store.registration / export.WP3_ANALYSIS_NAME).write_bytes(b"# edited\n")
    with pytest.raises(ExportError, match="WP3-analysis-v1.md: sha256 is not the pinned"):
        store.collect(pins)


def test_a_scoring_contract_in_an_adapted_directory_stops(store):
    pins = store.write()
    (store.adapted / "wp1-batch1-mutants" / "SCORING-CONTRACT.md").write_text("contract")
    with pytest.raises(ExportError, match="SCORING-CONTRACT.md exists"):
        store.collect(pins)


def test_a_nonzero_rc_a_changed_log_or_a_stderr_text_stops(store, other):
    pins = store.write()
    rc = store.scored / "wp1-batch1-parents" / export.RC_NAME
    rc.write_text(rc.read_text().replace("site rc=0", "site rc=1"))
    with pytest.raises(ExportError, match="not the pinned / listed one"):
        store.collect(pins)
    rc2 = dataclasses.replace(pins, rc={**pins.rc, "parents": _sha(rc.read_bytes())})
    with pytest.raises(ExportError, match="not 'stage31 rc=0'"):
        store.collect(rc2)
    pins2 = other.write()
    (other.scored / "wp1-batch1-mutants" / "site.stderr.log").write_text("boom")
    with pytest.raises(ExportError, match="not the pinned / listed one"):
        other.collect(pins2)


def test_the_pinned_sums_and_listed_file_shas_are_checked(store):
    pins = store.write()
    with pytest.raises(ExportError, match="RUNS.SHA256SUMS is not listed with the pinned sha256"):
        store.collect(dataclasses.replace(pins, batch_sums={**pins.batch_sums, "mutants": "0" * 64}))
    first = sorted((store.scored / "wp1-batch1-mutants/site/runs").iterdir())[0]
    first.write_bytes(first.read_bytes() + b" ")
    with pytest.raises(ExportError, match="not the pinned / listed one"):
        store.collect(pins)


def test_an_unlisted_file_on_disk_stops(store):
    pins = store.write()
    (store.scored / "wp1-batch1-mutants/site/runs/extra.json").write_text("{}")
    with pytest.raises(ExportError, match="files on disk"):
        store.collect(pins)


def test_a_run_manifest_that_is_not_the_pinned_one_or_has_an_unscored_record_stops(store):
    store.hooks["manifest"] = lambda b, e, m: m.update(unscored_records=[{"run_id": "x"}]) if (b, e) == ("parents", "site") else None
    with pytest.raises(ExportError, match="unscored_records"):
        store.collect()


def test_manifest_counts_must_be_the_results_counts(store):
    store.hooks["manifest"] = lambda b, e, m: m["counts"]["overall"].update(pass_=1) if (b, e) == ("mutants", "site") else None
    with pytest.raises(ExportError, match="counts differ"):
        store.collect()


def test_the_other_inputs_must_be_constant(store):
    store.docs["wp1-parent-s31-c5-s11"]["inputs_sha256"]["robot_card"] = "3" * 64
    with pytest.raises(ExportError, match="constant ones"):
        store.collect()


def test_a_version_or_source_other_than_the_pinned_one_stops(store):
    store.docs["wp1-parent-s31-c5-s11"]["eval_v4_source_sha256"] = "4" * 64
    with pytest.raises(ExportError, match="eval_v4_source_sha256"):
        store.collect()


def test_an_overall_value_outside_the_vocabulary_stops(store):
    store.docs["wp1-parent-s31-c5-s11"]["overall"] = "maybe"
    with pytest.raises(ExportError, match="overall: not one of the known values"):
        store.collect()


def test_an_unregistered_check_id_stops(store):
    doc = store.docs["wp1-parent-s31-c5-s33"]
    doc["failed_checks"][0]["check_id"] = "W9-NEW"
    with pytest.raises(ExportError, match="not registered"):
        store.collect()


def test_the_infeasible_check_and_the_infeasible_status_must_agree(store):
    store.docs["wp1-parent-s31-c5-s11"]["scene"]["infeasible"]["status"] = "infeasible"
    with pytest.raises(ExportError, match="INFEASIBLE check and scene.infeasible.status disagree"):
        store.collect()


def test_a_failed_run_without_a_failed_check_id_and_a_pass_with_a_failed_layer_stop(store, other):
    store.docs["wp1-parent-s31-c5-s33"]["failed_checks"] = []
    with pytest.raises(ExportError, match="overall fail without a failed check id"):
        store.collect()
    other.docs["wp1-parent-s31-c5-s11"]["layers"]["scene"] = "fail"
    with pytest.raises(ExportError, match="overall pass with a failed layer"):
        other.collect()


def test_an_infeasible_run_is_carried_with_its_pipeline_flag(store):
    store.docs["wp1-parent-s31-c5-s33"] = run_doc("wp1-parent-s31-c5-s33", "s31-c5", "stage31", overall="fail",
                                                  failed=["W2-MINIMAL"], infeasible=True, declared=True)
    results, _, _ = store.collect()
    row = next(r for r in results["results"] if r["run_id"] == "wp1-parent-s31-c5-s33")
    assert row["infeasible_status"] == "infeasible" and row["infeasible_pipeline_declared"] is True
    assert row["failed_check_ids"] == ["W2-MINIMAL", "INFEASIBLE"]


def test_the_csv_must_agree_with_the_json(store):
    def edit(batch, experiment, rows, failed):
        if (batch, experiment) == ("mutants", "stage31"):
            rows[0]["overall"] = "pass"
    store.hooks["csv"] = edit
    with pytest.raises(ExportError, match=r"differs from its run JSON in \['overall'\]"):
        store.collect()


def test_the_failed_checks_csv_must_agree_with_the_json(store):
    store.hooks["csv"] = lambda b, e, rows, failed: failed.pop() if (b, e) == ("mutants", "stage31") else None
    with pytest.raises(ExportError, match="failed check ids differ"):
        store.collect()


# ---------- the join with data/v4/wp1_batch1 ----------


def test_a_counted_verify_v3_launch_without_a_result_stops(store):
    def drop(v3):  # a counted launch of an executed mutant whose eval_v4 result does not exist
        v3["mutants_results.json"]["rows"].append({"item_id": MUTANT.format(task="i27-s5-w1"), "seed": 44, "launch": 1,
                                                   "errored": False, "passed": True, "task_id": "i27-s5-w1"})
    store.hooks["v3"] = drop
    with pytest.raises(ExportError, match="counted verify_v3 launches without an eval_v4 result"):
        store.collect()


def test_an_excluded_entry_that_is_not_the_errored_launch_stops(store):
    store.hooks["v3"] = lambda v3: v3["mutants_results.json"]["rows"].append(
        {"item_id": MUTANT.format(task="i27-s5-w1"), "seed": 44, "launch": 1, "errored": True, "passed": None, "task_id": "i27-s5-w1"})
    with pytest.raises(ExportError, match="launches without a verdict are not the adapted excluded entries"):
        store.collect()


def test_an_eval_v4_passed_that_differs_from_lane_cs_launch_stops(store):
    def flip(v3):  # Lane C's launch row says failed, the result says passed
        next(r for r in v3["parents_results.json"]["rows"] if (r["item_id"], r["seed"]) == ("parent__s31-c5", 11))["passed"] = False
    store.hooks["v3"] = flip
    with pytest.raises(ExportError, match="verify_v3.passed differs from Lane C's launch row"):
        store.collect()


def test_an_adapted_record_that_points_at_another_row_or_seed_stops(store):
    def move(batch, manifest):
        if batch == "parents":
            manifest["records"][0]["source"]["row"] += 1
    store.hooks["adapted"] = move
    with pytest.raises(ExportError, match="not a counted verify_v3 launch of the adapted record's row"):
        store.collect()


def test_a_result_for_a_mutant_blocked_at_the_contract_layer_stops(store):
    def block(v3):
        for row in v3["mutants_manifest.json"]["rows"]:
            if row["mutant_id"] == MUTANT.format(task="i27-s5-w1"):
                row["contract"]["rejected"] = True
    store.hooks["v3"] = block
    with pytest.raises(ExportError, match="not an executed mutant of the manifest"):
        store.collect()


def test_a_verify_v3_copy_the_manifest_does_not_register_is_refused(store):
    pins = store.write()
    path = store.root / "data/v4/wp1_batch1/parents_results.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ExportError, match="sha256 is not the MANIFEST's"):
        store.collect(pins)


def test_the_adapted_counts_and_converter_are_pinned(store):
    pins = store.write()
    with pytest.raises(ExportError, match="not 6 records and 0 excluded"):
        store.collect(dataclasses.replace(pins, adapted_records={**pins.adapted_records, "parents": 6}))
    with pytest.raises(ExportError, match="converter.commit is not the expected value"):
        store.collect(dataclasses.replace(pins, converter_commit="9" * 40))


# ---------- the comparison of R247 ----------


def test_the_comparison_files_must_say_that_v1_0_and_v1_2_agree(store):
    store.hooks["compare"] = lambda name, doc: doc.update(differ={"stage31/x": "y"}) if name == "compare-mutants.json" else None
    with pytest.raises(ExportError, match="none differing"):
        store.collect()


def test_a_comparison_whose_sha256sums_is_not_pinned_or_lists_a_changed_sum_stops(store):
    pins = store.write()
    with pytest.raises(ExportError, match="not the pinned / listed one"):
        store.collect(dataclasses.replace(pins, compare_sums="0" * 64))
    (store.tmp / "cold/v1.0-parents.RUNS.SHA256SUMS").write_bytes(b"changed\n")
    with pytest.raises(ExportError, match="does not have the listed sha256"):
        store.collect(pins)


# ---------- reading rules ----------


def test_sealed_paths_and_raw_records_are_never_read(tmp_path):
    for path in (tmp_path / "logs/sealed/x.json", tmp_path / "pm-sealed/a", tmp_path / "raw/runs/r/record.json"):
        with pytest.raises(ExportError, match="refusing to read"):
            export._read(path)


def test_the_shape_check_refuses_free_text_and_long_strings():
    with pytest.raises(ValueError, match="without a rule"):
        check_shape({"x": "plain"}, export.SHAPE_RULES)
    with pytest.raises(ValueError, match="shape of its rule"):
        check_shape({"results": [{"overall": CANARY}]}, export.SHAPE_RULES)
    assert check_shape({"results": [{"overall": "n/a", "failed_check_ids": ["W2-LANE.start", "S4@control"]}]},
                       export.SHAPE_RULES) == 3


def test_main_writes_the_files_registers_them_and_is_deterministic(store, monkeypatch, capsys):
    pins = store.write()
    monkeypatch.setattr(export, "PINS", pins)
    monkeypatch.setattr(export, "collect", lambda scored, root, **kw: collect(scored, root, pins=pins, **kw))
    args = ["--scored", str(store.scored), "--adapted", str(store.adapted), "--compare", str(store.compare),
            "--registration", str(store.registration), "--root", str(store.root)]
    assert main(args) == 0
    assert "9 results" in capsys.readouterr().out
    out = store.root / export.OUTPUT_DIR
    snapshot = lambda: {p.name: p.read_bytes() for p in out.iterdir()} | {"M": (store.root / "data/MANIFEST.json").read_bytes()}  # noqa: E731
    first = snapshot()
    assert main(args) == 0 and snapshot() == first
    assert sorted(p.name for p in out.iterdir()) == sorted(
        [export.RESULTS_NAME, export.PROVENANCE_NAME, export.MAPPING_FILE, export.CHECK_IDS_FILE, *export.COMPARE_FILES])
    files = json.loads((store.root / "data/MANIFEST.json").read_text())["files"]
    for name in (export.RESULTS_NAME, export.PROVENANCE_NAME, export.MAPPING_FILE, *export.COMPARE_FILES):
        entry = files[f"{export.OUTPUT_DIR}/{name}"]
        assert entry["sha256"] == sha256_file(out / name) and entry["filter"] == export.FILTER
        assert entry["eval_v4_version"] == "1.2.0"


def test_main_reports_a_failed_check_and_writes_nothing(store, monkeypatch, capsys):
    pins = store.write()
    (store.scored / "wp1-batch1-mutants/site/runs/extra.json").write_text("{}")
    monkeypatch.setattr(export, "PINS", pins)
    monkeypatch.setattr(export, "collect", lambda scored, root, **kw: collect(scored, root, pins=pins, **kw))
    args = ["--scored", str(store.scored), "--adapted", str(store.adapted), "--compare", str(store.compare),
            "--registration", str(store.registration), "--root", str(store.root)]
    assert main(args) == 1 and "files on disk" in capsys.readouterr().err
    assert not (store.root / export.OUTPUT_DIR).exists()


# ---------- the real import ----------


WP3_DEVIATIONS_AT_LAST_EXPORT = "7429b5b7edec3e74b2dafbf6d5fddca453eebeb4f8d67011877a4d474fbff28f"  # A49 refresh (through D17)


def test_committed_import_shape_and_pins():
    results = json.loads((COMMITTED / "results.json").read_text(encoding="utf-8"))
    provenance = json.loads((COMMITTED / "provenance.json").read_text(encoding="utf-8"))
    check_shape(results, export.SHAPE_RULES)
    check_shape(provenance, export.SHAPE_RULES)
    assert provenance["batch_sums"] == {
        "parents": "4c8585a7d55c18a0b5a4ff27de9a81c5e19d32b3c85a92bb2b958d62639fee34",
        "mutants": "1670df4ec19e2828d7abb78f6de1a9bc282ac3067a6116f2e5c9b5c954c296cd"}
    assert {k: v["run_manifest"][:8] for k, v in provenance["sub_batches"].items()} == {
        "parents_stage31": "0449f726", "parents_site": "f783e71b", "mutants_stage31": "ae193b4d",
        "mutants_site": "5e11b037"}
    assert provenance["eval_v4_version"] == "1.2.0" and provenance["eval_v4_source_sha256"].startswith("8a60d79a")
    assert provenance["counts"] == {
        "results": 339, "by_batch": {"mutants": 299, "parents": 40},
        "by_batch_experiment": {"mutants_site": 140, "mutants_stage31": 159, "parents_site": 15, "parents_stage31": 25},
        "overall": {"fail": 280, "pass": 59}, "unscored": 0}
    assert provenance["join"] == {"blocked_mutants_without_launch": 56, "counted_verify_v3_launches": 339,
                                  "eval_v4_results": 339}
    assert provenance["adapted"]["excluded"] == [{"batch": "mutants", "item_id": "eq_sun_elevation__s31-c8__scene_only",
                                                  "row": 168, "seed": 44}]
    assert provenance["adapted"]["scoring_contract"] == "absent"
    assert provenance["compare_v1_0_vs_v1_2"]["files"] == {
        "compare-mutants.json": "d97d13d0bef47c889b12cb390c69b56abddfab93d481e612e1f3b9ba46f7e891",
        "compare-parents.json": "3163dd64fb1779412fabc7f4d5e037cfda3f7506a840570b069863cc8009dd05"}
    # the pin is the file through D10 (PM R259, R260: 2026-11-15), 22074 bytes; the whole file's sha256 at export is the
    # file of the last re-export (A48, 2026-11-23: through D16, 62279 bytes; the append-only practice, as cfc2b18)
    assert (provenance["deviations"]["sha256"], provenance["deviations"]["bytes"], provenance["deviations"]["through"]) \
        == (export.DEVIATIONS_SHA256, 22074, "D10")
    assert export.DEVIATIONS_SHA256 == "26ef35491ca7c8ddc3674ae19b25cd04b1ede69ab785bb086cdfc5e588d629b7"
    assert provenance["deviations"]["sha256_at_export"] == WP3_DEVIATIONS_AT_LAST_EXPORT
    rows = results["results"]
    assert len(rows) == 339 and len({r["run_id"] for r in rows}) == 339
    assert all(r["role"] == "gen0" and r["exec_index"] == 0 for r in rows)
    assert sum(r["infeasible_status"] == "infeasible" for r in rows) == 120
    assert sum(r["execution_status"] == "not_evaluable" for r in rows) == 16
    assert not any(r["infeasible_pipeline_declared"] or r["counted_separately"] for r in rows)
    assert max(len(s) for r in rows for s in map(str, r.values())) <= 300
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for name in (export.RESULTS_NAME, export.PROVENANCE_NAME, export.MAPPING_FILE, export.CHECK_IDS_FILE,
                 *export.COMPARE_FILES):
        assert files[f"{export.OUTPUT_DIR}/{name}"]["sha256"] == sha256_file(COMMITTED / name)
    assert files[f"{export.OUTPUT_DIR}/{export.MAPPING_FILE}"]["sha256"] == export.PINS.mapping_sha256
    assert files[f"{export.OUTPUT_DIR}/{export.CHECK_IDS_FILE}"]["sha256"] == export.PINS.check_ids_sha256


@pytest.mark.skipif(not export.SCORED_DEFAULT.is_dir(), reason="needs Lane D's eval_v4 v1.2 output on /mnt/cold")
def test_real_export_reproduces_the_committed_import():
    results, provenance, copies = collect(export.SCORED_DEFAULT, REPO)
    # WP3-analysis-DEVIATIONS is append-only: its whole-file sha at export time is a record of that moment, so a later
    # append (D11, PM R291) changes a re-export's value and nothing else.  The committed value must be the pinned prefix's
    # sha (the file as it was at export) or the live file's; every other byte must reproduce.
    committed_prov = json.loads((COMMITTED / "provenance.json").read_bytes())
    at_export = committed_prov["deviations"]["sha256_at_export"]
    assert at_export in {export.PINS.deviations[0], provenance["deviations"]["sha256_at_export"]}
    provenance = json.loads(export._dump(provenance))
    provenance["deviations"]["sha256_at_export"] = at_export
    for name, raw in (("results.json", export._dump(results).encode()), ("provenance.json", export._dump(provenance).encode()),
                      *((n, copies[n]) for n in copies)):
        assert hashlib.sha256(raw).hexdigest() == sha256_file(COMMITTED / name)  # digests, not the text

