"""tools/eval_v4_adapters: Lane C item-batch results (isarc27-v4-run-results/v1) -> v3-form run records + eval_v4 run
indices. Synthetic results files (verdict values here are made up); the base-task tests read the repo's dev records
(only through eval_v4.devset, which reads no verdict field)."""

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from eval_v4 import adjudicate as A
from eval_v4 import devset, runner
from study.wp10 import anchors
from study.wp10 import sample_pages as sp
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters.__main__ import main

FIXTURE = Path(__file__).resolve().parent / "eval_v4" / "fixtures" / "evidence_min"
REAL_THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
RECORD_KEYS = {"run_id", "task_id", "capability", "task_kind", "seed", "candidates", "executions", "selection",
               "status", "outcome_code"}
CONVERTER = {"commit": "0" * 40, "dirty": False}


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def launch_dir(root: Path, item_id: str, seed: int, *, task_id: str, capability: int, episode: bool = True) -> Path:
    """A launch directory as Lane C lays it out (<results dir>/<item_id>/s<seed>-l1) with a job.json, and (episode)
    the files anchors.has_recorded_execution looks for."""
    d = root / item_id / f"s{seed}-l1"
    (d / "telemetry").mkdir(parents=True)
    (d / "job.json").write_text(json.dumps({"task_id": task_id, "capability": capability, "seed": seed,
                                            "candidate_id": f"cand-{item_id}"}))
    if episode:
        for name in ("build_manifest.json", "telemetry/actors.csv", "telemetry/rotations.csv"):
            (d / name).write_text("{}" if name.endswith(".json") else "")
    return d


def row(item_id, task_id, seed, evidence, *, passed=True, outcome="REACHED_GOAL", control_outcome=None) -> dict:
    return {"item_id": item_id, "task_id": task_id, "seed": seed, "launch": 1, "attempts": 1,
            "candidate_id": f"cand-{item_id}", "evidence": str(evidence), "passed": passed, "outcome": outcome,
            "control_outcome": control_outcome, "errored": False, "error": None, "failed_predicates": [],
            "kept_attempt_dirs": [], "infra_retries": []}


def results_doc(rows, items) -> dict:
    return {"schema_version": C.RESULTS_SCHEMA, "items": items, "rows": rows, "provenance": {},
            "runtime_lock_sha256": "x", "verdict_rule": "v2-predicates"}


def item(item_id, task_id, meta=None, seeds=(11,)) -> dict:
    return {"item_id": item_id, "task_id": task_id, "meta": meta or {}, "seeds": list(seeds), "launches_per_seed": 1,
            "majority_pass": True, "status": "completed"}


def write_results(path: Path, doc: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))
    return path


FX_TASKS = {"fx-c1": C.TaskInfo("fx-c1", 1, "C", "stage31", ()), "fx-w1": C.TaskInfo("fx-w1", 5, "W1", "site", ())}


@pytest.fixture
def mutants(tmp_path):
    """Three mutant launches of two base tasks (one stage31, one site)."""
    raw = tmp_path / "raw-mutants"
    rows, items = [], []
    for item_id, task, cap, seeds in (("op_a__fx-c1__scene_only", "fx-c1", 1, (11, 22)),
                                      ("op_b__fx-w1__goal_and_scene", "fx-w1", 5, (11,))):
        operator, _, placement = item_id.split("__")
        items.append(item(item_id, task, {"base_task_id": task, "capability": cap, "operator_id": operator,
                                          "placement": placement, "ground_truth": "wrong"}, seeds))
        for n, seed in enumerate(seeds):
            ev = launch_dir(raw, item_id, seed, task_id=task, capability=cap)
            rows.append(row(item_id, task, seed, ev, passed=bool(n % 2), outcome=f"CODE_{item_id[:4]}_{seed}",
                            control_outcome=None if n else "CTRL_OK"))
    return write_results(raw / "results.json", results_doc(rows, items))


# ---- the run_id scheme (agreed with Lane A) -----------------------------------------------------------------------

def test_run_id_scheme():
    assert C.run_id_for("wp1-parent", {"item_id": "parent__s31-c5", "task_id": "s31-c5", "seed": 11}) \
        == "wp1-parent-s31-c5-s11" == anchors.parent_run_id("s31-c5", 11)
    assert C.run_id_for("wp1-mutant", {"item_id": "edge_deleted__s31-c5__scene_only", "task_id": "s31-c5", "seed": 33}) \
        == "wp1-edge_deleted__s31-c5__scene_only-s33"
    assert C.run_id_for("wp8", {"item_id": "wp8-sweep-v03", "task_id": "i27-s8-w1", "seed": 55}) \
        == "wp8-wp8-sweep-v03-s55"
    with pytest.raises(C.AdapterError):
        C.run_id_for("wp1-parent", {"item_id": "parent__s31-c6", "task_id": "s31-c5", "seed": 11})
    with pytest.raises(C.AdapterError):
        C.run_id_for("nope", {"item_id": "x", "task_id": "s31-c5", "seed": 11})


@pytest.mark.parametrize("item_id", [
    "parent__s31-c5",  # wp1-parent__s31-c5-s11 would sit in the parents' namespace
    "parent-s31-c5__s31-c5__scene_only",  # wp1-parent-s31-c5__... starts like wp1-parent-<task>
    "edge_deleted",  # not <operator>__<base>__<placement>
    "edge_deleted__s31-c5",
    "edge_deleted__s31-c6__scene_only",  # middle part is not the row's base task
    "edge_deleted____scene_only",
])
def test_mutant_item_ids_cannot_collide_with_parents(item_id):
    with pytest.raises(C.AdapterError, match="mutant item_id"):
        C.run_id_for("wp1-mutant", {"item_id": item_id, "task_id": "s31-c5", "seed": 11})


def test_mutant_item_id_agrees_with_meta_operator_and_placement(mutants):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][0], doc["items"][0]
    for key in ("operator_id", "placement"):
        with pytest.raises(C.AdapterError, match=key):
            C.convert_row("wp1-mutant", r, {**it, "meta": {**it["meta"], key: "other"}}, FX_TASKS)


# ---- field mapping ------------------------------------------------------------------------------------------------

