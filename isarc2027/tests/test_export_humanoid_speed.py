"""``analysis/export_humanoid_speed.py`` (A45, user U150): each scene's commanded speed of the humanoid, over the run sets
of the pedestrian export.  Synthetic stores only; the last tests read the committed output, never the store."""

import json
from pathlib import Path

import pytest

import analysis.export_humanoid_speed as export
from analysis.manifest import add_entry, sha256_file, verify_manifest

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / export.OUTPUT
BATCHES = (("a", "store", "batch/a/raw", "batch A"), ("b", "data", "runs", "batch B"))
LONG_TEXT = "the registered wording that must never leave the job " * 40


def _sha(n):
    return f"{n:064x}"


def _scene(cap, actors):
    return {"capability": cap, "task_id": "t", "actors": actors}


HUMANOID = [{"actor_id": "humanoid", "actor_kind": "humanoid"}]
PEDESTRIAN_AND_CAR = [{"actor_id": "car", "prefab_id": "street_car_v1"},
                      {"actor_id": "pedestrian", "actor_kind": "humanoid"}]
JACKAL = [{"actor_id": "jackal", "prefab_id": "jackal_v1"}]


def _job(cap=5, speed=1.2, actors=HUMANOID, scene_sha=1, task="i27-s5-w1", control=True, goal_text=None, **extra):
    goal = {"command": {"kind": "straight", "distance_m": 4.0}}
    if speed is not None:
        goal["command"]["speed_m_s"] = speed
    if goal_text is not None:
        goal["source_wordings"] = [goal_text]
        goal["prompt"] = goal_text
    job = {"task_id": task, "candidate_id": f"c-{scene_sha}", "scene_sha256": _sha(scene_sha), "seed": 11,
           "scene": _scene(cap, actors), "goal": goal, "purpose": "evaluation", **extra}
    if control:
        job["control_scene"] = _scene(cap, actors)
    return job


def _write(root, rel, job):
    path = root / rel / "job.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(job).encode()
    path.write_bytes(data)
    return {"build_manifest": f"{rel}/build_manifest.json", "job": f"{rel}/job.json",
            "job_sha256": export._sha(data), "sha256": "0" * 64}


PARAM_VALUES = {**export.RULE_TEXTS, "humanoid_walk_speed_default_m_s": 1.2, "humanoid_run_speed_m_s": 3.2,
                "humanoid_walk_speed_cap_m_s": 1.4}


def _params(overrides=None):
    values = {**PARAM_VALUES, **(overrides or {})}
    return {"refs": [{"sha": "e" * 40}], "parameters": {
        k: {"value": v, "path": "UnityProjectV3/Assets/SceneLabV3/Editor/Build/SceneBuilderV3.cs", "lines": [10 + i],
            "line_text": f"line of {k}", "ref": "e" * 40}
        for i, (k, v) in enumerate(sorted(values.items())) if v is not None}}


def _setup(tmp_path, runs=None, params=None, batches=BATCHES):
    """A repo root with built.json (registered) and params.json, and the two roots with the jobs."""
    store, data, root = tmp_path / "store", tmp_path / "data", tmp_path / "root"
    roots = {"store": store, "data": data}
    runs = runs if runs is not None else _default_runs()
    out = {name: {"base": base, "dir": rel, "what": what, "files": []} for name, base, rel, what in batches}
    for name, rel, job, kind in runs:
        base = out[name]["base"]
        entry = _write(roots[base], rel, job)
        if kind:
            entry["other"] = kind
        else:
            entry["run"] = export.run_dir(entry["build_manifest"])
        out[name]["files"].append(entry)
    (root / "data/v4/setup_params").mkdir(parents=True)
    (root / export.SETUP_PARAMS).write_text(json.dumps(params or _params()))
    add_entry(root / "data/MANIFEST.json", root / export.SETUP_PARAMS, repo="r", ref="x", original_path="/abs")
    built = root / export.BUILT
    built.parent.mkdir(parents=True)
    built.write_text(json.dumps({"schema": export.BUILT_SCHEMA, "batches": out}))
    add_entry(root / "data/MANIFEST.json", built, repo="r", ref="x", original_path="/abs")
    return roots, root


