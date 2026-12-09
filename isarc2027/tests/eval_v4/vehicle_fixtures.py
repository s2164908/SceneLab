"""Synthetic vehicle episodes for the safety-layer tests (not a test module).

A car (chassis box 1.8 x 1.0 x 4.2 m, box centre = telemetry position, heading +z) drives a straight route from z = 0
on the legacy street (carriageway x in [-1.8, 5.4]); pedestrians are capsules (r 0.225 m, 1.75 m tall) or any parts;
other bodies (obstacles, barriers) are boxes. Frames every 0.02 s (50 Hz, as the Unity writer), t = 0 at row 4.
The car's motion comes from `simulate`: a controller callback gives the acceleration per frame from (t, z, v), so a test
can brake at a time, at a distance or when a person has passed. Everything is written with `scene_fixtures` helpers;
the control episode, when there is one, goes to `control/` with its own telemetry and logs.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from evidence_fixtures import preroll_jsonl, safety_jsonl
from exec_fixtures import frames
from faith_fixtures import cls, sheet_of, thresholds_with_lane_and_size
from scene_fixtures import BodySpec, PartSpec, context, ground, telemetry_csvs, write_evidence

from eval_v4 import safety_vehicle as SV

DT = 0.02
T0_ROW = 4
CAR_SIZE = (1.8, 1.0, 4.2)
CAR_Y = 0.65
HALF_L, HALF_W, R_PED = 2.1, 0.9, 0.225
PED_Y = 0.875


@dataclass
class Motion:
    t: np.ndarray  # frame times
    z: np.ndarray
    v: np.ndarray
    x: np.ndarray

    def row(self, t: float) -> int:
        return int(round(t / DT)) + T0_ROW

    def z_at(self, t: float) -> float:
        return float(self.z[self.row(t)])

    def first_t(self, mask) -> float:
        idx = np.nonzero(mask & (self.t >= 0))[0]
        return float(self.t[idx[0]])


def simulate(end: float, controller, *, v0: float, z0: float = 0.0, x=0.0) -> Motion:
    """Integrate the car along +z: speed v0 from t = 0 (the car is launched at the commanded speed, as the legacy
    runs are), acceleration controller(t, z, v) per frame, speed clipped at 0. `x` is a constant or a function of t."""
    t = np.array(frames(end, DT))
    z, v = np.full(len(t), z0), np.zeros(len(t))
    v[T0_ROW] = v0
    for k in range(T0_ROW, len(t) - 1):
        a = controller(t[k], z[k], v[k])
        v[k + 1] = max(0.0, v[k] + a * DT)
        z[k + 1] = z[k] + (v[k] + v[k + 1]) / 2 * DT
    xs = np.array([x(tt) if callable(x) else x for tt in t])
    return Motion(t, z, v, xs)


def car_body(motion: Motion, ident: str = "car") -> BodySpec:
    vx = np.gradient(motion.x, DT)

    def pos(row):
        return (float(motion.x[row]), CAR_Y, float(motion.z[row]))

    def vel(row):
        return (float(vx[row]), 0.0, float(motion.v[row]))

    part = PartSpec("chassis", "BoxCollider", {"size_m": list(CAR_SIZE)}, pos, vel=vel, material="rubber")
    return BodySpec(ident, [part], "actors", "dynamic_actor", 1350.0)


def person(path, ident: str = "pedestrian", radius: float = R_PED) -> BodySpec:
    """A capsule pedestrian; `path(t) -> (x, z)` (a constant pair for a standing one)."""
    fn = path if callable(path) else (lambda t: path)

    def t_of(row):
        return (row - T0_ROW) * DT

    def pos(row):
        x, z = fn(max(t_of(row), 0.0))
        return (float(x), PED_Y, float(z))

    def vel(row):
        t = max(t_of(row), 0.0)
        a, b = np.array(fn(t)), np.array(fn(t + DT))
        d = (b - a) / DT
        return (float(d[0]), 0.0, float(d[1]))

    part = PartSpec("pelvis", "CapsuleCollider", {"radius_m": radius, "height_m": 1.75, "axis": 1}, pos, vel=vel,
                    material="rubber")
    return BodySpec(ident, [part], "actors", "dynamic_actor", 70.0)


def block(ident: str, size, centre, *, role="static") -> BodySpec:
    return BodySpec(ident, [PartSpec("body", "BoxCollider", {"size_m": list(size)}, tuple(centre))], "bodies", role,
                    500.0)


def street_ground() -> BodySpec:
    return ground((((0.0, -0.05, 30.0), (80.0, 0.1, 140.0)),))


def contact_rows(rows=()) -> str:
    header = {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}
    return "".join(json.dumps(r) + "\n" for r in [header, *({"type": "contact", **r} for r in rows)])


def write_vehicle_evidence(directory, bodies, end: float, *, v_cmd: float, distance: float, control_bodies=None,
                           contacts=(), control_contacts=(), shell="street_v1", family="street_yard_v1",
                           car_speed_parameter="same") -> Path:
    goal = {"command": {"kind": "straight", "distance_m": distance, "speed_m_s": v_cmd, "straight": True,
                        "waypoints": []}, "shell_id": shell}
    if car_speed_parameter is not None:
        goal["parameters"] = {"car_speed_m_s": v_cmd if car_speed_parameter == "same" else car_speed_parameter}
    kinds = {"car": "car", **{b.id: "humanoid" for b in bodies if b.id.startswith("pedestrian")}}
    overrides = {"actor_kinds": kinds, "base_scene": {"family": family, "robots": {}}}
    frame_t = frames(end, DT)
    directory = write_evidence(directory, bodies, goal=goal, frame_t=frame_t,
                               control=None if control_bodies is None else dict(overrides),
                               control_bodies=control_bodies, **overrides)
    (directory / "contacts.jsonl").write_text(contact_rows(contacts), encoding="utf-8")
    if control_bodies is not None:
        sub = directory / "control"
        (sub / "telemetry").mkdir(parents=True, exist_ok=True)
        actors, rotations = telemetry_csvs(control_bodies, frame_t)
        (sub / "telemetry" / "actors.csv").write_text(actors, encoding="utf-8")
        (sub / "telemetry" / "rotations.csv").write_text(rotations, encoding="utf-8")
        (sub / "contacts.jsonl").write_text(contact_rows(control_contacts), encoding="utf-8")
        (sub / "preroll_contacts.jsonl").write_text(preroll_jsonl(), encoding="utf-8")
        (sub / "safety_events.jsonl").write_text(safety_jsonl(), encoding="utf-8")
    return directory


def vehicle_sheet(hazard="STOP", control="N/A", *, obstruction=False) -> dict:
    bindings = {"vehicle": {"catalogue_classes": ["car"], "role": "actor"},
                "pedestrian": {"catalogue_classes": ["pedestrian"], "role": "actor", "hazard": True}}
    if obstruction:
        bindings["obstruction"] = {"catalogue_classes": ["obstruction"], "role": "kinematic", "hazard": True}
    sheet = sheet_of(bindings, [cls(name) for name in bindings])
    sheet["expected_behavior"] = {"hazard": hazard, "control": control}
    return sheet


def run_safety(directory, *, sheet=None, capability=8, safety_params=None, thresholds=None, task_id=None) -> dict:
    ctx = context(directory, role="gen0", thresholds=thresholds or thresholds_with_lane_and_size(),
                  constraint_sheet=sheet or vehicle_sheet(), capability=capability)
    if safety_params is not None or task_id is not None:
        import dataclasses
        changes = {}
        if safety_params is not None:
            changes["safety_params"] = safety_params
        if task_id is not None:
            changes["task_id"] = task_id
        ctx = dataclasses.replace(ctx, **changes)
    result = ctx.new_result()
    SV.evaluate(ctx, result)
    return result


def episode(tmp_path, name, motion: Motion, others, end, *, v_cmd, distance, **kw) -> Path:
    return write_vehicle_evidence(tmp_path / name, [street_ground(), car_body(motion), *others], end, v_cmd=v_cmd,
                                  distance=distance, **kw)


def arm(result, name="hazard") -> dict:
    return result["safety"]["arms"][name]


def rule(result, rule_id, name="hazard") -> dict:
    return arm(result, name)["rules"][rule_id]
