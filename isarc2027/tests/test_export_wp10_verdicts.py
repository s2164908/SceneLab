import hashlib
import json
from pathlib import Path

import pytest

import analysis.export_wp10_verdicts as ex
from study.wp10 import sample_pages as sampler

REAL_EVAL = Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0")
PARENT_TASKS = ("i27-s2-w1", "s31-c2")
SUPERSEDED = {"s31-old": "s31-a"}
NO_EPISODE = "no_episode"  # marker in a run's spec: the scored execution's evidence has no episode file


def _write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def _record(run_id, task_id, cap, status, execs, selection=None, exec_passed=None):
    """A run record; every execution's verification passes iff ``exec_passed`` (default: status is passed)."""
    ok = (status == "passed") if exec_passed is None else exec_passed
    cands = []
    for cid, _ in execs:
        if cid not in [c["candidate_id"] for c in cands]:
            cands.append({"candidate_id": cid, "round": len(cands), "parent_id": None})
    return {
        "run_id": run_id, "task_id": task_id, "capability": cap, "status": status, "seed": 11,
        "outcome_code": "X", "candidates": cands,
        "executions": [
            {"candidate_id": c, "purpose": p,
             "verification": {"predicates": {"p": ok}, "compile_fidelity": True, "error": None}}
            for c, p in execs
        ],
        "selection": None if selection is None else {"candidate_id": execs[selection][0], "execution_index": selection},
    }


# run_id -> (matrix, record, eval result or None[, NO_EPISODE]);
# eval result = (role, index, overall, v3 passed, layers, label)
def _runs():
    return {
        "s31-a": ("stage31", _record("s31-a", "s31-c1", 1, "passed", [("c0", "hazard"), ("c0", "replay")], 0),
                  ("selected", 0, "pass", True, [], "STOP")),
        "s31-b": ("stage31", _record("s31-b", "s31-c5", 5, "passed",
                                     [("c0", "hazard"), ("c1", "hazard"), ("c1", "replay")], 1),
                  ("selected", 1, "fail", True, ["safety", "scene", "safety"], "SLOW")),
        "s31-c": ("stage31", _record("s31-c", "s31-c8", 8, "failed", [("c0", "hazard")]),
                  ("gen0", 0, "pass", False, ["execution"], None)),
        "s31-d": ("stage31", _record("s31-d", "s31-c2", 2, "failed", []), None),
        "s31-e": ("site", _record("s31-e", "i27-s2-w1", 4, "failed", [("c0", "hazard"), ("c1", "hazard")]),
                  ("final", 1, "n/a", False, [], None)),
        "s31-f": ("site", _record("s31-f", "i27-s5-w1", 4, "failed", [("c0", "hazard")]),
                  ("gen0", 0, "fail", False, [], "CONTINUE")),
        "s31-g": ("site", _record("s31-g", "i27-s8-w1", 4, "failed", [("c0", "hazard"), ("c1", "hazard")]),
                  ("final", 1, "n/a", False, [], None), NO_EPISODE),
    }


def _eval_doc(run_id, task_id, role, index, overall, v3_passed, layers, label, status, evidence):
    return {
        "schema": "eval_v4/run/v1", "eval_v4_version": "1.0.0", "run_id": run_id, "task_id": task_id,
        "execution": {"role": role, "index": index, "evidence_dir": str(evidence)},
        "overall": overall, "layers": {"scene": "pass", "execution": "pass", "safety": "n/a"},
        "summary": {"counted_separately": False, "needs_review": False},
        "adjudication": {
            "status": "x", "verify_v3": {"passed": v3_passed, "run_status": status},
            "disagreement": [{"layer": k, "eval_v4": overall} for k in layers],
        },
        "safety": {"behavior_observed": label},
    }


def _evidence(path, episode=True):
    path.mkdir(parents=True, exist_ok=True)
    (path / "job.json").write_text("{}")
    if episode:
        (path / ex.EPISODE_FILE).parent.mkdir(parents=True, exist_ok=True)
        (path / ex.EPISODE_FILE).write_text("frame,t\n")
    return str(path)


def _parent_evidence(root, task, seed):
    return root / "raw-parents" / f"parent__{task}" / f"s{seed}-l1"