def _default_runs():
    return [
        # batch a: one scene at 1.2 m/s declared in two seeds, one at 1.3 in one seed, a vehicle-pedestrian scene
        # (the goal's speed is the car's), a scene without a humanoid, and a smoke launch (left out)
        ("a", "batch/a/raw/ge1/s11-l1", _job(speed=1.2, scene_sha=1), None),
        ("a", "batch/a/raw/ge1/s22-l1", _job(speed=1.2, scene_sha=1, seed=22), None),
        ("a", "batch/a/raw/ge1b/s11-l1", _job(speed=1.3, scene_sha=2), None),
        ("a", "batch/a/raw/car/s11-l1", _job(cap=8, speed=10.0, actors=PEDESTRIAN_AND_CAR, scene_sha=3), None),
        ("a", "batch/a/raw/water/s11-l1", _job(cap=7, speed=1.15, actors=JACKAL, scene_sha=4), None),
        ("a", "batch/a/raw/smoke/s11-l1", _job(speed=9.9, scene_sha=5), "smoke launch"),
        # batch b: a run with an execution and a replay (one run), a capability-3 scene with no speed (the default
        # run speed), a capability-4 scene (stands)
        ("b", "runs/s31-aa/evidence/execution-0", _job(cap=6, speed=1.25, scene_sha=6), None),
        ("b", "runs/s31-aa/evidence/replay", _job(cap=6, speed=1.25, scene_sha=6), None),
        ("b", "runs/s31-bb/evidence/execution-0", _job(cap=3, speed=None, scene_sha=7, control=False), None),
        ("b", "runs/s31-cc/evidence/execution-0", _job(cap=4, speed=None, scene_sha=8, control=False), None),
    ]


def _collect(tmp_path, **kw):
    roots, root = _setup(tmp_path, **kw)
    return export.collect(roots, root, BATCHES)


# ---------- the rules ----------


def test_each_scene_gets_its_declared_speed_and_the_runs_are_counted_by_run_directory(tmp_path):
    doc = _collect(tmp_path)
    a = doc["batches"]["a"]
    assert (a["runs"], a["runs_with_commanded_humanoid"], a["runs_no_humanoid"],
            a["runs_protected_pedestrian_only"], a["other_build_manifests_left_out"]) == (5, 3, 1, 1, 1)
    assert [(s["speed_m_s"], s["source"], s["scenes"], s["runs"], s["capabilities"]) for s in a["speeds"]] == [
        (1.2, "declared", 1, 2, [5]), (1.3, "declared", 1, 1, [5])]
    scene = a["scenes"][0]
    assert (scene["scene_sha256"], scene["task_id"], scene["capability"], scene["speed_m_s"], scene["source"],
            scene["declared_m_s"], scene["capped"], scene["runs"]) == (_sha(1), "i27-s5-w1", 5, 1.2, "declared", 1.2,
                                                                       False, 2)
    assert len(scene["job_sha256"]) == 2 and scene["job_sha256"] == sorted(scene["job_sha256"])
    b = doc["batches"]["b"]
    assert b["runs"] == 3 and b["runs_with_commanded_humanoid"] == 3
    assert [(s["speed_m_s"], s["source"], s["scenes"], s["runs"]) for s in b["speeds"]] == [
        (0.0, "none_capability_4", 1, 1), (1.25, "declared", 1, 1), (3.2, "default", 1, 1)]