def test_record_fields_and_evidence_dir_verbatim(mutants):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][1], doc["items"][0]
    rec = C.convert_row("wp1-mutant", r, it, FX_TASKS)
    assert set(rec) == RECORD_KEYS
    assert rec["run_id"] == "wp1-op_a__fx-c1__scene_only-s22"
    assert (rec["task_id"], rec["capability"], rec["task_kind"], rec["seed"]) == ("fx-c1", 1, "C", 22)
    assert rec["candidates"] == [{"candidate_id": r["candidate_id"], "round": 0, "parent_id": None}]
    assert rec["selection"] is None
    (ex,) = rec["executions"]
    assert ex["evidence_dir"] == r["evidence"]  # the row's string, character for character
    assert set(ex) == {"candidate_id", "evidence_dir", "purpose", "seed", "perturbations", "verification"}
    assert (ex["candidate_id"], ex["purpose"], ex["seed"], ex["perturbations"]) == (r["candidate_id"], "hazard", 22, {})
    assert ex["verification"] == {"outcome_code": r["outcome"], "control_outcome_code": r["control_outcome"]}
    assert rec["outcome_code"] == r["outcome"]
    assert rec["status"] == ("passed" if r["passed"] else "failed")
    # eval_v4 reads it: one gen0 entry, execution 0, the verdict is about execution 0
    parsed = devset.parse_record(rec, experiment="stage31", record_path=Path("x.json"))
    (entry,) = devset.entries_of(parsed)
    assert (entry.role, entry.index, entry.execution.evidence_dir) == ("gen0", 0, r["evidence"])
    assert runner.verdict_index(parsed) == 0


def test_evidence_must_be_absolute_and_a_directory(mutants):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][0], doc["items"][0]
    with pytest.raises(C.AdapterError, match="absolute"):
        C.convert_row("wp1-mutant", {**r, "evidence": "raw/x/s11-l1"}, it, FX_TASKS, check_evidence=False)
    with pytest.raises(C.AdapterError, match="not a directory"):
        C.convert_row("wp1-mutant", {**r, "evidence": r["evidence"] + "-gone"}, it, FX_TASKS)


@pytest.mark.parametrize("mangle", [
    lambda e: e.replace("/s11-l1", "//s11-l1"), lambda e: e + "/", lambda e: e.replace("/s11-l1", "/./s11-l1"),
    lambda e: e.replace("/s11-l1", "/x/../s11-l1"), lambda e: "/" + e])
def test_non_normalised_evidence_is_refused_not_rewritten(mutants, mangle):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][0], doc["items"][0]
    bad = mangle(r["evidence"])
    assert bad != r["evidence"] and Path(bad).resolve() == Path(r["evidence"])  # the same directory, another string
    with pytest.raises(C.AdapterError, match="normalised"):
        C.convert_row("wp1-mutant", {**r, "evidence": bad}, it, FX_TASKS)


@pytest.mark.parametrize("bad", [None, 1, "true"])
def test_non_boolean_passed_is_refused(mutants, bad):
    doc = json.loads(mutants.read_text())
    with pytest.raises(C.AdapterError, match="passed"):
        C.convert_row("wp1-mutant", {**doc["rows"][0], "passed": bad}, doc["items"][0], FX_TASKS)


def test_job_json_cross_checks(mutants):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][0], doc["items"][0]
    job = Path(r["evidence"]) / "job.json"
    j = json.loads(job.read_text())
    job.write_text(json.dumps({**j, "seed": 99}))
    with pytest.raises(C.AdapterError, match="seed"):
        C.convert_row("wp1-mutant", r, it, FX_TASKS)
    job.write_text(json.dumps({**j, "capability": 7}))
    with pytest.raises(C.AdapterError, match="capability"):
        C.convert_row("wp1-mutant", r, it, FX_TASKS)
    for key in C.JOB_KEYS_READ:  # every key is required
        job.write_text(json.dumps({k: v for k, v in j.items() if k != key}))
        with pytest.raises(C.AdapterError, match=f"no '{key}'"):
            C.convert_row("wp1-mutant", r, it, FX_TASKS)
    job.unlink()  # a missing job.json is refused, not skipped
    with pytest.raises(C.AdapterError, match="job.json is missing|is missing"):
        C.convert_row("wp1-mutant", r, it, FX_TASKS)


def test_more_than_one_launch_per_seed_is_refused(mutants):
    doc = json.loads(mutants.read_text())
    with pytest.raises(C.AdapterError, match="launch"):
        C.convert_row("wp1-mutant", {**doc["rows"][0], "launch": 2}, doc["items"][0], FX_TASKS)


# ---- the base task: task_id, capability, task_kind -----------------------------------------------------------------

def test_mutant_takes_the_base_task(mutants):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][0], doc["items"][0]
    with pytest.raises(C.AdapterError, match="base_task_id"):
        C.convert_row("wp1-mutant", r, {**it, "meta": {**it["meta"], "base_task_id": "fx-w1"}}, FX_TASKS)
    with pytest.raises(C.AdapterError, match="capability"):
        C.convert_row("wp1-mutant", r, {**it, "meta": {**it["meta"], "capability": 5}}, FX_TASKS)
    with pytest.raises(C.AdapterError, match="base_task_id"):
        C.convert_row("wp1-mutant", r, {**it, "meta": {}}, FX_TASKS)
    with pytest.raises(C.AdapterError, match="no dev record"):
        C.convert_row("wp1-mutant", r, it, {})


def test_task_infos_match_every_dev_record_of_the_task():
    tasks = C.task_infos()
    records = devset.load_records()
    assert set(tasks) == {r.task_id for r in records}
    for r in records:
        t = tasks[r.task_id]
        assert (t.capability, t.task_kind, t.experiment) == (r.capability, r.task_kind, r.experiment)
        assert str(r.record_path) in t.sources
    assert (tasks["s31-c5"].capability, tasks["s31-c5"].task_kind, tasks["s31-c5"].experiment) == (5, "C", "stage31")
    assert (tasks["i27-s5-w1"].capability, tasks["i27-s5-w1"].task_kind, tasks["i27-s5-w1"].experiment) \
        == (5, "W1", "site")
    for task in sp.PARENT_TASKS:
        assert tasks[task].experiment == anchors.experiment_of(task)


# ---- the verify_v3 side, through eval_v4's own adjudication reader -------------------------------------------------

def _fake_result():
    return {"overall": "pass", "layers": {"scene": "pass", "execution": "pass", "safety": "pass"},
            "failed_checks": [], "summary": {}, "scene": {}, "execution_layer": {}, "safety": {}}


def test_verify_v3_is_the_rows_passed_through_adjudicate(mutants, tmp_path):
    out = tmp_path / "adapted" / "b"
    C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="b"), out, converter=CONVERTER)
    rows = {C.run_id_for("wp1-mutant", r): r for r in json.loads(mutants.read_text())["rows"]}
    seen = set()
    for index in sorted(out.glob("run_index.*.json")):
        _, selection = runner.index_items(index)
        assert selection.unscored == []
        for it in selection.items:
            r = rows[it.entry.run_id]
            # the file reader too (runner.items_of without raw)
            v_file = A.read_verdict(it.entry.record_path, [0], 0)
            for v in (it.verdict, v_file):
                v3 = A.adjudicate(_fake_result(), v, index=it.entry.index)[A.V3_KEY]
                assert v3["passed"] is r["passed"]
                assert v3["run_outcome"] == r["outcome"] == v3["execution_outcome"]
                assert v3["control_outcome"] == r["control_outcome"]
                assert v3["control_passed"] is None and v3["verdict_execution_index"] == 0
            assert it.entry.execution.evidence_dir == r["evidence"]
            seen.add(it.entry.run_id)
    assert seen == set(rows)
    assert {r["passed"] for r in rows.values()} == {True, False}  # both values exercised


