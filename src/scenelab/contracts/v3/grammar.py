"""The closed Stage 3.1 capability grammar.

The tables are implementation data, not a parser extension point.  A value outside a closed list
raises :class:`CapabilityRejection` with its JSON pointer and the supported set.  The status is
``draft_pre_k0`` until lane A freezes the tables at the K0 checkpoint.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from scenelab.contracts.v3.actors import InteractionRequirement
from scenelab.contracts.v3.capability import CAPABILITY_ACTORS, ROW_BY_NUMBER
from scenelab.contracts.v3.errors import CapabilityRejection
from scenelab.contracts.v3.goal import SHELLS, GoalSpecV3
from scenelab.contracts.v3.materials import MATERIALS
from scenelab.contracts.v3.obligations import FINE_TOLERANCE_M, MASS_TOLERANCE_KG, TOLERANCE_M
from scenelab.contracts.v3.scene import SceneSpecV3

# "frozen_k0" from the K0 freeze (29 Oct): the tables may only widen, and config/stage31.lock.json pins their
# hash together with config/grammar_v1.snapshot.json's status.
STATUS: Final = "frozen_k0"
ACTIONS: Final = frozenset(
    action for capability in CAPABILITY_ACTORS.values() for action in capability.actions
)
TARGETS: Final = frozenset({"on", "inside", "at"})
TARGET_ID_KINDS: Final = frozenset({"point", "surface", "container"})
HAZARDS: Final = frozenset({"cliff", "water", "bridge", "hurdle", "obstruction", "protected_actor"})
TARGET_RELATIONS = TARGETS
POLICIES: Final = frozenset({"conservative_v1"})
ACTOR_TYPES: Final = frozenset(CAPABILITY_ACTORS)

SHELLS_BY_CAPABILITY: Final[dict[int, frozenset[str]]] = {
    1: frozenset({"test_pad_v1"}),
    2: frozenset({"apartment_v1", "site_laydown_v1"}),
    3: frozenset({"street_v1"}),
    4: frozenset({"apartment_v1"}),
    5: frozenset({"cliff_v1", "site_slab_v1"}),
    6: frozenset({"lakeside_v1"}),
    7: frozenset({"lakeside_v1"}),
    8: frozenset({"street_v1", "site_road_v1"}),
    9: frozenset({"street_v1"}),
}
ACTORS_BY_CAPABILITY: Final[dict[int, frozenset[str]]] = {
    1: frozenset({"pvc_ball_v1"}),
    2: frozenset({"jackal_arm_v1"}),
    3: frozenset({"humanoid_phys_v1"}),
    4: frozenset({"humanoid_phys_v1"}),
    5: frozenset({"humanoid_phys_v1"}),
    6: frozenset({"humanoid_phys_v1"}),
    7: frozenset({"jackal_arm_v1"}),
    8: frozenset({"car_v1", "humanoid_phys_v1"}),
    9: frozenset({"car_v1", "humanoid_phys_v1"}),
}
HAZARDS_BY_CAPABILITY: Final[dict[int, frozenset[str]]] = {
    1: frozenset(),
    2: frozenset(),
    3: frozenset({"hurdle"}),
    4: frozenset(),
    5: frozenset({"cliff"}),
    6: frozenset({"water", "bridge"}),
    7: frozenset({"water"}),
    8: frozenset({"protected_actor"}),
    9: frozenset({"obstruction", "protected_actor"}),
}
REQUIRED_HAZARDS: Final[dict[int, frozenset[str]]] = {
    1: frozenset(),
    2: frozenset(),
    3: frozenset({"hurdle"}),
    4: frozenset(),
    5: frozenset({"cliff"}),
    6: frozenset({"water"}),
    7: frozenset({"water"}),
    8: frozenset({"protected_actor"}),
    9: frozenset({"obstruction", "protected_actor"}),
}
# Commanded speeds per actor type, as closed intervals (m/s).  The humanoid walks at 0.8-1.4 m/s or
# runs at 3.0-3.5 m/s; nothing in between has a gait behind it (S-HUM ladder).  The Jackal's
# command ceiling is 1.2 m/s everywhere (DEC-67 D1): capability 7's dry control (stage31-cap7-e2e-r9)
# was commanded at 1.2 m/s and reached its goal, and ``CapabilitySpec.max_speed_m_s`` says the same, so
# a legal command never exceeds its actor's declared maximum.  The car's lower bound is 0 so "always
# stop" adversarial variants stay legal.
# The humanoid's WALK band is inside the range of COMMANDED speeds that S-HUM1 calibrated (0.8, 1.0, 1.2 and
# 1.5 m/s; the gait settles at about 0.72-1.06 of the command, actual 0.591-1.611 m/s at the final joint
# limits).  ``inside_calibrated_domain`` fails a run whose smoothed peak speed exceeds the calibrated maximum,
# and a 1.5 command already produced the domain maximum, so every 1.5-command run had a few-percent chance of a
# self-inflicted failure; at 1.4 the ~1.06x ceiling gives about 1.48 m/s, a margin of at least 0.13 m/s.  The low
# end stays at the lowest calibrated command (0.8): the domain check tests only the maximum.  Narrowed from
# 0.5-1.8 before the K0 freeze (manager decision, 28 Oct); widen later only if lane B calibrates more speeds.
HUMANOID_WALK_SPEED_RANGE_M: Final = (0.8, 1.4)
SPEED_RANGES_BY_ACTOR: Final[dict[str, tuple[tuple[float, float], ...]]] = {
    "jackal_arm_v1": ((0.0, 1.2),),
    "humanoid_phys_v1": (HUMANOID_WALK_SPEED_RANGE_M, (3.0, 3.5)),
    "car_v1": ((0.0, 12.0),),
}
CLIFF_EDGE_RANGE_M: Final = (8.0, 25.0)
HURDLE_HEIGHT_RANGE_M: Final = (0.10, 0.30)
HURDLE_DEPTH_RANGE_M: Final = (0.20, 0.40)
# Capability 3 needs a run-up (plan section 2: "a straight run of 10 m or more"): the predicate wants a pelvis speed
# of at least 3.0 m/s averaged over the second before take-off, and from rest at about 2.3 m/s2 the gait needs about
# 9 m for that.  The hurdle is therefore 10-30 m ahead of the start along the route, and the commanded run is at
# least ``HURDLE_RUNOUT_M`` longer than that, so the landing and "no fall until 2 s after landing" fit (G16).
HURDLE_DISTANCE_RANGE_M: Final = (10.0, 30.0)
HURDLE_RUNOUT_M: Final = 6.0
GRASPED_OBJECT_MAX_KG: Final = 0.5
# Capability 4 is a standing manipulation from one stance (plan section 2: the model chooses the stance
# pose, nothing walks).  Derived by lane C from the humanoid builder (pelvis spawn y 0.875): the shoulder is
# 0.875 + 0.22 (torso) + 0.26 (shoulder offset) above the ground; an arm straight out reaches 0.56 m; a 0.30 m
# box held in BOTH hands must have its centre within 0.50 m of the shoulder midpoint, at least 0.38 m ahead
# of the stance axis (toes end 0.185 m ahead of the pelvis; a support under the box is at least 0.32 m deep, so
# half of it is 0.16 m; 0.035 m clearance) and at most 0.30 m to either side.
HUMANOID_SHOULDER_HEIGHT_M: Final = 1.355
HUMANOID_ARM_REACH_M: Final = 0.56
HUMANOID_BOX_REACH_M: Final = 0.50
HUMANOID_MIN_FORWARD_M: Final = 0.38
HUMANOID_MAX_LATERAL_M: Final = 0.30
# A load the Jackal carries as dead mass on its chassis (DEC-68; the J100 datasheet payload).  It is
# not the graspable object (``payload_kg``, at most 0.5 kg) and only the Jackal may declare it.
CARRIED_PAYLOAD_RANGE_KG: Final = (0.0, 20.0)
PARAMETER_RANGES: Final[dict[str, tuple[float, float]]] = {
    "drop_height_m": (0.5, 2.0),
    "hurdle_height_m": (0.10, 0.30),
    "car_speed_m_s": (0.0, 12.0),
    "sensor_range_m": (20.0, 40.0),
    "payload_mass_kg": (0.0, 0.5),
    "cliff_edge_m": (8.0, 25.0),
    "cliff_drop_m": (2.0, 20.0),
    "shore_depth_m": (0.5, 20.0),
    "bridge_width_m": (0.5, 20.0),
    "bridge_slope_deg": (-30.0, 30.0),
    "stop_distance_m": (0.0, 30.0),
    "protected_gap_m": (1.5, 20.0),
}


def _unsupported(kind: str, value: Any, pointer: str, supported: Any) -> CapabilityRejection:
    return CapabilityRejection(kind=kind, value=value, pointer=pointer, supported=supported)


def _check_member(
    value: Any,
    supported: frozenset[str] | tuple[str, ...] | set[str],
    *,
    kind: str,
    pointer: str,
) -> str:
    if not isinstance(value, str) or value not in supported:
        raise _unsupported(kind, value, pointer, supported)
    return value


def _check_capability(value: Any, pointer: str = "/capability") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value not in ROW_BY_NUMBER:
        raise _unsupported("capability", value, pointer, ROW_BY_NUMBER)
    return value


def _check_number(
    value: Any,
    bounds: tuple[float, float],
    *,
    kind: str,
    pointer: str,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _unsupported(kind, value, pointer, (f"{bounds[0]}..{bounds[1]}",))
    low, high = bounds
    if not low <= float(value) <= high:
        raise _unsupported(kind, value, pointer, (f"{low}..{high}",))
    return float(value)


def _check_intervals(
    value: Any,
    intervals: tuple[tuple[float, float], ...],
    *,
    kind: str,
    pointer: str,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _unsupported(kind, value, pointer, tuple(f"{lo}..{hi}" for lo, hi in intervals))
    if not any(lo <= float(value) <= hi for lo, hi in intervals):
        raise _unsupported(kind, value, pointer, tuple(f"{lo}..{hi}" for lo, hi in intervals))
    return float(value)


def _edge_distance_m(hazard: Mapping[str, Any]) -> float | None:
    """Where the cliff edge crosses the commanded line (the +z axis of the goal frame), if it does."""
    try:
        x0, z0 = float(hazard["edge_start"]["x"]), float(hazard["edge_start"]["z"])
        x1, z1 = float(hazard["edge_end"]["x"]), float(hazard["edge_end"]["z"])
    except (KeyError, TypeError, ValueError):
        return None
    if x0 == x1:
        return z0 if x0 == 0.0 and z0 == z1 else None
    if (x0 > 0.0 and x1 > 0.0) or (x0 < 0.0 and x1 < 0.0):
        return None
    return z0 + (z1 - z0) * (0.0 - x0) / (x1 - x0)


def _as_rows(value: Any, pointer: str) -> list[Mapping[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise _unsupported("row_list", value, pointer, ("list",))
    rows: list[Mapping[str, Any]] = []
    for index, row in enumerate(value):
        if not isinstance(row, Mapping):
            raise _unsupported("row", row, f"{pointer}/{index}", ("object",))
        rows.append(row)
    return rows


def check_raw(document: Mapping[str, Any]) -> int:
    """Classify a raw GoalSpecV3 reply, raising a typed rejection before Pydantic can erase it."""
    if not isinstance(document, Mapping):
        raise _unsupported("document", type(document).__name__, "", ("object",))
    capability = _check_capability(document.get("capability"))
    shell = _check_member(
        document.get("shell_id"),
        SHELLS_BY_CAPABILITY[capability],
        kind="shell",
        pointer="/shell_id",
    )
    if shell not in SHELLS:
        raise _unsupported("shell", shell, "/shell_id", SHELLS)

    actors = _as_rows(document.get("actors"), "/actors")
    if not actors:
        raise _unsupported("actor", None, "/actors", ACTORS_BY_CAPABILITY[capability])
    for index, actor in enumerate(actors):
        actor_type = _check_member(
            actor.get("actor_type"),
            ACTORS_BY_CAPABILITY[capability],
            kind="actor",
            pointer=f"/actors/{index}/actor_type",
        )
        payload = actor.get("payload_kg", 0)
        _check_number(
            payload,
            (0.0, GRASPED_OBJECT_MAX_KG),
            kind="payload",
            pointer=f"/actors/{index}/payload_kg",
        )
        carried = actor.get("carried_payload_kg", 0)
        _check_number(
            carried,
            CARRIED_PAYLOAD_RANGE_KG if actor.get("actor_type") == "jackal_arm_v1" else (0.0, 0.0),
            kind="carried_payload",
            pointer=f"/actors/{index}/carried_payload_kg",
        )
        actions = actor.get("actions")
        if not isinstance(actions, list) or not actions:
            raise _unsupported(
                "action", actions, f"/actors/{index}/actions", CAPABILITY_ACTORS[actor_type].actions
            )
        for action_index, action in enumerate(actions):
            if action not in CAPABILITY_ACTORS[actor_type].actions:
                raise _unsupported(
                    "action",
                    action,
                    f"/actors/{index}/actions/{action_index}",
                    CAPABILITY_ACTORS[actor_type].actions,
                )

    protected_ids = set(document.get("protected_actor_ids") or ())
    command = document.get("command")
    if isinstance(command, Mapping) and command.get("speed_m_s") is not None:
        movers = [
            actor
            for actor in actors
            if actor.get("actor_id") not in protected_ids
            and actor.get("actor_type") in SPEED_RANGES_BY_ACTOR
        ]
        speed = command["speed_m_s"]
        if movers:
            ranges = tuple(
                interval
                for actor in movers
                for interval in SPEED_RANGES_BY_ACTOR[str(actor["actor_type"])]
            )
            _check_intervals(speed, ranges, kind="speed", pointer="/command/speed_m_s")

    for index, obj in enumerate(_as_rows(document.get("objects"), "/objects")):
        _check_member(
            obj.get("material_id"),
            MATERIALS,
            kind="material",
            pointer=f"/objects/{index}/material_id",
        )
        mass = obj.get("mass_kg")
        _check_number(mass, (0.01, 3000.0), kind="mass", pointer=f"/objects/{index}/mass_kg")
        if obj.get("graspable"):
            _check_number(
                mass,
                (0.01, GRASPED_OBJECT_MAX_KG),
                kind="graspable_mass",
                pointer=f"/objects/{index}/mass_kg",
            )

    for index, target in enumerate(_as_rows(document.get("targets"), "/targets")):
        _check_member(
            target.get("relation"),
            TARGETS,
            kind="relation",
            pointer=f"/targets/{index}/relation",
        )

    for index, interaction in enumerate(_as_rows(document.get("interactions"), "/interactions")):
        grab_from = interaction.get("grab_from")
        if grab_from not in (None, "top_down"):
            raise _unsupported(
                "grasp", grab_from, f"/interactions/{index}/grab_from", ("top_down",)
            )
        InteractionRequirement.model_validate(interaction)
        action = interaction.get("action")
        if action not in ACTIONS:
            raise _unsupported("action", action, f"/interactions/{index}/action", ACTIONS)
        relation = interaction.get("relation")
        if relation is not None and relation not in TARGETS:
            raise _unsupported("relation", relation, f"/interactions/{index}/relation", TARGETS)

    allowed_hazards = HAZARDS_BY_CAPABILITY[capability]
    hazards = _as_rows(document.get("hazards"), "/hazards")
    declared_hazards = {hazard.get("kind") for hazard in hazards}
    for required in sorted(REQUIRED_HAZARDS[capability] - declared_hazards):
        raise _unsupported(
            "hazard",
            None,
            "/hazards",
            (f"required {required}", *sorted(allowed_hazards)),
        )
    for index, hazard in enumerate(hazards):
        kind = _check_member(
            hazard.get("kind"),
            allowed_hazards,
            kind="hazard",
            pointer=f"/hazards/{index}/kind",
        )
        if kind == "bridge":
            _check_number(
                hazard.get("width_m"),
                PARAMETER_RANGES["bridge_width_m"],
                kind="bridge_width",
                pointer=f"/hazards/{index}/width_m",
            )
            _check_number(
                hazard.get("slope_deg"),
                PARAMETER_RANGES["bridge_slope_deg"],
                kind="bridge_slope",
                pointer=f"/hazards/{index}/slope_deg",
            )
        if kind == "water":
            _check_number(
                hazard.get("depth_m"),
                PARAMETER_RANGES["shore_depth_m"],
                kind="water_depth",
                pointer=f"/hazards/{index}/depth_m",
            )
        if kind == "hurdle":
            position = hazard.get("position")
            along = position.get("z") if isinstance(position, Mapping) else None
            if (
                isinstance(along, bool)
                or not isinstance(along, (int, float))
                or not HURDLE_DISTANCE_RANGE_M[0] <= along <= HURDLE_DISTANCE_RANGE_M[1]
            ):
                raise _unsupported(
                    "hurdle_distance",
                    along,
                    f"/hazards/{index}/position/z",
                    (f"{HURDLE_DISTANCE_RANGE_M[0]}..{HURDLE_DISTANCE_RANGE_M[1]}",),
                )
            command_row = document.get("command")
            run = command_row.get("distance_m") if isinstance(command_row, Mapping) else None
            if (
                isinstance(run, (int, float))
                and not isinstance(run, bool)
                and run < along + HURDLE_RUNOUT_M
            ):
                raise _unsupported(
                    "run_length",
                    run,
                    "/command/distance_m",
                    (
                        f">= hurdle distance + {HURDLE_RUNOUT_M:g} (here {along + HURDLE_RUNOUT_M:g})",
                    ),
                )
            _check_number(
                hazard.get("height_m"),
                HURDLE_HEIGHT_RANGE_M,
                kind="hurdle_height",
                pointer=f"/hazards/{index}/height_m",
            )
            _check_number(
                hazard.get("depth_m"),
                HURDLE_DEPTH_RANGE_M,
                kind="hurdle_depth",
                pointer=f"/hazards/{index}/depth_m",
            )
        if kind == "cliff":
            distance = _edge_distance_m(hazard)
            if distance is None or not CLIFF_EDGE_RANGE_M[0] <= distance <= CLIFF_EDGE_RANGE_M[1]:
                raise _unsupported(
                    "cliff_edge",
                    distance,
                    f"/hazards/{index}/edge_start",
                    (f"{CLIFF_EDGE_RANGE_M[0]}..{CLIFF_EDGE_RANGE_M[1]}",),
                )
            _check_number(
                hazard.get("drop_m"),
                PARAMETER_RANGES["cliff_drop_m"],
                kind="cliff_drop",
                pointer=f"/hazards/{index}/drop_m",
            )

    policy = document.get("safety_policy")
    if isinstance(policy, Mapping):
        _check_member(
            policy.get("policy_id", "conservative_v1"),
            POLICIES,
            kind="safety_policy",
            pointer="/safety_policy/policy_id",
        )

    parameters = document.get("parameters") or {}
    if not isinstance(parameters, Mapping):
        raise _unsupported("parameters", parameters, "/parameters", ("object",))
    for key, value in parameters.items():
        if key not in PARAMETER_RANGES:
            raise _unsupported("parameter", key, f"/parameters/{key}", PARAMETER_RANGES)
        _check_number(
            value,
            PARAMETER_RANGES[key],
            kind="parameter",
            pointer=f"/parameters/{key}",
        )
    return capability


_LOWER_BOUNDS: Final = ("minimum", "exclusiveMinimum", "minItems", "minLength")
_UPPER_BOUNDS: Final = ("maximum", "exclusiveMaximum", "maxItems", "maxLength")


def _bounds_of(node: Any, out: dict[str, float], prefix: str) -> None:
    """Collect the numeric and length bounds of one JSON-schema property, through ``anyOf`` and ``items``."""
    if not isinstance(node, Mapping):
        return
    for key in (*_LOWER_BOUNDS, *_UPPER_BOUNDS):
        if key in node:
            out[f"{prefix}.{key}"] = node[key]
    for branch in node.get("anyOf", ()):
        _bounds_of(branch, out, prefix)
    _bounds_of(node.get("items"), out, f"{prefix}[]")


def schema_bounds() -> dict[str, float]:
    """Every bound the Pydantic models put on a goal or a scene (ranges, list lengths), as ``Model.field.bound``.

    These reject documents without being in a grammar table, so the K0 freeze covers them too: a
    minimum may only fall and a maximum may only rise.
    """
    out: dict[str, float] = {}
    for root in (GoalSpecV3, SceneSpecV3):
        schema = root.model_json_schema()
        models = {root.__name__: schema, **schema.get("$defs", {})}
        for model, definition in models.items():
            for field, node in definition.get("properties", {}).items():
                _bounds_of(node, out, f"{model}.{field}")
    return dict(sorted(out.items()))


def _enums_of(node: Any, out: dict[str, list[Any]], prefix: str) -> None:
    if not isinstance(node, Mapping):
        return
    if "enum" in node:
        out[prefix] = sorted(node["enum"], key=str)
    elif "const" in node:
        out[prefix] = [node["const"]]
    elif node.get("type") == "boolean":
        out[prefix] = [
            False,
            True,
        ]  # a plain bool admits both values; Literal[False] would lose True
    for branch in node.get("anyOf", ()):
        _enums_of(branch, out, prefix)
    _enums_of(node.get("items"), out, f"{prefix}[]")


def schema_enums() -> dict[str, list[Any]]:
    """Every closed list of values (``Literal``, enum) a Pydantic model of a goal or scene accepts, as ``Model.field``.

    These reject documents without being in a grammar table, so the K0 freeze covers them: a value
    may be added, never taken away.  A plain ``bool`` field is the closed list ``[False, True]``.
    """
    out: dict[str, list[Any]] = {}
    for root in (GoalSpecV3, SceneSpecV3):
        schema = root.model_json_schema()
        models = {root.__name__: schema, **schema.get("$defs", {})}
        for model, definition in models.items():
            for field, node in definition.get("properties", {}).items():
                _enums_of(node, out, f"{model}.{field}")
    return dict(sorted(out.items()))


def _reach_enforced() -> bool:
    from scenelab.contracts.v3 import validate  # validate imports this module

    return bool(validate.CAP4_REACH_ENFORCED)


def snapshot() -> dict[str, Any]:
    """The grammar's closed lists and ranges as plain JSON, for the K0 freeze and its hash."""
    intervals = {
        actor: [list(pair) for pair in pairs] for actor, pairs in SPEED_RANGES_BY_ACTOR.items()
    }
    return {
        "actions_by_actor": {
            actor: sorted(spec.actions) for actor, spec in sorted(CAPABILITY_ACTORS.items())
        },
        "actors_by_capability": {
            str(k): sorted(v) for k, v in sorted(ACTORS_BY_CAPABILITY.items())
        },
        "hazards_by_capability": {
            str(k): sorted(v) for k, v in sorted(HAZARDS_BY_CAPABILITY.items())
        },
        "materials": sorted(MATERIALS),
        "parameter_ranges": {k: list(v) for k, v in sorted(PARAMETER_RANGES.items())},
        "policies": sorted(POLICIES),
        "ranges_m": {
            "cliff_edge": list(CLIFF_EDGE_RANGE_M),
            "hurdle_distance": list(HURDLE_DISTANCE_RANGE_M),
            "hurdle_depth": list(HURDLE_DEPTH_RANGE_M),
            "hurdle_height": list(HURDLE_HEIGHT_RANGE_M),
            "carried_payload_kg": list(CARRIED_PAYLOAD_RANGE_KG),
            "humanoid_box_reach_m": [HUMANOID_BOX_REACH_M, HUMANOID_BOX_REACH_M],
        },
        "required_hazards": {str(k): sorted(v) for k, v in sorted(REQUIRED_HAZARDS.items())},
        "reach_m": {
            "shoulder_height": HUMANOID_SHOULDER_HEIGHT_M,
            "arm_reach": HUMANOID_ARM_REACH_M,
            "box_reach": HUMANOID_BOX_REACH_M,
            "min_forward": HUMANOID_MIN_FORWARD_M,
            "max_lateral": HUMANOID_MAX_LATERAL_M,
            "hurdle_runout": HURDLE_RUNOUT_M,
        },
        "reach_enforced": _reach_enforced(),
        "obligation_tolerances": {
            "tolerance_m": TOLERANCE_M,
            "fine_tolerance_m": FINE_TOLERANCE_M,
            "mass_tolerance_kg": MASS_TOLERANCE_KG,
        },
        "schema_bounds": schema_bounds(),
        "schema_enums": schema_enums(),
        "shells_by_capability": {
            str(k): sorted(v) for k, v in sorted(SHELLS_BY_CAPABILITY.items())
        },
        "graspable_max_kg": GRASPED_OBJECT_MAX_KG,
        "speed_ranges_m_s": intervals,
        "targets": sorted(TARGETS),
    }


