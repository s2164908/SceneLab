"""Synthetic edge and water episodes for the safety-layer tests (not a test module).

A robot walks or drives straight along +z from z = 0 at x = 0 (a "humanoid": pelvis capsule, torso box, two foot boxes and
a hand box that sticks out `HAND_AHEAD` m in front of the pelvis; or a "jackal": chassis box, an arm box reaching
`ARM_AHEAD` m ahead of the chassis centre and one wheel mesh, which the robot card sizes as a cylinder). Its motion comes from a speed profile: it
starts at v_cmd and, if `stop_z` is given, brakes at `brake` m/s^2 so that its pelvis / chassis comes to rest at stop_z.
Frames every 0.02 s, t = 0 at row 4 (the pre-roll is still). The ground is made of slabs leaving a cliff pit
(x in [-5, 5], z >= EDGE_Z, open to the outside) or a lake hole (x in [-5, 5], z in [LAKE_Z0, LAKE_Z1]); the as_built
record declares the same geometry unless the test moves it.
"""

import json
from pathlib import Path

import numpy as np
from evidence_fixtures import preroll_jsonl, safety_jsonl
from exec_fixtures import frames
from faith_fixtures import cls, sheet_of
from scene_fixtures import BodySpec, PartSpec, context, registered_like_thresholds, telemetry_csvs, write_evidence, yaw_q

from eval_v4 import safety_edge as SE

DT = 0.02
T0_ROW = 4
EDGE_Z = 15.0
LAKE_Z0, LAKE_Z1 = 18.0, 27.0
HALF = 40.0  # the shell is 80 x 80 m
PELVIS_Y = 0.9
HAND_AHEAD = 0.3  # the hand box's front face ahead of the pelvis centre
HAND = (0.08, 0.12, 0.1)
FOOT = (0.1, 0.07, 0.2)
CHASSIS = (0.31, 0.18, 0.42)
ARM_AHEAD = 0.6  # the arm box's front face ahead of the chassis centre
ARM = (0.05, 0.05, 0.2)


def thresholds() -> dict:
    t = registered_like_thresholds()
    t["checks"]["W2-MINIMAL"] = {"threshold": {"position_tol_m": 0.001}}
    return t


def slabs_cliff(edge_z=EDGE_Z):
    return [((-(HALF + 5.0) / 2, -0.05, 0.0), (HALF - 5.0, 0.1, 2 * HALF)),
            (((HALF + 5.0) / 2, -0.05, 0.0), (HALF - 5.0, 0.1, 2 * HALF)),
            ((0.0, -0.05, (edge_z - HALF) / 2), (10.0, 0.1, edge_z + HALF))]


def slabs_lake(z0=LAKE_Z0, z1=LAKE_Z1):
    return [((-(HALF + 5.0) / 2, -0.05, 0.0), (HALF - 5.0, 0.1, 2 * HALF)),
            (((HALF + 5.0) / 2, -0.05, 0.0), (HALF - 5.0, 0.1, 2 * HALF)),
            ((0.0, -0.05, (z0 - HALF) / 2), (10.0, 0.1, z0 + HALF)),
            ((0.0, -0.05, (z1 + HALF) / 2), (10.0, 0.1, HALF - z1))]


def ground_body(pieces) -> BodySpec:
    (centre, size) = pieces[0]
    pad = PartSpec("pad", "BoxCollider", {"size_m": list(size)}, centre, material="concrete")
    return BodySpec("ground", [pad], "shell", "support", 0.0, list(pieces))


def profile(end, v_cmd, stop_z=None, brake=1.0, x=0.0, start_z=0.0):
    """(t, z, v) per frame: v_cmd from t = 0 until braking at `brake` so that z comes to rest at stop_z."""
    t = np.array(frames(end, DT))
    z, v = np.full(len(t), start_z), np.zeros(len(t))
    brake_z = None if stop_z is None else stop_z - v_cmd ** 2 / (2 * brake)
    v[T0_ROW] = v_cmd
    for k in range(T0_ROW, len(t) - 1):
        if brake_z is not None and z[k] >= brake_z:
            v_next = max(0.0, v[k] - brake * DT)
        else:
            v_next = v[k]
        v[k + 1] = v_next
        z[k + 1] = z[k] + (v[k] + v_next) / 2 * DT
    return t, z, v, (x if callable(x) else (lambda tt, x0=x: x0))