@pytest.mark.skipif(not REAL_THRESHOLDS.is_file(), reason="registered wp2_thresholds_v2.json not available")
def test_end_to_end_runner_scores_a_converted_record(tmp_path):
    raw = tmp_path / "raw"
    ev = raw / "op__fx-c1__scene_only" / "s11-l1"
    shutil.copytree(FIXTURE, ev)
    job = json.loads((ev / "job.json").read_text())
    r = {**row("op__fx-c1__scene_only", "fx-c1", 11, ev, passed=False, outcome="SOME_CODE"),
         "candidate_id": job["candidate_id"]}
    r["seed"] = job["seed"]
    r["evidence"] = str(ev)
    res = write_results(raw / "results.json", results_doc([r], [item(r["item_id"], "fx-c1", {
        "base_task_id": "fx-c1", "capability": 1}, seeds=[job["seed"]])]))
    out = tmp_path / "adapted" / "e2e"
    C.write_batch(C.build_batch("wp1-mutant", res, FX_TASKS, batch="e2e"), out, converter=CONVERTER)
    _, selection = runner.index_items(out / "run_index.stage31.json")
    inputs = runner.load_inputs(REAL_THRESHOLDS)
    manifest = runner.run(selection.items, inputs, tmp_path / "eval", run_set="e2e", devset=False,
                          unscored=selection.unscored)
    assert manifest["results"] == 1 and manifest["unscored_records"] == []
    (path,) = (tmp_path / "eval" / "runs").iterdir()
    result = json.loads(path.read_text())
    assert result["adjudication"][A.V3_KEY]["passed"] is False
    assert result["adjudication"][A.V3_KEY]["run_outcome"] == "SOME_CODE"
    assert result["run_id"] == f"wp1-op__fx-c1__scene_only-s{job['seed']}"


# ---- outputs: indices, manifest, refusal to overwrite --------------------------------------------------------------

def test_indices_split_by_experiment_and_parse(mutants, tmp_path):
    out = tmp_path / "adapted" / "wp1-x"
    manifest = C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="wp1-x"), out,
                             converter=CONVERTER)
    names = sorted(p.name for p in out.glob("run_index.*.json"))
    assert names == ["run_index.site.json", "run_index.stage31.json"]
    for name, experiment, n in (("run_index.stage31.json", "stage31", 2), ("run_index.site.json", "site", 1)):
        index = json.loads((out / name).read_text())
        assert index["schema"] == runner.RUN_INDEX_SCHEMA and index["experiment"] == experiment
        assert index["run_set"] == f"wp1-x-{experiment}"
        assert all(not os.path.isabs(p) and p.startswith("records/") for p in index["records"])
        run_set, selection = runner.index_items(out / name)
        assert run_set == f"wp1-x-{experiment}" and len(selection.items) == n
        assert {i.entry.experiment for i in selection.items} == {experiment}
    assert manifest["counts"] == {"rows": 3, "planned": 3, "records": 3, "excluded": 0,
                                  "by_experiment": {"site": 1, "stage31": 2}}
    assert manifest["excluded"] == []


@pytest.mark.parametrize("passed", [None, True, False])
def test_errored_launch_is_listed_not_converted_whatever_passed_says(mutants, tmp_path, passed):
    doc = json.loads(mutants.read_text())
    doc["rows"][1].update(errored=True, passed=passed)
    write_results(mutants, doc)
    out = tmp_path / "adapted" / "err"
    m = C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="err"), out, converter=CONVERTER)
    gone = C.run_id_for("wp1-mutant", doc["rows"][1])
    assert m["counts"] == {"rows": 3, "planned": 3, "records": 2, "excluded": 1,
                           "by_experiment": {"site": 1, "stage31": 1}}
    assert [e["run_id"] for e in m["excluded"]] == [gone] and m["excluded"][0]["source"]["row"] == 1
    assert m["excluded"][0]["reason"] == C.EXCLUDED_ERRORED
    assert not (out / "records" / gone).exists()
    with pytest.raises(C.AdapterError, match="errored"):
        C.convert_row("wp1-mutant", doc["rows"][1], doc["items"][0], FX_TASKS)


def test_errored_launch_is_still_validated(mutants):
    doc = json.loads(mutants.read_text())
    for change, match in (({"launch": 2}, "launch"), ({"task_id": "fx-w1"}, "item_id|task_id"),
                          ({"errored": "yes"}, "errored")):
        bad = json.loads(json.dumps(doc))
        bad["rows"][1].update({"errored": True, "passed": None, **change})
        write_results(mutants, bad)
        with pytest.raises(C.AdapterError, match=match):
            C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="v")
    bad = json.loads(json.dumps(doc))
    bad["items"][0]["meta"]["base_task_id"] = "nowhere"
    for r in bad["rows"][:2]:  # both launches of item 0 errored: the base task is checked all the same
        r.update(errored=True, passed=None)
    write_results(mutants, bad)
    with pytest.raises(C.AdapterError, match="base_task_id"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="v")
    write_results(mutants, doc)


def test_not_errored_without_a_verdict_is_refused(mutants):
    doc = json.loads(mutants.read_text())
    doc["rows"][1].update(errored=False, passed=None)
    write_results(mutants, doc)
    with pytest.raises(C.AdapterError, match="passed"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="err2")


def test_planned_launches_without_a_row_or_rows_not_planned_are_refused(mutants):
    doc = json.loads(mutants.read_text())
    missing = {**doc, "rows": doc["rows"][1:]}
    write_results(mutants, missing)
    with pytest.raises(C.AdapterError, match="1 planned launch"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="pl")
    unplanned = json.loads(json.dumps(doc))
    unplanned["items"][0]["seeds"] = [11]  # seed 22 has a row but was not planned
    write_results(mutants, unplanned)
    with pytest.raises(C.AdapterError, match="1 row"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="pl")
    no_plan = json.loads(json.dumps(doc))
    del no_plan["items"][1]["launches_per_seed"]
    write_results(mutants, no_plan)
    with pytest.raises(C.AdapterError, match="launches_per_seed"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="pl")


def test_only_the_named_row_and_item_keys_are_read(mutants):
    doc = json.loads(mutants.read_text())
    r, it = doc["rows"][0], doc["items"][0]

    class Tripwire(dict):
        def __getitem__(self, key):
            if key not in C.ROW_KEYS_READ + C.ITEM_KEYS_READ:
                raise AssertionError(f"read {key}")
            return super().__getitem__(key)

        def get(self, key, default=None):
            return self[key] if key in self else default

    rec = C.convert_row("wp1-mutant", Tripwire(r), Tripwire(it), FX_TASKS)
    assert rec == C.convert_row("wp1-mutant", r, it, FX_TASKS)
    assert "errored" in C.ROW_KEYS_READ and "majority_pass" not in C.ITEM_KEYS_READ