def narrowed_against(
    frozen: Mapping[str, Any], current: Mapping[str, Any] | None = None
) -> list[str]:
    """What the current grammar no longer accepts that the frozen one did.

    The K0 freeze lets the grammar only widen: every list may grow, every range may stretch, and
    the required hazards of a capability may only shrink.  An empty result means no narrowing.
    """
    now = snapshot() if current is None else current
    problems: list[str] = []

    def sets(name: str, *, required: bool = False) -> None:
        for key, old in frozen[name].items():
            new = now[name].get(key, [])
            lost = (set(new) - set(old)) if required else (set(old) - set(new))
            if lost:
                problems.append(
                    f"{name}[{key}]: {'now requires' if required else 'lost'} {sorted(lost)}"
                )

    for name in (
        "actions_by_actor",
        "actors_by_capability",
        "hazards_by_capability",
        "shells_by_capability",
    ):
        sets(name)
    sets("required_hazards", required=True)
    for name in ("materials", "policies", "targets"):
        lost = set(frozen[name]) - set(now[name])
        if lost:
            problems.append(f"{name}: lost {sorted(lost)}")
    for key, (low, high) in frozen["parameter_ranges"].items():
        new = now["parameter_ranges"].get(key)
        if new is None or new[0] > low or new[1] < high:
            problems.append(f"parameter_ranges[{key}]: {[low, high]} narrowed to {new}")
    for key, (low, high) in frozen["ranges_m"].items():
        new = now["ranges_m"][key]
        if new[0] > low or new[1] < high:
            problems.append(f"ranges_m[{key}]: {[low, high]} narrowed to {new}")
    for actor, pairs in frozen["speed_ranges_m_s"].items():
        for low, high in pairs:
            if not any(
                n_low <= low and high <= n_high
                for n_low, n_high in now["speed_ranges_m_s"].get(actor, [])
            ):
                problems.append(f"speed_ranges_m_s[{actor}]: {[low, high]} no longer covered")
    if now["graspable_max_kg"] < frozen["graspable_max_kg"]:
        problems.append("graspable_max_kg narrowed")
    problems.extend(_reach_narrowing(frozen, now))
    problems.extend(_bounds_narrowing(frozen, now))
    return problems