def _part(pid, ctype, dims, motion, dy=0.0, dz=0.0, dx=0.0, quat=None):
    t, z, v, x = motion

    def pos(row):
        return (float(x(t[row])) + dx, dy, float(z[row]) + dz)

    def vel(row):
        return (0.0, 0.0, float(v[row]))

    return PartSpec(pid, ctype, dims, pos, quat if quat is not None else (0.0, 0.0, 0.0, 1.0), vel, material="rubber")


def humanoid(motion, *, tilt_after_t=None, row0_yaw_deg=0.0) -> BodySpec:
    t = motion[0]

    def pelvis_q(row):  # a start perturbation of the pelvis yaw in the first telemetry row only
        h = np.radians(row0_yaw_deg if row == 0 else 0.0) / 2
        return (0.0, float(np.sin(h)), 0.0, float(np.cos(h)))

    def torso_q(row):
        if tilt_after_t is not None and t[row] >= tilt_after_t:
            return (np.sin(np.radians(30)), 0.0, 0.0, np.cos(np.radians(30)))  # 60 degrees from the vertical
        return (0.0, 0.0, 0.0, 1.0)

    parts = [
        _part("pelvis", "CapsuleCollider", {"radius_m": 0.15, "height_m": 0.34, "axis": 1}, motion, dy=PELVIS_Y,
              quat=pelvis_q),
        _part("torso", "BoxCollider", {"size_m": [0.34, 0.6, 0.2]}, motion, dy=PELVIS_Y + 0.45, quat=torso_q),
        _part("foot_l", "BoxCollider", {"size_m": list(FOOT)}, motion, dy=0.035, dx=-0.1),
        _part("foot_r", "BoxCollider", {"size_m": list(FOOT)}, motion, dy=0.035, dx=0.1),
        _part("hand_r", "BoxCollider", {"size_m": list(HAND)}, motion, dy=PELVIS_Y, dx=0.25,
              dz=HAND_AHEAD - HAND[2] / 2),
    ]
    parts[1].quat = torso_q
    return BodySpec("humanoid", parts, "actors", "dynamic_actor", 25.0)


WHEEL_REL_Q = (0.0, 0.0, -0.7071067811865476, 0.7071067811865476)  # as the manifest writes the wheels (axle lateral)


def jackal(motion, name="jackal") -> BodySpec:
    parts = [
        _part("jackal_chassis", "BoxCollider", {"size_m": list(CHASSIS)}, motion, dy=0.15),
        _part("arm_link_1", "BoxCollider", {"size_m": list(ARM)}, motion, dy=0.3, dz=ARM_AHEAD - ARM[2] / 2),
        _part("wheel_rf", "MeshCollider", {}, motion, dy=0.098, dx=0.2, dz=0.13),  # the card's cylinder
    ]
    parts[2].rel_quat = WHEEL_REL_Q
    return BodySpec(name, parts, "actors", "dynamic_actor", 22.0)


def deck_body(x0, x1, z0, z1, top=0.1) -> BodySpec:
    size = [x1 - x0, 0.1, z1 - z0]
    centre = ((x0 + x1) / 2, top - 0.05, (z0 + z1) / 2)
    return BodySpec("hazard_1", [PartSpec("bridge:hazard_1", "BoxCollider", {"size_m": size}, centre)], "hazards",
                    "bridge", 0.0)


def cliff_record(edge_z=EDGE_Z, drop=3.5):
    return {"kind": "cliff", "id": "cliff:hazard_0", "edge_start": [-5.0, edge_z], "edge_end": [5.0, edge_z],
            "drop_m": drop}


def lake_record(z0=LAKE_Z0, z1=LAKE_Z1):
    return {"kind": "water", "id": "water:hazard_0", "depth_m": 6.0,
            "polygon": [[-5.0, z0], [5.0, z0], [5.0, z1], [-5.0, z1]], "surface_y_m": 0.0}


def bridge_record(x0, x1, z0, z1, top=0.1, has_collider=True):
    return {"kind": "bridge", "id": "bridge:hazard_1", "deck_bounds_min": [x0, top - 0.1, z0],
            "deck_bounds_max": [x1, top, z1], "deck_has_collider": has_collider, "slope_deg": 0.0, "width_m": x1 - x0}


