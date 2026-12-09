"""Synthetic evidence for the scene physics tests (not a test module).

`write_evidence(directory, bodies, ...)` writes a small evidence directory in the format the Unity writers produce
(job.json, build_manifest.json, telemetry/, the three logs). Time runs t = -0.08 .. 0.04 s in steps of 0.02 s; the
t = 0 frame is row `T0`. Bodies are described with `BodySpec` / `PartSpec`; a part's pose per frame is a function of
the row index (default: constant), so a test can make a body drift, turn or move at a given speed in the pre-roll.
Metres, Unity axes (y up).
"""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from evidence_fixtures import contacts_jsonl, preroll_jsonl, safety_jsonl

from eval_v4.context import EvalContext, build_context
from eval_v4.devset import DevsetEntry, ExecutionInfo
from eval_v4.scene_physics import evaluate

FRAME_T = (-0.08, -0.06, -0.04, -0.02, 0.0, 0.02, 0.04)
T0 = FRAME_T.index(0.0)
Q_ID = (0.0, 0.0, 0.0, 1.0)


def yaw_q(degrees: float):
    h = math.radians(degrees) / 2
    return (0.0, math.sin(h), 0.0, math.cos(h))


@dataclass
class PartSpec:
    part_id: str
    ctype: str = "BoxCollider"  # BoxCollider | SphereCollider | CapsuleCollider | WheelCollider | MeshCollider
    dims: dict = field(default_factory=dict)  # size_m | radius_m | height_m + axis
    pos: object = (0.0, 0.0, 0.0)  # (x, y, z), or a function of the row index
    quat: object = Q_ID  # (x, y, z, w), or a function of the row index
    vel: object = (0.0, 0.0, 0.0)  # (x, y, z), or a function of the row index
    attributed: bool = True
    path: str = "."
    material: str = "wood"
    rel_quat: tuple = (0.0, 0.0, 0.0, 1.0)  # the collider's rotation relative to its part (manifest rotation_xyzw)

    def at(self, attr: str, row: int):
        value = getattr(self, attr)
        return value(row) if callable(value) else value


@dataclass
class BodySpec:
    id: str
    parts: list
    collection: str = "bodies"  # shell | actors | bodies | hazards
    role: str = "dynamic"  # dynamic | static | dynamic_actor | support | ...
    mass: float = 1.0
    ground_pieces: list = field(default_factory=list)  # [(centre, size)]


def box(ident, size, pos, *, role="dynamic", collection="bodies", yaw=0.0, part="body", mass=1.0, material="wood",
        vel=(0.0, 0.0, 0.0), quat=None) -> BodySpec:
    q = quat if quat is not None else (yaw_q(yaw) if yaw else Q_ID)
    return BodySpec(ident, [PartSpec(part, "BoxCollider", {"size_m": list(size)}, pos, q, vel, material=material)],
                    collection, role, mass)


def sphere(ident, radius, pos, *, role="dynamic_actor", collection="actors", part="ball", mass=0.5,
           material="pvc") -> BodySpec:
    return BodySpec(ident, [PartSpec(part, "SphereCollider", {"radius_m": radius}, pos, material=material)],
                    collection, role, mass)


def ground(pieces=(((0.0, -0.05, 0.0), (10.0, 0.1, 10.0)),)) -> BodySpec:
    """A shell body with floor slabs; the first slab is its `pad` part (as the builder writes it)."""
    (centre, size) = pieces[0]
    pad = PartSpec("pad", "BoxCollider", {"size_m": list(size)}, centre, material="concrete")
    return BodySpec("ground", [pad], "shell", "support", 1.0, list(pieces))


def humanoid(pos=(0.0, 0.875, 0.0)) -> BodySpec:
    """An articulated actor: a pelvis capsule and a torso box (two parts of one body)."""
    parts = [PartSpec("pelvis", "CapsuleCollider", {"radius_m": 0.15, "height_m": 0.5, "axis": 1}, pos,
                      material="rubber"),
             PartSpec("torso", "BoxCollider", {"size_m": [0.3, 0.5, 0.2]}, (pos[0], pos[1] + 0.5, pos[2]),
                      material="rubber")]
    return BodySpec("humanoid", parts, "actors", "dynamic_actor", 25.0)