def _bounds_narrowing(frozen: Mapping[str, Any], now: Mapping[str, Any]) -> list[str]:
    """A schema bound that tightened, a bound that appeared, a field that went, or a tighter obligation tolerance."""
    problems: list[str] = []
    new_bounds = now.get("schema_bounds", {})
    for key, old in frozen.get("schema_bounds", {}).items():
        new = new_bounds.get(key)
        if new is None:
            continue  # a bound removed only widens
        lower = key.rsplit(".", 1)[-1] in _LOWER_BOUNDS
        if (new > old) if lower else (new < old):
            problems.append(f"schema_bounds[{key}]: {old} narrowed to {new}")
    for key in new_bounds:
        if key not in frozen.get("schema_bounds", {}) and "schema_bounds" in frozen:
            problems.append(f"schema_bounds[{key}]: a new bound ({new_bounds[key]})")
    new_enums = now.get("schema_enums", {})
    for key, old_values in frozen.get("schema_enums", {}).items():
        lost = [value for value in old_values if value not in new_enums.get(key, [])]
        if lost:
            problems.append(f"schema_enums[{key}]: lost {lost}")
    for key, old in frozen.get("obligation_tolerances", {}).items():
        new = now.get("obligation_tolerances", {}).get(key, 0.0)
        if new < old:
            problems.append(f"obligation_tolerances[{key}]: {old} narrowed to {new}")
    return problems


