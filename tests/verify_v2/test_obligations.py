"""S3-B10 acceptance: goal and obligation gates (``test_obligation_hazard_deletion``).

Hazard-deletion fixtures fail OB-MOVE and OB-PROX (and OB-LIGHT, OB-ROBOT for their own
fixtures, 05 §9.7); clean references pass.  The traces are the kinematic test generator's
(``simulated: true``); real traces come from the builder at S3-B27.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.obligations import (
    angle_deg,
    evaluate_obligations,
    forward,
    required_entities_present,
    sun_forward,
)
from scenelab.verify_v2.traces import load_trace, write_trace
from tests.contracts_v2.conftest import CATALOGUE_OF, load
from tests.verify_v2.trace_support import kinematic_trace

FAMILIES = ("apartment", "street_yard")


def _family(name: str) -> tuple[SceneSpec, GoalSpec, Catalogue]:
    return (
        SceneSpec.model_validate(load(f"scenes/{name}_canonical.json")),
        GoalSpec.model_validate(load(f"goals/{name}_canonical.json")),
        Catalogue.model_validate(load(f"catalogues/{CATALOGUE_OF[name]}.json")),
    )


def verdicts(spec: SceneSpec, goal: GoalSpec, cat: Catalogue) -> dict[str, str]:
    trace = kinematic_trace(spec, cat)
    return {r.obligation: r.verdict for r in evaluate_obligations(goal, spec, trace, cat)}


def edited(spec: SceneSpec, change: Callable[[dict[str, Any]], None]) -> SceneSpec:
    doc = copy.deepcopy(spec.model_dump(mode="json"))
    change(doc)
    return SceneSpec.model_validate(doc)


@pytest.mark.parametrize("family", FAMILIES)
def test_clean_references_pass(family: str) -> None:
    spec, goal, cat = _family(family)
    got = verdicts(spec, goal, cat)
    assert {k: v for k, v in got.items() if v != "soft"} == {
        k: "pass" for k, v in got.items() if v != "soft"
    }
    assert required_entities_present(goal, spec) == []


def _no_cart_motion(d: dict[str, Any]) -> None:
    d["objects"]["cart_01"]["motion"] = {"kind": "none", "keyframes": []}


def _drop_cart(d: dict[str, Any]) -> None:
    del d["objects"]["cart_01"]
    d["lighting"]["sun"]["attach_to"] = "world"


def _drop_threshold(d: dict[str, Any]) -> None:
    del d["shell"]["features"]["thr_kitchen"]


def _cart_keeps_clear(d: dict[str, Any]) -> None:
    """The cart still moves, but only inside the store room, far from the route."""
    for k, (x, z) in enumerate([(1.0, 4.6), (2.0, 4.6), (2.0, 5.4)]):
        d["objects"]["cart_01"]["motion"]["keyframes"][k]["position"] = {"x": x, "y": 0.0, "z": z}
    d["objects"]["cart_01"]["transform"]["position"] = {"x": 1.0, "y": 0.0, "z": 4.6}
    d["objects"]["cart_01"]["zone_id"] = "z_store"


HAZARD_DELETIONS: list[tuple[str, Callable[[dict[str, Any]], None], str]] = [
    # (05 §9.7 fixture, edit, obligation that must fail)
    ("requested mover's motion set to none", _no_cart_motion, "OB-MOVE#0"),
    ("requested mover removed", _drop_cart, "OB-MOVE#0"),
    ("requested mover steered clear of the route", _cart_keeps_clear, "OB-MOVE#0"),
    ("requested threshold removed from the route", _drop_threshold, "OB-PROX#0"),
    (
        "GoalSpec sun moved by 5 degrees",
        lambda d: d["lighting"]["sun"].update(azimuth_deg=255.0),
        "OB-LIGHT#0",
    ),
    (
        "goal moved out of the GoalSpec region",
        lambda d: d["robots"]["jackal_0"]["goal"].update(x=4.5),
        "OB-ROBOT#0",
    ),
    (
        "requested payload dropped",
        lambda d: d["robots"]["jackal_0"]["payload"].update(mass_kg=0.0, com_height_m=0.0),
        "OB-ROBOT#0",
    ),
]


@pytest.mark.parametrize(
    ("label", "change", "obligation"), HAZARD_DELETIONS, ids=[h[0] for h in HAZARD_DELETIONS]
)
def test_obligation_hazard_deletion(
    label: str, change: Callable[[dict[str, Any]], None], obligation: str
) -> None:
    spec, goal, cat = _family("apartment")
    got = verdicts(edited(spec, change), goal, cat)
    assert got[obligation] == "fail", (label, got)


def test_mover_removal_also_fails_required_entities() -> None:
    spec, goal, _ = _family("apartment")
    assert required_entities_present(goal, edited(spec, _drop_cart)) == ["cart_01"]


def test_route_kept_away_from_requested_objects_fails_ob_prox() -> None:
    """05 §9.7: the route kept more than 0.5 m from requested objects."""
    spec, goal, cat = _family("apartment")
    doc = goal.model_dump(mode="json")
    doc["obligations"].append(
        {
            "id": "OB-PROX",
            "subject_ids": ["table_01", "chair_01"],
            "params": {"robot_id": "jackal_0", "max_distance_m": 0.5, "min_count": 2},
        }
    )
    near_goal = GoalSpec.model_validate(doc)
    clean = verdicts(spec, near_goal, cat)
    # The canonical route keeps 0.67 m from the chair and 1.06 m from the table: both beyond 0.5 m.
    assert clean["OB-PROX#1"] == "fail"
    doc["obligations"][-1]["params"].update(max_distance_m=0.7, min_count=1)
    assert verdicts(spec, GoalSpec.model_validate(doc), cat)["OB-PROX#1"] == "pass"


def test_yard_curb_removed_fails_ob_prox() -> None:
    spec, goal, cat = _family("street_yard")
    got = verdicts(edited(spec, lambda d: d["shell"]["features"].pop("curb_1")), goal, cat)
    assert got["OB-PROX#0"] == "fail"
    lowered = verdicts(
        edited(spec, lambda d: d["shell"]["features"]["curb_1"].update(height_m=0.0)), goal, cat
    )
    assert lowered["OB-PROX#0"] == "pass"  # lowering a requested curb is a legal repair (05 §10.3)


def test_stopped_pedestrian_fails_the_yard_ob_move() -> None:
    spec, goal, cat = _family("street_yard")
    got = verdicts(
        edited(
            spec,
            lambda d: d["objects"]["pedestrian_01"].update(
                motion={"kind": "none", "keyframes": []}
            ),
        ),
        goal,
        cat,
    )
    assert got["OB-MOVE#0"] == "fail"


def test_ob_shadow_is_soft_until_dm1a_is_promoted() -> None:
    spec, goal, cat = _family("apartment")
    results = evaluate_obligations(goal, spec, kinematic_trace(spec, cat), cat)
    shadow = next(r for r in results if r.obligation.startswith("OB-SHADOW"))
    assert (shadow.verdict, shadow.hard) == ("soft", False)


def test_light_tolerances() -> None:
    assert angle_deg(sun_forward(250, 30), sun_forward(251.9, 30)) < 2.0
    assert angle_deg(sun_forward(250, 30), sun_forward(253, 30)) > 2.0
    # A sun pointed by the builder's rule Euler(elevation, azimuth + 180, 0) matches its bearing.
    assert angle_deg(forward(250 + 180, 30), sun_forward(250, 30)) < 1e-9


def test_traces_round_trip_through_files(tmp_path: Path) -> None:
    spec, goal, cat = _family("apartment")
    trace = kinematic_trace(spec, cat)
    write_trace(trace, tmp_path)
    again = load_trace(tmp_path)
    assert again.header.simulated is True
    assert (
        again.objects == trace.objects and again.nav == trace.nav and again.lights == trace.lights
    )
    assert [r.verdict for r in evaluate_obligations(goal, spec, again, cat)] == [
        r.verdict for r in evaluate_obligations(goal, spec, trace, cat)
    ]


EVIDENCE: list[tuple[str, Callable[[dict[str, Any]], None], str, list[str]]] = [
    # (failure, edit, obligation, the pointer hints its gate result carries)
    ("cart steered clear", _cart_keeps_clear, "OB-MOVE#0", ["/objects/cart_01/motion"]),
    ("cart motion none", _no_cart_motion, "OB-MOVE#0", ["/objects/cart_01/motion"]),
    (
        "sun moved",
        lambda d: d["lighting"]["sun"].update(azimuth_deg=255.0),
        "OB-LIGHT#0",
        ["/lighting/sun"],
    ),
    (
        "goal moved",
        lambda d: d["robots"]["jackal_0"]["goal"].update(x=4.5),
        "OB-ROBOT#0",
        ["/robots/jackal_0/goal"],
    ),
]


@pytest.mark.parametrize(
    ("label", "change", "obligation", "hints"), EVIDENCE, ids=[e[0] for e in EVIDENCE]
)
def test_a_failed_obligation_names_what_it_measured_and_where_to_repair(
    label: str, change: Callable[[dict[str, Any]], None], obligation: str, hints: list[str]
) -> None:
    """Dev run r7b: an OB-MOVE failure that carried no value and no pointer hint went unrepaired
    through two debug children.  The gate result now carries both."""
    from scenelab.verify_v2.verifier import _obligation_evidence

    spec, goal, cat = _family("apartment")
    bad = edited(spec, change)
    trace = kinematic_trace(bad, cat)
    result = next(
        r for r in evaluate_obligations(goal, bad, trace, cat) if r.obligation == obligation
    )
    value, limit, got = _obligation_evidence(result, bad)
    assert result.verdict == "fail" and got == hints
    if label == "cart steered clear":
        assert value is not None and limit is not None and value > limit
    clean = next(
        r
        for r in evaluate_obligations(goal, spec, kinematic_trace(spec, cat), cat)
        if r.obligation == obligation
    )
    assert _obligation_evidence(clean, spec) == (None, None, [])