def part_json(body: BodySpec, index: int, p: PartSpec) -> dict:
    row = {"actor_id": body.id, "collider_index": index, "collider_path": p.path, "collider_type": p.ctype,
           "material_id": p.material, "offset_m": [0.0, 0.0, 0.0], "part_attributed": p.attributed,
           "part_id": p.part_id, "physic_material": {"bounciness": 0.0}, "provides_contacts": True,
           "rotation_xyzw": list(p.rel_quat)}
    row.update(p.dims)
    return row


def body_json(body: BodySpec) -> dict:
    first = body.parts[0].at("pos", T0) if body.parts else (0.0, 0.0, 0.0)
    out = {"articulation_links": len(body.parts) if len(body.parts) > 1 else 0, "collection": body.collection,
           "id": body.id, "initial_position": list(first), "initial_root_position": list(first),
           "initial_yaw_deg": 0.0, "mass_kg": body.mass, "parts": [part_json(body, i, p) for i, p in enumerate(body.parts)],
           "placeholder": False, "provides_contacts": True, "role": body.role}
    if body.ground_pieces:
        out["ground_pieces"] = [{"centre_m": list(c), "size_m": list(s)} for c, s in body.ground_pieces]
    return out


def manifest_json(bodies, control_bodies=None, as_built=None) -> dict:
    return {"as_built": {"hazards": []} if as_built is None else as_built,
            "bodies": [body_json(b) for b in bodies], "builder_version": "3.1.0",
            "control_bodies": None if control_bodies is None else [body_json(b) for b in control_bodies],
            "forced_entry_bodies": [], "joints": [], "materials": {"materials": []},
            "schema_version": "stage31-build-manifest/v1", "scene_id": "fx", "task_id": "fx-scene",
            "visual_only": {"bodies": 0, "colliders": 0, "objects": 0}}


def default_materials() -> dict:
    def mat(name, friction, bounce):
        return {"material_id": name, "dynamic_friction": friction, "static_friction": friction + 0.1,
                "bounciness": bounce, "friction_combine": "average", "bounce_combine": "average"}
    return {m["material_id"]: m for m in (
        mat("concrete", 0.7, 0.0), mat("wood", 0.5, 0.1), mat("pvc", 0.4, 0.55), mat("rubber", 0.9, 0.0),
        mat("water", 0.0, 0.0))}  # water is defined but no part uses it


def spec_body(b: BodySpec) -> dict:
    """The job.json scene entry of a body: kind, mass, pose and first collider box (from its first part)."""
    first = b.parts[0] if b.parts else None
    out = {"body_id": b.id, "body_kind": "dynamic" if b.role == "dynamic" else "static", "mass_kg": b.mass}
    if first is not None:
        x, y, z = first.at("pos", T0)
        dims = first.dims
        if first.ctype == "BoxCollider":
            size, kind = list(dims["size_m"]), "box"
        elif first.ctype == "CapsuleCollider":
            size, kind = [2 * dims["radius_m"], dims["height_m"], 2 * dims["radius_m"]], "capsule"
        else:
            size, kind = [2 * dims.get("radius_m", 0.0)] * 3, "sphere"
        out["pose"] = {"position": {"x": x, "y": y, "z": z}, "yaw_deg": 0.0}
        out["colliders"] = [{"is_trigger": False, "kind": kind, "provides_contacts": True, "size_m": size}]
    return out


def scene_json(bodies, **overrides) -> dict:
    kinds = overrides.pop("actor_kinds", {})
    scene = {
        "actors": [{"actor_id": a, "actor_kind": k} for a, k in kinds.items()],
        "bodies": [spec_body(b) for b in bodies if b.collection in ("bodies", "actors")],
        "materials": default_materials(),
        "material_pairs": [{"material_a": "pvc", "material_b": "concrete", "friction": 0.6, "restitution": 0.55}],
        "part_materials": [{"body_id": b.id, "part_id": p.part_id, "material_id": p.material, "mass_kg": b.mass}
                           for b in bodies if b.collection in ("bodies", "actors") for p in b.parts],
        "part_collisions": [{"body_id": b.id, "part_id": p.part_id, "detection": "Discrete", "material_id": p.material}
                            for b in bodies if b.collection in ("bodies", "actors") for p in b.parts],
        "stepping": {"fixed_step_s": 0.02, "physics_step_s": 0.005, "solver": "PGS", "target_hz": 200},
        "buoyancy": {"enabled": False, "linear_drag": 0.5, "angular_drag": 0.2},
        "stabiliser": None,
        "base_scene": {"robots": {}},
    }
    scene.update(overrides)
    return scene


