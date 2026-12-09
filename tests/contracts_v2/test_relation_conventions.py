"""The relation convention table (ADOPTED as derived, DEC-58, operator bundle item 19; ``contracts.v2.relation_conventions``): its
bounds are what the written rules give from the catalogues, the registry and the leakage constants; its wordings
classify as the proposal says; and nothing uses it until the operator approves it."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

from scenelab.contracts.v2.relation_conventions import (
    CLOSE_PASS_M,
    CONVENTIONS,
    FAMILIES,
    STATUS,
    Constant,
    bound_for,
    classify,
    derive,
)
from scenelab.verify_v2.registry import DYNAMIC

REPO = Path(__file__).resolve().parents[2]


def _derived() -> dict:
    module = runpy.run_path(str(REPO / "scripts" / "check_track_g_constants.py"), run_name="c")
    constants = [Constant(c.name, float(c.value), c.unit) for c in module["constants"]()]
    nav = next(g for g in DYNAMIC if g.gate == "H.dyn_blocked_at_start").params
    cats = {
        f: json.loads((REPO / "catalogue" / f / "catalogue.json").read_text("utf-8"))
        for f in FAMILIES
    }
    robots = {}
    for name, prefab in (("jackal", "jackal_ab_v1"), ("humanoid", "humanoid_kin_v1")):
        info = cats["apartment_v1"]["robot_prefabs"][prefab]
        robots[name] = (info["half_width_m"], info["length_m"] / 2)
    return derive(cats, nav, robots, constants)


def test_the_table_is_what_the_rules_give() -> None:
    derived = _derived()
    for cls, conv in CONVENTIONS.items():
        assert (dict(conv.bound) if conv.bound else None) == derived["bounds"].get(cls), cls
    assert derived["close_pass"] == CLOSE_PASS_M == {"jackal": 0.68, "humanoid": 0.675}
    raw = derived["raw"]
    assert raw["apartment_v1"]["adjacent"] == (0.304, "lamp_round_floor")
    assert raw["street_yard_v1"]["vehicles_side"] == (1.56, "hatchback")
    # the apartment's median 0.605 rounds to 0.60, a defect value (D10a's payload height), and steps down to 0.50
    assert raw["apartment_v1"]["near"][0] == pytest.approx(0.6048)
    assert CONVENTIONS["near"].bound["apartment_v1"] == 0.50  # type: ignore[index]


@pytest.mark.parametrize(
    ("wording", "kw", "expected"),
    [
        ("floor lamp sits beside the sofa", {}, "adjacent"),
        ("coffee table in front of a long sofa", {}, "adjacent"),
        ("four chairs stand around the long table", {}, "adjacent"),
        ("armchair near the bookcase", {}, "near"),
        ("planter boxes stand just past the ramp", {}, "near"),  # beats the refused "past"
        ("sofa facing the television", {}, "facing"),
        ("sink is set between two base cabinets", {}, "between"),
        ("television on its cabinet", {}, "support"),
        ("stacked one on the other", {}, "support"),  # beats "on the other" (side)
        ("side table carries a small lit table lamp", {"tabletop_prop": True}, "support"),
        ("desk with its chair", {}, "adjacent"),
        ("cars parked side by side", {"both_vehicles": True}, "vehicles_side"),
        ("SUV is parked next to the curb", {}, "adjacent"),  # a vehicle class needs two vehicles
        ("parked nose to tail", {"both_vehicles": True}, "vehicles_nose_to_tail"),
        ("three construction cones in a row", {}, None),
        ("pair of bollards", {}, None),
        ("an armchair and a side table stand by the wall", {}, None),
        ("drives through to the kitchen, stopping next to the fridge", {}, None),
        ("a clear path to the door", {}, "clear_path"),
    ],
)
def test_wordings_classify(wording: str, kw: dict, expected: str | None) -> None:
    assert classify(wording, **kw) == expected


def test_bounds_by_family_robot_subject_and_robot() -> None:
    assert bound_for("adjacent", "street_yard_v1") == ("near", 0.20)
    # a robot subject cannot stand 0.20 m from an obstacle on the NavMesh: it takes the robot floor
    assert bound_for("adjacent", "street_yard_v1", robot_subject=True) == ("near", 0.30)
    assert bound_for("facing", "apartment_v1") == ("facing", 22.5)
    assert bound_for("support", "apartment_v1") == ("on", None)
    assert bound_for("clear_path", "apartment_v1", robot="humanoid") == ("clear_path", 0.425)
    with pytest.raises(ValueError, match="pass robot"):
        bound_for("clear_path", "apartment_v1")
    with pytest.raises(ValueError, match="no bound in apartment_v1"):
        bound_for("vehicles_side", "apartment_v1")


def test_it_is_adopted_and_only_the_goal_compiler_uses_it() -> None:
    """Adopted as derived (DEC-58, 26 Oct; item 19).  The goal compiler is its one user in the package; lane C's Track
    G scan reads its close-pass distance from scripts/."""
    assert STATUS.startswith("ADOPTED") and "DEC-58" in STATUS
    users = [
        p.relative_to(REPO / "src").as_posix()
        for p in (REPO / "src").rglob("*.py")
        if "relation_conventions" in p.read_text("utf-8") and p.name != "relation_conventions.py"
    ]
    assert users == ["scenelab/runs_v2/goal_compiler.py"]
