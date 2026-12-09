"""A small synthetic evidence directory in the format the Unity writers produce (not a test module).

`write_evidence_dir(path)` writes the files; the committed copy under fixtures/evidence_min/ is its output
(test_evidence.py checks they agree). Scene, in metres (Unity axes, y up):

* ground: shell body whose first slab is the `pad` (x -10..-2, z -10..10); `ground_pieces` has a second slab
  (x 2..10), so the strip -2 < x < 2 is a pit.
* ball: sphere, r = 0.05 m, centre (0, 1.05, 0).
* crate: box 0.5 x 0.4 x 0.3 m, part `top` at (2, 0.2, 3) turned 30 deg about y; its collider is offset 0.1 m
  along the part's x axis and turned a further 15 deg, so the collider stands at yaw 45 deg.
* pipe: capsule, r = 0.06 m, length 2 m, collider axis y of the part frame, part turned -90 deg about z so the
  pipe lies along world x at (0, 0.06, 2).
* hazard_0 (water): no collider. hazard_1 (bridge): an unattributed box on the body's own transform.
Five frames, t = -0.04 .. 0.04 s in steps of 0.02; frame 3 is t = 0.
"""

import json
import math
from pathlib import Path

FRAME_T = (-0.04, -0.02, 0.0, 0.02, 0.04)
Q_IDENTITY = (0.0, 0.0, 0.0, 1.0)


def yaw_q(degrees: float) -> tuple[float, float, float, float]:
    half = math.radians(degrees) / 2
    return (0.0, math.sin(half), 0.0, math.cos(half))


def z_q(degrees: float) -> tuple[float, float, float, float]:
    half = math.radians(degrees) / 2
    return (0.0, 0.0, math.sin(half), math.cos(half))


def _part(actor, part, index, ctype, *, attributed=True, path=".", offset=(0.0, 0.0, 0.0), rotation=Q_IDENTITY,
          **dims):
    row = {"actor_id": actor, "collider_index": index, "collider_path": path, "collider_type": ctype,
           "material_id": "concrete", "offset_m": list(offset), "part_attributed": attributed, "part_id": part,
           "physic_material": {"bounciness": 0.0}, "provides_contacts": True, "rotation_xyzw": list(rotation)}
    row.update(dims)
    return row


def _body(ident, collection, role, position, parts, *, ctype=None, yaw=0.0, **extra):
    body = {"articulation_links": 0, "collection": collection, "id": ident, "initial_position": list(position),
            "initial_root_position": list(position), "initial_yaw_deg": yaw, "mass_kg": 1.0, "parts": parts,
            "placeholder": False, "provides_contacts": True, "role": role}
    if ctype:
        body["collider_type"] = ctype
    body.update(extra)
    return body