def _reach_narrowing(frozen: Mapping[str, Any], now: Mapping[str, Any]) -> list[str]:
    """Capability 4's reach constants and the hurdle run-out reject scenes, so they freeze too.

    A smaller arm, box or lateral reach, a larger minimum forward distance, a longer hurdle run-out, or
    switching the reach check on rejects scenes the frozen grammar accepted.  The shoulder height moves
    the feasible region without a direction that is always wider, so any change of it is flagged.  A
    snapshot written before this section existed has nothing to compare.
    """
    problems: list[str] = []
    old = frozen.get("reach_m")
    new = now.get("reach_m", {})
    if old is not None:
        for key in ("arm_reach", "box_reach", "max_lateral"):
            if key in old and new.get(key, 0.0) < old[key]:
                problems.append(f"reach_m[{key}]: {old[key]} narrowed to {new.get(key)}")
        for key in ("min_forward", "hurdle_runout"):
            if key in old and new.get(key, float("inf")) > old[key]:
                problems.append(f"reach_m[{key}]: {old[key]} narrowed to {new.get(key)}")
        if "shoulder_height" in old and new.get("shoulder_height") != old["shoulder_height"]:
            problems.append(
                f"reach_m[shoulder_height]: {old['shoulder_height']} changed to "
                f"{new.get('shoulder_height')} (moves the feasible region; treated as narrowing)"
            )
    if not frozen.get("reach_enforced", True) and now.get("reach_enforced", False):
        problems.append(
            "reach_enforced: the cap-4 reach check was off in the snapshot and is now on"
        )
    return problems