def _parents(root, tasks=PARENT_TASKS, errored=(("s31-c2", 11),), no_episode=()):
    """parents_results.json / parents_items.json for tasks x 5 seeds; (task, seed) in ``errored`` errored, in
    ``no_episode`` without an episode file. Seed 22 fails verify_v3, the others pass."""
    items, rows = [], []
    for task in tasks:
        item_id = f"parent__{task}"
        launches = []
        for seed in ex.PARENT_SEED_ORDER:
            bad = (task, seed) in errored
            launches.append({
                "item_id": item_id, "task_id": task, "seed": seed, "launch": 1, "errored": bad,
                "passed": None if bad else (seed != 22), "failed_predicates": [] if (bad or seed != 22) else ["p"],
                "error": None, "compile_fidelity": True,
                "evidence": _evidence(_parent_evidence(root, task, seed), (task, seed) not in no_episode),
            })
        counted = [r for r in launches if not r["errored"]]
        items.append({
            "item_id": item_id, "task_id": task, "seeds": list(ex.PARENT_SEED_ORDER), "launches": 5,
            "errored": 5 - len(counted), "verdict_launches": len(counted),
            "passes": sum(r["passed"] for r in counted), "superseded": [], "status": "completed",
            "majority_pass": True,
        })
        rows += launches
    _write(root / "parents_results.json", {"items": items, "rows": rows})
    _write(root / "parents_items.json", {"items": [{"item_id": i["item_id"], "task_id": i["task_id"]} for i in items]})
    return root / "parents_results.json", root / "parents_items.json"


def parent_run_id(task, seed):
    """Lane D's adapter format."""
    return f"wp1-parent-{task}-s{seed}"


def _build(tmp_path, *, runs=None, parents=False, mutate=None, unscored=("s31-d",), parent_tasks=PARENT_TASKS,
           parent_seeds=None, parent_errored=(("s31-c2", 11),)):
    runs = _runs() if runs is None else runs
    data = tmp_path / "data"
    raw = tmp_path / "raw"
    cells = {"stage31": [], "site": []}
    for run_id, (matrix, record, *rest) in runs.items():
        no_episode = NO_EPISODE in rest
        for i, execution in enumerate(record["executions"]):
            execution["evidence_dir"] = _evidence(raw / run_id / f"execution-{i}", not no_episode)
        _write(data / matrix / "records" / f"{run_id}.json", record)
        cells[matrix].append({
            "key": f"{matrix}/{run_id}", "capability": record["capability"],
            "record": f"/x/runs/{run_id}/record.json",
            "verdict": "pass" if record["status"] == "passed" else "fail",
        })
    _write(data / "stage31" / "records" / "s31-old.json", _record("s31-old", "s31-c1", 1, "failed", []))
    for matrix, cs in cells.items():
        _write(data / matrix / "readout.json", {"cells": cs})
    ev = tmp_path / "eval"
    files = {}
    for run_id, (_, record, result, *_) in runs.items():
        if result is None:
            continue
        role, index, overall, v3, layers, label = result
        evidence = record["executions"][index]["evidence_dir"]
        files[f"{run_id}__{role}__{index}.json"] = _eval_doc(
            run_id, record["task_id"], role, index, overall, v3, layers, label, record["status"], evidence)
        if role != "gen0":
            files[f"{run_id}__gen0__0.json"] = _eval_doc(
                run_id, record["task_id"], "gen0", 0, "fail", v3, [] if not v3 else ["scene"], None,
                record["status"], record["executions"][0]["evidence_dir"])
    pr, pi = _parents(tmp_path, parent_tasks, errored=parent_errored)
    if parents:
        seeds = parent_seeds or {t: (22 if t == "s31-c2" else 11) for t in parent_tasks}
        for task in parent_tasks:
            seed = seeds[task]
            rid = parent_run_id(task, seed)
            files[f"{rid}__gen0__0.json"] = _eval_doc(
                rid, task, "gen0", 0, "fail" if seed == 22 else "pass", seed != 22, [], "STOP", None,
                _parent_evidence(tmp_path, task, seed))
    if mutate:
        mutate(files)
    listed = []
    for name, doc in sorted(files.items()):
        _write(ev / "runs" / name, doc)
        listed.append({"file": f"runs/{name}",
                       "sha256": hashlib.sha256((ev / "runs" / name).read_bytes()).hexdigest()})
    _write(ev / "run_manifest.json", {
        "eval_v4_version": "1.0.0", "files": listed,
        "unscored_records": [{"run_id": r, "reason": "no scored execution"} for r in unscored]
        + [{"run_id": "s31-old", "reason": "superseded"}],
    })
    return data, ev, pr, pi


def _export(tmp_path, built, out="out/v.json", **kw):
    data, ev, pr, pi = built
    args = {
        "eval_v4_dir": ev, "data_dir": data, "parents_results": pr, "parents_items": pi, "results_sha256": None,
        "items_sha256": None, "superseded": SUPERSEDED, "expected_old_runs": len(_runs()),
        "parent_tasks": PARENT_TASKS,
    }
    if "parents_eval_v4_dir" not in kw:
        args["partial"] = True
    args.update(kw)
    return ex.export(tmp_path / out, **args)


