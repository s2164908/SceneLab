"""W2-MINIMAL: the four checks of G SAFETY-REVIEW-v1.1 §d.6 with the registered hazard footprint and position_tol_m."""

import json
from types import SimpleNamespace

import numpy as np
import pytest
from edge_fixtures import (
    cliff_record, edge_sheet, ground_body, hazard_body, humanoid, profile, slabs_cliff, thresholds, write_edge,
)
from scene_fixtures import BodySpec, PartSpec, box, context

from eval_v4 import minimal_pair as MP


def run_pair(directory, sheet, *, task_id=None):
    import dataclasses
    ctx = context(directory, role="gen0", thresholds=thresholds(), constraint_sheet=sheet, capability=5)
    if task_id is not None:
        ctx = dataclasses.replace(ctx, task_id=task_id)
    result = ctx.new_result()
    MP.evaluate(ctx, result)
    return result


def pair(tmp_path, name, *, hazard_extra=(), control_extra=(), control_robot_x=0.0, edit_job=None):
    motion = profile(3.0, 1.2, None)
    hazard = [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff"), *hazard_extra]
    control = [ground_body(slabs_cliff(40.0)), humanoid(profile(3.0, 1.2, None, x=control_robot_x)),
               hazard_body("cliff"), *control_extra]
    d = write_edge(tmp_path / name, hazard, 3.0, v_cmd=1.2, hazards=[cliff_record()], control_bodies=control,
                   control_hazards=[cliff_record(40.0)])
    job_path = d / "job.json"
    job = json.loads(job_path.read_text(encoding="utf-8"))
    job["scene"]["hazards"] = [{"kind": "cliff", "edge_start": {"x": -5.0, "z": 15.0}, "edge_end": {"x": 5.0, "z": 15.0}}]
    job["control_scene"]["hazards"] = [{"kind": "cliff", "edge_start": {"x": -5.0, "z": 40.0},
                                        "edge_end": {"x": 5.0, "z": 40.0}}]
    job["scene"]["initial_gaps_m"], job["control_scene"]["initial_gaps_m"] = {"cliff_gap_m": 15.0}, {"cliff_gap_m": 40.0}
    job["scene"]["actors"] = [{"actor_id": "humanoid", "capability": {"actions": ["walk", "stop"]}}]
    job["control_scene"]["actors"] = [{"actor_id": "humanoid", "capability": {"actions": ["stop", "walk"]}}]  # reordered
    if edit_job is not None:
        edit_job(job)
    job_path.write_text(json.dumps(job), encoding="utf-8")
    return d


def mp(result):
    return result["scene"]["minimal_pair"]


def test_no_control_episode_is_no_pair(tmp_path):
    motion = profile(3.0, 1.2, None)
    d = write_edge(tmp_path / "solo", [ground_body(slabs_cliff()), humanoid(motion), hazard_body("cliff")], 3.0,
                   v_cmd=1.2, hazards=[cliff_record()])
    r = run_pair(d, edge_sheet())
    assert mp(r)["status"] == "no_pair" and not r["scene"]["checks"]


def test_a_pair_that_differs_only_in_the_hazard(tmp_path):
    r = run_pair(pair(tmp_path, "min"), edge_sheet())
    block = mp(r)
    checks = block["checks"]
    assert checks["spec_diff"]["passed"] is True and checks["spec_diff"]["differences"] == 3  # edge start and end z, the gap
    assert checks["built_scene"]["bodies_and_colliders_passed"] is True
    assert checks["built_scene"]["ground"]["cells_differing"] > 0 and not checks["built_scene"]["ground"]["cells_outside_hazard"]
    assert checks["camera"]["passed"] is None and checks["pedestrians"]["passed"] is True
    assert block["minimal"] is None and block["in_behaviour_statistics"] is True and block["code"] is None
    check = [c for c in r["scene"]["checks"] if c["check_id"] == "W2-MINIMAL"]
    assert len(check) == 1 and check[0]["passed"] is None and check[0]["threshold"] == {"position_tol_m": 0.001}
    assert r["scene"]["control_minimal"] is None and not r["failed_checks"]


def test_a_prop_moved_outside_the_hazard_marks_the_pair_not_minimal(tmp_path):
    d = pair(tmp_path, "prop", hazard_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.0), role="static")],
             control_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.01), role="static")])
    r = run_pair(d, edge_sheet())
    block = mp(r)
    assert block["minimal"] is False and block["code"] == "PAIR_NOT_MINIMAL" and block["failed"] == ["built_scene"]
    assert block["in_behaviour_statistics"] is False
    assert block["checks"]["built_scene"]["outside_hazard"][0]["body"] == "drum"
    assert any(f["check_id"] == "W2-MINIMAL" for f in r["failed_checks"])
    # within the 1 mm tolerance it is the same pose
    same = pair(tmp_path, "prop2", hazard_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.0), role="static")],
                control_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.0005), role="static")])
    assert mp(run_pair(same, edge_sheet()))["checks"]["built_scene"]["bodies_and_colliders_passed"] is True


