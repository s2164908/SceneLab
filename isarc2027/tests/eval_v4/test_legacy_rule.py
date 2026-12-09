"""Ruling R-D10b' (eval_v4 v1.1, PM R197): a run is legacy iff it is not a template run, its run_id is in the pinned dev
set AND the scored execution's job.json scene_sha256 equals the job.json scene_sha256 of at least one execution of the
dev-set record with that run_id. Fail closed: a dev record or job.json that cannot be read is never guessed."""

import json
import shutil

import pytest
from edge_fixtures import EDGE_Z, HAND_AHEAD, cliff_record, edge_sheet, ground_body, hazard_body, humanoid, profile, \
    slabs_cliff, write_edge
from test_templates import edge_run, ge1_decl, ge1_evidence, write

from eval_v4 import devset
from eval_v4 import safety_edge as SE
from eval_v4 import templates as T
from eval_v4.evidence import read_job

FIXTURE_RUN_ID = "r-fx"  # scene_fixtures.context
FIXTURE_SCENE_SHA = "2" * 64  # scene_fixtures.job_json
OTHER_SHA = "9" * 64

# the d10_report of a v1.0 run, key for key and the ruling byte for byte: v1.1 adds nothing to a run whose outcome the
# new condition does not change
V10_REPORT_KEYS = {"rule", "applies_to_grade", "legacy_dev_set_run", "dev_set_runs_known", "dev_set_run_ids_sha256",
                   "ruling", "arms", "undeclared_drop_near"}
V10_RULING = ("R-D10a, R-D10b: dev-set runs (by run_id) report G D10 points 3, 4, 6 only (grades.json and the D7 "
              "regression unchanged); every other run judges points 3, 4 in E2 / E4; R-D10c: on a new run a declared "
              "hazard edge that is not built leaves E1, the window and the declared E2 part not evaluable")


def minimal_job(sha):
    job = {"task_id": "t", "capability": 5, "seed": 7, "scene": {}, "goal": {}}
    if sha is not None:
        job["scene_sha256"] = sha
    return job


def write_dev_root(tmp_path, monkeypatch, records):
    """A dev-set data root: records {run_id: [(evidence_dir or None, scene_sha256 or None, write_job), ...]} (a hazard
    execution, then its replay), pinned as the dev set. Returns the root."""
    root = tmp_path / "data"
    for experiment in devset.EXPERIMENTS:
        (root / experiment / "records").mkdir(parents=True)
    for n, (run_id, executions) in enumerate(records.items()):
        rows = []
        for i, (directory, sha, write_job) in enumerate(executions):
            if directory is None:
                directory = tmp_path / "dev-evidence" / run_id / f"execution-{i}"
                directory.mkdir(parents=True)
                if write_job:
                    (directory / "job.json").write_text(json.dumps(minimal_job(sha)), encoding="utf-8")
            rows.append({"candidate_id": "c0", "evidence_dir": str(directory), "purpose": "hazard" if i == 0 else "replay",
                         "seed": 7, "perturbations": {}})
        raw = {"run_id": run_id, "task_id": f"t{n}", "capability": 5, "task_kind": "C", "seed": 11,
               "candidates": [{"candidate_id": "c0", "round": 0, "parent_id": None}], "executions": rows,
               "selection": {"candidate_id": "c0", "execution_index": 0, "replay_index": 1} if len(rows) > 1 else None}
        (root / "stage31" / "records" / f"{run_id}.json").write_text(json.dumps(raw), encoding="utf-8")
    ids = sorted(records)
    monkeypatch.setattr(devset, "pinned_devset", lambda: {"schema": devset.PINNED_SCHEMA, "run_ids": ids,
                                                          "count": len(ids), "_sha256": "p" * 64})
    return root


@pytest.fixture
def as_data_root(monkeypatch):
    """Make `root` the default data root (DATA_ROOT) for the safety layer, with no cached answer of another root."""
    def use(root):
        monkeypatch.setattr(devset, "DATA_ROOT", root)
        devset.devset_run_ids.cache_clear()
    yield use
    devset.devset_run_ids.cache_clear()


def scored_run(tmp_path, name="scored"):
    motion = profile(30.0, 1.2, EDGE_Z - 3.5 - HAND_AHEAD)
    return write_edge(tmp_path / name, [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 30.0,
                      v_cmd=1.2, hazards=[cliff_record()])


# ---- the helper ------------------------------------------------------------------------------------------------------

def test_legacy_for_a_dev_record_s_own_execution(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True), (None, "a" * 64, True)],
                                                  "s31-b": [(None, "b" * 64, True), (None, "b" * 64, True)]})
    assert devset.legacy_run("s31-a", "a" * 64, root) == (True, None)
    assert devset.legacy_run("s31-b", "b" * 64, root) == (True, None)


