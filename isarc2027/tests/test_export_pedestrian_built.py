"""``analysis/export_pedestrian_built.py`` (A41 fix rounds 2 and 3, PM R365): the crossing pedestrian as built and
declared, runs counted by run directory."""

import csv
import json
import re
from pathlib import Path

import pytest

import analysis.export_pedestrian_built as export
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / export.OUTPUT
BATCHES = (("a", "store", "batch/a/raw", "batch A"), ("b", "store", "batch/b", "batch B"),
           ("c", "data", "runs", "batch C"))
CROSSING_PATH = [{"x": -4.0, "z": 50.0}, {"x": 4.0, "z": 50.0}]


def _run(store, rel, *, mass=80.0, declared_mass=80.0, radius=0.22499999403953552, length=1.75, ped=True,
         radius_length=False, hazard_index=0, yard=True, yard_in_manifest=False, job=True, collider="CapsuleCollider",
         built_hazards=1, scene_hazards=1, scene_crossing=None, path=CROSSING_PATH):
    run = store / rel
    run.mkdir(parents=True)
    hazards = [{"id": "prop:obstruction", "kind": "obstruction"}] * hazard_index
    bodies = [{"id": "car", "articulation_links": 0, "mass_kg": 1350.0}]
    if ped:
        bodies.append({"id": "pedestrian", "articulation_links": 0, "collider_type": collider,
                       "collider_radius_m": radius, "collider_length_m": length, "mass_kg": mass})
        hazards = hazards + [{"id": "pedestrian", "kind": "protected_actor"}] * built_hazards
    manifest = {"bodies": bodies, "as_built": {"hazards": hazards}}
    if yard_in_manifest:
        manifest["visual"] = ["pedestrian_01"]
    (run / "build_manifest.json").write_text(json.dumps(manifest))
    collider_spec = {"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}
    if radius_length:
        collider_spec.update(radius_m=0.3, length_m=1.8)
    crossing = ped if scene_crossing is None else scene_crossing
    scene = {"bodies": [{"body_id": "pedestrian", "mass_kg": declared_mass, "colliders": [collider_spec]}],
             "hazards": [{"actor_id": "x", "kind": "obstruction"}] * hazard_index
             + ([{"actor_id": "pedestrian", "kind": "protected_actor", "path": path}] * scene_hazards
                if crossing else [])}
    if yard:
        scene["base_scene"] = {"objects": {"pedestrian_01": {"physics": {"mass_kg": 70.0, "role": "kinematic_mover"},
                                                             "motion": {"kind": "scripted_path"}}}}
    if job:
        (run / "job.json").write_text(json.dumps({"scene": scene}))


def _root(tmp_path, base_scene=True):
    root = tmp_path / "root"
    (root / "data/v4/setup_params").mkdir(parents=True)
    params = {"parameters": {"pedestrian_capsule_radius_m": {"value": 0.225},
                             "pedestrian_capsule_height_m": {"value": 1.75}, "pedestrian_mass_kg": {"value": 20.0}}}
    if base_scene:
        params["refs"] = [{"sha": "e" * 40}]
        params["base_scene_reads"] = {"what": "only HasStreetCar reads base_scene", "by_ref": {"e" * 40: {
            "path": "SceneBuilderV3.cs", "line": 1924, "line_text": 'if (!root.TryGet("base_scene", ...'}}}
    (root / export.SETUP_PARAMS).write_text(json.dumps(params))
    return root


def _roots(tmp_path, **kw):
    store, data = tmp_path / "store", tmp_path / "data"
    _run(store, "batch/a/raw/item1/s11-l1", **kw)
    _run(store, "batch/a/raw/item1/s22-l1", hazard_index=1)
    _run(store, "batch/b/runs/r1/evidence/execution-0", ped=False)
    # one run directory with an execution and a replay: one run, two build manifests
    _run(data, "runs/s31-aa/evidence/execution-0")
    _run(data, "runs/s31-aa/evidence/replay")
    # not runs: a smoke launch, a crashed attempt and the EditMode suite (checked, counted apart)
    _run(store, "batch/b/smoke/launches/x/r01-a1/evidence")
    _run(store, "batch/b/runs/r2/s22-l1-attempt1-unity_crash")
    _run(store, "batch/b/editmode-xcheck/suite-1", ped=False, job=False)
    return {"store": store, "data": data}


def test_runs_are_counted_by_run_directory_and_other_build_manifests_apart(tmp_path):
    doc = export.collect(_roots(tmp_path), _root(tmp_path), BATCHES)
    s = doc["summary"]
    assert (s["build_manifests"], s["runs_with_crossing_pedestrian"], s["build_manifests_with_crossing_pedestrian"],
            s["other_build_manifests"], s["other_build_manifests_with_crossing_pedestrian"]) == (8, 3, 6, 3, 2)
    c = doc["batches"]["c"]
    assert (c["build_manifests"], c["runs"], c["runs_with_crossing_pedestrian"]) == (2, 1, 1)
    assert {f["run"] for f in c["files"]} == {"runs/s31-aa"} and c["dir_shown"] == "<data>/runs"
    b = doc["batches"]["b"]
    assert b["other_build_manifests"] == {"EditMode test suite": 1, "crashed attempt": 1, "smoke launch": 1}
    assert (b["runs"], b["runs_with_crossing_pedestrian"]) == (1, 0)


def test_a_launch_attempt_the_wp_export_does_not_count_is_other_and_an_unlisted_attempt_stops(tmp_path, monkeypatch):
    store = tmp_path / "store"
    _run(store, "v4/wpx/launches/s31-aa/r01-a1/evidence")  # crashed or superseded: counted=False
    _run(store, "v4/wpx/launches/s31-aa/r01-a2/evidence")  # the retry: counted=True
    root = _root(tmp_path)
    (root / "data/v4/wpx").mkdir(parents=True)
    rows = "run_id,counted,dir\ns31-aa,False,launches/s31-aa/r01-a1\ns31-aa,True,launches/s31-aa/r01-a2\n"
    (root / "data/v4/wpx/launches.csv").write_text(rows)
    monkeypatch.setattr(export, "LAUNCH_EXPORTS", {"wpx": ("data/v4/wpx/launches.csv", "v4/wpx")})
    batches = (("wpx", "store", "v4/wpx", "WP x"),)
    b = export.collect({"store": store, "data": store}, root, batches)["batches"]["wpx"]
    assert (b["runs"], b["runs_with_crossing_pedestrian"]) == (1, 1)
    assert b["other_build_manifests"] == {export.NOT_COUNTED_ATTEMPT: 1}
    assert b["other_build_manifests_with_crossing_pedestrian"] == 1
    (root / "data/v4/wpx/launches.csv").write_text("run_id,counted,dir\ns31-aa,True,launches/s31-aa/r01-a2\n")
    with pytest.raises(export.ExportError, match="v4/wpx/launches/s31-aa/r01-a1 has no row in its WP export"):
        export.collect({"store": store, "data": store}, root, batches)


def test_an_mev_task_folds_into_its_baseline_and_one_run_per_arm(tmp_path):
    data = tmp_path / "data"
    for sub in ("baseline", "memory_off/round-1", "memory_off/round-2", "memory_on/round-1"):
        _run(data, f"runs/mev/tasks/s31-m8-1/seed-11/evidence/{sub}")
    batches = (("mev", "data", "runs/mev/tasks", "MEV"),)
    b = export.collect({"store": data, "data": data}, _root(tmp_path), batches)["batches"]["mev"]
    assert (b["build_manifests"], b["runs"], b["runs_with_crossing_pedestrian"]) == (4, 3, 3)
    assert {f["run"].rsplit("/", 1)[-1] for f in b["files"]} == {"baseline", "memory_off", "memory_on"}


def test_run_dir_strips_the_parts_of_one_run():
    assert export.run_dir("v4/x/runs/s31-ab/evidence/execution-2/build_manifest.json") == "v4/x/runs/s31-ab"
    assert export.run_dir("v4/x/runs/s31-ab/evidence/replay/build_manifest.json") == "v4/x/runs/s31-ab"
    assert export.run_dir("v4/x/runs/s31-ab/evidence/evidence-launch.failed-1-suite/build_manifest.json") == (
        "v4/x/runs/s31-ab")
    assert export.run_dir("v4/wp8/raw/item/s11-l1/build_manifest.json") == "v4/wp8/raw/item/s11-l1"
    assert export.run_dir("runs/mev/tasks/t/seed-11/evidence/memory_on/round-2/build_manifest.json") == (
        "runs/mev/tasks/t/seed-11/evidence/memory_on")
    assert export.other_kind("v4/wp4/smoke/launches/x/build_manifest.json") == "smoke launch"
    assert export.other_kind("v4/wp4/launches/x/build_manifest.json") is None


def test_the_values_and_the_code_evidence_are_recorded(tmp_path):
    doc = export.collect(_roots(tmp_path), _root(tmp_path), BATCHES)
    s = doc["summary"]
    assert (s["built_collider_type"], s["built_radius_m"], s["built_length_m"], s["built_mass_kg"]) == (
        "CapsuleCollider", 0.225, 1.75, 80.0)
    assert s["yard_pedestrian_in_build_manifests"] == 0 and "yard_pedestrian_built_runs" not in s
    assert s["yard_pedestrian_not_built_because"]["read_at"] == "SceneBuilderV3.cs:1924"
    assert [n["set"] for n in s["not_checked"]] == [name for name, _why in export.NOT_CHECKED]
    assert doc["batches"]["a"]["protected_hazard_index"] == {"0": 1, "1": 1}
    assert all(len(f["sha256"]) == 64 for b in doc["batches"].values() for f in b["files"])


@pytest.mark.parametrize("kw, message", [
    ({"declared_mass": 70.0}, "declared mass 70.0, built 80.0"),
    ({"radius_length": True}, "declares the capsule with radius_m and length_m"),
    ({"job": False}, "no job.json"),
    ({"mass": 90.0, "declared_mass": 90.0}, "built with different values"),
    ({"collider": "BoxCollider"}, "built with different values"),
    # the hazard-count stops (M3): built side and scene side, 0 and 2
    ({"built_hazards": 0}, "0 built hazards are the pedestrian as a protected actor"),
    ({"built_hazards": 2}, "2 built hazards are the pedestrian as a protected actor"),
    ({"scene_hazards": 2}, "2 scene hazards are the pedestrian as a protected actor"),
    ({"scene_crossing": False}, "0 scene hazards are the pedestrian as a protected actor"),
    # fail closed both ways (M3): the scene declares the crossing pedestrian, the build has none
    ({"ped": False, "scene_crossing": True}, "declares the protected crossing pedestrian, the build has 0"),
])
def test_a_run_that_does_not_fit_stops(tmp_path, kw, message):
    with pytest.raises(export.ExportError, match=message):
        export.collect(_roots(tmp_path, **kw), _root(tmp_path), BATCHES)


def test_a_protected_pedestrian_that_stands_still_is_not_a_crossing():
    scene = {"hazards": [{"actor_id": "pedestrian", "kind": "protected_actor",
                          "path": [{"x": 1.0, "z": 2.0}, {"x": 1.2, "z": 2.0}]}]}
    assert export._crossing_hazards(scene) == []
    scene["hazards"][0]["path"] = CROSSING_PATH
    assert len(export._crossing_hazards(scene)) == 1


def test_a_single_collider_type_other_than_a_capsule_and_a_non_default_size_stop(tmp_path):
    store = tmp_path / "store"
    _run(store, "batch/a/raw/x/s11-l1", collider="BoxCollider")
    with pytest.raises(export.ExportError, match="not a capsule"):
        export.collect({"store": store, "data": store}, _root(tmp_path), BATCHES[:1])
    store = tmp_path / "store2"
    _run(store, "batch/a/raw/x/s11-l1", radius=0.3)
    with pytest.raises(export.ExportError, match="not the builder's defaults"):
        export.collect({"store": store, "data": store}, _root(tmp_path / "r2"), BATCHES[:1])


def test_without_the_code_evidence_for_base_scene_the_export_stops(tmp_path):
    with pytest.raises(export.ExportError, match="no base_scene_reads"):
        export.collect(_roots(tmp_path), _root(tmp_path, base_scene=False), BATCHES)


# the WP8 batches here -> the WP8 eval export's batch names (analysis/export_wp8_eval_v4.py BATCHES)
WP8_NAMES = {"wp8_frozen_speed": "wp8-sweep-speed", "wp8_frozen_brakecal": "wp8-sweep-brakecal",
             "wp8v2_gate": "wp8v2-gate", "wp8v2_grid": "wp8v2-grid", "wp8v2_brakecal": "wp8v2-brake-cal",
             "wp8v2_densify": "wp8v2-densify"}


def _committed() -> dict:
    return json.loads(COMMITTED.read_text(encoding="utf-8"))


# The committed export's checks are split by what each one reads (A44 fix round 1), so that in the anonymous bundle
# each failure has one cause: the MANIFEST entry (a stale pin there: the table rewrites the file and its path), the
# paper's \WpFourCarN (overleaf/main.tex: a missing input there) and the export's own content.


def test_the_committed_export_is_registered_with_absolute_store_paths():
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][export.OUTPUT]
    assert entry["sha256"] == sha256_file(COMMITTED)
    # M2 (PM R362): the original path is the absolute store path, like every other entry
    assert entry["original_path"].startswith(f"{export.DATA_DEFAULT}/") and "<store>" not in entry["original_path"]
    assert f"{export.STORE_DEFAULT}/v4/wp1-mutation/batch1/raw-mutants" in entry["original_path"]


