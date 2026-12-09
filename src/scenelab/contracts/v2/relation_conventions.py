"""The relation convention table: each everyday relation wording maps to one ``Relation`` kind and one bound.

**ADOPTED as derived: DEC-58 (operator bundle item 19, decided 26 Oct 2026), with the close-pass distance.** It is the one
relation convention, and wordings it does not support are refused.  The humanoid's clearance, hence its ``clear_path``
bound and its close-pass distance, follows r_h when the navigation radius is fixed at G1b
(``docs/stage3/relation_convention_table_proposal.md``; 05 §8.2's 0.5 m close pass is superseded).

Why: the GoalSpec contract requires ``max_distance_m`` on ``near`` and ``max_angle_deg`` on ``facing``, prompts never
state a number, and the compiler must not invent one, so most relations were lost when Track G was compiled (the
audit lane, 23 Oct). A system table fixes each wording's bound once, by a written rule, and is not RA's (RA's numbers
serve only as a check afterwards).

**The rules.** Each bound comes from what ``H.goal_relations`` measures (``verify_v2/relations.py``) and from the
catalogue's object sizes:

* ``near`` measures the smallest planar gap between two footprints, so the object sizes are already taken out.
  - **Adjacent wordings** ("beside", "next to", "by", "in front of", "around", ...): no floor-standing object fits
    between them. The bound is the narrowest side of the family's narrowest floor-standing object.
  - **Near wordings** ("near", "close to", "nearby", ...): no typical floor-standing object fits between. The bound is
    the median, over the family's floor-standing objects, of each one's narrowest side.
  - **Vehicles side by side** ("parked side by side", "parked alongside", both subjects vehicles): no vehicle fits
    between. The bound is the narrowest vehicle's width.
  - **Vehicles nose to tail:** no vehicle fits between lengthwise. The bound is the shortest vehicle's length.
  - "Floor-standing" means a catalogue asset that blocks the NavMesh (``obstacle_static``) and is not a mover,
    buildings and vehicles excepted for the median.
* ``facing`` measures the planar angle between a's forward axis and the direction to b's centre. The bound is b's
  centre in a's forward octant of the 8-point compass, 22.5 degrees.
* ``on`` and ``between`` take no bound: the gate's own rules decide them.
* ``clear_path`` takes the robot's NavMesh clearance (radius less one voxel), the clearance the robot itself keeps.
* **Resolution:** a distance bound is rounded down to the 0.05 m grid (``relations.CLEAR_PATH_GRID_M``). Down keeps
  "nothing fits between" true.
* **Leakage:** if a bound lies within 10 % of a defect library or fixture value of the same unit (lane C's
  ``check_track_g_constants.py`` list), it steps down one grid cell until it does not. Hits on gate parameters are
  reported for review, not moved.
* **A robot subject:** "near" with a robot as a subject can only be as tight as the robot can stand on the NavMesh.
  That is the clearance less the robot's nearer half-extent, the largest over robots and headings, rounded up to the
  grid. Relations are measured at t = 0, so they place the spawn. Where the robot goes or stops is OB-ROBOT's goal
  region, never a relation.

**The close-pass distance** (OB-PROX's ``max_distance_m``, item 19): the robot's NavMesh clearance plus 0.25 m, per
robot. It is the same table's other number.

:func:`derive` recomputes every bound from the catalogues, the registry and the constants list. The test checks the
constants below against it, so a catalogue change shows up as a failing test, not a silent drift.
"""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final, Literal

STATUS: Final = (
    "ADOPTED as derived (DEC-58, operator bundle item 19, 26 Oct 2026), with the close-pass distance; the humanoid's "
    "clearance and close pass follow r_h at G1b"
)
FAMILIES: Final = ("apartment_v1", "street_yard_v1")
ROBOTS: Final = ("jackal", "humanoid")
GRID_M: Final = 0.05  # verify_v2.relations.CLEAR_PATH_GRID_M
LEAK_WINDOW: Final = 0.10  # check_track_g_constants.NEAR
FACING_OCTANT_DEG: Final = 22.5  # 360 / 8 / 2
CLOSE_PASS_MARGIN_M: Final = 0.25  # item 19: NavMesh clearance + 0.25 m
VEHICLES: Final = frozenset({"delivery_van", "hatchback", "sedan", "suv", "taxi", "truck", "van"})

