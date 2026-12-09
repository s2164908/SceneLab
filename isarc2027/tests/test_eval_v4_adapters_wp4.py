"""tools/eval_v4_adapters/wp4.py: WP4 rebuild launches (Lane E, wp4-before / wp4-after) -> v3-form records of the dev
run_id + eval_v4 run indices, one per (round, experiment). Synthetic phase directories and a synthetic dev-set data root
(verdict values here are made up); the published batches are checked byte for byte when they are on this machine."""

import csv
import dataclasses
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from eval_v4 import adjudicate as A
from eval_v4 import devset, runner
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp4 as W
from tools.eval_v4_adapters.__main__ import main

CONVERTER = {"commit": "0" * 40, "dirty": False}
CSV_COLUMNS = ["run_id", "round", "attempt", "source", "capability", "group", "humanoid", "task_id", "candidate_id",
               "started_at", "ended_at", "status", "counted", "exclusion", "passed", "verdict_match", "outcome_code",
               "outcome_matches_archive", "false_predicates", "predicates_differing", "safety_violation",
               "control_passed", "error_present", "suite_failure", "suite_rc", "incomplete_reason", "scene_sha256",
               "control_scene_sha256", "spec_sha256", "trajectory_sha256", "humanoid_step1_sha256", "joint_order",
               "telemetry_identical_to_archive", "suite_seconds", "worker_seconds", "unit", "dir"]
SAME = "s31-same0000000000000000"  # stage31, the selected candidate is the first one (gen0 == selected)
EVOLVED = "s31-evol0000000000000000"  # site, the selected candidate is a generation-1 child
SHA = {SAME: "a" * 64, EVOLVED: "b" * 64}
GEN0_SHA_EVOLVED = "c" * 64
PLANTED = "PLANTED_VERDICT_DETAIL"  # in columns / keys the converter must never read or copy


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- a synthetic dev-set data root (pinned as the dev set) ---------------------------------------------------------

def _dev_job(directory: Path, *, task_id, capability, seed, candidate_id, scene_sha256):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "job.json").write_text(json.dumps({
        "task_id": task_id, "capability": capability, "seed": seed, "candidate_id": candidate_id, "scene": {},
        "goal": {}, "scene_sha256": scene_sha256}))


@pytest.fixture
def dev_root(tmp_path, monkeypatch):
    root = tmp_path / "data"
    ev = tmp_path / "dev-evidence"
    for experiment in devset.EXPERIMENTS:
        (root / experiment / "records").mkdir(parents=True)
    same = {"run_id": SAME, "task_id": "fx-c5", "capability": 5, "task_kind": "C", "seed": 11,
            "candidates": [{"candidate_id": "cand-s0", "round": 0, "parent_id": None}],
            "executions": [{"candidate_id": "cand-s0", "evidence_dir": str(ev / SAME / "e0"), "purpose": "hazard",
                            "seed": 101, "perturbations": {}},
                           {"candidate_id": "cand-s0", "evidence_dir": str(ev / SAME / "e1"), "purpose": "replay",
                            "seed": 101, "perturbations": {}}],
            "selection": {"candidate_id": "cand-s0", "execution_index": 0, "replay_index": 1},
            "status": "passed", "outcome_code": "DEV_ONLY_CODE"}
    evolved = {"run_id": EVOLVED, "task_id": "fx-w1", "capability": 8, "task_kind": "W1", "seed": 22,
               "candidates": [{"candidate_id": "cand-e0", "round": 0, "parent_id": None},
                              {"candidate_id": "cand-e1", "round": 1, "parent_id": "cand-e0"}],
               "executions": [{"candidate_id": "cand-e0", "evidence_dir": str(ev / EVOLVED / "e0"), "purpose": "hazard",
                               "seed": 201, "perturbations": {}},
                              {"candidate_id": "cand-e1", "evidence_dir": str(ev / EVOLVED / "e1"), "purpose": "hazard",
                               "seed": 202, "perturbations": {}},
                              {"candidate_id": "cand-e1", "evidence_dir": str(ev / EVOLVED / "e2"), "purpose": "replay",
                               "seed": 202, "perturbations": {}}],
               "selection": {"candidate_id": "cand-e1", "execution_index": 1, "replay_index": 2},
               "status": "passed", "outcome_code": "DEV_ONLY_CODE"}
    for raw, experiment in ((same, "stage31"), (evolved, "site")):
        for n, e in enumerate(raw["executions"]):
            e["verification"] = {"outcome_code": "DEV_ONLY_CODE", "control_outcome_code": None, "control_passed": None}
            scene = GEN0_SHA_EVOLVED if (raw is evolved and n == 0) else SHA[raw["run_id"]]
            _dev_job(Path(e["evidence_dir"]), task_id=raw["task_id"], capability=raw["capability"], seed=e["seed"],
                     candidate_id=e["candidate_id"], scene_sha256=scene)
        (root / experiment / "records" / f"{raw['run_id']}.json").write_text(json.dumps(raw))
    ids = sorted([SAME, EVOLVED])
    monkeypatch.setattr(devset, "pinned_devset", lambda: {"schema": devset.PINNED_SCHEMA, "run_ids": ids,
                                                          "count": len(ids), "_sha256": "p" * 64})
    for f in (devset.devset_run_ids, devset._records_by_run_id, devset._dev_record_scene_sha256s):
        f.cache_clear()
    yield root
    for f in (devset.devset_run_ids, devset._records_by_run_id, devset._dev_record_scene_sha256s):
        f.cache_clear()


