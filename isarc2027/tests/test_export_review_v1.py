import csv
import json
from pathlib import Path

import pytest

import analysis.export_review_v1 as export_review_v1
from analysis.export_pilot_design import PILOT_REF, REPO_SLUG
from analysis.export_review_v1 import (
    ABSENT,
    GATES_OUTPUT,
    LEDGER_SHA256,
    MASS_KG,
    MASS_OUTPUT,
    MASS_REF,
    MASS_SHA256,
    MASS_SUMMARY_SHA256,
    NO_HAZARD_GAP_M,
    PLATFORMS_OUTPUT,
    SITE_RUNS,
    STAGE31_RUNS,
    ExportError,
    body_ids,
    car_x_range,
    check_ledger,
    check_mass,
    events,
    humanoid_speed,
    main,
    pair_metrics,
    scene_changes,
)
from analysis.manifest import sha256_file, verify_manifest

S31_REF, SITE_REF = "s31ref", "siteref"
OUTPUTS = {
    "evolution": ["data/stage31/evolution_steps.json", "data/site/evolution_steps.json"],
    "safety": ["data/stage31/safety_margins.json", "data/site/safety_margins.json"],
    "gates": [GATES_OUTPUT],
    "mass": [MASS_OUTPUT],
    "platforms": [PLATFORMS_OUTPUT],
}
ALL_OUTPUTS = [p for paths in OUTPUTS.values() for p in paths]


@pytest.fixture(autouse=True)
def _restore_pins():
    pins = ("LEDGER_SHA256", "MASS_SHA256", "MASS_SUMMARY_SHA256")
    saved = {name: getattr(export_review_v1, name) for name in pins}
    yield
    for name, value in saved.items():
        setattr(export_review_v1, name, value)


def _lines(rows):
    return "".join(json.dumps(r) + "\n" for r in rows).encode()


def _decision(t, gap, speed, stopped=False):
    return {
        "type": "safety_decision", "t": t, "gap_m": gap, "speed_m_s": speed, "stopped": stopped,
        "policy_m": 1.5, "latency_s": 0.03, "calibrated_decel_m_s2": 6.0,
    }


def _actors(rows):
    """actors.csv text; a row is (frame, t, actor, part, x, z, vx, vz)."""
    lines = ["frame,t,actor_id,part_id,pose_x,pose_z,vx,vz"] + [",".join(str(v) for v in r) for r in rows]
    return ("\n".join(lines) + "\n").encode()


# ---------- scene changes ----------


def test_scene_changes_lists_every_changed_leaf_sorted_by_path():
    before = {"scene_id": "a", "bodies": [{"pose": {"x": 1, "z": 2}}, {"pose": {"x": 3}}], "name": "n"}
    after = {"scene_id": "b", "bodies": [{"pose": {"x": 1, "z": 5}}, {"pose": {"x": 4}}], "name": "n"}
    assert scene_changes(before, after) == [["/bodies/0/pose/z", 2, 5], ["/bodies/1/pose/x", 3, 4]]


def test_scene_changes_are_not_truncated():
    before = {"v": list(range(300))}
    after = {"v": [x + 1 for x in range(300)]}
    changes = scene_changes(before, after)
    assert len(changes) == 300 and changes[0] == ["/v/0", 0, 1] and changes[1] == ["/v/1", 1, 2]
    assert changes[2] == ["/v/10", 10, 11]  # sorted as strings


def test_scene_changes_mark_a_path_missing_on_one_side():
    before = {"a": {"x": 1}, "gone": 7}
    after = {"a": {"x": 1, "y": 2}, "new": [8]}
    assert scene_changes(before, after) == [
        ["/a/y", ABSENT, 2],
        ["/gone", 7, ABSENT],
        ["/new/0", ABSENT, 8],
    ]


def test_scene_changes_ignore_the_scene_id_and_equal_scenes():
    assert scene_changes({"scene_id": "a", "x": None}, {"scene_id": "b", "x": None}) == []


# ---------- safety figures ----------


def test_events_leave_the_no_hazard_sentinel_out_of_gap_and_ttc():
    assert NO_HAZARD_GAP_M == 1000.0
    rows = [
        _decision(0.0, NO_HAZARD_GAP_M, 5.0),
        _decision(1.0, 999.0, 5.0),  # at the cut: still the sentinel
        _decision(2.0, 998.9, 5.0),
        _decision(3.0, 20.0, 5.0),
        _decision(4.0, 8.0, 4.0),
        {"type": "other", "t": 4.5, "gap_m": 0.1, "speed_m_s": 9.0},
        _decision(5.0, 3.5, 0.0, stopped=True),
    ]
    out = events(_lines(rows))
    assert out["route_gap_min_m"] == 3.5 and out["route_gap_final_m"] == 3.5
    assert out["ttc_route_min_s"] == pytest.approx(2.0)  # 8 / 4; the 998.9 gap would give 199.78
    assert out["peak_speed_m_s"] == 5.0 and out["first_stopped_t"] == 5.0 and out["speed_at_end_m_s"] == 0.0
    assert (out["policy_m"], out["latency_s"], out["decel_m_s2"]) == (1.5, 0.03, 6.0)


def test_events_without_a_hazard_ahead():
    out = events(_lines([_decision(0.0, NO_HAZARD_GAP_M, 5.0), _decision(1.0, NO_HAZARD_GAP_M, 5.0)]))
    assert out["route_gap_min_m"] is None and out["route_gap_final_m"] is None and out["ttc_route_min_s"] is None
    assert out["first_stopped_t"] is None and out["peak_speed_m_s"] == 5.0


def test_events_ttc_needs_a_speed_above_005():
    slow = events(_lines([_decision(0.0, 4.0, 0.05), _decision(1.0, 3.0, 0.0)]))
    assert slow["ttc_route_min_s"] is None
    moving = events(_lines([_decision(0.0, 4.0, 0.06), _decision(1.0, 3.0, 0.0)]))
    assert moving["ttc_route_min_s"] == pytest.approx(4.0 / 0.06, abs=1e-4)