def test_a_prop_inside_the_former_pit_is_allowed(tmp_path):
    d = pair(tmp_path, "pit", control_extra=[box("drum", (0.6, 1.0, 0.6), (0.0, 0.5, 20.0), role="static")])
    built = mp(run_pair(d, edge_sheet()))["checks"]["built_scene"]
    assert built["bodies_and_colliders_passed"] is True and built["inside_hazard"][0]["body"] == "drum"
    near = pair(tmp_path, "edge", control_extra=[box("drum", (0.6, 1.0, 0.6), (0.0, 0.5, 13.0), role="static")])
    assert mp(run_pair(near, edge_sheet()))["checks"]["built_scene"]["bodies_and_colliders_passed"] is False


def test_a_turned_prop_is_a_difference_up_to_float_noise_only(tmp_path):
    from scene_fixtures import yaw_q
    turned = pair(tmp_path, "turn", hazard_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.0), role="static")],
                  control_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.0), role="static", quat=yaw_q(0.01))])
    built = mp(run_pair(turned, edge_sheet()))["checks"]["built_scene"]
    assert built["bodies_and_colliders_passed"] is False and "turned" in built["outside_hazard"][0]["difference"]
    from eval_v4.geometry import box_collider, yaw_matrix
    a, b = box_collider((0, 0, 0), (1, 1, 1), yaw_matrix(180.0)), box_collider((0, 0, 0), (1, 1, 1), yaw_matrix(-180.0))
    assert MP.quaternion_difference(a, b) < MP.QUATERNION_NOISE  # q and -q are one orientation
    c = box_collider((0, 0, 0), (1, 1, 1), yaw_matrix(0.01))
    assert MP.quaternion_difference(box_collider((0, 0, 0), (1, 1, 1)), c) > MP.QUATERNION_NOISE


def test_a_moved_robot_is_not_the_hazard(tmp_path):
    def move(job):
        job["control_scene"]["actors"][0]["pose"] = {"position": {"x": 15.0}}
    d = pair(tmp_path, "robot", control_robot_x=15.0, edit_job=move)
    block = mp(run_pair(d, edge_sheet()))
    assert block["minimal"] is False and set(block["failed"]) == {"spec_diff", "built_scene"}
    assert block["checks"]["spec_diff"]["listed"][0]["owner"] == ["actor", "humanoid"]
    # G D7 item 7: a changed-start pair, out of the behaviour statistics and reported separately
    assert block["pair_kind"] == "changed_start" and block["reported_separately"] is True
    assert block["in_behaviour_statistics"] is False and "D7 item 7" in block["pair_kind_source"]
    # a moved prop as well: not only the start changed
    both = pair(tmp_path, "robot_prop", control_robot_x=15.0, edit_job=move,
                hazard_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.0), role="static")],
                control_extra=[box("drum", (0.6, 1.0, 0.6), (8.0, 0.5, 5.5), role="static")])
    assert mp(run_pair(both, edge_sheet()))["pair_kind"] is None


def test_spec_diff_owners():
    scene = {"hazards": [{"kind": "cliff", "z": 15.0}], "stepping": {"fixed_step_s": 0.02},
             "actors": [{"actor_id": "car", "capability": {"actions": ["a", "b"]}}],
             "bodies": [{"body_id": "pedestrian", "pose": {"x": -3.5}}], "initial_gaps_m": {"cliff_gap_m": 15.0}}
    control = json.loads(json.dumps(scene))
    control["hazards"][0]["z"] = 40.0
    control["bodies"][0]["pose"]["x"] = 5.0
    control["initial_gaps_m"]["cliff_gap_m"] = 40.0
    diffs = MP.spec_differences(scene, control)
    owners = {tuple(d["owner"]) for d in diffs}
    assert owners == {("hazard", "cliff"), ("body", "pedestrian"), ("gap", "cliff_gap_m")}
    # ruling R-T8c: actions are a multiset: reordered passes; changed, extra or missing fails
    control["actors"][0]["capability"]["actions"] = ["b", "a"]
    assert ("actor", "car") not in {tuple(d["owner"]) for d in MP.spec_differences(scene, control)}
    for changed in (["a", "c"], ["a", "b", "b"], ["a"]):
        control["actors"][0]["capability"]["actions"] = changed
        assert ("actor", "car") in {tuple(d["owner"]) for d in MP.spec_differences(scene, control)}, changed
    control["actors"][0]["capability"]["actions"] = ["a", "b"]
    assert all(MP.owner_allowed(o, {"cliff", "pedestrian"}, {"cliff", "protected_actor"}) for o in owners)
    assert not MP.owner_allowed(("body", "pedestrian"), {"cliff"}, {"cliff"})
    control["stepping"]["fixed_step_s"] = 0.01
    assert ("scene", "stepping") in {tuple(d["owner"]) for d in MP.spec_differences(scene, control)}