def test_same_run_id_with_another_spec_sha_is_new(tmp_path, monkeypatch):  # WP7-like: the scene was recompiled
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True), (None, "a" * 64, True)],
                                                  "s31-b": [(None, "b" * 64, True), (None, "b" * 64, True)]})
    legacy, note = devset.legacy_run("s31-a", "b" * 64, root)  # another record's sha does not count either
    assert legacy is False
    assert note["run_id_in_dev_set"] is True and note["scene_sha256"] == "b" * 64
    assert note["dev_record_scene_sha256"] == ["a" * 64] and note["dev_record"] == "stage31/records/s31-a.json"
    assert "R-D10b'" in note["ruling"]


def test_any_execution_of_the_dev_record_matches(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True), (None, "c" * 64, True)]})
    assert devset.legacy_run("s31-a", "c" * 64, root) == (True, None)


def test_a_run_id_outside_the_dev_set_is_new_without_a_note(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True)]})
    assert devset.legacy_run("s31-zz", "a" * 64, root) == (False, None)


def test_fail_closed_when_a_dev_job_json_is_missing(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True), (None, None, False)]})
    with pytest.raises(devset.DevsetError, match=r"R-D10b'.*s31-a.*executions\[1\]"):
        devset.legacy_run("s31-a", "a" * 64, root)  # even though executions[0] matches: never guess


def test_fail_closed_when_a_dev_job_json_has_no_scene_sha256(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, None, True)]})
    with pytest.raises(devset.DevsetError, match="no scene_sha256"):
        devset.legacy_run("s31-a", "a" * 64, root)


def test_fail_closed_when_the_scored_job_has_no_scene_sha256(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True)]})
    with pytest.raises(devset.DevsetError, match="scored execution"):
        devset.legacy_run("s31-a", None, root)


def test_fail_closed_when_the_dev_record_is_unreadable(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True)]})
    path = root / "stage31" / "records" / "s31-a.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["executions"] = "not a list"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(devset.DevsetError, match="R-D10b'"):
        devset.legacy_run("s31-a", "a" * 64, root)


def test_fail_closed_when_two_record_files_share_the_run_id(tmp_path, monkeypatch):  # review M2
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True)]})
    shutil.copy(root / "stage31" / "records" / "s31-a.json", root / "site" / "records" / "s31-a.json")
    with pytest.raises(devset.DevsetError, match=r"R-D10b'.*2 dev-set record files carry run_id s31-a.*exactly one"):
        devset.legacy_run("s31-a", "a" * 64, root)


@pytest.mark.parametrize("bad", ["A" * 64, "a" * 63, "a" * 65, "g" * 64, " " + "a" * 63, "a" * 64 + "\n", ""])
def test_fail_closed_when_the_scored_scene_sha256_is_malformed(tmp_path, monkeypatch, bad):  # review M4
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True)]})
    with pytest.raises(devset.DevsetError, match="R-D10b'.*scored execution.*64 lowercase hex"):
        devset.legacy_run("s31-a", bad, root)


@pytest.mark.parametrize("bad", ["A" * 64, "a" * 63, "z" * 64, ""])
def test_fail_closed_when_a_dev_scene_sha256_is_malformed(tmp_path, monkeypatch, bad):  # review M4
    # the malformed hash is on the replay: the hazard execution's would match, still never a guess
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True), (None, bad, True)]})
    with pytest.raises(devset.DevsetError, match=r"R-D10b'.*s31-a executions\[1\].*64 lowercase hex"):
        devset.legacy_run("s31-a", "a" * 64, root)


def test_a_malformed_scene_sha256_outside_the_dev_set_needs_no_lookup(tmp_path, monkeypatch):
    root = write_dev_root(tmp_path, monkeypatch, {"s31-a": [(None, "a" * 64, True)]})
    assert devset.legacy_run("s31-zz", "not a hash", root) == (False, None)


def test_the_dev_scene_table_and_its_digest(tmp_path, monkeypatch):
    import hashlib
    root = write_dev_root(tmp_path, monkeypatch, {"s31-b": [(None, "b" * 64, True), (None, "a" * 64, True)],
                                                  "s31-a": [(None, "c" * 64, True), (None, "c" * 64, True)],
                                                  "s31-e": []})
    table = devset.dev_scene_table(root)
    assert table == {"s31-a": ["c" * 64], "s31-b": ["a" * 64, "b" * 64], "s31-e": []}
    canonical = json.dumps(table, sort_keys=True, separators=(",", ":")).encode()
    assert devset.dev_scene_table_sha256(root) == hashlib.sha256(canonical).hexdigest()


def test_the_repo_dev_set_is_legacy_under_the_new_rule():
    """Every scored execution of the real dev set is its own record's execution: all legacy (the dev set is unchanged)."""
    if not (devset.DATA_ROOT / "stage31" / "records").is_dir():
        pytest.skip("no dev-set records in this checkout")
    entries = devset.devset_index()
    if not all((e.evidence_path / "job.json").is_file() for e in entries):
        pytest.skip("dev-set evidence not present")
    for entry in entries:
        assert devset.legacy_run(entry.run_id, read_job(entry.evidence_path)[0].scene_sha256) == (True, None), entry