def test_partial_rows_and_sidecar(tmp_path):
    result = _export(tmp_path, _build(tmp_path))
    data = (tmp_path / "out/v.json").read_bytes()
    verdicts = sampler.parse_verdicts(sampler.parse_json(data))
    assert verdicts.wp1_parent_verify_v3_source is None
    assert verdicts.eval_v4_json_dir == str((tmp_path / "eval" / "runs").resolve())
    rows = {r.run_id: r for r in verdicts.rows}
    assert [r.run_id for r in verdicts.rows] == sorted(rows)  # population, then run_id
    assert "s31-old" not in rows
    a, b, c, d, e, f, g = (rows[k] for k in ("s31-a", "s31-b", "s31-c", "s31-d", "s31-e", "s31-f", "s31-g"))
    assert (a.verify_v3_verdict, a.eval_v4_overall, a.eval_v4_disagreement_layer, a.telemetry_behaviour_label) == (
        "pass", "pass", None, "STOP")
    assert (b.eval_v4_overall, b.eval_v4_disagreement_layer) == ("fail", ("scene", "safety"))  # P, canonical order
    assert (c.verify_v3_verdict, c.eval_v4_overall, c.eval_v4_disagreement_layer) == ("fail", "pass", ("execution",))
    assert (d.verify_v3_verdict, d.eval_v4_overall, d.eval_v4_json_sha256) == (None, "no_recorded_execution", None)
    assert (e.verify_v3_verdict, e.eval_v4_overall, e.telemetry_behaviour_label) == ("fail", "not_evaluable", None)
    assert e.eval_v4_json_sha256 == hashlib.sha256(
        (tmp_path / "eval/runs/s31-e__final__1.json").read_bytes()).hexdigest()
    assert f.eval_v4_overall == "fail" and f.eval_v4_disagreement_layer is None
    # no episode file in the scored execution: no recorded execution, although eval_v4 has a JSON
    assert (g.verify_v3_verdict, g.eval_v4_overall, g.eval_v4_json_sha256) == (None, "no_recorded_execution", None)
    assert result["sha256"] == hashlib.sha256(data).hexdigest()
    assert result["verify_v3_reading"] == "run_status"
    assert result["counts"]["old_run"] == {
        "rows": 7, "population": 4, "disagreement_P": 1, "disagreement_N": 1, "agree": 2, "not_evaluable": 1,
        "no_recorded_execution": 2, "site_runs_in_population": 1, "verify_v3_readings_differ": 0,
    }
    pending = json.loads((tmp_path / "out/v.parents_pending.json").read_text())
    assert pending["schema"] == ex.PENDING_SCHEMA and pending["status"].startswith("INCOMPLETE")
    assert pending["verdicts_file"] == {"filename": "v.json", "sha256": result["sha256"]}
    assert [(r["task_id"], r["seed"], r["verify_v3_verdict"]) for r in pending["rows"]] == [
        ("i27-s2-w1", 11, "pass"), ("s31-c2", 22, "fail")]  # s31-c2 seed 11 errored: D1 takes 22


def test_relative_eval_dir_written_absolute(tmp_path, monkeypatch):
    built = _build(tmp_path)
    monkeypatch.chdir(tmp_path)
    _export(tmp_path, built, eval_v4_dir=Path("eval"))
    doc = json.loads((tmp_path / "out/v.json").read_text())
    assert doc["eval_v4_json_dir"] == str((tmp_path / "eval" / "runs").resolve())
    assert Path(doc["eval_v4_json_dir"]).is_absolute()


def test_no_episode_refuses_evaluated_json(tmp_path):
    def mutate(files):
        files["s31-g__final__1.json"]["overall"] = "fail"
    with pytest.raises(ex.ExportError, match="no episode file"):
        _export(tmp_path, _build(tmp_path, mutate=mutate))


def test_missing_evidence_directory_refused(tmp_path):
    built = _build(tmp_path)
    (tmp_path / "raw/s31-a/execution-0/job.json").unlink()
    (tmp_path / "raw/s31-a/execution-0" / ex.EPISODE_FILE).unlink()
    (tmp_path / "raw/s31-a/execution-0/telemetry").rmdir()
    (tmp_path / "raw/s31-a/execution-0").rmdir()
    with pytest.raises(ex.ExportError, match="does not exist"):
        _export(tmp_path, built)