def test_the_committed_export_has_the_counted_wp4_launches_of_the_paper():
    doc = _committed()
    # fix round 4 (I-1): the attempts the WP4 exports do not count are not runs, so each WP4 arm has the counted
    # vehicle launches of \WpFourCarN
    macro = re.search(r"\\newcommand\{\\WpFourCarN\}\{(\d+)\}", (REPO / "overleaf/main.tex").read_text(encoding="utf-8"))
    for name in ("wp4_before", "wp4_after"):
        assert doc["batches"][name]["runs_with_crossing_pedestrian"] == int(macro.group(1)), name


def test_the_committed_export_states_what_the_supplement_says():
    doc = _committed()
    s = doc["summary"]
    params = json.loads((REPO / export.SETUP_PARAMS).read_text(encoding="utf-8"))
    p = params["parameters"]
    assert (s["built_radius_m"], s["built_length_m"]) == (p["pedestrian_capsule_radius_m"]["value"],
                                                          p["pedestrian_capsule_height_m"]["value"])
    assert s["built_mass_kg"] == s["declared_mass_kg"] != p["pedestrian_mass_kg"]["value"]
    assert s["radius_and_length_declared_build_manifests"] == 0 and s["yard_pedestrian_in_build_manifests"] == 0
    # M1: the conclusion rests on the code (the one base_scene read), not on the manifests
    primary = params["base_scene_reads"]["by_ref"]["e0e747b9e686e907c25b3a64ecbb5beb6e88b988"]
    assert s["yard_pedestrian_not_built_because"]["read_at"] == f"{primary['path']}:{primary['line']}"
    assert list(doc["batches"]) == sorted(name for name, *_ in export.BATCHES)
    # I1: the run sets the re-review found missing are read
    for name in ("wp1_mutants", "wp1_parents", "wp7_rollback", "fig2_t17b", "fig2_t17b_repeat", "fig2_t19b",
                 "stage31", "stage31_mev"):
        assert doc["batches"][name]["build_manifests"] > 0, name
    assert doc["batches"]["wp1_mutants"]["runs_with_crossing_pedestrian"] > 0
    # I2: runs are counted by run directory, fewer than the build manifests where replays exist
    assert s["runs_with_crossing_pedestrian"] < s["build_manifests_with_crossing_pedestrian"]
    for name in ("wp4_before", "wp4_after", "wp7_rollback"):
        assert doc["batches"][name]["runs"] == sum(
            1 for row in csv.DictReader((REPO / export.LAUNCH_EXPORTS[name][0]).open(encoding="utf-8"))
            if row["counted"] == "True"), name
    # A45 fix round 2 (N-I2): every WP8 batch of the WP8 eval export (the WP8-v2 gate batch included) is read, with
    # the export's number of runs
    from analysis.export_wp8_eval_v4 import BATCHES as WP8_BATCHES

    assert sorted(WP8_NAMES.values()) == sorted(WP8_BATCHES)
    assert sorted(n for n, *_ in export.BATCHES if n.startswith("wp8")) == sorted(WP8_NAMES)
    for name, wp8 in WP8_NAMES.items():
        b = doc["batches"][name]
        assert b["runs"] == b["runs_with_crossing_pedestrian"] == WP8_BATCHES[wp8]["records"], name
    # M-1: the registered MEV runs are read
    assert doc["batches"]["stage31_mev"]["runs_with_crossing_pedestrian"] > 0
    assert all(not f["build_manifest"].startswith("/") for b in doc["batches"].values() for f in b["files"])
