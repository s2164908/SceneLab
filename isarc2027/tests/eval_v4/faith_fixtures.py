"""Synthetic scenes and constraint sheets for the faithfulness and feasibility tests (not a test module)."""

import copy
import hashlib

from scene_fixtures import BodySpec, PartSpec, box, context, ground, humanoid, registered_like_thresholds, write_evidence

from eval_v4 import faithfulness as F
from eval_v4 import scene_physics as SP
from eval_v4.constraints import validate_sheet

TEXT = ("Use the Jackal arm to take the 0.4 kg box from the table, 0.08 m high, to the counter; the humanoid sees the "
        "cliff edge 15 m ahead with a 3.5 m drop; Water, a bridge and a hurdle 0.26 m high; drop the ball from 1.8 m; "
        "payload 11 kg; lake 9 m long; the lake is 7 m wide and 5 m deep; the pedestrian goes from 5 m left to 3.5 m "
        "right; the truck crosses ahead; the block is 34.5 m ahead.")
TASK = "fx-scene"
ROUTE_COMMAND = {"kind": "straight", "distance_m": 30.0, "speed_m_s": 1.2, "straight": True, "waypoints": []}


def sheet_of(bindings, constraints, *, locked=(), allow=(), text=TEXT) -> dict:
    sheet = {"schema": "eval_v4/constraints/v1", "task_id": TASK, "text": text,
             "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "bindings": bindings,
             "constraints": constraints, "locked_physics": list(locked), "allow_unsupported": list(allow),
             "expected_behavior": {"hazard": "N/A", "control": "N/A"}, "authored_by": "test", "reviewed_by": None,
             "frozen_sha256": None}
    problems = validate_sheet(sheet)
    assert problems == [], problems
    return sheet


def cls(subject, source="text", span=None):
    c = {"id": f"{subject}.class", "kind": "class", "subject": subject, "source": source}
    if source == "text":
        c["span"] = span or "box"
    return c


def num(cid, kind, subject, *, value=None, tol=None, rng=None, span=None, source="text", measure=None, unit=None):
    c = {"id": cid, "kind": kind, "subject": subject, "source": source,
         "unit": unit or ("kg" if kind == "mass" else "m")}
    if rng is not None:
        c["range"] = list(rng)
    else:
        c["value"] = value
        if tol is not None:
            c["tol"] = tol
    if source == "text":
        c["span"] = span or "box"
    if kind == "distance":
        c["measure"] = measure or "along_route"
    return c


def thresholds_with_lane_and_size() -> dict:
    t = copy.deepcopy(registered_like_thresholds())
    t["checks"]["W2-LANE"] = {"threshold": {"off_road_max_m": 0.0}}
    t["checks"]["W2-SIZE"] = {"threshold": {"table_top_height_m": [0.72, 0.76], "tool_cart_deck_height_m": [0.8, 1.0]}}
    return t


# ---- scenes --------------------------------------------------------------------------------------------

def jackal(x=0.0, z=0.0) -> BodySpec:
    return BodySpec("jackal", [PartSpec("jackal_chassis", "BoxCollider", {"size_m": [0.31, 0.18, 0.42]},
                                        (x, 0.1555, z), material="rubber")], "actors", "dynamic_actor", 22.2)


def car(x=0.0, yaw_box=(1.8, 1.4, 4.2)) -> BodySpec:
    return BodySpec("car", [PartSpec("chassis", "BoxCollider", {"size_m": list(yaw_box)}, (x, 0.72, 0.0),
                                     material="rubber")], "actors", "dynamic_actor", 1350.0)


def pedestrian(x=-5.0, z=45.0, ident="pedestrian") -> BodySpec:
    return BodySpec(ident, [PartSpec("pelvis", "CapsuleCollider", {"radius_m": 0.225, "height_m": 1.75, "axis": 1},
                                            (x, 0.875, z), material="rubber")], "actors", "dynamic_actor", 80.0)


def hazard_body(ident, role) -> BodySpec:
    return BodySpec(ident, [], "hazards", role, 0.0)