def test_manifest_hashes(mutants, tmp_path):
    out = tmp_path / "adapted" / "m"
    C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="m"), out, converter=CONVERTER)
    m = json.loads((out / "MANIFEST.json").read_text())
    assert m["schema"] == C.MANIFEST_SCHEMA and m["batch"] == "m" and m["kind"] == "wp1-mutant"
    assert m["converter"]["commit"] == CONVERTER["commit"] and m["converter"]["source_sha256"] == C.converter_sha256()
    assert m["eval_v4"]["source_sha256"] == runner.source_sha256()
    (res,) = [i for i in m["inputs"] if i["role"] == "results"]
    assert res["path"] == str(mutants) and res["sha256"] == sha(mutants)
    assert len(m["records"]) == 3
    for rec in m["records"]:
        assert rec["sha256"] == sha(out / rec["file"])
        assert rec["file"] == f"records/{rec['run_id']}/record.json"
        assert rec["source"]["results"] == str(mutants) and isinstance(rec["source"]["row"], int)
        assert set(rec) == {"run_id", "file", "sha256", "experiment", "task_id", "source"}
    for idx in m["indices"]:
        assert idx["sha256"] == sha(out / idx["file"])
    # no verdict value is written into the manifest
    text = (out / "MANIFEST.json").read_text()
    assert "CODE_" not in text and "CTRL_OK" not in text and '"passed"' not in text


def test_refuses_to_overwrite(mutants, tmp_path):
    out = tmp_path / "adapted" / "o"
    C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="o"), out, converter=CONVERTER)
    before = {p: sha(p) for p in out.rglob("*") if p.is_file()}
    with pytest.raises(C.AdapterError, match="exists"):
        C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="o"), out, converter=CONVERTER)
    assert {p: sha(p) for p in out.rglob("*") if p.is_file()} == before
    empty = tmp_path / "adapted" / "empty"
    empty.mkdir()
    with pytest.raises(C.AdapterError, match="exists"):
        C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="empty"), empty, converter=CONVERTER)
    assert list(empty.iterdir()) == []


def test_duplicate_item_seed_is_refused(mutants):
    doc = json.loads(mutants.read_text())
    doc["rows"].append(dict(doc["rows"][0]))
    write_results(mutants, doc)
    with pytest.raises(C.AdapterError, match="twice"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="d")


def test_results_schema_is_checked(mutants):
    doc = json.loads(mutants.read_text())
    write_results(mutants, {**doc, "schema_version": "other/v1"})
    with pytest.raises(C.AdapterError, match="schema"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="s")


def test_items_file_cross_check(mutants, tmp_path):
    manifest = tmp_path / "manifest.json"
    doc = json.loads(mutants.read_text())
    rows = [{"mutant_id": it["item_id"], "base_task_id": it["meta"]["base_task_id"],
             "capability": it["meta"]["capability"]} for it in doc["items"]]
    manifest.write_text(json.dumps({"schema_version": "isarc27-wp1-mutants/v1", "rows": rows}))
    batch = C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="i", items_path=manifest)
    assert [i["role"] for i in batch.inputs] == ["results", "items"]
    items_json = tmp_path / "items.json"  # the items.json layout: task_id, seeds, launches_per_seed
    defs = [{k: it[k] for k in ("item_id", "task_id", "seeds", "launches_per_seed")} for it in doc["items"]]
    items_json.write_text(json.dumps({"schema_version": "x", "items": defs}))
    C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="i", items_path=items_json)
    defs[0]["seeds"] = [11, 22, 33]
    items_json.write_text(json.dumps({"schema_version": "x", "items": defs}))
    with pytest.raises(C.AdapterError, match="seeds"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="i", items_path=items_json)
    rows[0]["base_task_id"] = "fx-w1"
    manifest.write_text(json.dumps({"schema_version": "isarc27-wp1-mutants/v1", "rows": rows}))
    with pytest.raises(C.AdapterError, match="items file"):
        C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="i", items_path=manifest)


# ---- WP1 parents and the WP10 combined index -----------------------------------------------------------------------

@pytest.fixture
def parents(tmp_path):
    """8 parents x seeds 11, 22; s31-c6's seed-11 launch left no episode files (D1 takes seed 22)."""
    raw = tmp_path / "raw-parents"
    tasks = C.task_infos()
    rows, items = [], []
    for task in sp.PARENT_TASKS:
        item_id = f"parent__{task}"
        items.append(item(item_id, task, {"role": "unmutated parent"}, seeds=(11, 22)))
        for seed in (11, 22):
            ev = launch_dir(raw, item_id, seed, task_id=task, capability=tasks[task].capability,
                            episode=not (task == "s31-c6" and seed == 11))
            rows.append(row(item_id, task, seed, ev, passed=seed == 11, outcome=f"P_{seed}"))
    return write_results(raw / "results.json", results_doc(rows, items))


def test_parent_seed_choice_is_anchors(parents, tmp_path):
    chosen = C.wp10_parent_run_ids(parents)
    assert sorted(chosen) == sorted(c.run_id for c in anchors.parent_candidates(parents))
    assert "wp1-parent-s31-c6-s22" in chosen and "wp1-parent-s31-c5-s11" in chosen and len(chosen) == 8


def test_parents_batch_and_wp10_index(parents, tmp_path):
    out_root = tmp_path / "adapted"
    tasks = C.task_infos()
    C.write_batch(C.build_batch("wp1-parent", parents, tasks, batch="wp1-batch1-parents"),
                  out_root / "wp1-batch1-parents", converter=CONVERTER)
    m = C.write_wp10(parents, out_root / "wp1-batch1-parents", out_root / "wp10-v1.0", converter=CONVERTER)
    ids = {}
    no_entries = {r.run_id for r in devset.load_records() if not devset.entries_of(r)}
    for name in ("run_index.stage31.json", "run_index.site.json"):
        run_set, selection = runner.index_items(out_root / "wp10-v1.0" / name)
        experiment = json.loads((out_root / "wp10-v1.0" / name).read_text())["experiment"]
        # old runs with no execution (nothing compiled) are listed unscored by eval_v4, never parents
        assert {u["run_id"] for u in selection.unscored} <= no_entries - {anchors.SUPERSEDED_RUN_ID}
        for it in selection.items:
            ids.setdefault(it.entry.run_id, it.entry.experiment)
        for u in selection.unscored:
            ids[u["run_id"]] = experiment
        index = json.loads((out_root / "wp10-v1.0" / name).read_text())
        assert all(not os.path.isabs(p) for p in index["records"])
    old = set(devset.pinned_devset()["run_ids"]) - {anchors.SUPERSEDED_RUN_ID}
    parents_ids = set(C.wp10_parent_run_ids(parents))
    assert set(ids) == old | parents_ids and len(old) == 108 and len(ids) == 116
    by_exp = {e: sum(v == e for v in ids.values()) for e in ("stage31", "site")}
    assert by_exp == {"stage31": 81 + 5, "site": 27 + 3}
    assert m["counts"] == {"old_runs": 108, "wp1_parents": 8, "by_experiment": by_exp}
    for rec in m["records"]:
        assert rec["sha256"] == sha(rec["path"])
    for idx in m["indices"]:
        assert idx["sha256"] == sha(out_root / "wp10-v1.0" / idx["file"])
    # a parent record changed after conversion is refused
    victim = out_root / "wp1-batch1-parents" / "records" / "wp1-parent-s31-c5-s11" / "record.json"
    victim.write_text(victim.read_text() + " ")
    with pytest.raises(C.AdapterError, match="sha256"):
        C.write_wp10(parents, out_root / "wp1-batch1-parents", out_root / "wp10-again", converter=CONVERTER)
    assert not (out_root / "wp10-again").exists()