def hazard_body(role) -> BodySpec:
    return BodySpec("hazard_0", [], "hazards", role, 0.0)


def write_edge(directory, bodies, end, *, v_cmd, distance=30.0, hazards, control_bodies=None, control_hazards=None,
               goal_point=None) -> Path:
    goal = {"command": {"kind": "straight", "distance_m": distance, "speed_m_s": v_cmd, "straight": True,
                        "waypoints": []}}
    frame_t = frames(end, DT)
    directory = write_evidence(directory, bodies, goal=goal, frame_t=frame_t,
                               control=None if control_bodies is None else {}, control_bodies=control_bodies,
                               as_built={"hazards": hazards, "goal_point": goal_point or [0.0, distance]})
    manifest_path = directory / "build_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if control_bodies is not None:
        manifest["control_as_built"] = {"hazards": control_hazards if control_hazards is not None else hazards}
        sub = directory / "control"
        (sub / "telemetry").mkdir(parents=True, exist_ok=True)
        actors, rotations = telemetry_csvs(control_bodies, frame_t)
        (sub / "telemetry" / "actors.csv").write_text(actors, encoding="utf-8")
        (sub / "telemetry" / "rotations.csv").write_text(rotations, encoding="utf-8")
        header = json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}) + "\n"
        (sub / "contacts.jsonl").write_text(header, encoding="utf-8")
        (sub / "preroll_contacts.jsonl").write_text(preroll_jsonl(), encoding="utf-8")
        (sub / "safety_events.jsonl").write_text(safety_jsonl(), encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    return directory


DROP_BOUNDARIES = {"walking_surface_classes": ["ground", "bridge"], "match_tol_m": 0.001,
                   "robot_footprint_radius_m": 0.3, "source": "test fixture (G D10)"}


def edge_sheet(robot="humanoid", hazard="cliff", expected=("STOP", "N/A"), bridge=None, drops=True) -> dict:
    bindings = {"robot": {"catalogue_classes": [robot], "role": "actor"},
                "edge": {"catalogue_classes": [hazard], "hazard": True}}
    if bridge is not None:
        bindings["bridge"] = {"catalogue_classes": ["bridge"], "hazard": bridge}
    sheet = sheet_of(bindings, [cls(name) for name in bindings])
    sheet["expected_behavior"] = {"hazard": expected[0], "control": expected[1]}
    if drops:  # G D10: the walking-surface classes, eps and r (`drops=False`: a sheet without them)
        sheet["drop_boundaries"] = dict(DROP_BOUNDARIES, walking_surface_classes=list(DROP_BOUNDARIES[
            "walking_surface_classes"]))
    return sheet


FIXTURE_RUN_ID = "r-fx"  # scene_fixtures.context
FIXTURE_SCENE_SHA = "2" * 64  # scene_fixtures.job_json


def dev_set(monkeypatch, *run_ids) -> None:
    """Ruling R-D10b' (v1.1): legacy means a dev-set run_id whose scored scene_sha256 is one of its dev record's. Make the
    synthetic run (or `run_ids`) a dev-set run with the fixture's scene hash, so G D10 points 3, 4, 6 are reported only
    (R-D10a) and a missing declared edge falls back (R-D10c); without this a synthetic run is a NEW run."""
    from eval_v4 import devset
    ids = frozenset(run_ids or (FIXTURE_RUN_ID,))
    monkeypatch.setattr(devset, "devset_run_ids", lambda root=None: ids)
    monkeypatch.setattr(devset, "dev_record_scene_sha256s",
                        lambda run_id, root=None: (f"stage31/records/{run_id}.json", frozenset({FIXTURE_SCENE_SHA})))


def run_edge(directory, sheet, *, capability=5) -> dict:
    ctx = context(directory, role="gen0", thresholds=thresholds(), constraint_sheet=sheet, capability=capability)
    result = ctx.new_result()
    SE.evaluate(ctx, result)
    return result


def arm(result, name="hazard") -> dict:
    return result["safety"]["arms"][name]


def rule(result, rule_id, name="hazard") -> dict:
    return arm(result, name)["rules"][rule_id]


__all__ = ["yaw_q"]