def test_the_default_is_the_walk_speed_outside_capability_3_and_the_run_speed_in_it(tmp_path):
    null = _job(cap=6, scene_sha=3)
    null["goal"]["command"]["speed_m_s"] = None  # CommandSpeed falls back for a null
    runs = [("a", "batch/a/raw/x/s11-l1", _job(cap=5, speed=None, scene_sha=1), None),
            ("a", "batch/a/raw/y/s11-l1", _job(cap=3, speed=0, scene_sha=2), None),
            ("a", "batch/a/raw/z/s11-l1", null, None)]
    a = _collect(tmp_path, runs=runs)["batches"]["a"]
    assert [(s["speed_m_s"], s["source"], s["capabilities"]) for s in a["speeds"]] == [
        (1.2, "default", [5, 6]), (3.2, "default", [3])]
    assert all(s["declared_m_s"] is None or s["declared_m_s"] == 0 for s in a["scenes"])


def test_a_declared_speed_above_the_cap_is_capped_outside_capability_3_and_a_negative_one_stands(tmp_path):
    runs = [("a", "batch/a/raw/x/s11-l1", _job(cap=5, speed=2.0, scene_sha=1), None),
            ("a", "batch/a/raw/y/s11-l1", _job(cap=3, speed=3.5, scene_sha=2), None),
            ("a", "batch/a/raw/z/s11-l1", _job(cap=6, speed=-1, scene_sha=3), None)]
    scenes = {s["scene_sha256"]: s for s in _collect(tmp_path, runs=runs)["batches"]["a"]["scenes"]}
    assert (scenes[_sha(1)]["speed_m_s"], scenes[_sha(1)]["capped"], scenes[_sha(1)]["declared_m_s"]) == (1.4, True, 2.0)
    assert (scenes[_sha(2)]["speed_m_s"], scenes[_sha(2)]["capped"]) == (3.5, False)
    assert (scenes[_sha(3)]["speed_m_s"], scenes[_sha(3)]["source"]) == (0.0, "standing_negative")


def test_capability_4_gives_no_speed_and_one_that_gives_a_speed_stops(tmp_path):
    runs = [("a", "batch/a/raw/x/s11-l1", _job(cap=4, speed=None, scene_sha=1, control=False), None)]
    scene = _collect(tmp_path, runs=runs)["batches"]["a"]["scenes"][0]
    assert (scene["speed_m_s"], scene["source"], scene["declared_m_s"]) == (0.0, "none_capability_4", None)
    # fix round 2 (N-M2): any declared speed stops, an explicit 0 (or -0) included, so "none given" stays true
    for i, speed in enumerate((0.8, 0, 0.0, -0.0)):
        runs = [("a", "batch/a/raw/x/s11-l1", _job(cap=4, speed=speed, scene_sha=1, control=False), None)]
        with pytest.raises(export.ExportError, match="capability-4 scene .* gives a speed"):
            _collect(tmp_path / str(i), runs=runs)


def test_a_null_speed_is_no_speed_and_counted_by_category(tmp_path):
    ball = _job(cap=1, actors=[{"actor_id": "ball", "prefab_id": "pvc_ball_v1"}], scene_sha=1, control=False)
    ball["goal"]["command"]["speed_m_s"] = None
    walker = _job(cap=5, scene_sha=2)
    walker["goal"]["command"]["speed_m_s"] = None
    runs = [("a", "batch/a/raw/x/s11-l1", ball, None), ("a", "batch/a/raw/y/s11-l1", walker, None)]
    doc = _collect(tmp_path, runs=runs)
    assert doc["batches"]["a"]["runs_speed_null"] == {"commanded": 1, "no_humanoid": 1, "protected_pedestrian": 0}
    assert doc["summary"]["runs_speed_null"]["no_humanoid"] == 1
    assert [(s["speed_m_s"], s["source"]) for s in doc["batches"]["a"]["speeds"]] == [(1.2, "default")]