# ---- the safety layer ------------------------------------------------------------------------------------------------

def test_safety_edge_legacy_for_the_dev_record_s_own_execution(tmp_path, monkeypatch, as_data_root):
    scored = scored_run(tmp_path)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(scored, FIXTURE_SCENE_SHA, False)]}))
    report = edge_run(scored, edge_sheet())["safety"]["d10_report"]
    assert report["legacy_dev_set_run"] is True and report["applies_to_grade"] is False
    assert set(report) == V10_REPORT_KEYS and report["ruling"] == V10_RULING  # nothing new on a legacy run


def test_safety_edge_same_run_id_same_spec_from_another_evidence_dir_is_legacy(tmp_path, monkeypatch, as_data_root):
    # WP4-like: a rebuild launch of the same archived candidate spec, in its own evidence directory
    scored = scored_run(tmp_path)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(None, FIXTURE_SCENE_SHA, True),
                                                                         (None, FIXTURE_SCENE_SHA, True)]}))
    report = edge_run(scored, edge_sheet())["safety"]["d10_report"]
    assert report["legacy_dev_set_run"] is True and report["applies_to_grade"] is False
    assert set(report) == V10_REPORT_KEYS and report["ruling"] == V10_RULING


def test_safety_edge_same_run_id_other_spec_is_new(tmp_path, monkeypatch, as_data_root):
    # WP7-like: a locked rerun under the same run_id whose scene was recompiled
    scored = scored_run(tmp_path)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(None, OTHER_SHA, True),
                                                                         (None, OTHER_SHA, True)]}))
    s = edge_run(scored, edge_sheet())["safety"]
    report = s["d10_report"]
    assert report["legacy_dev_set_run"] is False and report["applies_to_grade"] is True
    assert set(report) == V10_REPORT_KEYS | {"new_by_scene_sha256"} and report["ruling"] == V10_RULING
    note = report["new_by_scene_sha256"]
    assert note["scene_sha256"] == FIXTURE_SCENE_SHA and note["dev_record_scene_sha256"] == [OTHER_SHA]
    assert note["run_id_in_dev_set"] is True and "R-D10b'" in note["ruling"]


def test_safety_edge_template_runs_are_never_legacy(tmp_path, monkeypatch, as_data_root):
    directory = ge1_evidence(tmp_path)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(directory, FIXTURE_SCENE_SHA, False)]}))

    def never(*args, **kwargs):
        raise AssertionError("a template run needs no dev-set lookup")
    monkeypatch.setattr(SE, "legacy_run", never)
    decls = {"hazard": write(tmp_path, "h.json", ge1_decl("hazard", guarded=False)),
             "control": write(tmp_path, "c.json", ge1_decl("control"))}
    report = edge_run(directory, edge_sheet(), T.bind_template_run(decls))["safety"]["d10_report"]
    assert report["legacy_dev_set_run"] is False and report["applies_to_grade"] is True
    assert set(report) == V10_REPORT_KEYS


def test_safety_edge_fails_closed_when_the_dev_evidence_is_unreadable(tmp_path, monkeypatch, as_data_root):
    scored = scored_run(tmp_path)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(None, FIXTURE_SCENE_SHA, False)]}))
    s = edge_run(scored, edge_sheet())["safety"]
    assert s["status"] == "not_evaluable" and s["grade"] == "n/a"
    assert "legacy dev set cannot be told" in s["reason"] and "R-D10b'" in s["reason"] and "job.json" in s["reason"]
    assert "d10_report" not in s


def test_safety_edge_fails_closed_when_the_scored_job_has_no_spec_sha(tmp_path, monkeypatch, as_data_root):
    scored = scored_run(tmp_path)
    other = tmp_path / "copy"
    shutil.copytree(scored, other)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(other, FIXTURE_SCENE_SHA, False)]}))
    job = json.loads((scored / "job.json").read_text(encoding="utf-8"))
    del job["scene_sha256"]
    (scored / "job.json").write_text(json.dumps(job), encoding="utf-8")
    s = edge_run(scored, edge_sheet())["safety"]
    assert s["status"] == "not_evaluable" and "scored execution" in s["reason"]


def test_safety_edge_fails_closed_when_the_scored_spec_sha_is_malformed(tmp_path, monkeypatch, as_data_root):
    scored = scored_run(tmp_path)
    other = tmp_path / "copy"
    shutil.copytree(scored, other)
    as_data_root(write_dev_root(tmp_path, monkeypatch, {FIXTURE_RUN_ID: [(other, FIXTURE_SCENE_SHA, False)]}))
    job = json.loads((scored / "job.json").read_text(encoding="utf-8"))
    job["scene_sha256"] = FIXTURE_SCENE_SHA[:-1]  # 63 digits
    (scored / "job.json").write_text(json.dumps(job), encoding="utf-8")
    s = edge_run(scored, edge_sheet())["safety"]
    assert s["status"] == "not_evaluable" and "rulings R-D10b, R-D10b'" in s["reason"]
    assert "64 lowercase hex" in s["reason"]