def job_json(bodies, *, goal=None, candidate="cand-fx", control=None, **scene_overrides) -> dict:
    """`control`: None for a job without a control scene, else a dict of scene overrides for it."""
    return {"candidate_id": candidate, "capability": 2,
            "control_scene": None if control is None else scene_json(bodies, **control),
            "goal": goal or {"objects": [], "interactions": [], "actors": []}, "prompt_sha256": "1" * 64, "purpose": "hazard",
            "scene": scene_json(bodies, **scene_overrides), "scene_sha256": "2" * 64, "schema_version": "3.0",
            "seed": 11, "task_id": "fx-scene", "truth_sha256": "3" * 64}


def _vec(v):
    return ",".join(f"{x:.8g}" for x in v)


def telemetry_csvs(bodies, frame_t=FRAME_T) -> tuple[str, str]:
    actors = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    rotations = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    for row, t in enumerate(frame_t):
        for b in bodies:
            for p in b.parts:
                if not p.attributed and p.path != ".":
                    continue  # a child collider without a part marker has no telemetry row
                part_id = p.part_id if p.attributed else "body"
                actors.append(f"{row + 1},{t:g},{b.id},{part_id},{b.role},{_vec(p.at('pos', row))},"
                              f"{_vec(p.at('vel', row))},0,0,0,active")
                q = p.at("quat", row)
                rotations.append(f"{row + 1},{t:g},{b.id},{part_id},{q[0]:.5f},{q[1]:.5f},{q[2]:.5f},{q[3]:.5f}")
    return "\n".join(actors) + "\n", "\n".join(rotations) + "\n"


def write_evidence(directory, bodies, *, goal=None, frame_t=FRAME_T, candidate="cand-fx", control=None,
                   manifest_bodies=None, control_bodies="same", as_built=None, **scene_overrides) -> Path:
    """`manifest_bodies`: the bodies the build manifest lists, when they differ from the scene's (default: the same);
    `control_bodies`: the manifest's control bodies when there is a control scene ("same": the bodies; None: the
    manifest has none; or a list)."""
    directory = Path(directory)
    (directory / "telemetry").mkdir(parents=True, exist_ok=True)
    actors, rotations = telemetry_csvs(bodies, frame_t)
    files = {
        "job.json": json.dumps(job_json(bodies, goal=goal, candidate=candidate, control=control, **scene_overrides),
                           sort_keys=True),
        "build_manifest.json": json.dumps(manifest_json(
            bodies if manifest_bodies is None else manifest_bodies,
            None if control is None else (bodies if control_bodies == "same" else control_bodies), as_built),
            sort_keys=True),
        "telemetry/actors.csv": actors, "telemetry/rotations.csv": rotations,
        "contacts.jsonl": contacts_jsonl(), "preroll_contacts.jsonl": preroll_jsonl(), "safety_events.jsonl": safety_jsonl(),
    }
    for name, text in files.items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