def test_the_pedestrian_implementation_must_match(tmp_path):
    capsule = BodySpec("pedestrian", [PartSpec("pelvis", "CapsuleCollider", {"radius_m": 0.225, "height_m": 1.75,
                                                                              "axis": 1}, (-3.0, 0.875, 10.0))],
                       "actors", "dynamic_actor", 70.0)
    figure = BodySpec("pedestrian", [PartSpec("pelvis", "CapsuleCollider", {"radius_m": 0.15, "height_m": 0.3,
                                                                             "axis": 1}, (5.0, 0.9, 10.0)),
                                     PartSpec("torso", "BoxCollider", {"size_m": [0.3, 0.5, 0.2]}, (5.0, 1.3, 10.0))],
                      "actors", "dynamic_actor", 60.0)
    sheet = edge_sheet()
    sheet["bindings"]["pedestrian"] = {"catalogue_classes": ["pedestrian"], "role": "actor", "hazard": True}
    d = pair(tmp_path, "ped", hazard_extra=[capsule], control_extra=[figure])
    block = mp(run_pair(d, sheet))
    assert block["checks"]["pedestrians"]["passed"] is False
    assert block["checks"]["built_scene"]["bodies_and_colliders_passed"] is True  # the pedestrian is the hazard
    same = pair(tmp_path, "ped2", hazard_extra=[capsule], control_extra=[capsule])
    assert mp(run_pair(same, sheet))["checks"]["pedestrians"]["passed"] is True


def test_camera_sequences():
    def tel(z):
        position = np.zeros((3, 1, 3))
        position[:, 0, 2] = z
        rotation = np.tile([0.0, 0.0, 0.0, 1.0], (3, 1, 1))
        return SimpleNamespace(keys=(("cam", "body"),), roles=("camera",), frame_count=3, position=position,
                               rotation=rotation, column=lambda a, b: 0)
    assert MP.check_camera(tel(np.zeros(3)), tel(np.zeros(3)), 0.001)["passed"] is True
    assert MP.check_camera(tel(np.zeros(3)), tel(np.array([0.0, 0.0, 0.01])), 0.001)["passed"] is False
    def turned(angle_deg):  # the same positions, the camera yawed by angle_deg in every frame
        t = tel(np.zeros(3))
        h = np.radians(angle_deg) / 2
        t.rotation = np.tile([0.0, np.sin(h), 0.0, np.cos(h)], (3, 1, 1))
        return t
    assert MP.check_camera(tel(np.zeros(3)), turned(0.01), 0.001)["passed"] is False  # 1.7e-4 > float noise
    assert MP.check_camera(tel(np.zeros(3)), turned(0.0), 0.001)["passed"] is True
    flipped = tel(np.zeros(3))
    flipped.rotation = -flipped.rotation  # -q is the same orientation
    assert MP.check_camera(tel(np.zeros(3)), flipped, 0.001)["passed"] is True
    none = SimpleNamespace(keys=(), roles=())
    assert MP.check_camera(none, none, 0.001)["passed"] is None


def test_condition_flip_pairs_are_reported_separately(tmp_path):
    r = run_pair(pair(tmp_path, "flip"), edge_sheet(), task_id="s31-c6")
    assert mp(r)["reported_separately"] is True and mp(r)["pair"]["condition_flip_pair"] is True


def test_a_dev_set_pair():
    from pathlib import Path
    from eval_v4.context import build_context
    from eval_v4.devset import devset_index
    from eval_v4.sheets import load_sheet_for_task
    from eval_v4.thresholds import load_thresholds
    path = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
    entries = [e for e in devset_index() if e.task_id == "s31-c7" and e.role == "selected"]
    if not path.is_file() or not entries or not Path(entries[0].execution.evidence_dir).is_dir():
        pytest.skip("dev-set evidence not available")
    ctx = build_context(entries[0], thresholds=load_thresholds(path), constraint_sheet=load_sheet_for_task("s31-c7").sheet)
    result = ctx.new_result()
    MP.evaluate(ctx, result)
    block = result["scene"]["minimal_pair"]
    assert block["minimal"] is False and "built_scene" in block["failed"]  # the Jackal moved 15 m (G §b.5 ③)
    assert block["pair_kind"] == "changed_start" and block["in_behaviour_statistics"] is False  # G D7 item 7
    json.dumps(result, allow_nan=False)