def _pass_by(closing_speed=10.0):
    """The car drives along +x at 10 m/s past a pedestrian 2 m to the side, 20 m ahead of it at t = 0."""
    rows = []
    for frame, t, car_x, ped_x in ((0, -0.02, -0.2, 19.5), (1, 0.0, 0.0, 20.0), (2, 1.0, 10.0, 20.0),
                                   (3, 2.0, 20.0, 20.0), (4, 3.0, 30.0, 20.0)):
        rows.append((frame, t, "car", "chassis", car_x, 0.0, closing_speed, 0.0))
        rows.append((frame, t, "car", "wheel", car_x + 5, 9.0, closing_speed, 0.0))  # other parts: ignored
        rows.append((frame, t, "pedestrian", "pelvis", ped_x, 2.0, 0.0, 0.0))
        rows.append((frame, t, "humanoid", "pelvis", 99.0, 99.0, 50.0, 0.0))  # other actors: ignored
    return _actors(rows)


def test_pair_metrics_of_a_pass_by():
    out = pair_metrics(_pass_by())
    assert out["centre_dist_min_m"] == 2.0 and out["t_at_min_s"] == 2.0
    assert out["car_speed_at_min_dist_m_s"] == 10.0 and out["lateral_offset_at_min_m"] == 2.0
    assert out["ttc_pair_min_s"] == pytest.approx(1.04)  # frame t = 1: (10^2 + 2^2) / (10 * 10)
    assert out["car_draws_level"] is True
    assert out["passing_speed_m_s"] == 10.0 and out["passing_lateral_m"] == 2.0
    assert out["pedestrian_path_m"] == 0.5  # the walk counts from the first frame, before t = 0 too


def test_pair_metrics_ttc_only_while_closing_faster_than_005():
    stopped = pair_metrics(_pass_by(closing_speed=0.04))
    assert stopped["ttc_pair_min_s"] is None and stopped["car_draws_level"] is False
    assert stopped["lateral_offset_at_min_m"] is None  # no heading yet: the car never moved faster than 0.5 m/s
    assert pair_metrics(_pass_by(closing_speed=0.06))["ttc_pair_min_s"] is not None


def test_pair_metrics_is_none_without_a_pedestrian():
    car_only = _actors([(0, 0.0, "car", "chassis", 0.0, 0.0, 5.0, 0.0), (0, 0.0, "pedestrian", "hand", 1, 1, 0, 0)])
    assert pair_metrics(car_only) is None


def test_humanoid_speed_is_the_peak_from_t_zero():
    rows = [
        (0, -1.0, "humanoid", "pelvis", 0, 0, 30.0, 40.0),  # before t = 0
        (1, 0.0, "humanoid", "pelvis", 0, 0, 3.0, 4.0),
        (2, 1.0, "humanoid", "pelvis", 0, 0, 1.0, 0.0),
        (2, 1.0, "humanoid", "hand", 0, 0, 90.0, 0.0),
    ]
    assert humanoid_speed(_actors(rows)) == {"pelvis_peak_speed_m_s": 5.0}


# ---------- a repository of fake runs ----------