def test_two_mutant_directories_with_one_scene_sha_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "MUTANT_BATCHES", ("a",))
    runs = [("a", "batch/a/raw/m1__goal_only/s11-l1", _job(scene_sha=1), None),
            ("a", "batch/a/raw/m1__goal_only/s22-l1", _job(scene_sha=1, seed=22), None)]
    assert len(_collect(tmp_path, runs=runs)["batches"]["a"]["scenes"]) == 1  # seeds of one mutant: one scene
    runs.append(("a", "batch/a/raw/m2__goal_only/s11-l1", _job(scene_sha=1, seed=33), None))
    with pytest.raises(export.ExportError, match=r"mutant directories that share a scene_sha256.*m1__goal_only.*m2"):
        _collect(tmp_path / "2", runs=runs)


CAR_RUNS = [("a", "batch/a/raw/v03/s11-l1", _job(cap=8, speed=3.0, actors=PEDESTRIAN_AND_CAR, scene_sha=1), None),
            ("a", "batch/a/raw/v10/s11-l1", _job(cap=8, speed=10.0, actors=PEDESTRIAN_AND_CAR, scene_sha=2), None),
            ("b", "runs/s31-aa/evidence/execution-0", _job(cap=9, speed=5.0, actors=PEDESTRIAN_AND_CAR, scene_sha=3),
             None),
            ("b", "runs/s31-bb/evidence/execution-0", _job(cap=9, speed=5.0, actors=PEDESTRIAN_AND_CAR, scene_sha=3),
             None)]
CAR_EXPORTS = {"a": {"file": "data/v4/x/measured.json", "list": "rows", "sets": ("gate",), "per": "run",
                     "review": (("/x/runs", ("gate",), "run"),)},
               "b": {"file": "data/v4/y/results.json", "list": "items", "sets": None, "per": "item",
                     "review": (("/y/speeds", None, "speed"),)}}


def _car_files(root, rows=None, items=None):
    (root / "data/v4/x").mkdir(parents=True, exist_ok=True)
    (root / "data/v4/y").mkdir(parents=True, exist_ok=True)
    rows = rows if rows is not None else [{"set": "gate", "v_cmd": 3.0}, {"set": "gate", "v_cmd": 10.0}]
    items = items if items is not None else [{"meta": {"v_cmd": 5.0}, "launches": 2}]
    (root / "data/v4/x/measured.json").write_text(json.dumps({"rows": rows}))
    (root / "data/v4/y/results.json").write_text(json.dumps({"items": items}))


def test_the_car_speed_is_pointed_to_the_wp8_exports_rows_of_each_batch(tmp_path, monkeypatch):
    """Fix round 2 (N-M1): the rows of each batch are selected by ``set`` (per run) or are items with their launches;
    the selection carries v_cmd and numbers the batch's runs exactly."""
    monkeypatch.setattr(export, "CAR_SPEED_EXPORTS", CAR_EXPORTS)
    roots, root = _setup(tmp_path, runs=CAR_RUNS)
    _car_files(root)
    car = export.collect(roots, root, BATCHES)["summary"]["car_speed"]
    assert car["reported_in"] == [
        {"batch": "a", "what": "batch A", "file": "data/v4/x/measured.json", "list": "rows", "sets": ["gate"],
         "per": "run", "review": [{"pointer": "/x/runs", "sets": ["gate"], "per": "run"}], "runs": 2},
        {"batch": "b", "what": "batch B", "file": "data/v4/y/results.json", "list": "items", "sets": None,
         "per": "item", "review": [{"pointer": "/y/speeds", "sets": None, "per": "speed"}], "runs": 2}]
    assert (car["reported_runs"], car["not_exported_runs"], car["field"]) == (4, 0, "goal.command.speed_m_s")