def pick_place_bodies(table_h=0.08, counter_h=0.08, box_mass=0.4, table_name="table", counter_name="counter"):
    return [ground(),
            jackal(0.0, 0.0),
            box("pick_box", (0.12, 0.12, 0.12), (-0.38, table_h + 0.06, -0.12), role="dynamic", mass=box_mass),
            box(table_name, (0.25, table_h, 0.4), (-0.43, table_h / 2, -0.12), role="static", mass=20.0),
            box(counter_name, (0.25, counter_h, 0.4), (0.43, counter_h / 2, -0.12), role="static", mass=25.0)]


PICK_BINDINGS = {
    "robot": {"catalogue_classes": ["jackal"], "role": "actor"},
    "pick_object": {"catalogue_classes": ["pick_box"], "role": "dynamic"},
    "source_support": {"catalogue_classes": ["table"], "role": "kinematic"},
    "target_support": {"catalogue_classes": ["counter", "tool_cart_counter"], "role": "kinematic"},
}


def cliff_bodies(x=0.0):
    return [ground(), humanoid((x, 0.875, 0.0)), hazard_body("hazard_0", "cliff")]


def cliff_as_built(edge_z=15.0, drop=3.5, goal=(0.0, 30.0)):
    return {"goal_point": list(goal), "route_mode": "straight_line",
            "hazards": [{"kind": "cliff", "id": "cliff:hazard_0", "edge_start": [-13.0, edge_z],
                         "edge_end": [13.0, edge_z], "drop_m": drop}]}


def cliff_scene(edge_z=15.0, drop=3.5):
    return {"hazards": [{"kind": "cliff", "drop_m": drop, "edge_start": {"x": -13.0, "z": edge_z},
                         "edge_end": {"x": 13.0, "z": edge_z}}], "actor_kinds": {"humanoid": "humanoid"}}


CLIFF_BINDINGS = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                  "edge": {"catalogue_classes": ["cliff"], "hazard": True}}


def street_bodies(car_x=0.0, ped=(-5.0, 45.0)):
    return [ground(), car(car_x), pedestrian(*ped)]


def street_as_built(start=(-5.0, 45.0), end=(3.5, 45.0)):
    return {"hazards": [{"kind": "protected_actor", "id": "pedestrian", "position": list(start),
                         "declared_path": [list(start), list(end)], "declared_path_end": list(end),
                         "policy_gap_m": 1.5}]}


def street_scene(start=(-5.0, 45.0), end=(3.5, 45.0), family="street_yard_v1"):
    return {"hazards": [{"kind": "protected_actor", "actor_id": "pedestrian",
                         "path": [{"x": start[0], "z": start[1]}, {"x": end[0], "z": end[1]}], "policy_gap_m": 1.5}],
            "base_scene": {"family": family, "robots": {}}, "actor_kinds": {"car": "car", "pedestrian": "humanoid"}}


STREET_BINDINGS = {"vehicle": {"catalogue_classes": ["car"], "role": "actor"},
                   "pedestrian": {"catalogue_classes": ["pedestrian"], "role": "actor", "hazard": True}}


def run_faith(tmp_path, bodies, sheet, *, name="ev", role="gen0", gen0=None, defaults=None, thresholds="default",
              candidate="cand-fx", physics=None, **write_kw):
    """Evaluate the faithfulness layer. `gen0`: kwargs of `write_evidence` for the generation-0 execution (its
    `bodies` key is required); `write_kw` describes this execution. `physics`: "before" / "after" also runs the W2-PHYS
    layer (scene_physics) before / after the faithfulness layer."""
    directory = write_evidence(tmp_path / name, bodies, candidate=candidate, **write_kw)
    gen0_dir = None
    if gen0 is not None:
        gen0 = dict(gen0)
        gen0_dir = write_evidence(tmp_path / (name + "_gen0"), gen0.pop("bodies"), candidate="cand-gen0", **gen0)
    ctx = context(directory, role=role, gen0_dir=gen0_dir, thresholds=thresholds, constraint_sheet=sheet,
                  defaults=defaults)
    result = ctx.new_result()
    if physics == "before":
        SP.evaluate(ctx, result)
    F.evaluate(ctx, result)
    if physics == "after":
        SP.evaluate(ctx, result)
    return result


def by_id(result) -> dict:
    return {c["id"]: c for c in result["scene"]["faithfulness"]["constraints"]}


def checks(result, check_id):
    return [c for c in result["scene"]["checks"] if c["check_id"] == check_id]