Kind = Literal["on", "near", "facing", "between", "clear_path"]


@dataclass(frozen=True)
class Convention:
    kind: Kind
    rule: str
    bound: (
        Mapping[str, float] | None
    )  # family (or robot, for clear_path) -> bound; None when the kind takes none
    unit: str = "m"


# The bounds, as derive() gives them (the test holds them equal).
CONVENTIONS: Final[dict[str, Convention]] = {
    "support": Convention(
        "on", "a rests on b: the gate's support rule (0.01 m), no bound", None, "-"
    ),
    "between": Convention(
        "between", "a's footprint touches the segment b-c inside it: no bound", None, "-"
    ),
    "adjacent": Convention(
        "near",
        "no floor-standing object fits between: below the family's narrowest floor-standing object's narrowest side",
        {"apartment_v1": 0.30, "street_yard_v1": 0.20},
    ),
    "near": Convention(
        "near",
        "no typical floor-standing object fits between: below the median narrowest side of the family's "
        "floor-standing objects (buildings and vehicles aside)",
        {"apartment_v1": 0.50, "street_yard_v1": 0.85},
    ),
    "vehicles_side": Convention(
        "near",
        "no vehicle fits between them side by side: below the narrowest vehicle's width",
        {"street_yard_v1": 1.55},
    ),
    "vehicles_nose_to_tail": Convention(
        "near",
        "no vehicle fits between them nose to tail: below the shortest vehicle's length",
        {"street_yard_v1": 3.05},
    ),
    "robot_adjacent": Convention(
        "near",
        "a robot subject: the smallest footprint gap every robot can keep on the NavMesh in any heading (clearance "
        "less its nearer half-extent), rounded up",
        {"apartment_v1": 0.30, "street_yard_v1": 0.30},
    ),
    "facing": Convention(
        "facing",
        "b's centre lies in a's forward octant (8-point compass)",
        {"apartment_v1": 22.5, "street_yard_v1": 22.5},
        "deg",
    ),
    "clear_path": Convention(
        "clear_path",
        "the robot's own NavMesh clearance (radius less one voxel)",
        {"jackal": 0.43, "humanoid": 0.425},
    ),
}
# DEC-58's close-pass distance (OB-PROX), per robot: NavMesh clearance + 0.25 m (the humanoid's follows r_h at G1b).
CLOSE_PASS_M: Final[dict[str, float]] = {"jackal": 0.68, "humanoid": 0.675}