# ---- a synthetic phase directory (Lane E's layout) -----------------------------------------------------------------

CANDS = {
    SAME: {"run_id": SAME, "source": "s31", "task_id": "fx-c5", "capability": 5, "task_kind": "C", "seed": 11,
           "candidate_id": "cand-s0", "execution_index": 0, "job_seed": 101, "spec_scene_sha256": SHA[SAME]},
    EVOLVED: {"run_id": EVOLVED, "source": "site", "task_id": "fx-w1", "capability": 8, "task_kind": "W1", "seed": 22,
              "candidate_id": "cand-e1", "execution_index": 1, "job_seed": 202, "spec_scene_sha256": SHA[EVOLVED]},
}


def launch(phase_root: Path, run_id, rnd, attempt, *, counted=True, passed=True, outcome="OUT_X", control=None,
           exclusion="", status=None, job_changes=None):
    """One attempt directory + its CSV row. control: None (no control arm) or (control_outcome_code, control_passed)."""
    c = CANDS[run_id]
    rel = f"launches/{run_id}/r{rnd:02d}-a{attempt}"
    d = phase_root / rel
    ev = d / "evidence"
    (ev / "telemetry").mkdir(parents=True)
    (ev / "telemetry" / "actors.csv").write_text("")
    job = {"task_id": c["task_id"], "capability": c["capability"], "seed": c["job_seed"],
           "candidate_id": c["candidate_id"], "scene": {}, "goal": {}, "scene_sha256": c["spec_scene_sha256"],
           "summary_path": str(ev / "summary.json"), **(job_changes or {})}
    (ev / "job.json").write_text(json.dumps(job))
    if control is not None:
        (ev / "control" / "telemetry").mkdir(parents=True)
        (ev / "control" / "telemetry" / "actors.csv").write_text("")
    status = status or ("complete" if counted else "incomplete")
    ctrl_code, ctrl_passed = control if control is not None else (None, None)
    lj = {"schema": W.PHASES[phase_root.name.split("-")[-1]].launch_schema, "run_id": run_id, "round": rnd,
          "attempt": attempt, "source": c["source"], "capability": c["capability"], "task_id": c["task_id"],
          "candidate_id": c["candidate_id"], "status": status, "passed": passed if counted else None,
          "outcome_code": outcome if counted else None, "control_passed": ctrl_passed if counted else None,
          "false_predicates": [PLANTED], "predicates_differing": [PLANTED],
          "verification": None if not counted else {
              "outcome_code": outcome, "control_outcome_code": ctrl_code, "control_passed": ctrl_passed,
              "predicates": {PLANTED: False}, "metrics": {PLANTED: 1}, "safety_violation": None, "error": None,
              "compile_fidelity": {}}}
    (d / "launch.json").write_text(json.dumps(lj))
    blank = lambda v: "" if v is None else str(v)  # noqa: E731
    return {**{k: "" for k in CSV_COLUMNS}, "run_id": run_id, "round": str(rnd), "attempt": str(attempt),
            "source": c["source"], "capability": str(c["capability"]), "task_id": c["task_id"],
            "candidate_id": c["candidate_id"], "status": status, "counted": str(counted), "exclusion": exclusion,
            "passed": blank(lj["passed"]), "outcome_code": blank(lj["outcome_code"]),
            "control_passed": blank(lj["control_passed"]), "false_predicates": PLANTED,
            "predicates_differing": PLANTED, "spec_sha256": c["spec_scene_sha256"], "dir": rel}