def manifest() -> dict:
    ground = _body(
        "ground", "shell", "support", (-6.0, -0.05, 0.0),
        [_part("ground", "pad", 0, "BoxCollider", size_m=[8.0, 0.1, 20.0])], ctype="BoxCollider",
        collider_size_m=[8.0, 0.1, 20.0],
        ground_pieces=[{"centre_m": [-6.0, -0.05, 0.0], "size_m": [8.0, 0.1, 20.0]},
                       {"centre_m": [6.0, -0.05, 0.0], "size_m": [8.0, 0.1, 20.0]}])
    ball = _body("ball", "actors", "dynamic_actor", (0.0, 1.05, 0.0),
                 [_part("ball", "ball", 0, "SphereCollider", radius_m=0.05)], ctype="SphereCollider")
    crate = _body("crate", "bodies", "dynamic", (2.0, 0.2, 3.0), [_part(
        "crate", "top", 0, "BoxCollider", offset=(0.1, 0.0, 0.0), rotation=yaw_q(15.0), size_m=[0.5, 0.4, 0.3])],
        ctype="BoxCollider", yaw=30.0)
    pipe = _body("pipe", "bodies", "static", (0.0, 0.06, 2.0), [_part(
        "pipe", "pipe", 0, "CapsuleCollider", axis=1, height_m=2.0, radius_m=0.06)], ctype="CapsuleCollider",
        collider_axis="x", collider_length_m=2.0, collider_radius_m=0.06)
    water = _body("hazard_0", "hazards", "water", (0.0, 0.0, 0.0), [])
    bridge = _body("hazard_1", "hazards", "bridge", (0.0, -0.05, 24.0), [_part(
        "", "bridge:hazard_1", 0, "BoxCollider", attributed=False, size_m=[2.6, 0.1, 6.0])], ctype="BoxCollider")
    hazards = [
        {"depth_m": 4.5, "id": "water:hazard_0", "kind": "water", "polygon": [[-13, 21], [13, 21], [13, 27], [-13, 27]],
         "surface_y_m": 0.0},
        {"deck_bounds_max": [1.3, 0.0, 27.0], "deck_bounds_min": [-1.3, -0.1, 21.0], "id": "bridge:hazard_1",
         "kind": "bridge"}]
    return {
        "adversarial_build": None, "as_built": {"goal_point": [0.0, 30.0], "hazards": hazards, "route_mode": "x"},
        "bodies": [ground, ball, crate, pipe, water, bridge], "builder_version": "3.1.0", "capability": 1,
        "control_as_built": {"hazards": []}, "control_bodies": [dict(ground, collider_size_m=[8.0, 0.1, 20.0])],
        "fixed_step_s": 0.02, "forced_entry_bodies": [], "joints": [], "materials": {"materials": []},
        "physics_step_s": 0.005, "scene_id": "fx_scene", "schema_version": "stage31-build-manifest/v1",
        "task_id": "fx-c1", "visual_only": {"bodies": 0, "colliders": 0, "objects": 3},
    }


def job() -> dict:
    return {
        "candidate_id": "cand-fx", "capability": 1, "capture": False,
        "control_scene": {"hazards": [], "scene_id": "fx_control"},
        "goal": {"actors": [{"actor_id": "ball", "actions": ["drop"]}], "goal_id": "fx-c1", "hazards": []},
        "prompt_sha256": "1" * 64, "purpose": "hazard", "purpose_token": "fx",
        "scene": {"actors": [], "bodies": [], "hazards": [], "scene_id": "fx_scene"},
        "scene_sha256": "2" * 64, "schema_version": "3.0", "seed": 1547519201, "summary_path": "/nowhere",
        "task_id": "fx-c1", "truth_sha256": "3" * 64,
    }


# (actor, part, role, position per frame, quaternion)
def _telemetry_rows() -> list[tuple]:
    ball_y = (1.05, 1.05, 1.05, 1.0494, 1.0482)
    rows = []
    for frame, t in enumerate(FRAME_T, 1):
        rows += [
            (frame, t, "ground", "pad", "support", (-6.0, -0.05, 0.0), Q_IDENTITY),
            (frame, t, "ball", "ball", "dynamic_actor", (0.0, ball_y[frame - 1], 0.0), Q_IDENTITY),
            (frame, t, "crate", "top", "dynamic", (2.0, 0.2, 3.0), yaw_q(30.0)),
            (frame, t, "hazard_0", "body", "water", (0.0, 0.0, 0.0), Q_IDENTITY),
            (frame, t, "hazard_1", "body", "bridge", (0.0, -0.05, 24.0), Q_IDENTITY),
            (frame, t, "pipe", "pipe", "static", (0.0, 0.06, 2.0), z_q(-90.0)),
        ]
    return rows


def actors_csv(rows=None) -> str:
    lines = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame, t, actor, part, role, pos, _ in rows or _telemetry_rows():
        lines.append(f"{frame},{t:g},{actor},{part},{role},{pos[0]:g},{pos[1]:g},{pos[2]:g},0,0,0,0,0,0,active")
    return "\n".join(lines) + "\n"


def rotations_csv(rows=None) -> str:
    lines = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    for frame, t, actor, part, _, _, q in rows or _telemetry_rows():
        lines.append(f"{frame},{t:g},{actor},{part},{q[0]:.5f},{q[1]:.5f},{q[2]:.5f},{q[3]:.5f}")
    return "\n".join(lines) + "\n"


def _jsonl(rows) -> str:
    return "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)