def test_cli_converts_and_refuses_a_dirty_tree_without_flag(parents, tmp_path, capsys, monkeypatch):
    out_root = tmp_path / "adapted"
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": True})
    assert main(["results", "--kind", "wp1-parent", "--results", str(parents), "--batch", "p",
                 "--out-root", str(out_root)]) == 2
    assert not (out_root / "p").exists()
    assert main(["results", "--kind", "wp1-parent", "--results", str(parents), "--batch", "p",
                 "--out-root", str(out_root), "--allow-dirty"]) == 0
    text = capsys.readouterr().out
    assert "records 16" in text and "P_11" not in text and "passed" not in text
    assert main(["wp10", "--parents-results", str(parents), "--parents-batch", str(out_root / "p"),
                 "--batch", "w", "--out-root", str(out_root), "--allow-dirty"]) == 0
    assert (out_root / "w" / "MANIFEST.json").is_file()
    assert main(["results", "--kind", "wp1-parent", "--results", str(parents), "--batch", "p",
                 "--out-root", str(out_root), "--allow-dirty"]) == 2  # exists


def _fingerprint(it):
    e = it.entry
    return (e.run_id, e.role, e.index, e.experiment, e.task_id, e.capability, e.task_kind, e.seed,
            e.execution.evidence_dir, e.gen0.index, e.same_execution, str(e.record_path), it.verdict)


def test_wp10_old_runs_read_exactly_as_eval_v4_devset(parents, tmp_path):
    out_root = tmp_path / "adapted"
    C.write_batch(C.build_batch("wp1-parent", parents, C.task_infos(), batch="p"), out_root / "p",
                  converter=CONVERTER)
    C.write_wp10(parents, out_root / "p", out_root / "w", converter=CONVERTER)
    items, unscored = [], []
    for name in ("run_index.stage31.json", "run_index.site.json"):
        _, selection = runner.index_items(out_root / "w" / name)
        items += [i for i in selection.items if not i.entry.run_id.startswith("wp1-parent-")]
        unscored += selection.unscored
    dev = runner.devset_items()
    dev_unscored = [u for u in dev.unscored if u["run_id"] != anchors.SUPERSEDED_RUN_ID]
    assert len(items) == len(dev.items) == 187 and len(unscored) == len(dev_unscored) == 11
    key = lambda f: (f[0], f[1])  # noqa: E731
    assert sorted(map(_fingerprint, items), key=key) == sorted(map(_fingerprint, dev.items), key=key)
    assert sorted(unscored, key=lambda u: u["run_id"]) == sorted(dev_unscored, key=lambda u: u["run_id"])


def test_deterministic(mutants, parents, tmp_path):
    for kind, res in (("wp1-mutant", mutants), ("wp1-parent", parents)):
        tasks = FX_TASKS if kind == "wp1-mutant" else C.task_infos()
        outs = []
        for n in (1, 2):
            out = tmp_path / f"{kind}-root{n}" / "b"
            C.write_batch(C.build_batch(kind, res, tasks, batch="b"), out, converter=CONVERTER, created="T")
            outs.append(out)
        files = sorted(p.relative_to(outs[0]) for p in outs[0].rglob("*") if p.is_file())
        assert files == sorted(p.relative_to(outs[1]) for p in outs[1].rglob("*") if p.is_file())
        assert all((outs[0] / f).read_bytes() == (outs[1] / f).read_bytes() for f in files)
    w = [C.write_wp10(parents, tmp_path / "wp1-parent-root1" / "b", tmp_path / f"wroot{n}" / "w", converter=CONVERTER,
                      created="T") for n in (1, 2)]
    assert w[0] == w[1]
    assert all((tmp_path / "wroot1" / "w" / i["file"]).read_bytes() == (tmp_path / "wroot2" / "w" / i["file"]).read_bytes()
               for i in w[0]["indices"])


def test_symlinked_out_root(parents, tmp_path):
    real = tmp_path / "deep" / "er" / "real-root"
    real.mkdir(parents=True)
    link = tmp_path / "link-root"
    link.symlink_to(real)
    C.write_batch(C.build_batch("wp1-parent", parents, C.task_infos(), batch="p"), link / "p", converter=CONVERTER)
    C.write_wp10(parents, link / "p", link / "w", converter=CONVERTER)
    assert (real / "w" / "MANIFEST.json").is_file() and not any(p.name.startswith(".") for p in real.iterdir())
    n = 0
    for name in ("run_index.stage31.json", "run_index.site.json"):
        _, selection = runner.index_items(link / "w" / name)  # read through the link, as D would
        n += len({i.entry.run_id for i in selection.items} | {u["run_id"] for u in selection.unscored})
    assert n == 116
    assert C.identity_check(link / "w")["entries"] == 116


def test_identity_check_of_a_written_batch(mutants, parents, tmp_path):
    out = tmp_path / "adapted" / "m"
    C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="m"), out, converter=CONVERTER)
    assert C.identity_check(out, tasks=FX_TASKS) == {"records": 3, "indices": 2, "entries": 3}
    victim = sorted((out / "records").rglob("record.json"))[0]
    victim.write_text(victim.read_text().replace('"seed"', '"seed" ', 1))
    with pytest.raises(C.AdapterError, match="differ"):
        C.identity_check(out, tasks=FX_TASKS)


PUBLISHED = C.OUT_ROOT


@pytest.mark.skipif(not (PUBLISHED / "wp10-v1.0" / "MANIFEST.json").is_file(), reason="published batches not here")
@pytest.mark.parametrize("batch", ["wp1-batch1-parents", "wp1-batch1-mutants", "wp10-v1.0"])
def test_published_batches_are_reproduced_byte_for_byte(batch):
    """Rebuilding the published batches in memory at this commit gives the same record and index bytes (and so the
    sha256 their MANIFESTs list); only the converter commit / source fields of a MANIFEST may differ. The WP10 batch
    is rebuilt from the dev records of the checkout it was built from, in whichever checkout this test runs."""
    if batch == "wp10-v1.0":
        try:
            C.wp10_data_root(json.loads((PUBLISHED / batch / "MANIFEST.json").read_text()))
        except C.AdapterError as exc:
            pytest.skip(str(exc))
    counts = C.identity_check(PUBLISHED / batch)
    assert counts["entries"] == {"wp1-batch1-parents": 40, "wp1-batch1-mutants": 299, "wp10-v1.0": 116}[batch]