@pytest.mark.parametrize("rows, items, message", [
    # one row too few, one row too many (a substring test for "v_cmd" would pass both)
    ([{"set": "gate", "v_cmd": 3.0}], None, "cover 1 runs; the batch has 2"),
    ([{"set": "gate", "v_cmd": 3.0}] * 3, None, "cover 3 runs; the batch has 2"),
    (None, [{"meta": {"v_cmd": 5.0}, "launches": 3}], "cover 3 runs; the batch has 2"),
    # a selected row without v_cmd, a row without a set, an item without its launches
    ([{"set": "gate", "v_cmd": 3.0}, {"set": "gate"}], None, "no v_cmd"),
    ([{"set": "gate", "v_cmd": 3.0}, {"v_cmd": 3.0}], None, "has no set"),
    (None, [{"meta": {"v_cmd": 5.0}}], "no run count"),
    # a set of the file that belongs to none of its batches (the batch is missing from the scope)
    ([{"set": "gate", "v_cmd": 3.0}, {"set": "gate", "v_cmd": 10.0}, {"set": "refine", "v_cmd": 10.0}], None,
     r"set \['refine'\] belong to none of its batches"),
])
def test_car_speed_rows_that_do_not_number_the_batchs_runs_stop(tmp_path, monkeypatch, rows, items, message):
    monkeypatch.setattr(export, "CAR_SPEED_EXPORTS", CAR_EXPORTS)
    roots, root = _setup(tmp_path, runs=CAR_RUNS)
    _car_files(root, rows, items)
    with pytest.raises(export.ExportError, match=message):
        export.collect(roots, root, BATCHES)


def test_car_speed_of_a_batch_with_runs_other_than_the_protected_pedestrian_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "CAR_SPEED_EXPORTS", CAR_EXPORTS)
    runs = [*CAR_RUNS[:3], ("b", "runs/s31-bb/evidence/execution-0", _job(scene_sha=4), None)]
    roots, root = _setup(tmp_path, runs=runs)
    _car_files(root)
    with pytest.raises(export.ExportError, match="1 with the protected pedestrian only"):
        export.collect(roots, root, BATCHES)
    with pytest.raises(export.ExportError, match="missing"):
        export.collect(*_setup(tmp_path / "2", runs=CAR_RUNS), BATCHES)


def test_the_humanoid_is_found_by_the_builders_prefab_and_kind_rules():
    assert export.humanoid_actors({"actors": [{"actor_id": "worker", "prefab_id": "humanoid_worker_v1"}]}) == 1
    assert export.humanoid_actors({"actors": [{"actor_id": "w", "base": "humanoid_v1", "actor_kind": "x"}]}) == 1
    assert export.humanoid_actors({"actors": [{"actor_id": "w", "role": "humanoid"}]}) == 1
    assert export.humanoid_actors({"actors": [{"actor_id": "humanoid_7"}]}) == 1  # the prefab falls back to the id
    assert export.humanoid_actors({"actors": {"humanoid": {"pose": {}}}}) == 1  # an object of actors
    assert export.humanoid_actors({"robots": {"h": {"actor_kind": "humanoid"}}}) == 1
    assert export.humanoid_actors({"actors": [{"actor_id": "box", "actor_kind": "dynamic"}]}) == 0
    assert export.humanoid_actors({}) == 0
    with pytest.raises(export.ExportError, match="both a car or Jackal and a humanoid"):
        export.humanoid_actors({"actors": [{"actor_id": "x", "prefab_id": "street_car_v1", "actor_kind": "humanoid"}]})


def test_the_same_scene_with_different_speeds_stops_and_lists_them(tmp_path):
    runs = [("a", "batch/a/raw/x/s11-l1", _job(speed=1.2, scene_sha=1), None),
            ("a", "batch/a/raw/x/s22-l1", _job(speed=1.3, scene_sha=1), None),
            ("b", "runs/s31-aa/evidence/execution-0", _job(speed=1.0, scene_sha=9), None),
            ("b", "runs/s31-bb/evidence/execution-0", _job(speed=1.1, scene_sha=9), None)]
    with pytest.raises(export.ExportError) as error:
        _collect(tmp_path, runs=runs)
    text = str(error.value)
    assert f"a {_sha(1)}" in text and f"b {_sha(9)}" in text and "1.2" in text and "1.3" in text