CAR = {"body_id": "car", "colliders": [{"kind": "box", "size_m": [1.8, 1.4, 4.2]}]}
PEDESTRIAN = {"body_id": "pedestrian", "colliders": [{"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}]}
SCENES = {
    "A": {"scene_id": "g0", "part_collisions": [{"detection": "Discrete"}],
          "bodies": [{**CAR, "pose": {"z": 0.85}}, PEDESTRIAN]},
    "B": {"scene_id": "g1", "part_collisions": [{"detection": "ContinuousDynamic"}],
          "bodies": [{**CAR, "pose": {"z": 0.85}}, PEDESTRIAN]},
    "C": {"scene_id": "g2", "part_collisions": [{"detection": "ContinuousDynamic"}],
          "bodies": [{**CAR, "pose": {"z": 0.95}}, PEDESTRIAN], "extra": True},
}


def _platform(body_id, size, pose_x, kinds=("box",)):
    return {"body_id": body_id, "pose": {"position": {"x": pose_x}},
            "colliders": [{"kind": k, "size_m": size} for k in kinds]}


# laydown scenes: P has a table (a sphere collider first) and a counter, Q has a table only
SCENES["P"] = {"scene_id": "p", "bodies": [
    _platform("table", [0.25, 0.08, 0.4], -0.43, ("sphere", "box")), _platform("counter", [0.3, 0.08, 0.4], 0.43),
    _platform("cup", [0.1, 0.1, 0.1], 0.0)]}
SCENES["Q"] = {"scene_id": "q", "bodies": [_platform("table", [0.25, 0.09, 0.4], -0.43)]}


def _arm(directory, rows, actors=None):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "safety_events.jsonl").write_bytes(_lines(rows))
    if actors is not None:
        (directory / "telemetry").mkdir(exist_ok=True)
        (directory / "telemetry/actors.csv").write_bytes(actors)


def _execution(directory, scene=None, purpose="hazard", metrics=None):
    directory.mkdir(parents=True, exist_ok=True)
    if scene is not None:
        (directory / "job.json").write_text(json.dumps({"scene": SCENES[scene], "job_id": "j"}), encoding="utf-8")
    return {
        "purpose": purpose,
        "evidence_dir": str(directory),
        "verification": {"metrics": metrics or {}, "control_outcome_code": "REACHED_GOAL"},
    }


def _record(run_id, capability, kind, seed, executions, index=None, status="passed", task_id="t0"):
    return {
        "run_id": run_id, "capability": capability, "task_kind": kind, "seed": seed, "task_id": task_id,
        "status": status, "outcome_code": "SAFE_STOP", "executions": executions,
        "selection": None if index is None else {"execution_index": index},
    }


def _write(root, matrix, record):
    path = root / f"data/{matrix}/records/{record['run_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")


def _slots(root):
    """data/pilot_v1/slots.csv and a ledger with the same two slots, the second one listed first."""
    fields = ["block", "position", "case_id", "seed", "condition", "status", "run_id", "accepted"]
    rows = [
        dict(zip(fields, ["0", "0", "h1", "11", "B", "ACCEPTED", "r-a", "True"], strict=True)),
        dict(zip(fields, ["1", "0", "h2", "22", "C", "FAILED", "r-b", "False"], strict=True)),
    ]
    (root / "data/pilot_v1").mkdir(parents=True, exist_ok=True)
    with open(root / "data/pilot_v1/slots.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    ledger = [{"type": "header", "executor": "unity"}]
    for row in reversed(rows):
        ledger.append({
            "type": "slot",
            "slot": {"block": int(row["block"]), "position": int(row["position"]), "case_id": row["case_id"],
                     "seed": int(row["seed"]), "condition": row["condition"]},
            "result": {"run_id": row["run_id"], "condition": row["condition"], "case_id": row["case_id"],
                       "seed": int(row["seed"]), "status": row["status"], "accepted": row["accepted"] == "True",
                       "steps": ["plan", "finalize:" + row["status"]], "terminal_reason": None, "inference_usd": 1.0},
            "detail": {"big": "x"},
        })
    path = root / "ledger.jsonl"
    _set_ledger(path, _lines(ledger))
    return path


def _set_ledger(path, data):
    """Write the fake ledger and pin its sha256 in place of the real ledger's."""
    path.write_bytes(data)
    export_review_v1.LEDGER_SHA256 = sha256_file(path)


def _repo(tmp_path):
    """A repository with Stage 3.1 runs (cap 4 with 3 hazard executions + a replay, cap 4 with one hazard
    execution, cap 8 selecting its second of two, cap 5, and an unreferenced cap 8 run whose evidence does
    not exist) and a site run (cap 8, two hazard executions), all evidence under ``tmp_path/ev``."""
    root, ev = tmp_path / "repo", tmp_path / "ev"
    ped = _pass_by()
    s = _arm  # alias
    # cap 4, passed after evolution: hazard A, B, C then a replay of C
    evolving = [_execution(ev / "s4/e0", "A"), _execution(ev / "s4/e1", "B"), _execution(ev / "s4/e2", "C"),
                _execution(ev / "s4/e3", "C", purpose="replay")]
    _write(root, "stage31", _record("s31-c4", 4, "C", 11, evolving, index=2))
    _write(root, "stage31", _record("s31-c4b", 4, "C", 22, [_execution(ev / "s4b/e0", "A")], status="failed"))
    # cap 8, the second of two hazard executions selected; hazard and control arms differ
    c8 = [_execution(ev / "s8/e0", "A"),
          _execution(ev / "s8/e1", "B", metrics={"stop_gap_m": 3.1234567891, "control_stop_gap_m": 9.5,
                                                 "min_protected_clearance_m": 3.25, "unkept_metric": 1.0})]
    s(ev / "s8/e0", [_decision(0.0, 2.0, 5.0)], ped)
    s(ev / "s8/e1", [_decision(0.0, NO_HAZARD_GAP_M, 8.0), _decision(1.0, 3.3333333333, 2.0, True)], ped)
    s(ev / "s8/e1/control", [_decision(0.0, NO_HAZARD_GAP_M, 8.0), _decision(1.0, 40.0, 8.0)], _pass_by(5.0))
    _write(root, "stage31", _record("s31-c8", 8, "C", 11, c8, index=1))
    # cap 5: no selection, the first execution; humanoid telemetry
    humanoid = _actors([(0, 0.0, "humanoid", "pelvis", 0, 0, 3.0, 4.0)])
    _write(root, "stage31", _record("s31-c5", 5, "C", 11, [_execution(ev / "s5/e0", "A")], status="failed"))
    s(ev / "s5/e0", [_decision(0.0, 4.0, 1.5)], humanoid)
    s(ev / "s5/e0/control", [_decision(0.0, 30.0, 1.5)], humanoid)
    # cap 9: a car and no pedestrian in the telemetry; no control arm
    car_only = _actors([(0, 0.0, "car", "chassis", -2.0, 0.0, 5.0, 0.0),
                        (1, 1.0, "car", "chassis", 3.0, 0.0, 5.0, 0.0)])
    _write(root, "stage31", _record("s31-c9", 9, "C", 11, [_execution(ev / "s9/e0", "A")], index=0))
    s(ev / "s9/e0", [_decision(0.0, 6.0, 5.0)], car_only)
    # cap 2: laydown platforms in two hazard executions and a replay; one with a counter, one without
    cap2 = [_execution(ev / "s2/e0", "P"), _execution(ev / "s2/e1", "Q"),
            _execution(ev / "s2/e2", "P", purpose="replay")]
    _write(root, "stage31", _record("s31-c2", 2, "C", 11, cap2, index=1))
    # not in the readout: never read
    _write(root, "stage31", _record("s31-extra", 8, "C", 33, [_execution(ev / "nowhere/e0", "A")], index=0))
    cells = [{"key": f"c0{r['capability']}/C/{r['seed']}", "capability": r["capability"],
              "record": f"{STAGE31_RUNS}/{r['run_id']}/record.json"}
             for r in map(lambda p: json.loads(p.read_text()), sorted((root / "data/stage31/records").glob("*.json")))
             if r["run_id"] != "s31-extra"]
    (root / "data/stage31/readout.json").write_text(json.dumps({"cells": cells}), encoding="utf-8")
    # site: two hazard executions, cap 8 selecting the first; both arms
    site = [_execution(ev / "site/e0", "B", metrics={"stop_gap_m": 4.5}), _execution(ev / "site/e1", "C")]
    s(ev / "site/e0", [_decision(0.0, 5.0, 3.0)], ped)
    s(ev / "site/e0/control", [_decision(0.0, 7.0, 3.0)], ped)
    _write(root, "site", _record("s31-site", 8, "W1", 11, site, index=0, task_id="i27-s8-w1"))
    # site capability 2: a task of the laydown family (its table is a box after a sphere) and one of another
    _write(root, "site", _record("s31-site2", 2, "W1", 11, [_execution(ev / "site2/e0", "Q")], index=0,
                                 task_id="i27-s2-w1"))
    _write(root, "site", _record("s31-site3", 2, "W1", 22, [_execution(ev / "nowhere2/e0", "P")], index=0,
                                 task_id="i27-s3-w1"))
    # the MANIFEST: the records' refs
    files = {}
    for matrix, ref in (("stage31", S31_REF), ("site", SITE_REF)):
        for path in (root / f"data/{matrix}/records").glob("*.json"):
            files[f"data/{matrix}/records/{path.name}"] = {
                "ref": ref, "repo": REPO_SLUG, "original_path": "x", "sha256": "0",
            }
    (root / "data/MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": files}), encoding="utf-8")
    _mass_dir(tmp_path)
    return root, _slots(root)