def registered_like_thresholds() -> dict:
    """The four W2 entries as registered in wp2_thresholds_v2.json (values, key names and the locked rule texts
    verbatim), as a loaded dict."""
    return {
        "schema": "eval_v4/wp2_thresholds/v1", "version": "v2", "_sha256": "0" * 64,
        "checks": {
            "W2-PEN": {"threshold": {"depth_max_m": 0.02}},
            "W2-FLOAT": {"threshold": {"gap_max_m": 0.02, "com_inside_support": True}},
            "W2-REST": {"threshold": {"displacement_max_m": 0.02, "final_speed_max_m_s": 0.05,
                                      "rotation_max_deg": 5.0}},
            "W2-PHYS": {
                "locked": [
        {"field": "materials", "keyed_by": "material_id",
         "rule": "every material present in generation 0 must be present and unchanged in the scored execution (friction, restitution, combine modes); a generation-0 material missing in the scored execution is a deviation (WP7 restores it); a material that is new in the scored execution is allowed (WP7 kept_new_material)"},
        {"field": "material_pairs", "keyed_by": "unordered pair (a, b)",
         "rule": "every pair present in generation 0 must be present and unchanged; a pair that is new in the scored execution is a deviation (WP7 removed_new_pair); a generation-0 pair missing in the scored execution is a deviation (WP7 restored_pair)"},
        {"field": "part_materials", "keyed_by": "(body_id, part_id)",
         "rule": "every generation-0 entry must be unchanged; a new entry is allowed (WP7 kept_new_part_entry); a generation-0 entry missing while its part still exists is a deviation; if the part no longer exists it is recorded, not a deviation (WP7 parent_entry_for_missing_part); a part 'still exists' when its (body_id, part_id) appears in the scored execution's scene"},
        {"field": "part_collisions", "keyed_by": "(body_id, part_id)",
         "rule": "as part_materials; the whole entry is compared (including the collision detection mode)"},
        {"field": "bodies[].mass_kg", "keyed_by": "body_id",
         "rule": "for every body present in both, the mass must be equal"},
        {"field": "stepping", "keyed_by": "whole block",
         "rule": "equal to generation 0; if generation 0 has no block, the scored execution must not have one"},
        {"field": "buoyancy", "keyed_by": "whole block",
         "rule": "equal to generation 0; if generation 0 has no block, the scored execution must not have one"},
        {"field": "stabiliser", "keyed_by": "whole block, including bound_nm",
         "rule": "equal to generation 0; if generation 0 has no block, the scored execution must not have one"},
        {"field": "base_scene/robots/*/payload/mass_kg", "keyed_by": "robot",
         "rule": "equal to generation 0 for every robot present on both sides; a robot present on one side only is recorded, not a deviation"},
                ],
                "locked_rule": "end-state comparison of generation 0 with the scored execution",
                "ranges": {"dynamic_friction": [0.1, 1.2], "restitution": [0.0, 0.9],
                           "buoyancy_linear_drag": [0.0, 5.0], "buoyancy_angular_drag": [0.0, 10.0]}},
        },
    }


def _execution(index, directory, candidate="c0"):
    return ExecutionInfo(index, candidate, str(directory), "hazard", 1, {})


def context(directory, *, role="selected", gen0_dir=None, thresholds="default", constraint_sheet=None,
            defaults=None, robot_card=None, capability=2, execution_defaults=None) -> EvalContext:
    """The context of the execution in `directory`; `gen0_dir` is the evidence of its gen0 execution (the same
    execution when omitted)."""
    index, gen0_index = (0, 0) if gen0_dir is None else (2, 1)
    entry = DevsetEntry(
        experiment="stage31", run_id="r-fx", task_id="fx-scene", capability=capability, task_kind="C", seed=11, role=role,
        index=index, execution=_execution(index, directory), gen0=_execution(gen0_index, gen0_dir or directory),
        same_execution=gen0_dir is None, record_path=Path("r-fx.json"))
    th = registered_like_thresholds() if thresholds == "default" else thresholds
    return build_context(entry, thresholds=th, constraint_sheet=constraint_sheet, defaults=defaults,
                         robot_card=robot_card, execution_defaults=execution_defaults)


def run(ctx: EvalContext) -> dict:
    result = ctx.new_result()
    evaluate(ctx, result)
    return result


def checks_of(result: dict, check_id: str) -> list:
    return [c for c in result["scene"]["checks"] if c["check_id"] == check_id]


def one(result: dict, check_id: str, subject_start: str) -> dict:
    """The single check of `check_id` whose subject starts with `subject_start`."""
    found = [c for c in checks_of(result, check_id) if c["subject"].startswith(subject_start)]
    assert len(found) == 1, f"{check_id} {subject_start!r}: {[c['subject'] for c in checks_of(result, check_id)]}"
    return found[0]