def test_a_run_whose_scenes_fall_in_different_categories_stops(tmp_path):
    runs = [("b", "runs/s31-aa/evidence/execution-0", _job(scene_sha=1), None),
            ("b", "runs/s31-aa/evidence/execution-1", _job(cap=2, actors=JACKAL, speed=None, scene_sha=2), None)]
    with pytest.raises(export.ExportError, match="runs/s31-aa.*more than one category"):
        _collect(tmp_path, runs=runs)


def test_a_control_scene_of_another_capability_or_humanoid_count_stops(tmp_path):
    job = _job(scene_sha=1)
    job["control_scene"] = _scene(6, HUMANOID)
    with pytest.raises(export.ExportError, match="control_scene.*capability"):
        _collect(tmp_path, runs=[("a", "batch/a/raw/x/s11-l1", job, None)])
    job = _job(scene_sha=1, forced_entry_scene=_scene(5, []))
    with pytest.raises(export.ExportError, match="forced_entry_scene.*humanoid"):
        _collect(tmp_path / "2", runs=[("a", "batch/a/raw/x/s11-l1", job, None)])


@pytest.mark.parametrize("change, message", [
    ({"capability": "5"}, "no integer capability"),
    ({"scene_sha256": "abc"}, "scene_sha256"),
])
def test_a_job_that_does_not_fit_stops(tmp_path, change, message):
    job = _job(scene_sha=1)
    if "capability" in change:
        job["scene"]["capability"] = change["capability"]
    else:
        job.update(change)
    with pytest.raises(export.ExportError, match=message):
        _collect(tmp_path, runs=[("a", "batch/a/raw/x/s11-l1", job, None)])


def test_a_speed_that_is_not_a_number_and_a_calibration_program_stop(tmp_path):
    job = _job(scene_sha=1)
    job["goal"]["command"]["speed_m_s"] = "fast"
    with pytest.raises(export.ExportError, match="speed_m_s is not a number"):
        _collect(tmp_path, runs=[("a", "batch/a/raw/x/s11-l1", job, None)])
    job = _job(scene_sha=1, calibration_reach=[])
    with pytest.raises(export.ExportError, match="calibration_reach"):
        _collect(tmp_path / "2", runs=[("a", "batch/a/raw/x/s11-l1", job, None)])


def test_a_job_whose_bytes_are_not_the_ones_built_json_records_stops(tmp_path):
    roots, root = _setup(tmp_path)
    (roots["store"] / "batch/a/raw/ge1/s11-l1/job.json").write_text(json.dumps(_job(speed=1.2, scene_sha=1)) + " ")
    with pytest.raises(export.ExportError, match="sha256"):
        export.collect(roots, root, BATCHES)


def test_a_built_json_that_is_not_the_registered_one_or_has_other_batches_stops(tmp_path):
    roots, root = _setup(tmp_path)
    with pytest.raises(export.ExportError, match="batches"):
        export.collect(roots, root, BATCHES[:1])
    (root / export.BUILT).write_text((root / export.BUILT).read_text() + "\n")
    with pytest.raises(export.ExportError, match="MANIFEST"):
        export.collect(roots, root, BATCHES)


@pytest.mark.parametrize("key, value", [("humanoid_speed_command_field", "pace_m_s"),
                                        ("humanoid_speed_protected_rule", "scenarioCapability == 8"),
                                        ("humanoid_walk_speed_default_m_s", None),
                                        ("humanoid_actor_loop_robots", "bots"),
                                        ("humanoid_actor_loop_array", 'StringAt(actor, "name", "actor_" + index)'),
                                        ("goal_command_speed_car", "Max"),
                                        ("goal_command_speed_jackal_condition", 'IntAt(rootSpec, "capability", 0) == 6'),
                                        ("humanoid_speed_command_number_test", "speed.Kind == JsonKind.Float")])