# Wording -> convention class.  Longest match wins; a vehicle class applies only when both subjects are vehicles,
# and otherwise the wording's non-vehicle class does.  ``with`` and ``carries`` read as ``on`` when one subject is a
# tabletop prop (catalogue nav role ``ignored``) smaller than the other, which is then ``a``; otherwise as adjacent.
WORDINGS: Final[dict[str, str]] = {
    # on
    "on": "support",
    "on top": "support",
    "on top of": "support",
    "stands on": "support",
    "sits on": "support",
    "rests on": "support",
    "resting on": "support",
    "lies on": "support",
    "on it": "support",
    "stack of": "support",
    "stacked": "support",
    "one on the other": "support",
    "pile of": "support",
    "piled": "support",
    "in a planter": "support",
    "in each": "support",
    "carries": "with",
    "with": "with",
    # between
    "between": "between",
    # facing
    "faces": "facing",
    "face": "facing",
    "facing": "facing",
    "turned towards": "facing",
    "turned toward": "facing",
    "looks at": "facing",
    "looking at": "facing",
    "pointing at": "facing",
    # adjacent
    "beside": "adjacent",
    "next to": "adjacent",
    "by": "adjacent",
    "at the side of": "adjacent",
    "against": "adjacent",
    "up against": "adjacent",
    "pulled up to": "adjacent",
    "at each end of": "adjacent",
    "at the end of": "adjacent",
    "at its foot": "adjacent",
    "at its": "adjacent",
    "side by side": "adjacent",
    "alongside": "adjacent",
    "along": "adjacent",
    "line the sides of": "adjacent",
    "on one side of": "adjacent",
    "on the other": "adjacent",
    "on either side of": "adjacent",
    "flanked by": "adjacent",
    "under": "adjacent",
    "below": "adjacent",
    "above": "adjacent",
    "in front of": "adjacent",
    "behind": "adjacent",
    "around": "adjacent",
    # near
    "near": "near",
    "close to": "near",
    "nearby": "near",
    "together": "near",
    "just past": "near",
    "outside": "near",
    # vehicles (both subjects vehicles)
    "parked side by side": "vehicles_side",
    "parked alongside": "vehicles_side",
    "parked next to": "vehicles_side",
    "parked beside": "vehicles_side",
    "nose to tail": "vehicles_nose_to_tail",
    "bumper to bumper": "vehicles_nose_to_tail",
    # clear_path (no prompt uses one yet)
    "clear path": "clear_path",
    "clear way": "clear_path",
    "kept clear": "clear_path",
    "room to pass": "clear_path",
}
# Wordings that never compile to a relation, and why.
NOT_RELATIONS: Final[dict[str, str]] = {
    "in a row": "a row is alignment and spacing, the scene's choice (a Row motif); H.goal_relations measures neither",
    "a row of": "as 'in a row'",
    "parked in a row": "as 'in a row'",
    "line the": "as 'in a row' (a line of objects along an edge)",
    "lines the": "as 'in a row'",
    "pair of": "a count, not a placement",
    "opposite": "two facing relations when both face each other; otherwise a placement the gate cannot read",
    "across": "spanning, not a gap",
    "stopping next to": "where the robot stops is OB-ROBOT's goal region; relations are measured at t = 0",
    "stops by": "as 'stopping next to'",
    "past": "the route passing an object is OB-PROX (the close-pass distance)",
    "near the window": "a window is an opening: no relation subject (goal.RELATION_SUBJECTS)",
    "by the wall": "a wall is not a relation subject",
    "along one wall": "as 'by the wall'",
    "in the corner": "a room's corner is not a relation subject",
}


def classify(
    wording: str, *, both_vehicles: bool = False, tabletop_prop: bool = False
) -> str | None:
    """The convention class of a wording: the longest table wording it contains; None when it holds none, or when
    it is listed under :data:`NOT_RELATIONS` (which wins over a shorter relation wording).  ``tabletop_prop``: one
    subject is a tabletop prop smaller than the other (``with`` and ``carries`` then read as ``on``)."""
    text = wording.lower()
    found: list[tuple[int, str, str]] = []
    for phrase, cls in WORDINGS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", text):
            found.append((len(phrase), phrase, cls))
    blocked = [p for p in NOT_RELATIONS if re.search(rf"\b{re.escape(p)}\b", text)]
    if not found:
        return None
    _, phrase, cls = max(found)
    if blocked and max(len(p) for p in blocked) >= len(phrase):
        return None
    if cls.startswith("vehicles") and not both_vehicles:
        return "adjacent"
    if cls == "with":
        return "support" if tabletop_prop else "adjacent"
    return cls


def bound_for(
    cls: str, family: str, *, robot_subject: bool = False, robot: str | None = None
) -> tuple[Kind, float | None]:
    """The relation kind and bound a class gives in a family.  A ``near`` with a robot subject takes at least the
    robot floor; ``clear_path`` takes the task's robot's clearance (``robot`` is required for it)."""
    conv = CONVENTIONS[cls]
    if conv.bound is None:
        return conv.kind, None
    if conv.kind == "clear_path":
        if robot is None:
            raise ValueError("clear_path takes the task robot's clearance: pass robot")
        return conv.kind, conv.bound[robot]
    value = conv.bound.get(family)
    if value is None:
        raise ValueError(f"{cls} has no bound in {family}")
    if robot_subject and conv.kind == "near":
        value = max(value, CONVENTIONS["robot_adjacent"].bound[family])  # type: ignore[index]
    return conv.kind, value