def test_cli_check(mutants, parents, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    out_root = tmp_path / "adapted"
    assert main(["results", "--kind", "wp1-parent", "--results", str(parents), "--batch", "p",
                 "--out-root", str(out_root)]) == 0
    assert main(["check", str(out_root / "p")]) == 0
    assert "identical" in capsys.readouterr().out
    (out_root / "p" / "run_index.site.json").write_text("{}")
    assert main(["check", str(out_root / "p")]) == 2


# ---- WP8 (kinds wp8 and wp8-v2; PM R204 option A: the base task_id, eval_v4 v1.1) ---------------------------------

WP8_TASKS = {**FX_TASKS, C.WP8_BASE_TASK: C.TaskInfo(C.WP8_BASE_TASK, 8, "W1", "site", ())}
WP8_ITEMS = (("wp8-sweep-v03", (11, 22)), ("wp8-sweep-v10", (11,)))
WP8V2_ITEMS = (("wp8v2-coarse-dry-v03-t0870", (22,)), ("wp8v2-coarse-dry-v04-t2150", (22,)),
               ("wp8v2-refine-dry-v03-t2613-s77", (77,)))
RETRIED = ("wp8v2-coarse-dry-v04-t2150", 22)


def wp8_batch(root: Path, items_seeds, *, retried=None, task_id=C.WP8_BASE_TASK):
    """A Lane C WP8 results file (rows of the base task i27-s8-w1, capability 8) and a WP8-v2 evidence manifest.
    `retried` (item, seed): that launch's crashed first attempt is kept beside the counted one, with its own job.json
    (as grid wp8v2-coarse-dry-v04-t2150: 101 job.json for 100 rows)."""
    raw = root / "raw"
    rows, items, runs = [], [], []
    for item_id, seeds in items_seeds:
        items.append(item(item_id, task_id, {"v_cmd": 5.0, "registration": "x"}, seeds))
        for seed in seeds:
            ev = launch_dir(raw, item_id, seed, task_id=task_id, capability=8)
            r = row(item_id, task_id, seed, ev, passed=seed != 22, outcome=f"W8_{seed}")
            if (item_id, seed) == retried:
                attempt = ev.parent / f"{ev.name}-attempt1-unity_crash"
                attempt.mkdir()
                (attempt / "job.json").write_text((ev / "job.json").read_text())
                r.update(attempts=2, kept_attempt_dirs=[str(attempt)], infra_retries=["unity_crash: editor_hang"])
            rows.append(r)
            runs.append({"run_id": f"{item_id}-s{seed}-l1", "item_id": item_id, "seed": seed, "launch": 1,
                         "evidence": str(ev), "evidence_sha256": "0" * 64, "set": "coarse", "v_cmd": 5.0})
    results = write_results(raw / "results.json", results_doc(rows, items))
    manifest = root / "export" / "evidence-manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"schema": C.WP8V2_MANIFEST_SCHEMA, "source_export_sha256": "x", "runs": runs}))
    return results, manifest


def test_wp8_frozen_segment_records_take_the_base_task_id(tmp_path):
    results, _ = wp8_batch(tmp_path, WP8_ITEMS)
    b = C.build_batch("wp8", results, WP8_TASKS, batch="wp8-frozen")
    assert [c.run_id for c in b.records] == ["wp8-wp8-sweep-v03-s11", "wp8-wp8-sweep-v03-s22", "wp8-wp8-sweep-v10-s11"]
    for c in b.records:
        rec = c.record
        assert set(rec) == RECORD_KEYS and c.experiment == "site"
        assert (rec["task_id"], rec["capability"], rec["task_kind"]) == (C.WP8_BASE_TASK, 8, "W1")  # PM R204 option A
    out = tmp_path / "adapted" / "wp8-frozen"
    m = C.write_batch(b, out, converter=CONVERTER)
    assert m["field_sources"]["task_id"].startswith(C.WP8_BASE_TASK) and m["field_sources"]["run_id"].startswith("wp8-")
    assert m["not_converted_attempts"] == [] and m["counts"]["not_converted_attempts"] == 0
    assert {r["task_id"] for r in m["records"]} == {C.WP8_BASE_TASK}
    _, selection = runner.index_items(out / "run_index.site.json")
    assert {i.entry.task_id for i in selection.items} == {C.WP8_BASE_TASK} and selection.unscored == []
    assert C.identity_check(out, tasks=WP8_TASKS) == {"records": 3, "indices": 1, "entries": 3}


@pytest.mark.parametrize("kind", C.WP8_KINDS)
def test_wp8_manifest_states_the_scoring_contract(kind):
    contract = C.field_sources(kind)["scoring_contract"]
    assert contract == C.WP8_SCORING_CONTRACT and "R204" in contract and "§1.4a" in contract
    for report in ("S1-S7", "T1-T3", "grade", "PASS_BINARY", "behavior_observed"):
        assert report in contract.partition("Do NOT report")[0], report
    for withheld in ("`passed`", "`behavior_expected`", "§d.4 confusion cell"):
        assert withheld in contract.partition("Do NOT report")[2], withheld


def test_wp1_manifests_keep_their_field_sources_and_layout(mutants, tmp_path):
    assert C.field_sources("wp1-mutant") is C.FIELD_SOURCES and C.field_sources("wp1-parent") is C.FIELD_SOURCES
    m = C.write_batch(C.build_batch("wp1-mutant", mutants, FX_TASKS, batch="m"), tmp_path / "m", converter=CONVERTER)
    assert m["field_sources"] == C.FIELD_SOURCES and "not_converted_attempts" not in m
    assert "not_converted_attempts" not in m["counts"]


def test_wp8_launch_must_be_of_the_base_task(tmp_path):
    results, _ = wp8_batch(tmp_path / "a", WP8_ITEMS, task_id="fx-w1")
    with pytest.raises(C.AdapterError, match="base task i27-s8-w1"):
        C.build_batch("wp8", results, WP8_TASKS, batch="x")
    results, _ = wp8_batch(tmp_path / "b", WP8_ITEMS)
    doc = json.loads(results.read_text())
    job = Path(doc["rows"][0]["evidence"]) / "job.json"
    job.write_text(json.dumps({**json.loads(job.read_text()), "task_id": "i27-s8-w2"}))
    with pytest.raises(C.AdapterError, match="job.json task_id"):
        C.build_batch("wp8", results, WP8_TASKS, batch="x")
    job.write_text(json.dumps({**json.loads(job.read_text()), "task_id": C.WP8_BASE_TASK, "capability": 9}))
    with pytest.raises(C.AdapterError, match="capability"):
        C.build_batch("wp8", results, WP8_TASKS, batch="x")


def test_wp8v2_run_ids_come_from_the_evidence_manifest_and_the_retry_attempt_is_not_converted(tmp_path):
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    assert len(list((tmp_path / "raw").rglob("job.json"))) == 4  # 3 runs + the kept attempt
    b = C.build_batch("wp8-v2", results, WP8_TASKS, batch="wp8v2-grid", manifest_path=manifest)
    assert [c.run_id for c in b.records] == ["wp8v2-coarse-dry-v03-t0870-s22-l1", "wp8v2-coarse-dry-v04-t2150-s22-l1",
                                             "wp8v2-refine-dry-v03-t2613-s77-s77-l1"]
    runs = {r["run_id"]: r for r in json.loads(manifest.read_text())["runs"]}
    for c in b.records:
        ev = c.record["executions"][0]["evidence_dir"]
        assert ev == runs[c.run_id]["evidence"] and "attempt" not in ev and ev.endswith(("s22-l1", "s77-l1"))
        assert c.record["task_id"] == C.WP8_BASE_TASK
    (attempt,) = b.attempts
    assert attempt["run_id"] == "wp8v2-coarse-dry-v04-t2150-s22-l1"
    assert attempt["attempt_dir"].endswith("wp8v2-coarse-dry-v04-t2150/s22-l1-attempt1-unity_crash")
    out = tmp_path / "adapted" / "wp8v2-grid"
    m = C.write_batch(b, out, converter=CONVERTER)
    assert m["counts"]["not_converted_attempts"] == 1 and m["not_converted_attempts"][0]["attempt_dir"] \
        == attempt["attempt_dir"]
    (inp,) = [i for i in m["inputs"] if i["role"] == "evidence_manifest"]
    assert inp["path"] == str(manifest) and inp["sha256"] == sha(manifest)
    assert m["field_sources"]["run_id"].startswith("the WP8-v2 evidence manifest's run_id")
    text = (out / "MANIFEST.json").read_text()
    assert "W8_" not in text and '"passed"' not in text  # no verdict value in the MANIFEST
    assert C.identity_check(out, tasks=WP8_TASKS) == {"records": 3, "indices": 1, "entries": 3}
    doctored = json.loads(text)
    doctored["not_converted_attempts"] = []
    (out / "MANIFEST.json").write_text(json.dumps(doctored))
    with pytest.raises(C.AdapterError, match="not converted attempts"):
        C.identity_check(out, tasks=WP8_TASKS)


def _edit_json(path: Path, change) -> None:
    doc = json.loads(path.read_text())
    change(doc)
    path.write_text(json.dumps(doc))


@pytest.mark.parametrize("change, match", [
    (lambda d: d.update(schema="other"), "not a WP8-v2 evidence manifest"),
    (lambda d: d["runs"][1].update(run_id=d["runs"][0]["run_id"]), "is not wp8v2-"),
    (lambda d: d["runs"].append(dict(d["runs"][0])), "listed twice"),
    (lambda d: d["runs"][0].update(run_id="wp8v2-coarse-dry-v03-t0870-s22"), "is not wp8v2-"),
    (lambda d: d["runs"][0].update(evidence=d["runs"][0]["evidence"] + "-attempt1-unity_crash"), "counted launch"),
    (lambda d: d["runs"].pop(0), "not in the WP8-v2 evidence manifest"),
    (lambda d: d["runs"].append({**d["runs"][0], "item_id": "wp8v2-extra", "run_id": "wp8v2-extra-s22-l1",
                                 "evidence": d["runs"][0]["evidence"].replace("t0870", "extra")}), "have no row"),
])
def test_wp8v2_evidence_manifest_is_checked(tmp_path, change, match):
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    _edit_json(manifest, change)
    with pytest.raises(C.AdapterError, match=match):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)