def test_a_setup_export_whose_rule_lines_differ_or_are_missing_stops(tmp_path, key, value):
    with pytest.raises(export.ExportError, match=key):
        _collect(tmp_path, params=_params({key: value}))


# ---------- only the speed is copied ----------


def test_only_the_speed_and_the_scene_identifiers_are_taken_from_a_job():
    job = _job(scene_sha=1, goal_text=LONG_TEXT)
    job["scene"]["note"] = LONG_TEXT
    got = export.extract(job, "x/job.json")
    assert set(got) == {"task_id", "scene_sha256", "capability", "declared_m_s", "speed_null", "humanoid_actors"}
    assert LONG_TEXT not in json.dumps(got)


def test_a_long_text_under_goal_does_not_reach_the_output(tmp_path, capsys):
    runs = [("a", "batch/a/raw/x/s11-l1", _job(scene_sha=1, goal_text=LONG_TEXT), None)]
    roots, root = _setup(tmp_path, runs=runs)
    assert export.main(["--store", str(roots["store"]), "--data", str(roots["data"]), "--root", str(root)],
                       batches=BATCHES) == 0
    out = (root / export.OUTPUT).read_text(encoding="utf-8")
    assert "registered wording" not in out and "source_wordings" not in out and "prompt" not in out
    printed = capsys.readouterr()
    assert "registered wording" not in printed.out + printed.err


# ---------- output ----------


def test_main_is_deterministic_sorted_store_relative_and_registers_the_manifest(tmp_path, capsys):
    roots, root = _setup(tmp_path)
    argv = ["--store", str(roots["store"]), "--data", str(roots["data"]), "--root", str(root)]
    assert export.main(argv, batches=BATCHES) == 0
    path = root / export.OUTPUT
    first = path.read_bytes()
    assert export.main(argv, batches=BATCHES) == 0
    assert path.read_bytes() == first
    doc = json.loads(first)
    assert doc["schema"] == export.SCHEMA
    assert not {k for k in doc["summary"] if "time" in k or "date" in k or k.endswith("_at") and k != "read_at"}
    for batch in doc["batches"].values():
        assert [s["scene_sha256"] for s in batch["scenes"]] == sorted(s["scene_sha256"] for s in batch["scenes"])
        assert [s["speed_m_s"] for s in batch["speeds"]] == sorted(s["speed_m_s"] for s in batch["speeds"])
        assert batch["dir_shown"].startswith(("<store>/", "<data>/"))
    assert str(tmp_path) not in first.decode()
    entry = json.loads((root / "data/MANIFEST.json").read_text())["files"][export.OUTPUT]
    assert entry["sha256"] == sha256_file(path) and entry["exporter"] == "analysis/export_humanoid_speed.py"
    assert entry["original_path"].startswith(f"{roots['store']}/batch/a/raw")
    assert verify_manifest(root / "data/MANIFEST.json", root) == []


def test_main_writes_nothing_when_a_check_fails(tmp_path, capsys):
    runs = [("a", "batch/a/raw/x/s11-l1", _job(speed=1.2, scene_sha=1), None),
            ("a", "batch/a/raw/x/s22-l1", _job(speed=1.3, scene_sha=1), None)]
    roots, root = _setup(tmp_path, runs=runs)
    assert export.main(["--store", str(roots["store"]), "--data", str(roots["data"]), "--root", str(root)],
                       batches=BATCHES) == 1
    assert "different" in capsys.readouterr().err
    assert not (root / export.OUTPUT).exists()