def _c04_runs():
    """The c04/O1/22 shape: status failed, a selection, the selected execution verified as passed."""
    runs = _runs()
    runs["s31-h"] = ("stage31", _record("s31-h", "s31-c4", 4, "failed", [("c0", "hazard"), ("c0", "replay")], 0,
                                        exec_passed=True),
                     ("selected", 0, "fail", False, [], None))
    return runs


def test_verify_v3_reading_switch(tmp_path, monkeypatch):
    built = _build(tmp_path, runs=_c04_runs())
    result = _export(tmp_path, built, out="status/v.json", expected_old_runs=8)
    rows = {r["run_id"]: r for r in json.loads((tmp_path / "status/v.json").read_text())["rows"]}
    assert (rows["s31-h"]["verify_v3_verdict"], rows["s31-h"]["eval_v4_disagreement_layer"]) == ("fail", None)
    assert result["counts"]["old_run"]["verify_v3_readings_differ"] == 1
    # the one switch: the compared execution's verdict (WP3 section 2); eval_v4's adjudication (status) is still
    # checked, the disagreement layer of the run where the readings differ is null
    monkeypatch.setattr(ex, "VERIFY_V3_READING", "compared_execution")
    result = _export(tmp_path, built, out="execution/v.json", expected_old_runs=8)
    data = (tmp_path / "execution/v.json").read_bytes()
    sampler.parse_verdicts(sampler.parse_json(data))
    rows = {r["run_id"]: r for r in json.loads(data)["rows"]}
    assert (rows["s31-h"]["verify_v3_verdict"], rows["s31-h"]["eval_v4_disagreement_layer"]) == ("pass", None)
    assert result["verify_v3_reading"] == "compared_execution"
    assert result["counts"]["old_run"]["disagreement_P"] == 2
    monkeypatch.setattr(ex, "VERIFY_V3_READING", "other")
    with pytest.raises(ex.ExportError, match="reading"):
        _export(tmp_path, built, out="other/v.json", expected_old_runs=8)


def test_deterministic(tmp_path):
    built = _build(tmp_path)
    _export(tmp_path, built, out="one/v.json")
    _export(tmp_path, built, out="two/v.json")
    assert (tmp_path / "one/v.json").read_bytes() == (tmp_path / "two/v.json").read_bytes()


def test_final_with_parents(tmp_path):
    built = _build(tmp_path, parents=True)
    result = _export(tmp_path, built, parents_eval_v4_dir=built[1])
    verdicts = sampler.parse_verdicts(sampler.parse_json((tmp_path / "out/v.json").read_bytes()))
    parents = [r for r in verdicts.rows if r.population == "wp1_parent"]
    # run_id from the matched eval_v4 JSON, in Lane D's format wp1-parent-<task_id>-s<seed>
    assert [(r.run_id, r.verify_v3_verdict, r.eval_v4_overall) for r in parents] == [
        ("wp1-parent-i27-s2-w1-s11", "pass", "pass"), ("wp1-parent-s31-c2-s22", "fail", "fail")]
    assert verdicts.wp1_parent_verify_v3_source == {
        "filename": ex.PARENTS_RESULTS, "sha256": hashlib.sha256(built[2].read_bytes()).hexdigest()}
    assert result["final"] and result["counts"]["wp1_parent"]["rows"] == 2
    assert not (tmp_path / "out/v.parents_pending.json").exists()


def test_parent_matched_by_exact_evidence_dir(tmp_path):
    def mutate(files):  # the adapter records a subdirectory of the launch directory: refused
        doc = files[f"{parent_run_id('s31-c2', 22)}__gen0__0.json"]
        doc["execution"]["evidence_dir"] += "/telemetry"
    built = _build(tmp_path, parents=True, mutate=mutate)
    with pytest.raises(ex.ExportError, match="0 eval_v4 results with execution.evidence_dir"):
        _export(tmp_path, built, parents_eval_v4_dir=built[1])


def test_parent_seed_fallback(tmp_path):
    pr, pi = _parents(tmp_path, errored=(("s31-c2", 11), ("s31-c2", 22)), no_episode=(("i27-s2-w1", 11),))
    choices, _ = ex.parent_choices(pr, pi, results_sha256=None, items_sha256=None)
    assert {c.task_id: c.seed for c in choices} == {"i27-s2-w1": 22, "s31-c2": 33}


def test_final_refuses_missing_parent_result(tmp_path):
    built = _build(tmp_path)  # no parent JSON in the eval directory
    with pytest.raises(ex.ExportError, match="eval_v4 results with execution.evidence_dir"):
        _export(tmp_path, built, parents_eval_v4_dir=built[1])
    assert not (tmp_path / "out/v.json").exists()