# --- the derivation -----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Constant:
    name: str
    value: float
    unit: str

    @property
    def is_defect_value(self) -> bool:
        """A defect library or fixture value (the ones a bound must not sit on), not a gate parameter."""
        return self.name.startswith("library:") or "=" in self.name


def _down(x: float) -> float:
    return round(math.floor(x / GRID_M + 1e-9) * GRID_M, 4)


def _up(x: float) -> float:
    return round(math.ceil(x / GRID_M - 1e-9) * GRID_M, 4)


def hits(value: float, unit: str, constants: Iterable[Constant]) -> list[Constant]:
    return [
        c
        for c in constants
        if c.unit == unit and abs(value - c.value) <= LEAK_WINDOW * abs(c.value) + 1e-12
    ]


def _off_defects(value: float, unit: str, constants: list[Constant]) -> float:
    while value > GRID_M and any(c.is_defect_value for c in hits(value, unit, constants)):
        value = round(value - GRID_M, 4)
    return value


def derive(
    catalogues: Mapping[str, Mapping[str, Any]],
    nav: Mapping[str, float],
    robots: Mapping[str, tuple[float, float]],
    constants: Iterable[Constant],
) -> dict[str, Any]:
    """Every bound from its rule.

    ``catalogues`` maps a family to its ``catalogue.json``. ``nav`` holds ``H.dyn_blocked_at_start``'s parameters.
    ``robots`` maps a robot to its footprint (half-width, half-length). ``constants`` is the leakage list."""
    consts = list(constants)
    out: dict[str, Any] = {"raw": {}, "bounds": {}}
    clearance = {r: round(nav[f"radius_{r}_m"] - nav["voxel_m"], 4) for r in ROBOTS}  # 0.43, 0.425
    for family in FAMILIES:
        assets = catalogues[family]["assets"]
        floor = {
            k: a
            for k, a in assets.items()
            if a["default_nav"]["role"] == "obstacle_static"
            and a["default_physics"]["role"] != "kinematic_mover"
        }
        narrow = {k: min(a["size_m"]["x"], a["size_m"]["z"]) for k, a in floor.items()}
        typical = [
            v for k, v in narrow.items() if k not in VEHICLES and not k.startswith("building")
        ]
        smallest = min(narrow, key=lambda k: narrow[k])
        raw = {
            "adjacent": (narrow[smallest], smallest),
            "near": (statistics.median(typical), f"median of {len(typical)}"),
        }
        vehicles = {k: a for k, a in assets.items() if k in VEHICLES}
        if vehicles:
            width = min(
                vehicles, key=lambda k: min(vehicles[k]["size_m"]["x"], vehicles[k]["size_m"]["z"])
            )
            length = min(
                vehicles, key=lambda k: max(vehicles[k]["size_m"]["x"], vehicles[k]["size_m"]["z"])
            )
            raw["vehicles_side"] = (
                min(vehicles[width]["size_m"]["x"], vehicles[width]["size_m"]["z"]),
                width,
            )
            raw["vehicles_nose_to_tail"] = (
                max(vehicles[length]["size_m"]["x"], vehicles[length]["size_m"]["z"]),
                length,
            )
        out["raw"][family] = raw
        for cls, (value, _) in raw.items():
            out["bounds"].setdefault(cls, {})[family] = _off_defects(_down(value), "m", consts)
        floor_gap = max(clearance[r] - min(robots[r]) for r in ROBOTS)
        out["raw"][family]["robot_adjacent"] = (floor_gap, "max over robots and headings")
        out["bounds"].setdefault("robot_adjacent", {})[family] = _up(floor_gap)
        out["bounds"].setdefault("facing", {})[family] = FACING_OCTANT_DEG
    out["bounds"]["clear_path"] = dict(clearance)
    out["close_pass"] = {r: round(clearance[r] + CLOSE_PASS_MARGIN_M, 4) for r in ROBOTS}
    out["clearance"] = clearance
    return out