def test_the_summary_states_the_rules_and_the_code_lines(tmp_path):
    s = _collect(tmp_path)["summary"]
    assert s["field"] == "goal.command.speed_m_s"
    assert s["read_at"]["file"] == "SceneBuilderV3.cs" and isinstance(s["read_at"]["line"], int)
    assert (s["default_walk_m_s"], s["default_run_m_s"], s["cap_m_s"]) == (1.2, 3.2, 1.4)
    assert "capabilities 8 and 9" in s["has_humanoid_rule"] and "scene_sha256" in s["scene_key_rule"]
    assert (s["runs"], s["runs_with_commanded_humanoid"], s["runs_no_humanoid"],
            s["runs_protected_pedestrian_only"], s["other_build_manifests_left_out"]) == (8, 6, 1, 1, 1)
    assert s["scenes_with_commanded_humanoid"] == 5
    assert (s["scenes_default"], s["scenes_capped"], s["scenes_none_capability_4"], s["scenes_standing_negative"]) == (
        1, 0, 1, 0)
    # every code line S14.2 cites is in the summary, with its file and line
    for key in export.EVIDENCE:
        assert set(s[key]) >= {"file", "line", "line_text"}, key
    assert s["car_speed"]["not_exported_runs"] == 1 and s["car_speed"]["reported_in"] == []


# ---------- the committed output ----------


def test_the_committed_output_is_registered():
    """The MANIFEST pin and the absolute original path only (a stale pin once the bundle's table rewrites the file)."""
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][export.OUTPUT]
    assert entry["sha256"] == sha256_file(COMMITTED)
    for path in entry["original_path"].split("; "):
        assert path.startswith((f"{export.STORE_DEFAULT}/", f"{export.DATA_DEFAULT}/")), path


def test_the_committed_output_names_the_built_json_it_read():
    """The pin of built.json only (as above)."""
    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    assert doc["summary"]["built_sha256"] == sha256_file(REPO / export.BUILT)


def test_the_committed_output_is_small_and_covers_the_pedestrian_exports_batches():
    from analysis.export_pedestrian_built import BATCHES as PED_BATCHES

    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    assert COMMITTED.stat().st_size < 200_000
    assert sorted(doc["batches"]) == sorted(name for name, *_ in PED_BATCHES)
    built = json.loads((REPO / export.BUILT).read_text(encoding="utf-8"))
    for name, batch in doc["batches"].items():
        b = built["batches"][name]
        assert batch["runs"] == b["runs"], name
        assert batch["other_build_manifests_left_out"] == b["other_build_manifests_total"], name
        assert batch["runs"] == (batch["runs_with_commanded_humanoid"] + batch["runs_no_humanoid"]
                                 + batch["runs_protected_pedestrian_only"]), name
        assert all(s["source"] in export.SOURCES for s in batch["speeds"]), name
    s = doc["summary"]
    assert (s["field"], s["read_at"]["file"]) == ("goal.command.speed_m_s", "SceneBuilderV3.cs")


def test_the_car_speed_exports_select_each_wp8_batch_by_the_wp8_eval_exports_sets():
    """Fix round 2 (N-M1): the ``set`` values per WP8-v2 batch are the WP8 eval export's, and the committed summary
    names every WP8 batch, in the pedestrian export's order."""
    from analysis.export_pedestrian_built import BATCHES as PED_BATCHES
    from analysis.export_wp8_eval_v4 import BATCHES as WP8_BATCHES
    from tests.test_export_pedestrian_built import WP8_NAMES

    assert sorted(export.CAR_SPEED_EXPORTS) == sorted(WP8_NAMES)
    for name, spec in export.CAR_SPEED_EXPORTS.items():
        if spec["sets"] is not None:
            assert tuple(spec["sets"]) == WP8_BATCHES[WP8_NAMES[name]]["sets"], name
    car = json.loads(COMMITTED.read_text(encoding="utf-8"))["summary"]["car_speed"]
    assert [r["batch"] for r in car["reported_in"]] == [n for n, *_ in PED_BATCHES if n in export.CAR_SPEED_EXPORTS]