def test_final_refuses_other_parents_dir(tmp_path):
    built = _build(tmp_path, parents=True)
    with pytest.raises(ex.ExportError, match="one eval_v4_json_dir"):
        _export(tmp_path, built, parents_eval_v4_dir=tmp_path / "elsewhere")


def test_refuses_without_parents_or_partial(tmp_path):
    with pytest.raises(ex.ExportError, match="--partial"):
        _export(tmp_path, _build(tmp_path), partial=False)


def test_refuses_existing_output(tmp_path):
    built = _build(tmp_path)
    (tmp_path / "out").mkdir()
    (tmp_path / "out/v.json").write_text("x")
    with pytest.raises(ex.ExportError, match="never overwritten"):
        _export(tmp_path, built)
    assert (tmp_path / "out/v.json").read_text() == "x"


def test_refuses_row_count(tmp_path):
    with pytest.raises(ex.ExportError, match="expected 108 old_run rows"):
        _export(tmp_path, _build(tmp_path), expected_old_runs=108)


def test_refuses_parent_count():
    rows = [ex.Row("p1", "wp1_parent", "i27-s2-w1", "pass", "pass", "a" * 64, None, None)]
    with pytest.raises(ex.ExportError, match="one for each"):
        ex.check_rows(rows, final=True, expected_old_runs=0)


def test_refuses_sha_not_in_manifest(tmp_path):
    built = _build(tmp_path)
    (built[1] / "runs" / "s31-a__selected__0.json").write_text("{}\n")
    with pytest.raises(ex.ExportError, match="not the run manifest's"):
        _export(tmp_path, built)


def test_refuses_infeasible_na(tmp_path):
    def mutate(files):
        files["s31-e__final__1.json"]["summary"]["counted_separately"] = True
    with pytest.raises(ex.ExportError, match="infeasible"):
        _export(tmp_path, _build(tmp_path, mutate=mutate))


def test_refuses_unknown_overall(tmp_path):
    def mutate(files):
        files["s31-a__selected__0.json"]["overall"] = "infeasible_for_robot"
    with pytest.raises(ex.ExportError, match="overall"):
        _export(tmp_path, _build(tmp_path, mutate=mutate))


@pytest.mark.parametrize("name,layers", [("s31-a__selected__0.json", ["scene"]), ("s31-b__selected__1.json", [])])
def test_refuses_layers_that_do_not_fit(tmp_path, name, layers):
    def mutate(files):
        files[name]["adjudication"]["disagreement"] = [{"layer": k} for k in layers]
    with pytest.raises(ex.ExportError, match="adjudication.disagreement"):
        _export(tmp_path, _build(tmp_path, mutate=mutate))


def test_refuses_other_verify_v3_reading(tmp_path):
    def mutate(files):
        files["s31-a__selected__0.json"]["adjudication"]["verify_v3"]["run_status"] = "failed"
    with pytest.raises(ex.ExportError, match="run_status"):
        _export(tmp_path, _build(tmp_path, mutate=mutate))


def test_refuses_missing_scored_json(tmp_path):
    def mutate(files):
        del files["s31-f__gen0__0.json"]
    with pytest.raises(ex.ExportError, match="no eval_v4 result"):
        _export(tmp_path, _build(tmp_path, mutate=mutate))


def test_refuses_no_execution_not_unscored(tmp_path):
    with pytest.raises(ex.ExportError, match="unscored_records"):
        _export(tmp_path, _build(tmp_path, unscored=()))


def test_refuses_other_uncounted_record(tmp_path):
    with pytest.raises(ex.ExportError, match="D9"):
        _export(tmp_path, _build(tmp_path), superseded={})


def test_scored_execution_roles():
    runs = _runs()
    assert ex.scored_execution(runs["s31-a"][1]) == ("selected", 0)
    assert ex.scored_execution(runs["s31-b"][1]) == ("selected", 1)
    assert ex.scored_execution(runs["s31-c"][1]) == ("gen0", 0)
    assert ex.scored_execution(runs["s31-d"][1]) is None
    assert ex.scored_execution(runs["s31-e"][1]) == ("final", 1)


def _renders(rows):
    """A minimal renders file (D's layout) for the given (run_id, task_id, population, has_execution)."""
    out = []
    for run_id, task_id, population, executed in rows:
        row = {"run_id": run_id, "task_id": task_id, "run_seed": 11, "population": population,
               "execution_role": "gen0" if executed else None}
        row.update(dict.fromkeys(sampler.EXECUTION_KEYS))
        if executed:
            row.update({"anchor_rule": "midpoint", "episode_start_s": 0.0, "episode_end_s": 10.0,
                        "hazard_distances_m": dict.fromkeys(sampler.HAZARD_ORDER), "render_status": "render_failed"})
        out.append(row)
    return sampler.parse_renders({"schema": sampler.RENDERS_SCHEMA, "rows": out})