def write_csv(path: Path, rows):
    with path.open("w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def write_manifest(phase_root: Path, rounds=2, plan=None):
    spec = W.PHASES[phase_root.name.split("-")[-1]]
    cands = [{**c, "archive_passed": PLANTED, "archive_outcome_code": PLANTED, "group": "x",
              "stored_evidence": None} for c in CANDS.values()]
    if plan is None:
        plan = [{"round": r, "run_id": i} for r in range(1, rounds + 1) for i in sorted(CANDS)]
    (phase_root / spec.manifest_name).write_text(json.dumps(
        {"schema": spec.manifest_schema, "rounds": rounds, "candidates": cands, "plan": plan, "worktrees": {}}))


def fill_stored_evidence(phase_root: Path, dev_root: Path):
    """manifest stored_evidence = the dev record's evidence_dir of the selected execution (as Lane E wrote it)."""
    spec = W.PHASES[phase_root.name.split("-")[-1]]
    path = phase_root / spec.manifest_name
    m = json.loads(path.read_text())
    recs = {r.run_id: r for r in devset.load_records(dev_root)}
    for c in m["candidates"]:
        r = recs[c["run_id"]]
        c["stored_evidence"] = r.executions[r.selection.execution_index].evidence_dir
    path.write_text(json.dumps(m))


@pytest.fixture
def phase(tmp_path, dev_root):
    """wp4-before: 2 runs x 2 rounds; SAME round 1 crashed once (a1, excluded) before its counted a2."""
    root = tmp_path / "v4" / "wp4-before"
    rows = [
        launch(root, SAME, 1, 1, counted=False, exclusion="unity_crash"),
        launch(root, SAME, 1, 2, passed=True, outcome="OUT_S1", control=("CTRL_S1", True)),
        launch(root, EVOLVED, 1, 1, passed=False, outcome="OUT_E1"),
        launch(root, SAME, 2, 1, passed=False, outcome="OUT_S2", control=(None, False)),
        launch(root, EVOLVED, 2, 1, passed=True, outcome=None),
    ]
    write_csv(root / W.LAUNCHES_CSV, rows)
    write_manifest(root)
    fill_stored_evidence(root, dev_root)
    return root


def build(phase_root, dev_root, batch="wp4-before", phase_name="before"):
    return W.build_batch(phase_name, phase_root, batch=batch, root=dev_root)


def rows_of(phase_root):
    return list(csv.DictReader((phase_root / W.LAUNCHES_CSV).open(newline="")))


def rewrite(phase_root, change):
    rows = rows_of(phase_root)
    change(rows)
    write_csv(phase_root / W.LAUNCHES_CSV, rows)


def edit_launch(phase_root, rel, change):
    p = phase_root / rel / "launch.json"
    lj = json.loads(p.read_text())
    change(lj)
    p.write_text(json.dumps(lj))


# ---- mapping -------------------------------------------------------------------------------------------------------

def test_record_mirrors_the_dev_record_with_the_launch_as_the_selected_execution(phase, dev_root):
    b = build(phase, dev_root)
    by = {(c.run_id, c.source["round"]): c for c in b.records}
    assert set(by) == {(SAME, 1), (SAME, 2), (EVOLVED, 1), (EVOLVED, 2)}
    dev = {r.run_id: json.loads(Path(r.record_path).read_text()) for r in devset.load_records(dev_root)}

    rec = by[(EVOLVED, 1)].record
    assert list(rec) == ["run_id", "task_id", "capability", "task_kind", "seed", "candidates", "executions",
                         "selection", "status", "outcome_code"]
    d = dev[EVOLVED]
    assert (rec["run_id"], rec["task_id"], rec["capability"], rec["task_kind"], rec["seed"]) \
        == (EVOLVED, d["task_id"], d["capability"], d["task_kind"], d["seed"])
    assert rec["candidates"] == d["candidates"] and rec["selection"] == d["selection"]
    launch_ev = str(phase / f"launches/{EVOLVED}/r01-a1/evidence")
    for n, (got, want) in enumerate(zip(rec["executions"], d["executions"], strict=True)):
        base = {k: want[k] for k in ("candidate_id", "evidence_dir", "purpose", "seed", "perturbations")}
        if n == d["selection"]["execution_index"]:
            assert got == {**base, "evidence_dir": launch_ev,
                           "verification": {"outcome_code": "OUT_E1", "control_outcome_code": None,
                                            "control_passed": None}}
        else:  # the dev record's other executions, verbatim, and no verdict field of the dev record
            assert got == base
    assert (rec["status"], rec["outcome_code"]) == ("failed", "OUT_E1")
    # eval_v4 reads it as it reads the dev record: gen0 (the archived gen0) + selected (the launch), verdict = launch
    parsed = devset.parse_record(rec, experiment="site", record_path=Path("x.json"))
    entries = devset.entries_of(parsed)
    assert [(e.role, e.index) for e in entries] == [("gen0", 0), ("selected", 1)]
    assert entries[1].execution.evidence_dir == launch_ev and entries[0].execution.evidence_dir == d["executions"][0][
        "evidence_dir"]
    assert runner.verdict_index(parsed) == 1

    rec = by[(SAME, 1)].record  # the counted a2, not the crashed a1
    ex = rec["executions"][0]
    assert ex["evidence_dir"] == str(phase / f"launches/{SAME}/r01-a2/evidence")
    assert ex["verification"] == {"outcome_code": "OUT_S1", "control_outcome_code": "CTRL_S1", "control_passed": True}
    assert rec["executions"][1] == {k: dev[SAME]["executions"][1][k] for k in
                                    ("candidate_id", "evidence_dir", "purpose", "seed", "perturbations")}
    assert (rec["status"], rec["outcome_code"]) == ("passed", "OUT_S1")
    entries = devset.entries_of(devset.parse_record(rec, experiment="stage31", record_path=Path("x.json")))
    assert [(e.role, e.index, e.same_execution) for e in entries] == [("gen0", 0, True), ("selected", 0, True)]
    assert by[(EVOLVED, 2)].record["outcome_code"] is None  # a null code is copied as null
    assert "DEV_ONLY_CODE" not in json.dumps([c.record for c in b.records])  # nothing of the dev verdict is copied
    assert PLANTED not in json.dumps([c.record for c in b.records])


def test_counted_filter_and_exclusions(phase, dev_root):
    b = build(phase, dev_root)
    assert len(b.records) == 4 and b.rows == 5 and b.planned == 4
    assert b.excluded == [{"run_id": SAME, "round": 1, "attempt": 1, "dir": f"launches/{SAME}/r01-a1",
                           "status": "incomplete", "exclusion": "unity_crash", "row": 0}]
    rewrite(phase, lambda rows: rows[0].update(exclusion=""))  # not counted needs its reason
    with pytest.raises(C.AdapterError, match="exclusion"):
        build(phase, dev_root)


@pytest.mark.parametrize("change, match", [
    (lambda rows: rows[1].update(counted="true"), "counted"),
    (lambda rows: rows[1].update(status="incomplete"), "complete|status"),
    (lambda rows: rows[1].update(exclusion="unity_crash"), "exclusion"),
    (lambda rows: rows.append(dict(rows[2])), "twice"),
    (lambda rows: rows.pop(3), "slot|planned"),
    (lambda rows: rows[2].update(dir=f"launches/{EVOLVED}/r02-a1"), "dir"),
    (lambda rows: rows[2].update(task_id="fx-c5"), "task_id"),
    (lambda rows: rows[2].update(spec_sha256="d" * 64), "spec_sha256|scene_sha256"),
])
def test_csv_rows_are_checked(phase, dev_root, change, match):
    rewrite(phase, change)
    with pytest.raises(C.AdapterError, match=match):
        build(phase, dev_root)


def test_two_counted_launches_of_one_slot_are_refused(phase, dev_root):
    rewrite(phase, lambda rows: rows[0].update(counted="True", exclusion="", status="complete",
                                                   passed="True", outcome_code="X", control_passed=""))
    edit_launch(phase, f"launches/{SAME}/r01-a1", lambda lj: lj.update(
        status="complete", passed=True, outcome_code="X", control_passed=None,
        verification={"outcome_code": "X", "control_outcome_code": None, "control_passed": None}))
    with pytest.raises(C.AdapterError, match="counted launches|twice"):
        build(phase, dev_root)


def test_slot_not_planned_is_refused(phase, dev_root):
    write_manifest(phase, plan=[{"round": 1, "run_id": SAME}, {"round": 1, "run_id": EVOLVED},
                                {"round": 2, "run_id": SAME}])
    fill_stored_evidence(phase, dev_root)
    with pytest.raises(C.AdapterError, match="plan"):
        build(phase, dev_root)


@pytest.mark.parametrize("key, value", [("candidate_id", "cand-other"), ("execution_index", 1), ("job_seed", 1),
                                        ("task_kind", "X"), ("source", "site"), ("stored_evidence", "/elsewhere")])
def test_phase_manifest_must_agree_with_the_dev_record(phase, dev_root, key, value):
    spec = W.PHASES["before"]
    m = json.loads((phase / spec.manifest_name).read_text())
    m["candidates"][0][key] = value
    (phase / spec.manifest_name).write_text(json.dumps(m))
    with pytest.raises(C.AdapterError):
        build(phase, dev_root)


@pytest.mark.parametrize("key, value", [("candidate_id", "cand-x"), ("seed", 5), ("task_id", "fx-w1"),
                                        ("capability", 1)])
def test_job_json_cross_checks(phase, dev_root, key, value):
    p = phase / f"launches/{SAME}/r02-a1/evidence/job.json"
    p.write_text(json.dumps({**json.loads(p.read_text()), key: value}))
    with pytest.raises(C.AdapterError, match=key):
        build(phase, dev_root)


def test_launch_json_ids_must_agree_with_the_csv(phase, dev_root):
    edit_launch(phase, f"launches/{SAME}/r02-a1", lambda lj: lj.update(round=1))
    with pytest.raises(C.AdapterError, match="round"):
        build(phase, dev_root)


def test_launch_json_schema_is_the_phase_one(phase, dev_root):
    edit_launch(phase, f"launches/{SAME}/r02-a1", lambda lj: lj.update(schema=W.PHASES["after"].launch_schema))
    with pytest.raises(C.AdapterError, match="schema"):
        build(phase, dev_root)


# ---- legacy (R-D10b'): the scored job.json scene_sha256 is one of the dev record's ---------------------------------

def set_evolved_scene(phase, scene):
    """Every launch of EVOLVED, its CSV rows and the phase manifest say `scene` (all agree; only the dev record not)."""
    for rnd in (1, 2):
        p = phase / f"launches/{EVOLVED}/r{rnd:02d}-a1/evidence/job.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "scene_sha256": scene}))
    rewrite(phase, lambda rows: [r.update(spec_sha256=scene) for r in rows if r["run_id"] == EVOLVED])
    m = json.loads((phase / "manifest.json").read_text())
    for c in m["candidates"]:
        if c["run_id"] == EVOLVED:
            c["spec_scene_sha256"] = scene
    (phase / "manifest.json").write_text(json.dumps(m))


def test_legacy_scene_sha256_mismatch_is_refused(phase, dev_root):
    set_evolved_scene(phase, "e" * 64)  # even when the CSV and the phase manifest say so too: the dev record decides
    assert devset.legacy_run(EVOLVED, "e" * 64, dev_root)[0] is False
    with pytest.raises(C.AdapterError, match="legacy|R-D10b"):
        build(phase, dev_root)


def test_legacy_requires_the_selected_executions_scene(phase, dev_root):
    """legacy_run accepts the scene of ANY execution of the dev record; a rebuild of the selected candidate must have
    the SELECTED execution's scene (stricter)."""
    # the gen0 scene of EVOLVED is a dev-record scene (legacy_run says legacy), but not the selected candidate's
    set_evolved_scene(phase, GEN0_SHA_EVOLVED)
    assert devset.legacy_run(EVOLVED, GEN0_SHA_EVOLVED, dev_root) == (True, None)
    with pytest.raises(C.AdapterError, match="selected"):
        build(phase, dev_root)


def test_run_id_not_in_the_dev_set_is_refused(phase, dev_root, monkeypatch):
    monkeypatch.setattr(devset, "pinned_devset", lambda: {"schema": devset.PINNED_SCHEMA, "run_ids": [SAME],
                                                          "count": 1, "_sha256": "q" * 64})
    devset.devset_run_ids.cache_clear()
    with pytest.raises(C.AdapterError):
        build(phase, dev_root)


def test_missing_scene_sha256_is_refused(phase, dev_root):
    p = phase / f"launches/{SAME}/r02-a1/evidence/job.json"
    j = json.loads(p.read_text())
    del j["scene_sha256"]
    p.write_text(json.dumps(j))
    with pytest.raises(C.AdapterError, match="scene_sha256"):
        build(phase, dev_root)


# ---- verify_v3: the launch's own recorded verdict (launch.json), checked against launches.csv ------------------------

def _fake_result():
    return {"overall": "pass", "layers": {"scene": "pass", "execution": "pass", "safety": "pass"},
            "failed_checks": [], "summary": {}, "scene": {}, "execution_layer": {}, "safety": {}}


def test_verify_v3_is_the_launchs_verdict_through_adjudicate(phase, dev_root, tmp_path):
    out = tmp_path / "adapted" / "wp4-before"
    W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    launches = {(r["run_id"], int(r["round"])): json.loads((phase / r["dir"] / "launch.json").read_text())
                for r in rows_of(phase) if r["counted"] == "True"}
    seen = set()
    for index in sorted(out.glob("run_index.*.json")):
        rnd = int(index.name.split(".")[1][1:])
        _, selection = runner.index_items(index)
        assert selection.unscored == []
        for it in selection.items:
            lj = launches[(it.entry.run_id, rnd)]
            for v in (it.verdict, A.read_verdict(it.entry.record_path, sorted({0, it.entry.index}),
                                                 it.verdict.verdict_index)):
                v3 = A.adjudicate(_fake_result(), v, index=it.entry.index)[A.V3_KEY]
                assert v3["passed"] is lj["passed"]
                assert v3["run_outcome"] == lj["outcome_code"]
                if it.entry.index == v.verdict_index:  # the launch
                    assert v3["execution_outcome"] == lj["verification"]["outcome_code"]
                    assert v3["control_outcome"] == lj["verification"]["control_outcome_code"]
                    assert v3["control_passed"] is lj["verification"]["control_passed"]
                    attempt = 2 if (it.entry.run_id, rnd) == (SAME, 1) else 1
                    want = phase / f"launches/{it.entry.run_id}/r{rnd:02d}-a{attempt}/evidence"
                    assert it.entry.execution.evidence_dir == str(want)
            seen.add((it.entry.run_id, rnd, it.entry.role))
    assert seen == {(r, n, role) for r in (SAME, EVOLVED) for n in (1, 2) for role in ("gen0", "selected")}
    assert {lj["passed"] for lj in launches.values()} == {True, False}


@pytest.mark.parametrize("change, match", [
    (lambda lj: lj.update(passed=None), "passed"),
    (lambda lj: lj.update(passed="true"), "passed"),
    (lambda lj: lj.pop("passed"), "passed"),
    (lambda lj: lj.update(verification=None), "verification"),
    (lambda lj: lj["verification"].pop("control_passed"), "control_passed"),
    (lambda lj: lj["verification"].pop("outcome_code"), "outcome_code"),
    (lambda lj: lj["verification"].update(control_passed=1), "control_passed"),
    (lambda lj: lj["verification"].update(control_outcome_code=3), "control_outcome_code"),
    (lambda lj: lj.update(outcome_code="OTHER"), "outcome_code"),
    (lambda lj: lj.update(control_passed=False), "control_passed"),
    (lambda lj: lj["verification"].update(control_passed=None) or lj.update(control_passed=None), "control"),
])
def test_launch_verdict_fails_closed(phase, dev_root, change, match):
    edit_launch(phase, f"launches/{SAME}/r01-a2", change)
    with pytest.raises(C.AdapterError, match=match) as info:
        build(phase, dev_root)
    assert "OUT_S1" not in str(info.value) and "CTRL_S1" not in str(info.value)  # never a verdict value in a message


@pytest.mark.parametrize("column, value", [("passed", "False"), ("outcome_code", "OUT_ELSE"),
                                           ("control_passed", "False"), ("passed", "")])
def test_csv_verdict_columns_must_agree_with_launch_json(phase, dev_root, column, value):
    rewrite(phase, lambda rows: rows[1].update({column: value}))
    with pytest.raises(C.AdapterError, match=column) as info:
        build(phase, dev_root)
    assert "OUT_S1" not in str(info.value)


def test_a_control_verdict_without_a_control_arm_is_refused(phase, dev_root):
    edit_launch(phase, f"launches/{EVOLVED}/r01-a1", lambda lj: lj.update(control_passed=True) or lj[
        "verification"].update(control_passed=True))
    rewrite(phase, lambda rows: rows[2].update(control_passed="True"))
    with pytest.raises(C.AdapterError, match="control"):
        build(phase, dev_root)


# ---- layout: no output collision, one evaluate per index -----------------------------------------------------------

def test_layout_one_index_per_round_and_experiment_without_collisions(phase, dev_root, tmp_path):
    out = tmp_path / "adapted" / "wp4-before"
    m = W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    names = sorted(p.name for p in out.glob("run_index.*.json"))
    assert names == ["run_index.r01.site.json", "run_index.r01.stage31.json", "run_index.r02.site.json",
                     "run_index.r02.stage31.json"]
    assert m["counts"]["evaluate_invocations"] == len(names) == len(m["indices"])
    every = []
    for name in names:
        index = json.loads((out / name).read_text())
        rnd, experiment = name.split(".")[1], name.split(".")[2]
        assert index["run_set"] == f"wp4-before-{rnd}-{experiment}" and index["experiment"] == experiment
        run_set, selection = runner.index_items(out / name)
        targets = [f"{i.entry.run_id}__{i.entry.role}__{i.entry.index}.json" for i in selection.items]
        assert len(targets) == len(set(targets))  # eval_v4's output names never collide within one invocation
        ids = [i.entry.run_id for i in selection.items if i.entry.role == "selected"]
        assert len(ids) == len(set(ids))
        every += [(i, rnd) for i in ids]
    assert sorted(every) == sorted((r, f"r{n:02d}") for r in (SAME, EVOLVED) for n in (1, 2))
    for rec in m["records"]:
        assert rec["file"] == f"records/{rec['run_id']}/r{rec['round']:02d}-a{rec['attempt']}/record.json"
        assert rec["sha256"] == sha(out / rec["file"])
    assert m["counts"] == {"launches": 5, "planned": 4, "counted": 4, "excluded": 1,
                           "excluded_by_reason": {"unity_crash": 1}, "records": 4, "indices": 4,
                           "evaluate_invocations": 4,
                           "by_round": {"r01": {"site": 1, "stage31": 1}, "r02": {"site": 1, "stage31": 1}}}


def test_manifest_inputs_hashes_and_isolation(phase, dev_root, tmp_path):
    out = tmp_path / "adapted" / "wp4-before"
    W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    m = json.loads((out / "MANIFEST.json").read_text())
    assert m["schema"] == W.MANIFEST_SCHEMA and m["kind"] == W.KIND and m["phase"] == "before"
    assert m["converter"]["commit"] == CONVERTER["commit"] and m["converter"]["source_sha256"] == C.converter_sha256()
    assert m["eval_v4"]["source_sha256"] == runner.source_sha256()
    roles = {i["role"]: i for i in m["inputs"]}
    assert roles["launches_csv"]["sha256"] == sha(phase / "launches.csv")
    assert roles["phase_manifest"]["sha256"] == sha(phase / "manifest.json")
    for run_id in (SAME, EVOLVED):
        assert roles[f"dev_record:{run_id}"]["sha256"] == sha(roles[f"dev_record:{run_id}"]["path"])
    for rec in m["records"]:
        src = rec["source"]
        assert src["launch_json_sha256"] == sha(phase / src["dir"] / "launch.json")
        assert src["job_json_sha256"] == sha(phase / src["dir"] / "evidence" / "job.json")
    text = (out / "MANIFEST.json").read_text()
    for value in ("OUT_S1", "OUT_S2", "OUT_E1", "CTRL_S1", PLANTED, '"passed"', "DEV_ONLY_CODE"):
        assert value not in text


def test_refuses_to_overwrite(phase, dev_root, tmp_path):
    out = tmp_path / "adapted" / "wp4-before"
    W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    before = {p: sha(p) for p in out.rglob("*") if p.is_file()}
    with pytest.raises(C.AdapterError, match="exists"):
        W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    assert {p: sha(p) for p in out.rglob("*") if p.is_file()} == before
    assert not [p for p in out.parent.iterdir() if p.name.startswith(".")]


def test_deterministic(phase, dev_root, tmp_path):
    outs = []
    for n in (1, 2):
        out = tmp_path / f"root{n}" / "wp4-before"
        W.write_batch(build(phase, dev_root), out, converter=CONVERTER, created="T")
        outs.append(out)
    files = sorted(p.relative_to(outs[0]) for p in outs[0].rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(outs[1]) for p in outs[1].rglob("*") if p.is_file())
    assert all((outs[0] / f).read_bytes() == (outs[1] / f).read_bytes() for f in files)


def test_identity_check_and_cli(phase, dev_root, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    out_root = tmp_path / "adapted"
    assert main(["wp4", "--phase", "before", "--input", str(phase), "--batch", "wp4-before",
                 "--out-root", str(out_root), "--data-root", str(dev_root),
                 "--allow-test-data-root"]) == 0
    text = capsys.readouterr().out
    assert "records 4" in text and "OUT_" not in text and "CTRL_" not in text and "passed" not in text
    assert C.identity_check(out_root / "wp4-before", root=dev_root) == {"records": 4, "indices": 4, "entries": 4}
    assert main(["check", "--data-root", str(dev_root), "--allow-test-data-root", str(out_root / "wp4-before")]) == 0
    assert "identical" in capsys.readouterr().out
    victim = sorted((out_root / "wp4-before" / "records").rglob("record.json"))[0]
    victim.write_text(victim.read_text() + " ")
    assert main(["check", "--data-root", str(dev_root), "--allow-test-data-root", str(out_root / "wp4-before")]) == 2
    assert main(["wp4", "--phase", "before", "--input", str(phase), "--batch", "wp4-before",
                 "--out-root", str(out_root), "--data-root", str(dev_root),
                 "--allow-test-data-root"]) == 2  # exists


def test_after_phase(tmp_path, dev_root):
    root = tmp_path / "v4" / "wp4-after"
    rows = [launch(root, r, n, 1, passed=bool(n % 2), outcome=f"A{n}") for n in (1, 2) for r in (SAME, EVOLVED)]
    write_csv(root / W.LAUNCHES_CSV, rows)
    write_manifest(root)
    fill_stored_evidence(root, dev_root)
    b = W.build_batch("after", root, batch="wp4-after", root=dev_root)
    assert len(b.records) == 4 and b.excluded == []
    with pytest.raises(C.AdapterError, match="manifest"):
        W.build_batch("before", root, batch="wp4-x", root=dev_root)  # an after directory read as before


# ---- the published batches (when on this machine) ------------------------------------------------------------------

PUBLISHED = C.OUT_ROOT


@pytest.mark.skipif(not (PUBLISHED / "wp4-after" / "MANIFEST.json").is_file(), reason="published batches not here")
@pytest.mark.parametrize("batch", ["wp4-before", "wp4-after"])
def test_published_wp4_batches_are_reproduced_byte_for_byte(batch):
    counts = C.identity_check(PUBLISHED / batch)
    assert counts == {"records": 700, "indices": 20, "entries": 700}


# ---- review round 1: scoring contract, registration rules, data root, a stricter check -------------------------------

def test_manifest_scoring_contract_and_data_root(phase, dev_root, tmp_path):
    out = tmp_path / "adapted" / "wp4-before"
    m = W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    assert m["schema"] == W.MANIFEST_SCHEMA and m["score_role"] == "selected"
    assert m["gen0_archived_run_ids"] == [EVOLVED]  # its selected candidate is a generation-1 child
    assert m["data_root"] == str(dev_root.resolve())
    assert m["rules"] == W.RULES and set(W.RULES_V1_KEYS) < set(W.RULES)
    assert {"scoring", "attempts", "data_root"} == set(W.RULES) - set(W.RULES_V1_KEYS)


def test_missing_archived_gen0_evidence_is_refused(phase, dev_root, monkeypatch):
    gen0 = Path(json.loads((dev_root / "site" / "records" / f"{EVOLVED}.json").read_text())["executions"][0][
        "evidence_dir"])
    shutil.rmtree(gen0)
    with pytest.raises(C.AdapterError, match="gen0 evidence is missing"):
        build(phase, dev_root)


@pytest.mark.parametrize("change", [lambda r: dataclasses.replace(r, superseded_by="s31-other"),
                                    lambda r: dataclasses.replace(r, selection=None)])
def test_superseded_or_unselected_dev_record_is_refused(phase, dev_root, monkeypatch, change):
    real = W._dev_records
    monkeypatch.setattr(W, "_dev_records", lambda root: {k: change(v) if k == SAME else v
                                                         for k, v in real(root).items()})
    with pytest.raises(C.AdapterError, match="no selection or is superseded"):
        build(phase, dev_root)


def _add_attempt(phase, run_id, rnd, attempt, **kw):
    rows = rows_of(phase)
    rows.append(launch(phase, run_id, rnd, attempt, **kw))
    write_csv(phase / W.LAUNCHES_CSV, rows)


def test_more_than_three_attempts_are_refused(phase, dev_root):
    rewrite(phase, lambda rows: rows.pop(2))  # EVOLVED round 1 becomes: crash, crash, crash, counted a4
    shutil.rmtree(phase / f"launches/{EVOLVED}/r01-a1")
    for attempt in (1, 2, 3):
        _add_attempt(phase, EVOLVED, 1, attempt, counted=False, exclusion="unity_crash")
    _add_attempt(phase, EVOLVED, 1, 4, passed=True, outcome="O4")
    with pytest.raises(C.AdapterError, match="n <= 3"):
        build(phase, dev_root)


def test_an_attempt_after_the_counted_one_is_refused(phase, dev_root):
    _add_attempt(phase, EVOLVED, 2, 2, counted=False, exclusion="unity_crash")
    with pytest.raises(C.AdapterError, match="after the counted"):
        build(phase, dev_root)


def test_attempt_numbers_must_have_no_gap(phase, dev_root):
    rewrite(phase, lambda rows: rows.pop(2))
    shutil.rmtree(phase / f"launches/{EVOLVED}/r01-a1")
    _add_attempt(phase, EVOLVED, 1, 2, passed=True, outcome="O2")  # a2 without an a1
    with pytest.raises(C.AdapterError, match="1..n"):
        build(phase, dev_root)


@pytest.mark.parametrize("reason", ["interrupted", "refused", "crash", "Unity_crash"])
def test_exclusion_outside_the_registered_vocabulary_is_refused(phase, dev_root, reason):
    rewrite(phase, lambda rows: rows[0].update(exclusion=reason))
    with pytest.raises(C.AdapterError, match="exclusion"):
        build(phase, dev_root)


@pytest.mark.parametrize("reason", W.EXCLUSIONS)
def test_every_registered_exclusion_is_accepted(phase, dev_root, reason):
    rewrite(phase, lambda rows: rows[0].update(exclusion=reason))
    assert build(phase, dev_root).excluded[0]["exclusion"] == reason


def test_cli_refuses_a_data_root_without_the_test_flag_and_an_existing_out_dir(phase, dev_root, tmp_path,
                                                                                monkeypatch, capsys):
    monkeypatch.setattr(C, "git_state", lambda: {"commit": "f" * 40, "dirty": False})
    out_root = tmp_path / "adapted"
    args = ["wp4", "--phase", "before", "--input", str(phase), "--batch", "b", "--out-root", str(out_root)]
    assert main(args + ["--data-root", str(dev_root)]) == 2 and not (out_root / "b").exists()
    assert "test" in capsys.readouterr().err
    (out_root / "b").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(W, "build_batch", lambda *a, **k: calls.append(1))
    assert main(args + ["--data-root", str(dev_root), "--allow-test-data-root"]) == 2
    assert calls == []  # refused before anything was built
    assert main(["check", "--data-root", str(dev_root), str(out_root / "b")]) == 2


def _published(phase, dev_root, tmp_path):
    out = tmp_path / "adapted" / "wp4-before"
    W.write_batch(build(phase, dev_root), out, converter=CONVERTER)
    return out, json.loads((out / "MANIFEST.json").read_text())


@pytest.mark.parametrize("tamper", [
    lambda m: m["counts"].update(excluded=2),
    lambda m: m["counts"]["excluded_by_reason"].update(unity_crash=2),
    lambda m: m["inputs"][0].update(sha256="0" * 64),
    lambda m: m["inputs"][1].update(path="/elsewhere/manifest.json"),
    lambda m: next(i for i in m["inputs"] if i["role"].startswith("dev_record:")).update(sha256="0" * 64),
    lambda m: m["rules"].update(legacy="something else"),
    lambda m: m["rules"].pop("scoring"),
    lambda m: m["field_sources"].update(status="x"),
    lambda m: m.update(score_role="gen0"),
    lambda m: m.update(gen0_archived_run_ids=[]),
    lambda m: m.update(schema="eval_v4_adapters/wp4_manifest/v9"),
])
def test_check_compares_inputs_counts_rules(phase, dev_root, tmp_path, tamper):
    out, m = _published(phase, dev_root, tmp_path)
    assert C.identity_check(out, root=dev_root)["records"] == 4
    tamper(m)
    (out / "MANIFEST.json").write_text(json.dumps(m))
    with pytest.raises(C.AdapterError):
        C.identity_check(out, root=dev_root)


def _as_v1(m):
    for k in ("score_role", "gen0_archived_run_ids", "data_root"):
        m.pop(k)
    m["schema"] = W.MANIFEST_SCHEMA_V1
    m["rules"] = {k: W.RULES[k] for k in W.RULES_V1_KEYS}


def test_check_accepts_a_v1_manifest_only_with_the_v1_rules(phase, dev_root, tmp_path):
    out, m = _published(phase, dev_root, tmp_path)
    _as_v1(m)
    (out / "MANIFEST.json").write_text(json.dumps(m))
    assert C.identity_check(out, root=dev_root)["records"] == 4
    for bad in (lambda m: m["rules"].update(scoring=W.RULES["scoring"]), lambda m: m.update(score_role="selected")):
        m2 = json.loads(json.dumps(m))
        bad(m2)
        (out / "MANIFEST.json").write_text(json.dumps(m2))
        with pytest.raises(C.AdapterError):
            C.identity_check(out, root=dev_root)


@pytest.mark.skipif(not (PUBLISHED / "wp4-after" / "MANIFEST.json").is_file(), reason="published batches not here")
@pytest.mark.parametrize("batch", ["wp4-before", "wp4-after"])
def test_published_wp4_batches_are_v1_and_name_the_four_archived_gen0_runs(batch):
    m = json.loads((PUBLISHED / batch / "MANIFEST.json").read_text())
    assert m["schema"] == W.MANIFEST_SCHEMA_V1 and "score_role" not in m
    b = W.build_batch(m["phase"], Path(next(i["path"] for i in m["inputs"] if i["role"] == "launches_csv")).parent,
                      batch=batch)
    assert b.gen0_archived_run_ids == ["s31-3ba031d84d3ffd909acf", "s31-4daea7a580b2b69bb719",
                                       "s31-8d523aa7eee1c7374de6", "s31-b22676b34701649ad6b0"]