def test_wp8v2_needs_the_manifest_and_only_wp8v2_takes_it(tmp_path, mutants):
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS)
    with pytest.raises(C.AdapterError, match="evidence manifest is required"):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x")
    with pytest.raises(C.AdapterError, match="evidence manifest"):
        C.run_id_for("wp8-v2", json.loads(results.read_text())["rows"][0])
    for kind, res in (("wp8", results), ("wp1-mutant", mutants)):
        with pytest.raises(C.AdapterError, match="only for it"):
            C.build_batch(kind, res, {**WP8_TASKS}, batch="x", manifest_path=manifest)


def test_wp8_launch_directories_are_all_accounted_for(tmp_path):
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    rows = json.loads(results.read_text())["rows"]
    stray = Path(rows[0]["evidence"]).parent / "s22-l2"  # a launch directory no row names
    stray.mkdir()
    (stray / "job.json").write_text("{}")
    with pytest.raises(C.AdapterError, match="neither a row's evidence nor a row's kept attempt"):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)
    stray.joinpath("job.json").unlink()
    (i,) = [n for n, r in enumerate(rows) if (r["item_id"], r["seed"]) == RETRIED]
    for bad in ([rows[i]["evidence"]], [str(Path(rows[i]["evidence"]).parent.parent / "elsewhere-attempt1")],
                [rows[i]["kept_attempt_dirs"][0]] * 2, "not a list"):
        _edit_json(results, lambda d: d["rows"][i].update(kept_attempt_dirs=bad))
        with pytest.raises(C.AdapterError, match="kept"):
            C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)


def test_wp8_and_wp8v2_refuse_each_others_items(tmp_path):
    """Review I1: kind wp8 must not take WP8-v2 items (its run_ids would bypass the evidence manifest), nor wp8-v2 the
    frozen segment's."""
    v2_results, manifest = wp8_batch(tmp_path / "v2", WP8V2_ITEMS)
    with pytest.raises(C.AdapterError, match="converted with kind wp8-v2"):
        C.build_batch("wp8", v2_results, WP8_TASKS, batch="x")
    frozen_results, _ = wp8_batch(tmp_path / "frozen", WP8_ITEMS)
    with pytest.raises(C.AdapterError, match="WP8-v2 items only"):
        C.build_batch("wp8-v2", frozen_results, WP8_TASKS, batch="x", manifest_path=manifest)
    r = {"item_id": "wp8v2-gate-dry-v03-t0870", "task_id": C.WP8_BASE_TASK, "seed": 22, "launch": 1}
    with pytest.raises(C.AdapterError, match="never with kind wp8"):
        C.run_id_for("wp8", r)


def test_wp8_errored_row_attempts_are_validated_and_listed(tmp_path):
    """Review M2: a kept attempt of an errored launch is validated and listed (not refused as an unknown directory)."""
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    (i,) = [n for n, r in enumerate(json.loads(results.read_text())["rows"]) if (r["item_id"], r["seed"]) == RETRIED]
    _edit_json(results, lambda d: d["rows"][i].update(errored=True))
    b = C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)
    assert [e["run_id"] for e in b.excluded] == ["wp8v2-coarse-dry-v04-t2150-s22-l1"] and len(b.records) == 2
    (attempt,) = b.attempts
    assert attempt["run_id"] == "wp8v2-coarse-dry-v04-t2150-s22-l1"
    _edit_json(results, lambda d: d["rows"][i].update(kept_attempt_dirs=[d["rows"][i]["evidence"] + "/x"]))
    with pytest.raises(C.AdapterError, match="is not a sibling <evidence>-attempt"):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)