def _read(root, rel):
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _manifest(root):
    return json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]


def _run_main(root, ledger, *args):
    mass_dir = root.parent / "mass-test"
    assert main(["--root", str(root), "--ledger", str(ledger), "--mass-dir", str(mass_dir), *args]) == 0


def test_evolution_of_the_runs_with_two_hazard_executions(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "evolution")
    doc = _read(root, "data/stage31/evolution_steps.json")
    assert doc["schema"] == "evolution-steps/v1"
    # the single-hazard run is skipped; the replay is not a step; runs are sorted by key
    assert [(r["key"], r["split"]) for r in doc["runs"]] == [
        ("c02/C/11", "after_evolution"),
        ("c04/C/11", "after_evolution"),
        ("c08/C/11", "after_evolution"),
    ]
    run = doc["runs"][1]
    assert run["run_id"] == "s31-c4"
    assert run["steps"] == [
        {"from": 0, "to": 1, "body_ids": {},
         "changes": [["/part_collisions/0/detection", "Discrete", "ContinuousDynamic"]]},
        {"from": 1, "to": 2, "body_ids": {"0": "car"},
         "changes": [["/bodies/0/pose/z", 0.85, 0.95], ["/extra", ABSENT, True]]},
    ]
    site = _read(root, "data/site/evolution_steps.json")
    assert [(r["key"], r["split"]) for r in site["runs"]] == [("i27-s8-w1/11", "first_pass")]


def test_evolution_steps_name_the_bodies_their_changes_touch(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "evolution")
    run = next(r for r in _read(root, "data/stage31/evolution_steps.json")["runs"] if r["key"] == "c02/C/11")
    (step,) = run["steps"]  # laydown scene P -> Q: the counter and the cup go, the table's box size changes
    assert [c[0] for c in step["changes"]][:3] == [
        "/bodies/0/colliders/0/kind", "/bodies/0/colliders/0/size_m/1", "/bodies/0/colliders/1/kind",
    ]
    assert step["body_ids"] == {"0": "table", "1": "counter", "2": "cup"}  # 1 and 2: from the earlier scene


def test_body_ids_prefer_the_later_scene():
    before = {"bodies": [{"body_id": "old"}, {"body_id": "gone"}]}
    after = {"bodies": [{"body_id": "new"}]}
    changes = [["/bodies/0/x", 1, 2], ["/bodies/1/x", 1, ABSENT], ["/other/2/x", 1, 2], ["/bodies/0/y", 1, 2]]
    assert body_ids(changes, before, after) == {"0": "new", "1": "gone"}


def test_split_labels(tmp_path):
    root, ledger = _repo(tmp_path)
    ev = tmp_path / "ev"
    first = _record("s31-c1", 1, "C", 11, [_execution(ev / "f/e0", "A"), _execution(ev / "f/e1", "B")], index=0)
    failed = _record("s31-c6", 6, "C", 11, [_execution(ev / "g/e0", "A"), _execution(ev / "g/e1", "B")], index=None)
    unselected = _record("s31-c7", 7, "C", 11, [_execution(ev / "h/e0", "A"), _execution(ev / "h/e1", "B")], index=1,
                         status="failed")  # selected but the cell failed
    for record in (first, failed, unselected):
        _write(root, "stage31", record)
    readout = _read(root, "data/stage31/readout.json")
    readout["cells"] += [{"key": f"c0{r['capability']}/C/11", "capability": r["capability"],
                          "record": f"{STAGE31_RUNS}/{r['run_id']}/record.json"} for r in (first, failed, unselected)]
    (root / "data/stage31/readout.json").write_text(json.dumps(readout), encoding="utf-8")
    _run_main(root, ledger, "--part", "evolution")
    splits = {r["key"]: r["split"] for r in _read(root, "data/stage31/evolution_steps.json")["runs"]}
    assert splits["c01/C/11"] == "first_pass" and splits["c06/C/11"] == "fail" and splits["c07/C/11"] == "fail"


def test_evolution_refuses_a_hazard_execution_without_a_job(tmp_path):
    root, ledger = _repo(tmp_path)
    (tmp_path / "ev/s4/e1/job.json").unlink()
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "evolution"]) == 1
    assert not (root / "data/stage31/evolution_steps.json").exists()


def test_evolution_manifest_entries(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "evolution")
    files = _manifest(root)
    for matrix, ref, original in (("stage31", S31_REF, STAGE31_RUNS), ("site", SITE_REF, SITE_RUNS)):
        entry = files[f"data/{matrix}/evolution_steps.json"]
        assert (entry["repo"], entry["ref"], entry["original_path"]) == (REPO_SLUG, ref, original)
        assert entry["sha256"] == sha256_file(root / f"data/{matrix}/evolution_steps.json")
    jobs = files["data/stage31/evolution_steps.json"]["sources"]
    assert [s["path"] for s in jobs] == sorted(s["path"] for s in jobs)
    assert len(jobs) == 7  # s2: two hazard executions, s4: three, s8: two; replays and the single hazard are not read
    assert all(s["sha256"] == sha256_file(Path(s["path"])) for s in jobs)
    assert {Path(s["path"]).name for s in jobs} == {"job.json"}