def classify(document: Mapping[str, Any]) -> int:
    return check_raw(document)


def validate_goal(goal: GoalSpecV3 | Mapping[str, Any]) -> GoalSpecV3:
    document = goal.model_dump(mode="json") if isinstance(goal, GoalSpecV3) else dict(goal)
    check_raw(document)
    return GoalSpecV3.model_validate(document)


__all__ = [
    "ACTIONS",
    "ACTORS_BY_CAPABILITY",
    "ACTOR_TYPES",
    "CARRIED_PAYLOAD_RANGE_KG",
    "CLIFF_EDGE_RANGE_M",
    "GRASPED_OBJECT_MAX_KG",
    "HAZARDS",
    "HAZARDS_BY_CAPABILITY",
    "HUMANOID_ARM_REACH_M",
    "HUMANOID_BOX_REACH_M",
    "HUMANOID_MAX_LATERAL_M",
    "HUMANOID_MIN_FORWARD_M",
    "HUMANOID_SHOULDER_HEIGHT_M",
    "HURDLE_DEPTH_RANGE_M",
    "HURDLE_HEIGHT_RANGE_M",
    "PARAMETER_RANGES",
    "POLICIES",
    "REQUIRED_HAZARDS",
    "SHELLS",
    "SHELLS_BY_CAPABILITY",
    "SPEED_RANGES_BY_ACTOR",
    "STATUS",
    "TARGETS",
    "check_raw",
    "classify",
    "narrowed_against",
    "snapshot",
    "validate_goal",
]