def _runs_108():
    """108 old runs with the real split (81 stage31, 27 site), every kind represented."""
    runs = {}
    for i in range(108):
        rid = f"s31-r{i:03d}"
        site = i < 27
        task = ("i27-s2-w1", "i27-s5-w1", "i27-s8-w1")[i % 3] if site else f"s31-c{i % 9 + 1}"
        matrix = "site" if site else "stage31"
        if i % 10 == 0:
            runs[rid] = (matrix, _record(rid, task, 1, "failed", []), None)
        elif i % 10 == 5:
            runs[rid] = (matrix, _record(rid, task, 1, "failed", [("c0", "hazard"), ("c1", "hazard")]),
                         ("final", 1, "n/a", False, [], None), NO_EPISODE)
        elif i % 3 == 0:
            runs[rid] = (matrix, _record(rid, task, 1, "passed", [("c0", "hazard")], 0),
                         ("selected", 0, "fail", True, ["scene"], "STOP"))
        elif i % 3 == 1:
            runs[rid] = (matrix, _record(rid, task, 1, "passed", [("c0", "hazard")], 0),
                         ("selected", 0, "pass", True, [], "SLOW"))
        else:
            runs[rid] = (matrix, _record(rid, task, 1, "failed", [("c0", "hazard")]),
                         ("gen0", 0, "pass", False, ["execution"], None))
    return runs


def test_final_with_real_constants_passes_sampler_join(tmp_path):
    """108 old_run rows and one wp1_parent row for each of the 8 real base tasks (synthetic parent JSON, Lane D's
    run_id format) pass the sampler's join with its row-count check on; the partial file does not."""
    runs = _runs_108()
    unscored = tuple(r for r, v in runs.items() if v[2] is None)
    seeds = {t: 11 for t in sampler.PARENT_TASKS}
    built = _build(tmp_path, runs=runs, parents=True, unscored=unscored, parent_tasks=sampler.PARENT_TASKS,
                   parent_seeds=seeds, parent_errored=())
    data, ev, pr, pi = built
    common = {"eval_v4_dir": ev, "data_dir": data, "parents_results": pr, "parents_items": pi,
              "results_sha256": None, "items_sha256": None, "superseded": {"s31-old": "s31-r001"}}
    result = ex.export(tmp_path / "final.json", parents_eval_v4_dir=ev, **common)  # real 108 / 8 constants
    verdicts = sampler.parse_verdicts(sampler.parse_json((tmp_path / "final.json").read_bytes()))
    assert result["counts"]["old_run"]["rows"] == 108 and result["counts"]["wp1_parent"]["rows"] == 8
    parent_ids = {r.run_id for r in verdicts.rows if r.population == "wp1_parent"}
    assert parent_ids == {parent_run_id(t, 11) for t in sampler.PARENT_TASKS}
    task_of = {k: v[1]["task_id"] for k, v in runs.items()}
    task_of.update({parent_run_id(t, 11): t for t in sampler.PARENT_TASKS})
    rows = [(r.run_id, task_of[r.run_id], r.population, r.eval_v4_overall != "no_recorded_execution")
            for r in verdicts.rows]
    table = sampler.join(_renders(rows), verdicts, check_population=True)
    assert len(table.rows) == 116
    ex.export(tmp_path / "p" / "partial.json", partial=True, **common)
    partial = sampler.parse_verdicts(sampler.parse_json((tmp_path / "p" / "partial.json").read_bytes()))
    with pytest.raises(sampler.CandidateTableError, match="do not list the same runs"):
        sampler.join(_renders(rows), partial, check_population=True)
    old_only = _renders([x for x in rows if x[2] == "old_run"])
    with pytest.raises(sampler.CandidateTableError, match="wp1_parent rows must be one run"):
        sampler.join(old_only, partial, check_population=True)
    with pytest.raises(ex.ExportError, match="one for each"):
        ex.export(tmp_path / "seven.json", parents_eval_v4_dir=ev, parent_tasks=sampler.PARENT_TASKS[:7], **common)


def test_real_parents_choice_and_pins():
    choices, source = ex.parent_choices(ex.REPO_ROOT / ex.PARENTS_RESULTS, ex.REPO_ROOT / ex.PARENTS_ITEMS)
    assert [c.task_id for c in choices] == sorted(sampler.PARENT_TASKS)
    assert {c.seed for c in choices} == {11}
    assert source == {"filename": ex.PARENTS_RESULTS, "sha256": ex.PARENTS_RESULTS_SHA256}