def test_safety_margins_of_the_cap_5_and_8_runs(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "safety")
    doc = _read(root, "data/stage31/safety_margins.json")
    assert doc["schema"] == "safety-margins/v1"
    # cap 4 and the unreferenced run are out; sorted by key
    assert [(r["key"], r["capability"]) for r in doc["runs"]] == [("c05/C/11", 5), ("c08/C/11", 8), ("c09/C/11", 9)]
    cliff, road, stop = doc["runs"]
    assert cliff["hazard"]["pelvis_peak_speed_m_s"] == 5.0 and cliff["control"]["route_gap_final_m"] == 30.0
    assert cliff["hazard"]["route_gap_final_m"] == 4.0 and "centre_dist_min_m" not in cliff["hazard"]
    assert (road["run_id"], road["outcome"], road["control_outcome"]) == ("s31-c8", "SAFE_STOP", "REACHED_GOAL")
    # the selected (second) execution; the gaps keep the analysis' 4 places, other floats are rounded to 6
    assert road["hazard"]["route_gap_final_m"] == 3.3333 and road["hazard"]["first_stopped_t"] == 1.0
    assert road["hazard"]["peak_speed_m_s"] == 8.0 and road["hazard"]["route_gap_min_m"] == 3.3333
    assert road["hazard"]["record_metrics"] == {"stop_gap_m": 3.123457, "min_protected_clearance_m": 3.25}
    assert road["hazard"]["centre_dist_min_m"] == 2.0 and road["hazard"]["passing_speed_m_s"] == 10.0
    # the control arm is read from control/, with the control_ metric names
    assert road["control"]["route_gap_final_m"] == 40.0 and road["control"]["passing_speed_m_s"] == 5.0
    assert road["control"]["record_metrics"] == {"stop_gap_m": 9.5}
    # sizes of the car and the pedestrian from the hazard execution's job.json (capability 8 and 9 only)
    sizes = {"car": [1.8, 1.4, 4.2], "pedestrian": [0.45, 1.75, 0.45]}
    assert road["sizes"] == stop["sizes"] == sizes and "sizes" not in cliff
    # the car's x over the frames with t >= 0 of each arm (the frame at t = -0.02 is out)
    assert (road["hazard"]["car_x_min_m"], road["hazard"]["car_x_max_m"]) == (0.0, 30.0)
    assert (road["control"]["car_x_min_m"], road["control"]["car_x_max_m"]) == (0.0, 30.0)
    assert "car_x_min_m" not in cliff["hazard"]
    # capability 9 without a pedestrian in the telemetry: no pair figures, and no control arm
    assert (stop["hazard"]["car_x_min_m"], stop["hazard"]["car_x_max_m"]) == (-2.0, 3.0)
    assert "centre_dist_min_m" not in stop["hazard"] and stop["control"] is None
    assert stop["hazard"]["route_gap_final_m"] == 6.0
    site = _read(root, "data/site/safety_margins.json")["runs"]
    assert [r["key"] for r in site] == ["i27-s8-w1/11"] and site[0]["control"]["route_gap_final_m"] == 7.0


def test_car_x_range_is_over_the_frames_from_t_zero():
    assert car_x_range(_pass_by()) == {"car_x_min_m": 0.0, "car_x_max_m": 30.0}
    rows = [(0, -1.0, "car", "chassis", 5.0, 0, 0, 0)]
    assert car_x_range(_actors(rows)) == {"car_x_min_m": None, "car_x_max_m": None}


def test_safety_refuses_a_selected_execution_out_of_range(tmp_path):
    root, ledger = _repo(tmp_path)
    path = root / "data/stage31/records/s31-c8.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["selection"]["execution_index"] = 5
    path.write_text(json.dumps(record), encoding="utf-8")
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "safety"]) == 1
    assert not (root / "data/stage31/safety_margins.json").exists()


def test_safety_refuses_a_car_or_pedestrian_missing_from_the_scene(tmp_path):
    root, ledger = _repo(tmp_path)
    (tmp_path / "ev/s8/e1/job.json").write_text(json.dumps({"scene": SCENES["P"]}), encoding="utf-8")
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "safety"]) == 1


def test_safety_arm_without_events_is_null_for_the_control_and_refused_for_the_hazard(tmp_path):
    root, ledger = _repo(tmp_path)
    (tmp_path / "ev/s5/e0/control/safety_events.jsonl").unlink()
    _run_main(root, ledger, "--part", "safety")
    assert _read(root, "data/stage31/safety_margins.json")["runs"][0]["control"] is None
    (tmp_path / "ev/s5/e0/safety_events.jsonl").unlink()
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "safety"]) == 1


def test_safety_manifest_sources_list_every_file_read(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "safety")
    entry = _manifest(root)["data/stage31/safety_margins.json"]
    assert (entry["ref"], entry["original_path"]) == (S31_REF, STAGE31_RUNS)
    names = [(Path(s["path"]).parent.parent.name if s["path"].endswith("actors.csv") else Path(s["path"]).parent.name,
              Path(s["path"]).name) for s in entry["sources"]]
    paths = [s["path"] for s in entry["sources"]]
    assert paths == sorted(paths) and len(paths) == len(set(paths))
    # c05: hazard and control events + 2 humanoid csvs; c08: both arms' events + csv, and its job.json;
    # c09: hazard events + csv, and its job.json
    assert len(paths) == 4 + 5 + 3
    assert all(s["sha256"] == sha256_file(Path(s["path"])) for s in entry["sources"])
    assert sum(n == "actors.csv" for _, n in names) == 5
    assert sum(n == "job.json" for _, n in names) == 2
    assert _manifest(root)["data/site/safety_margins.json"]["ref"] == SITE_REF