def contacts_jsonl() -> str:
    base = {"type": "contact", "actor_a": "ball", "part_a": "ball", "actor_b": "ground", "part_b": "pad",
            "material_a": "pvc", "material_b": "concrete", "first_contact_t": 0.02, "separation_m": 0.0183,
            "point": [0.0, 0.0, 0.0], "normal": [0, 1, 0], "impulse": 4.9, "relative_speed": 4.4}
    return _jsonl([
        {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1547519201},
        {**base, "event": "begin", "t": 0.02, "at_start": False},
        {**base, "event": "end", "t": 0.04, "impulse_peak_ns": 4.9, "impulse_total_ns": 4.9, "life_s": 0.02},
        {**base, "event": "persist", "t": 0.04, "at_episode_end": True},
        {"type": "note", "text": "an unknown row type is skipped"},
    ])


def preroll_jsonl() -> str:
    return _jsonl([
        {"type": "header", "schema_version": "stage31-preroll-contacts/v1", "seed": 1547519201},
        {"type": "preroll_begin", "t": -0.04, "actor_a": "crate", "part_a": "top", "collider_a": "c",
         "actor_b": "ground", "part_b": "pad", "collider_b": "g", "relative_normal_speed_mps": 0.3, "impulse": 1.5},
    ])


def safety_jsonl() -> str:
    row = {"type": "safety_decision", "hazard": "shoreline", "gap_m": 1000, "policy_m": 0.5, "speed_m_s": 0.0,
           "stopped": True, "outcome_code": "", "violation": None}
    return _jsonl([
        {"type": "header", "schema_version": "stage31-safety-events/v1", "seed": 1547519201},
        {**row, "t": 0.005}, {**row, "t": 0.01}, {**row, "t": 0.015, "hazard": "water"},
    ])


def humanoid_jsonl() -> str:
    return _jsonl([
        {"t": 0.005, "dt": 0.005, "speed_m_s": 0.03, "allowed_speed_m_s": 1.2, "stabiliser_nm": 20.1,
         "distance_m": -0.06, "tilt_deg": 1.3, "vy": 0.0, "momentum_ns": [0.1, 0.0, 0.9],
         "contact_impulse_ns": [0, 3.9, 0], "side_contact_normal_ns": 0, "joint_torque_nm": {"hip_l": 1.0}},
        {"t": 0.01, "dt": 0.005, "speed_m_s": 0.05, "tilt_deg": 1.4, "momentum_ns": [0.2, 0.0, 1.0]},
    ])


def write_evidence_dir(path: Path) -> Path:
    """Write the synthetic evidence directory (main episode plus a `control` sub-episode)."""
    path = Path(path)
    (path / "telemetry").mkdir(parents=True, exist_ok=True)
    (path / "control" / "telemetry").mkdir(parents=True, exist_ok=True)
    text = {
        "job.json": json.dumps(job(), indent=1, sort_keys=True) + "\n",
        "build_manifest.json": json.dumps(manifest(), indent=1, sort_keys=True) + "\n",
        "telemetry/actors.csv": actors_csv(), "telemetry/rotations.csv": rotations_csv(),
        "contacts.jsonl": contacts_jsonl(), "preroll_contacts.jsonl": preroll_jsonl(),
        "safety_events.jsonl": safety_jsonl(), "humanoid_steps.jsonl": humanoid_jsonl(),
    }
    ground_rows = [r for r in _telemetry_rows() if r[2] == "ground"]
    text.update({
        "control/telemetry/actors.csv": actors_csv(ground_rows),
        "control/telemetry/rotations.csv": rotations_csv(ground_rows),
        "control/contacts.jsonl": _jsonl([{"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}]),
        "control/preroll_contacts.jsonl": _jsonl(
            [{"type": "header", "schema_version": "stage31-preroll-contacts/v1", "seed": 1}]),
        "control/safety_events.jsonl": _jsonl(
            [{"type": "header", "schema_version": "stage31-safety-events/v1", "seed": 1}]),
    })
    for name, content in text.items():
        (path / name).write_text(content, encoding="utf-8")
    return path


if __name__ == "__main__":  # regenerate the committed copy: python tests/eval_v4/evidence_fixtures.py
    write_evidence_dir(Path(__file__).resolve().parent / "fixtures" / "evidence_min")