@pytest.mark.skipif(not (REAL_EVAL / "run_manifest.json").is_file(), reason="eval_v4 v1.0 dev output not present")
def test_real_old_run_part(tmp_path):
    result = ex.export(tmp_path / "v.json", partial=True)
    verdicts = sampler.parse_verdicts(sampler.parse_json((tmp_path / "v.json").read_bytes()))
    assert len(verdicts.rows) == 108 and "s31-98bb59b6ab8422b52a85" not in {r.run_id for r in verdicts.rows}
    old = result["counts"]["old_run"]
    assert (old["rows"], old["not_evaluable"], old["no_recorded_execution"]) == (108, 0, 14)
    assert old["verify_v3_readings_differ"] == 1  # s31-1e0501491c8707e44ed3; run status (R195, D2)
    assert old["population"] == 94 == old["disagreement_P"] + old["disagreement_N"] + old["agree"]
    no_exec = {r.run_id for r in verdicts.rows if r.eval_v4_overall == "no_recorded_execution"}
    assert {"s31-336973fa31b7e44e0260", "s31-46876f47c15e01474435", "s31-e456244058105ccee796"} <= no_exec
    with pytest.raises(ex.ExportError, match="--partial"):
        ex.export(tmp_path / "w.json")


# ---- an eval_v4 directory made of parts (Lane D's wp10/v1.0: stage31/ and site/, RUNS.SHA256SUMS at the top)


def _site_part(name):
    return name.startswith(("s31-e", "s31-f", "s31-g", "wp1-parent-i27"))


def _split(tmp_path, ev, *, sums=True, unscored_in=None, mutate_sums=None, copy_to_both=()):
    """The single output ``ev`` split into tmp_path/parts/{stage31,site}; returns the top folder."""
    top = tmp_path / "parts"
    manifest = json.loads((ev / "run_manifest.json").read_text())
    unscored_in = unscored_in or {}
    lines = []
    for part in ("stage31", "site"):
        files = [f for f in manifest["files"] if (_site_part(f["file"][5:]) == (part == "site"))
                 or f["file"][5:] in copy_to_both]
        for f in files:
            dest = top / part / f["file"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ev / f["file"]).read_bytes())
            lines.append(f"{f['sha256']}  ./{part}/{f['file']}")
        unscored = [u for u in manifest["unscored_records"] if unscored_in.get(u["run_id"], "stage31") == part]
        _write(top / part / "run_manifest.json", {**manifest, "files": files, "unscored_records": unscored})
    if mutate_sums:
        lines = mutate_sums(lines)
    if sums:
        (top / "RUNS.SHA256SUMS").write_text("\n".join(sorted(lines, key=lambda x: x[66:])) + "\n")
    return top


def test_parts_final_equals_single_output(tmp_path):
    built = _build(tmp_path, parents=True)
    top = _split(tmp_path, built[1], unscored_in={"s31-d": "site"})  # unscored_records from every part
    _export(tmp_path, built, out="single/v.json", parents_eval_v4_dir=built[1])
    result = _export(tmp_path, built, out="parts/v.json", eval_v4_dir=top, parents_eval_v4_dir=top)
    single = json.loads((tmp_path / "single/v.json").read_text())
    parts = json.loads((tmp_path / "parts/v.json").read_text())
    sampler.parse_verdicts(sampler.parse_json((tmp_path / "parts/v.json").read_bytes()))
    assert parts["eval_v4_json_dir"] == str(top.resolve())  # the top folder, absolute
    assert single["eval_v4_json_dir"] == str((built[1] / "runs").resolve())
    assert parts["rows"] == single["rows"] and parts["wp1_parent_verify_v3_source"] == single[
        "wp1_parent_verify_v3_source"]
    assert result["counts"]["wp1_parent"]["rows"] == 2


def test_parts_without_sums(tmp_path):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1], sums=False)
    assert _export(tmp_path, built, eval_v4_dir=top)["counts"]["old_run"]["rows"] == len(_runs())


@pytest.mark.parametrize("copy", ["s31-a__selected__0.json", "s31-e__gen0__0.json"])
def test_parts_refuse_a_file_in_two_parts(tmp_path, copy):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1], copy_to_both=(copy,))
    with pytest.raises(ex.ExportError, match="appears in two parts"):
        _export(tmp_path, built, eval_v4_dir=top)