# ---------- laydown platforms ----------


def test_platforms_of_the_hazard_executions_of_the_laydown_tasks(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "platforms")
    doc = _read(root, PLATFORMS_OUTPUT)
    assert doc["schema"] == "laydown-platforms/v1"
    # the replay, the other capabilities and the site task outside i27-s2-* (its evidence is missing) are out
    assert [(e["key"], e["exec_index"]) for e in doc["executions"]] == [
        ("c02/C/11", 0), ("c02/C/11", 1), ("i27-s2-w1/11", 0),
    ]
    first, second, site = doc["executions"]
    assert first["run_id"] == "s31-c2" and site["run_id"] == "s31-site2"
    # the first box collider's size (not the sphere before it), the pose as it is, and null for a missing body
    assert first["bodies"] == {
        "table": {"size_m": [0.25, 0.08, 0.4], "pose": {"position": {"x": -0.43}}},
        "counter": {"size_m": [0.3, 0.08, 0.4], "pose": {"position": {"x": 0.43}}},
    }
    assert second["bodies"] == {"table": {"size_m": [0.25, 0.09, 0.4], "pose": {"position": {"x": -0.43}}},
                                "counter": None}
    assert site["bodies"]["counter"] is None


def test_platforms_manifest_entry_names_both_matrices_and_lists_the_jobs(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "platforms")
    entry = _manifest(root)[PLATFORMS_OUTPUT]
    assert entry["ref"] == f"{S31_REF} (stage31 runs) and {SITE_REF} (site runs)"
    assert entry["original_path"] == f"{STAGE31_RUNS} and {SITE_RUNS}"
    assert [Path(s["path"]).parent.name for s in entry["sources"]] == ["e0", "e1", "e0"]
    assert all(s["sha256"] == sha256_file(Path(s["path"])) for s in entry["sources"])


def test_platforms_refuse_a_table_without_a_box(tmp_path):
    root, ledger = _repo(tmp_path)
    scene = {"bodies": [_platform("table", [1, 1, 1], 0.0, ("sphere",))]}
    (tmp_path / "ev/s2/e1/job.json").write_text(json.dumps({"scene": scene}), encoding="utf-8")
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "platforms"]) == 1
    assert not (root / PLATFORMS_OUTPUT).exists()


# ---------- pilot gates ----------


def test_gates_copy_the_ledger_byte_for_byte(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger, "--part", "gates")
    assert (root / GATES_OUTPUT).read_bytes() == ledger.read_bytes()
    entry = _manifest(root)[GATES_OUTPUT]
    assert (entry["ref"], entry["original_path"]) == (PILOT_REF, str(ledger))
    assert entry["source_sha256"] == sha256_file(ledger)
    assert entry["sha256"] == entry["source_sha256"]


def test_gates_refuse_a_ledger_that_is_not_the_pinned_one(tmp_path):
    root, ledger = _repo(tmp_path)
    export_review_v1.LEDGER_SHA256 = "0" * 64
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "gates"]) == 1
    assert not (root / GATES_OUTPUT).exists()


def _check(root, ledger):
    return check_ledger(ledger.read_bytes(), (root / "data/pilot_v1/slots.csv").read_text(encoding="utf-8"))


def test_check_ledger_counts_the_slot_lines(tmp_path):
    root, ledger = _repo(tmp_path)
    assert _check(root, ledger) == 2  # the header line is not a slot


def test_gates_refuse_a_run_id_the_slots_do_not_have(tmp_path):
    root, ledger = _repo(tmp_path)
    _set_ledger(ledger, ledger.read_bytes().replace(b'"r-b"', b'"r-z"'))
    with pytest.raises(ExportError, match="run ids"):
        _check(root, ledger)
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "gates"]) == 1
    assert not (root / GATES_OUTPUT).exists()


def test_gates_refuse_a_missing_slot(tmp_path):
    root, ledger = _repo(tmp_path)
    _set_ledger(ledger, b"".join(ledger.read_bytes().splitlines(keepends=True)[:2]))
    with pytest.raises(ExportError, match="run ids"):
        _check(root, ledger)


@pytest.mark.parametrize(
    "old, new",
    [
        (b'"status": "FAILED"', b'"status": "ERROR"'),
        (b'"accepted": false', b'"accepted": true'),
        (b'"condition": "C"', b'"condition": "D"'),
        (b'"case_id": "h2"', b'"case_id": "h3"'),
        (b'"seed": 22', b'"seed": 23'),
    ],
)
def test_gates_refuse_a_field_that_disagrees_with_slots_csv(tmp_path, old, new):
    root, ledger = _repo(tmp_path)
    data = ledger.read_bytes()
    assert old in data
    _set_ledger(ledger, data.replace(old, new))
    with pytest.raises(ExportError):
        _check(root, ledger)


def test_gates_refuse_a_block_that_disagrees_with_slots_csv(tmp_path):
    root, ledger = _repo(tmp_path)
    _set_ledger(ledger, ledger.read_bytes().replace(b'"block": 1', b'"block": 2'))
    with pytest.raises(ExportError, match="block"):
        _check(root, ledger)


# ---------- main ----------


def test_export_is_byte_deterministic_and_the_manifest_verifies(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger)
    first = {p: (root / p).read_bytes() for p in ALL_OUTPUTS}
    manifest = (root / "data/MANIFEST.json").read_bytes()
    _run_main(root, ledger)
    assert {p: (root / p).read_bytes() for p in ALL_OUTPUTS} == first
    assert (root / "data/MANIFEST.json").read_bytes() == manifest
    assert all(data.endswith(b"\n") for data in first.values())
    problems = verify_manifest(root / "data/MANIFEST.json", root)  # the fake records' sha256 are not real
    assert not [p for p in problems if any(output in p for output in ALL_OUTPUTS)]