def test_wp8_kept_attempt_must_be_a_launch_directory(tmp_path):
    """Review M3: a kept attempt is an existing directory with a job.json."""
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    rows = json.loads(results.read_text())["rows"]
    (attempt,) = [a for r in rows for a in r["kept_attempt_dirs"]]
    (Path(attempt) / "job.json").unlink()
    with pytest.raises(C.AdapterError, match="not an existing launch directory with a job.json"):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)
    shutil.rmtree(attempt)
    with pytest.raises(C.AdapterError, match="not an existing launch directory with a job.json"):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)


def test_wp8_launch_message_is_kind_correct(tmp_path):
    """Review M4: the WP8-v2 run_id carries the launch; the refusal of launch 2 says why it is refused all the same."""
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS)
    _edit_json(manifest, lambda d: d["runs"][0].update(launch=2, run_id=d["runs"][0]["run_id"][:-1] + "2"))
    _edit_json(results, lambda d: d["rows"][0].update(launch=2))
    with pytest.raises(C.AdapterError, match="WP8-v2 run_id carries the launch"):
        C.build_batch("wp8-v2", results, WP8_TASKS, batch="x", manifest_path=manifest)
    frozen, _ = wp8_batch(tmp_path / "frozen", WP8_ITEMS)
    _edit_json(frozen, lambda d: d["rows"][0].update(launch=2))
    with pytest.raises(C.AdapterError, match="the run_id scheme has one launch per item and seed"):
        C.build_batch("wp8", frozen, WP8_TASKS, batch="x")


@pytest.mark.parametrize("kind, items, run_id", [("wp8", WP8_ITEMS, "wp8-wp8-sweep-v03-s11"),
                                                 ("wp8-v2", WP8V2_ITEMS, "wp8v2-coarse-dry-v03-t0870-s22-l1")])
def test_wp8_run_id_colliding_with_a_dev_set_run_id_is_refused(tmp_path, monkeypatch, kind, items, run_id):
    """Review M5: no WP8 run_id may be a dev-set run_id (eval_v4/defaults/devset_run_ids.json)."""
    results, manifest = wp8_batch(tmp_path, items)
    monkeypatch.setattr(C.devset, "devset_run_ids", lambda root=None: ["s31-0000000000000000000a", run_id])
    with pytest.raises(C.AdapterError, match=f"run_id {run_id} is a dev-set run_id"):
        C.build_batch(kind, results, WP8_TASKS, batch="x", manifest_path=manifest if kind == "wp8-v2" else None)


def test_identity_check_compares_the_wp8_field_sources(tmp_path):
    """Review M6: the MANIFEST's field_sources (WP8: the scoring contract) must be the converter's."""
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    out = tmp_path / "adapted" / "v2"
    C.write_batch(C.build_batch("wp8-v2", results, WP8_TASKS, batch="v2", manifest_path=manifest), out,
                  converter=CONVERTER)
    assert C.identity_check(out, tasks=WP8_TASKS)["records"] == 3
    _edit_json(out / "MANIFEST.json",
               lambda d: d["field_sources"].update(scoring_contract=d["field_sources"]["scoring_contract"][:-1]))
    with pytest.raises(C.AdapterError, match="field_sources differ"):
        C.identity_check(out, tasks=WP8_TASKS)


def test_cli_wp8v2(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    monkeypatch.setattr(C, "task_infos", lambda root=None: WP8_TASKS)
    results, manifest = wp8_batch(tmp_path, WP8V2_ITEMS, retried=RETRIED)
    out_root = tmp_path / "adapted"
    assert main(["results", "--kind", "wp8-v2", "--results", str(results), "--batch", "v2-noman",
                 "--out-root", str(out_root)]) == 2
    assert main(["results", "--kind", "wp8-v2", "--results", str(results), "--evidence-manifest", str(manifest),
                 "--batch", "v2", "--out-root", str(out_root)]) == 0
    out = capsys.readouterr().out
    assert "records 3" in out and "not_converted_attempts 1" in out and "W8_" not in out
    assert main(["check", str(out_root / "v2")]) == 0


# ---- WP8: the real batches (Lane C's results and evidence manifest), built in memory only -------------------------

WP8_ROOT = Path("/mnt/cold/scenelab-isarc27/v4")
WP8_REAL = (("wp8", "wp8-sweep/speed", 40), ("wp8", "wp8-sweep/brake-cal", 12), ("wp8-v2", "wp8-v2/gate", 4),
            ("wp8-v2", "wp8-v2/brake-cal", 12), ("wp8-v2", "wp8-v2/grid", 100), ("wp8-v2", "wp8-v2/densify", 66))
WP8V2_MANIFEST = WP8_ROOT / "wp8-v2/export/evidence-manifest.json"


@pytest.mark.skipif(not WP8V2_MANIFEST.is_file(), reason="WP8 results not available")
def test_real_wp8_batches_convert_in_memory():
    assert sha(WP8V2_MANIFEST).startswith("b36ae097")
    assert sha(WP8_ROOT / "wp8-v2/export/evidence-files.SHA256SUMS").startswith("788f154f")
    tasks = C.task_infos()
    ids, attempts = [], []
    for kind, where, n in WP8_REAL:
        b = C.build_batch(kind, WP8_ROOT / where / "raw/results.json", tasks, batch="x",
                          manifest_path=WP8V2_MANIFEST if kind == "wp8-v2" else None)
        assert (len(b.records), b.rows, b.excluded) == (n, n, [])
        assert {(c.record["task_id"], c.record["capability"], c.record["task_kind"], c.experiment)
                for c in b.records} == {(C.WP8_BASE_TASK, tasks[C.WP8_BASE_TASK].capability,
                                         tasks[C.WP8_BASE_TASK].task_kind, "site")}
        assert all("attempt" not in c.record["executions"][0]["evidence_dir"] for c in b.records)
        assert all(c.run_id.startswith("wp8v2-" if kind == "wp8-v2" else "wp8-wp8-") for c in b.records)
        ids += [c.run_id for c in b.records]
        attempts += [(where, a["run_id"]) for a in b.attempts]
    assert len(ids) == len(set(ids)) == 52 + 182 and not set(ids) & set(devset.devset_run_ids())
    assert attempts == [("wp8-v2/grid", "wp8v2-coarse-dry-v04-t2150-s22-l1")]  # the one infra retry
    assert len(list((WP8_ROOT / "wp8-v2/grid/raw").rglob("job.json"))) == 101  # 100 runs + the kept attempt
    manifest_ids = {r["run_id"] for r in json.loads(WP8V2_MANIFEST.read_text())["runs"]}
    assert manifest_ids == {i for i in ids if i.startswith("wp8v2-")}