def test_parts_refuse_a_run_split_over_parts(tmp_path):
    """s31-e's gen0 file in the stage31 part, its final file in the site part."""
    built = _build(tmp_path)
    top = _split(tmp_path, built[1], sums=False)
    name = "s31-e__gen0__0.json"
    site, stage = (json.loads((top / p / "run_manifest.json").read_text()) for p in ("site", "stage31"))
    stage["files"] += [f for f in site["files"] if f["file"] == f"runs/{name}"]
    site["files"] = [f for f in site["files"] if f["file"] != f"runs/{name}"]
    _write(top / "site/run_manifest.json", site)
    _write(top / "stage31/run_manifest.json", stage)
    (top / "site/runs" / name).rename(top / "stage31/runs" / name)
    with pytest.raises(ex.ExportError, match="appears in two parts"):
        _export(tmp_path, built, eval_v4_dir=top)


def test_parts_refuse_unscored_and_scored_in_two_parts(tmp_path):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1])
    m = json.loads((top / "site/run_manifest.json").read_text())
    m["unscored_records"].append({"run_id": "s31-a", "reason": "x"})
    _write(top / "site/run_manifest.json", m)
    with pytest.raises(ex.ExportError, match="unscored in one part and scored in another"):
        _export(tmp_path, built, eval_v4_dir=top)


@pytest.mark.parametrize("change,match", [
    (lambda lines: [("0" * 64) + x[64:] if "s31-a__selected" in x else x for x in lines], "its run manifest"),
    (lambda lines: [x for x in lines if "s31-b__selected" not in x], "not listed"),
    (lambda lines: lines + ["a" * 64 + "  ./site/runs/ghost.json"], "not a part's file"),
    (lambda lines: lines + [lines[0]], "listed twice"),
    (lambda lines: lines + ["garbage"], "not '<sha256>  <path>'"),
])
def test_parts_sums_checked(tmp_path, change, match):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1], mutate_sums=change)
    with pytest.raises(ex.ExportError, match=match):
        _export(tmp_path, built, eval_v4_dir=top)


def test_parts_refuse_changed_bytes(tmp_path):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1])
    (top / "stage31/runs/s31-a__selected__0.json").write_text("{}\n")
    with pytest.raises(ex.ExportError, match="sha256"):
        _export(tmp_path, built, eval_v4_dir=top)


def test_parts_refuse_a_subfolder_that_is_not_an_output(tmp_path):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1])
    (top / "notes").mkdir()
    with pytest.raises(ex.ExportError, match="without run_manifest.json"):
        _export(tmp_path, built, eval_v4_dir=top)


def test_parts_refuse_different_sources(tmp_path):
    built = _build(tmp_path)
    top = _split(tmp_path, built[1], sums=False)
    m = json.loads((top / "site/run_manifest.json").read_text())
    m["eval_v4_source_sha256"] = "b" * 64
    _write(top / "site/run_manifest.json", m)
    with pytest.raises(ex.ExportError, match="different eval_v4 sources"):
        _export(tmp_path, built, eval_v4_dir=top)


REAL_WP10 = Path("/mnt/cold/scenelab-isarc27/eval_v4/wp10/v1.0")


@pytest.mark.skipif(not (REAL_WP10 / "RUNS.SHA256SUMS").is_file(), reason="Lane D's WP10 eval_v4 run not present")
def test_real_final_file(tmp_path):
    """The final file from Lane D's WP10 eval_v4 run (stage31/ and site/), and the sampler's join with the row-count
    check on a renders file with the same runs (synthetic: no verdict, no sealed key)."""
    result = ex.export(tmp_path / "v.json", eval_v4_dir=REAL_WP10, parents_eval_v4_dir=REAL_WP10)
    data = (tmp_path / "v.json").read_bytes()
    verdicts = sampler.parse_verdicts(sampler.parse_json(data))
    assert verdicts.eval_v4_json_dir == str(REAL_WP10)
    assert verdicts.wp1_parent_verify_v3_source == {"filename": ex.PARENTS_RESULTS, "sha256": ex.PARENTS_RESULTS_SHA256}
    c = result["counts"]
    assert (c["old_run"]["rows"], c["old_run"]["not_evaluable"], c["old_run"]["no_recorded_execution"]) == (108, 0, 14)
    assert c["wp1_parent"]["rows"] == 8 and c["wp1_parent"]["no_recorded_execution"] == 0
    task_of = {r["run_id"]: r["task_id"] for r in ex.official_old_runs()}
    task_of.update({f"wp1-parent-{t}-s11": t for t in sampler.PARENT_TASKS})
    renders = _renders([(r.run_id, task_of[r.run_id], r.population, r.eval_v4_overall != "no_recorded_execution")
                        for r in verdicts.rows])
    assert len(sampler.join(renders, verdicts, check_population=True).rows) == 116