@pytest.mark.parametrize("part", sorted(OUTPUTS))
def test_part_touches_only_its_own_outputs_and_entries(tmp_path, part):
    root, ledger = _repo(tmp_path)
    before = _manifest(root)
    _run_main(root, ledger, "--part", part)
    written = {p for p in ALL_OUTPUTS if (root / p).exists()}
    assert written == set(OUTPUTS[part])
    after = _manifest(root)
    assert {k for k in after if after[k] != before.get(k)} == set(OUTPUTS[part])


def test_part_leaves_the_other_parts_files_as_they_are(tmp_path):
    root, ledger = _repo(tmp_path)
    _run_main(root, ledger)
    sentinel = {p: (root / p).read_bytes() for p in OUTPUTS["gates"] + OUTPUTS["safety"]}
    entries = _manifest(root)
    (tmp_path / "ev/s4/e1/job.json").write_text(json.dumps({"scene": SCENES["C"]}), encoding="utf-8")
    _run_main(root, ledger, "--part", "evolution")
    assert {p: (root / p).read_bytes() for p in sentinel} == sentinel
    after = _manifest(root)
    assert all(after[k] == entries[k] for k in [*OUTPUTS["gates"], *OUTPUTS["safety"]])
    assert after["data/stage31/evolution_steps.json"] != entries["data/stage31/evolution_steps.json"]


def test_main_refuses_without_one_ref_for_the_records(tmp_path):
    root, ledger = _repo(tmp_path)
    files = _manifest(root)
    files["data/site/records/s31-site.json"]["ref"] = "other"
    files["data/site/records/other.json"] = {**files["data/site/records/s31-site.json"], "ref": "third"}
    (root / "data/MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": files}), encoding="utf-8")
    assert main(["--root", str(root), "--ledger", str(ledger), "--part", "safety"]) == 1
    assert not (root / "data/site/safety_margins.json").exists()


# ---------- the committed export ----------

REPO = Path(__file__).resolve().parent.parent


def _committed(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def test_committed_evolution_steps():
    stage31, site = (_committed(f"data/{m}/evolution_steps.json") for m in ("stage31", "site"))
    assert [len(d["runs"]) for d in (stage31, site)] == [20, 3]
    assert [sum(len(r["steps"]) for r in d["runs"]) for d in (stage31, site)] == [53, 9]
    run = next(r for r in stage31["runs"] if r["key"] == "c04/C/11")
    assert run["run_id"] == "s31-4daea7a580b2b69bb719" and run["split"] == "after_evolution"
    assert [s["changes"] for s in run["steps"]] == [
        [["/part_collisions/1/detection", "Discrete", "ContinuousDynamic"]],
        [["/actors/0/pose/position/z", 0.85, 0.95], ["/bodies/0/pose/position/z", 0.85, 0.95]],
        [["/actors/0/pose/position/x", -0.24, 0.0], ["/bodies/0/pose/position/x", -0.24, 0.0]],
    ]
    big = next(r for r in site["runs"] if r["run_id"] == "s31-e456244058105ccee796")
    assert [(s["from"], s["to"], len(s["changes"])) for s in big["steps"]][-1] == (2, 3, 410)
    changes = [c for d in (stage31, site) for r in d["runs"] for s in r["steps"] for c in s["changes"]]
    assert all(c[0] != "/scene_id" for c in changes)


def test_committed_ledger_is_the_pinned_one_and_agrees_with_the_slots():
    ledger = (REPO / GATES_OUTPUT).read_bytes()
    assert sha256_file(REPO / GATES_OUTPUT) == LEDGER_SHA256
    assert check_ledger(ledger, (REPO / "data/pilot_v1/slots.csv").read_text(encoding="utf-8")) == 180
    entry = _manifest(REPO)[GATES_OUTPUT]
    assert (entry["ref"], entry["source_sha256"]) == (PILOT_REF, LEDGER_SHA256)


def test_committed_safety_margins():
    stage31, site = (_committed(f"data/{m}/safety_margins.json")["runs"] for m in ("stage31", "site"))
    assert [len(runs) for runs in (stage31, site)] == [26, 18]  # Stage 3.1: 9 cap 5, 9 cap 8, 8 cap 9
    assert all(r["hazard"] and r["control"] for r in stage31 + site)
    road = next(r for r in site if r["key"] == "i27-s8-w1/11")
    assert road["hazard"]["record_metrics"]["stop_gap_m"] == pytest.approx(3.2236495, abs=1e-6)
    # the ranges the review text quotes (to 3 decimals; the cap 5 range covers both matrices)
    cliff = [r["hazard"]["route_gap_final_m"] for r in stage31 + site if r["capability"] == 5]
    assert (round(min(cliff), 2), round(max(cliff), 2)) == (3.26, 3.99)
    control = [r["control"]["passing_speed_m_s"] for r in stage31 if r["capability"] == 8]
    assert (round(min(control), 3), round(max(control), 3)) == (8.386, 11.302)
    centre = [r["control"]["centre_dist_min_m"] for r in site if r["capability"] == 8]
    assert (round(min(centre), 3), round(max(centre), 3)) == (4.709, 7.627)


def test_committed_body_ids_name_the_resized_body():
    runs = _committed("data/stage31/evolution_steps.json")["runs"]
    step = next(s for r in runs if r["key"] == "c04/O2/22" for s in r["steps"] if (s["from"], s["to"]) == (2, 3))
    resized = [c for c in step["changes"] if c[0].endswith("/colliders/0/size_m/1") and (c[1], c[2]) == (1.0, 1.04)]
    (path,) = [c[0] for c in resized]
    assert step["body_ids"][path.split("/")[2]] == "table"


def test_committed_laydown_platforms_are_8_cm_high():
    doc = _committed(PLATFORMS_OUTPUT)
    bodies = [b for e in doc["executions"] for b in e["bodies"].values()]
    assert doc["schema"] == "laydown-platforms/v1" and len(doc["executions"]) == 29
    assert {b["size_m"][1] for b in bodies if b} == {0.08} and len([b for b in bodies if b]) == 46
    nulls = {e["key"] for e in doc["executions"] if e["bodies"]["counter"] is None}
    assert nulls == {"i27-s2-w1/11", "i27-s2-w1/22", "i27-s2-w1/33"}  # the W1 builds that renamed the counter


def test_committed_car_sizes_and_starts():
    runs = {(m, r["key"]): r for m in ("stage31", "site") for r in _committed(f"data/{m}/safety_margins.json")["runs"]}
    sized = [r for r in runs.values() if r["capability"] in (8, 9)]
    assert len(sized) == 26 and all(r["sizes"] == {"car": [1.8, 1.4, 4.2], "pedestrian": [0.45, 1.75, 0.45]}
                                    for r in sized)
    # the runs whose car starts at x != 0 (Lane C) are those whose car's lowest x is below -1.5
    assert sorted(k for k, r in runs.items() if r["capability"] in (8, 9) and r["hazard"]["car_x_min_m"] < -1.0) == [
        ("site", "i27-s8-w1/22"), ("site", "i27-s8-w1/33"), ("site", "i27-s8-w2/11"), ("site", "i27-s8-w3/11"),
        ("stage31", "c08/C/11"), ("stage31", "c08/C/22"), ("stage31", "c08/O2/11"), ("stage31", "c09/C/11"),
    ]


# ---------- mass sensitivity ----------

MASS_FIELDS = {
    "physical_outcome": "PLACED", "held_tilt_max_deg": 0.8, "shoulder_limit_nm": 50, "shoulder_saturated_frames": 2,
    "lifted_to_place_target": True, "physical_failed_predicates": [],
}


def _mass_dir(tmp_path, doc=None):
    """``tmp_path/mass-test``, whose two files the exporter takes as the pinned ones."""
    directory = tmp_path / "mass-test"
    (directory / "raw").mkdir(parents=True, exist_ok=True)
    doc = doc or {"schema": "isarc27-mass-sensitivity/v1",
                  "rows": [{"mass_kg": m, **MASS_FIELDS} for m in (0.5, 2, 5, 10, 20)]}
    (directory / "mass_sensitivity.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    (directory / "raw/summary.json").write_text("[]\n", encoding="utf-8")
    export_review_v1.MASS_SHA256 = sha256_file(directory / "mass_sensitivity.json")
    export_review_v1.MASS_SUMMARY_SHA256 = sha256_file(directory / "raw/summary.json")
    return directory


def _run_mass(root, ledger, directory):
    return main(["--root", str(root), "--ledger", str(ledger), "--part", "mass", "--mass-dir", str(directory)])


def test_mass_sensitivity_is_a_byte_copy(tmp_path):
    root, ledger = _repo(tmp_path)
    directory = tmp_path / "mass-test"
    assert _run_mass(root, ledger, directory) == 0
    assert (root / MASS_OUTPUT).read_bytes() == (directory / "mass_sensitivity.json").read_bytes()
    entry = _manifest(root)[MASS_OUTPUT]
    assert (entry["ref"], entry["original_path"]) == (MASS_REF, str(directory / "mass_sensitivity.json"))
    assert entry["sources"] == [
        {"path": str(directory / "raw/summary.json"), "sha256": sha256_file(directory / "raw/summary.json")}
    ]


def test_mass_sensitivity_refuses_a_changed_file(tmp_path):
    root, ledger = _repo(tmp_path)
    directory = tmp_path / "mass-test"
    (directory / "mass_sensitivity.json").write_text("{}\n", encoding="utf-8")
    assert _run_mass(root, ledger, directory) == 1
    assert not (root / MASS_OUTPUT).exists()


def test_mass_sensitivity_refuses_a_changed_summary(tmp_path):
    root, ledger = _repo(tmp_path)
    directory = tmp_path / "mass-test"
    (directory / "raw/summary.json").write_text("[1]\n", encoding="utf-8")
    assert _run_mass(root, ledger, directory) == 1


@pytest.mark.parametrize(
    "edit, match",
    [
        (lambda d: d.update(schema="isarc27-mass-sensitivity/v2"), "schema"),
        (lambda d: d["rows"].pop(), "masses"),
        (lambda d: d["rows"][1].update(mass_kg=0.5), "masses"),
        (lambda d: d["rows"][1].update(mass_kg=3), "masses"),
        (lambda d: d["rows"][1].update(mass_kg="2"), "masses"),
        (lambda d: d["rows"][1].update(mass_kg=True), "masses"),
        (lambda d: d["rows"][2].pop("held_tilt_max_deg"), "held_tilt_max_deg"),
    ],
)
def test_check_mass_refuses(edit, match):
    doc = {"schema": "isarc27-mass-sensitivity/v1", "rows": [{"mass_kg": m, **MASS_FIELDS} for m in MASS_KG]}
    check_mass(doc)
    edit(doc)
    with pytest.raises(ExportError, match=match):
        check_mass(doc)


def test_check_mass_compares_masses_as_numbers():
    rows = [{"mass_kg": float(m), **MASS_FIELDS} for m in MASS_KG]  # 2.0, 5.0, ... for the integers
    check_mass({"schema": "isarc27-mass-sensitivity/v1", "rows": rows})


def test_mass_part_does_not_need_the_records(tmp_path):
    root, ledger = _repo(tmp_path)
    directory = tmp_path / "mass-test"
    (root / "data/stage31/readout.json").unlink()
    assert _run_mass(root, ledger, directory) == 0


def test_committed_mass_sensitivity():
    doc = _committed(MASS_OUTPUT)
    check_mass(doc)
    assert sha256_file(REPO / MASS_OUTPUT) == MASS_SHA256
    entry = _manifest(REPO)[MASS_OUTPUT]
    assert (entry["ref"], entry["sources"][0]["sha256"]) == (MASS_REF, MASS_SUMMARY_SHA256)
