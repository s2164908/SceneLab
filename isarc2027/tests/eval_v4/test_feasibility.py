"""INFEASIBLE via the robot capability card (eval_v4/feasibility.py): the W2-REACH model, the decision text, the
sheet-to-requirement mapping, and the run-level table of DESIGN 2.3.3."""

import json
import math
from pathlib import Path

import pytest
from faith_fixtures import PICK_BINDINGS, cls, num, pick_place_bodies, sheet_of, thresholds_with_lane_and_size
from scene_fixtures import context, write_evidence

from eval_v4 import feasibility as P
from eval_v4.sheets import load_defaults, load_robot_card, load_sheet_for_task, sheet_task_ids
from eval_v4.thresholds import load_thresholds

REGISTERED = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
DECISION = ("infeasible if a required pick or place height is above the model's bound at its radius, or the object mass "
            "exceeds payload_declared_kg; unknown if the constraint sheet lacks a needed quantity")


@pytest.fixture(scope="module")
def card():
    return load_robot_card("jackal_arm5")


def height(subject, lo, hi, source="text"):
    return num(f"{subject}.top_height", "size", subject, rng=(lo, hi), source=source, span="0.08 m")


def mass(value, tol=0.05):
    return num("pick_object.mass", "mass", "pick_object", value=value, tol=tol, span="0.4 kg")


def pick_sheet(*extra):
    return sheet_of(PICK_BINDINGS, [cls("robot", span="Jackal"), cls("pick_object"), *extra])


# ---- the model --------------------------------------------------------------------------------------------

def test_the_bounds_at_the_most_favourable_radius_are_the_registered_worked_values(card):
    bounds = P.reach_bounds(card)
    assert bounds["place_max_m"] == pytest.approx(0.4525)  # W2-REACH.worked_values.r_0_place_max_m
    assert bounds["pick_max_m"] == pytest.approx(0.2475 + 0.5 - 0.18 - 0.11 - 0.08)  # the approach point is not clipped by L_carry
    assert bounds["radius_m"] == 0.0
    at_042 = P.reach_bounds(card, 0.42)  # the registered worked values at r = 0.42
    assert at_042["place_max_m"] == pytest.approx(0.22, abs=0.001) and at_042["pick_max_m"] == pytest.approx(0.149, abs=0.001)
    with pytest.raises(ValueError):
        P.reach_bounds(card, 0.6)  # beyond L_carry: the placement is infeasible


def test_the_decision_text_is_the_registered_one_verbatim(card):
    assert card["W2-REACH"]["decision"] == DECISION
    if REGISTERED.exists():
        assert load_thresholds(REGISTERED)["checks"]["W2-REACH"]["decision"] == DECISION
        assert P.assess(pick_sheet(), card, load_thresholds(REGISTERED)).decision == DECISION


# ---- the verdicts -------------------------------------------------------------------------------------------

def test_a_table_top_the_arm_cannot_reach_is_infeasible_at_every_radius(card):
    sheet = pick_sheet(height("source_support", 0.72, 0.76, "default:table_top"),
                       height("target_support", 0.8, 1.0, "default:tool_cart_deck"), mass(0.4))
    verdict = P.assess(sheet, card)
    assert verdict.status == P.INFEASIBLE and verdict.decision == DECISION
    assert len(verdict.reasons) == 2 and "pick height >= 0.72" in verdict.reasons[0] and "place height >= 0.8" in verdict.reasons[1]
    assert "default:table_top" in verdict.reasons[0]
    assert verdict.terms["pick_max_m"] < 0.72 and verdict.terms["place_max_m"] < 0.8


def test_one_unreachable_height_is_enough(card):
    verdict = P.assess(pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.8, 1.0), mass(0.4)), card)
    assert verdict.status == P.INFEASIBLE and len(verdict.reasons) == 1 and "place height" in verdict.reasons[0]


def test_a_requirement_is_taken_at_its_most_favourable_value(card):
    straddling = pick_sheet(height("source_support", 0.3, 0.6), height("target_support", 0.2, 0.3), mass(0.4))
    assert P.assess(straddling, card).status == P.FEASIBLE  # 0.3 is reachable: the range is not infeasible as a whole


def test_an_object_heavier_than_the_declared_payload_is_infeasible(card):
    sheet = pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.1, 0.2), mass(0.6))
    verdict = P.assess(sheet, card)
    assert verdict.status == P.INFEASIBLE and "exceeds payload_declared_kg 0.5" in verdict.reasons[0]
    assert P.assess(pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.1, 0.2), mass(0.5)), card
                    ).status == P.FEASIBLE  # equal to the payload does not exceed it


def test_a_task_the_card_can_meet_is_feasible(card):
    sheet = pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.1, 0.2), mass(0.4))
    verdict = P.assess(sheet, card)
    assert verdict.status == P.FEASIBLE and verdict.reasons == []


def test_a_missing_needed_quantity_is_unknown_unless_something_is_already_infeasible(card):
    no_mass = P.assess(pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.1, 0.2)), card)
    assert no_mass.status == P.UNKNOWN and "pick_object.mass" in no_mass.reasons[0]
    no_place = P.assess(pick_sheet(height("source_support", 0.1, 0.2), mass(0.4)), card)
    assert no_place.status == P.UNKNOWN and "target_support.top_height" in no_place.reasons[0]
    decided = P.assess(pick_sheet(height("source_support", 0.72, 0.76), mass(0.4)), card)
    assert decided.status == P.INFEASIBLE and len(decided.reasons) == 2  # the violation, then what is missing


def test_a_load_on_the_chassis_is_never_an_arm_payload(card):
    bindings = {"robot": {"catalogue_classes": ["jackal"], "role": "actor"},
                "water": {"catalogue_classes": ["water"], "hazard": True}}
    sheet = sheet_of(bindings, [cls("robot", span="Jackal"),
                                num("robot.payload_mass", "mass", "robot", value=11.0, tol=0.5, span="11 kg"), cls("water", span="Water")])
    verdict = P.assess(sheet, card)
    assert verdict.status == P.FEASIBLE and "load on the chassis" in verdict.reasons[1]
    # also not when the same Jackal has a light object to pick
    with_pick = pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.1, 0.2), mass(0.4),
                           num("robot.payload_mass", "mass", "robot", value=11.0, tol=0.5, span="11 kg"))
    assert P.assess(with_pick, card).status == P.FEASIBLE
    assert "payload_mass" not in " ".join(P.assess(with_pick, card).reasons)


def test_a_robot_the_card_does_not_cover_is_unknown(card):
    bindings = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                "pick_object": {"catalogue_classes": ["pick_box"], "role": "dynamic"}}
    verdict = P.assess(sheet_of(bindings, [cls("robot", span="humanoid")]), card)
    assert verdict.status == P.UNKNOWN and "not covered in v1" in verdict.reasons[0]
    car = {"vehicle": {"catalogue_classes": ["car"], "role": "actor"}}
    assert P.assess(sheet_of(car, [cls("vehicle", span="truck")]), card).status == P.UNKNOWN


def test_the_card_judges_only_a_sheet_with_exactly_one_commanded_actor(card):
    two = dict(PICK_BINDINGS)
    two["second_robot"] = {"catalogue_classes": ["jackal"], "role": "actor"}
    verdict = P.assess(sheet_of(two, [cls("robot", span="Jackal"), cls("second_robot", span="Jackal"), cls("pick_object"),
                                      height("source_support", 0.72, 0.76), mass(0.4)]), card)
    assert verdict.status == P.UNKNOWN and "2 bindings could be the commanded actor (robot, second_robot)" in verdict.reasons[0]
    nobody = {k: v for k, v in PICK_BINDINGS.items() if k != "robot"}
    assert "no commanded-actor binding" in P.assess(sheet_of(nobody, [cls("pick_object")]), card).reasons[0]
    # a hazard actor is not the commanded one
    hazard = dict(two)
    hazard["second_robot"] = {"catalogue_classes": ["humanoid"], "role": "actor", "hazard": True}
    assert P.assess(sheet_of(hazard, [cls("robot", span="Jackal"), cls("pick_object"), height("source_support", 0.72, 0.76),
                                      mass(0.4)]), card).status == P.INFEASIBLE
    # a binding that allows a class the card does not cover cannot be judged either
    mixed = dict(PICK_BINDINGS)
    mixed["robot"] = {"catalogue_classes": ["jackal", "humanoid"], "role": "actor"}
    assert P.assess(sheet_of(mixed, [cls("robot", span="Jackal"), cls("pick_object"), height("source_support", 0.72, 0.76),
                                     mass(0.4)]), card).status == P.UNKNOWN


def test_without_a_sheet_or_a_card_nothing_is_decided(card):
    assert P.assess(None, card).status == P.UNKNOWN
    assert P.assess(pick_sheet(), None).status == P.UNKNOWN
    assert P.assess(pick_sheet(), {"robot": "jackal_arm5"}).status == P.UNKNOWN


def test_a_card_whose_decision_differs_from_the_registered_text_is_not_trusted(card):
    thresholds = {"checks": {"W2-REACH": {"decision": "something else"}}}
    verdict = P.assess(pick_sheet(), card, thresholds)
    assert verdict.status == P.UNKNOWN and "differs from the registered text" in verdict.reasons[0]


# ---- the stored sheets ---------------------------------------------------------------------------------------

def stored(task_id, card):
    return P.assess(load_sheet_for_task(task_id, require_frozen=True, defaults=load_defaults()).sheet, card)


S2_WORDINGS = {f"i27-s2-w{w}" for w in range(1, 11)}  # W1-W3 dev set; W4-W10 WP17 (eval_v4 v1.3), as their base W1


@pytest.mark.parametrize("task_id", ["s31-c2", "o1-c2", *sorted(S2_WORDINGS)])
def test_the_jackal_pick_and_place_wordings_with_a_real_table_are_infeasible(card, task_id):
    verdict = stored(task_id, card)
    assert verdict.status == P.INFEASIBLE and any("pick height" in r for r in verdict.reasons)


def test_the_jackal_wordings_without_an_arm_task_are_feasible_and_the_rest_are_not_judged(card):
    expected = {}
    for task_id in sheet_task_ids():
        expected[task_id] = stored(task_id, card).status
    assert {t for t, s in expected.items() if s == P.FEASIBLE} == {"s31-c1", "o1-c1", "o2-c1", "s31-c7", "o1-c7-s", "o2-c7"}
    assert {t for t, s in expected.items() if s == P.INFEASIBLE} == {"s31-c2", "o1-c2", *S2_WORDINGS}
    assert expected["o2-c2"] == P.UNKNOWN  # no table, no height, no mass in the wording
    assert all(s == P.UNKNOWN for t, s in expected.items() if t.startswith(("s31-c5", "o1-c5", "i27-s8", "s31-c8", "o1-c4")))


# ---- evaluate -------------------------------------------------------------------------------------------------

def run_feasibility(tmp_path, sheet, card, *, bodies=None, role="gen0"):
    directory = write_evidence(tmp_path / "ev", bodies or pick_place_bodies())
    ctx = context(directory, role=role, constraint_sheet=sheet, robot_card=card)
    result = ctx.new_result()
    P.evaluate(ctx, result)
    return result


def test_evaluate_records_the_check_the_block_and_the_status(tmp_path, card):
    sheet = pick_sheet(height("source_support", 0.72, 0.76, "default:table_top"), mass(0.4))
    result = run_feasibility(tmp_path, sheet, card)
    block = result["scene"]["infeasible"]
    assert block["status"] == "infeasible" and block["pipeline_declared"] is None and block["decision"] == DECISION
    assert block["robot_card"] == "jackal_arm5" and block["terms"]["place_max_m"] == pytest.approx(0.4525)
    [check] = result["scene"]["checks"]
    assert check["check_id"] == "INFEASIBLE" and check["passed"] is False
    assert "jackal_arm5.json:W2-REACH.decision" in check["source"]
    assert check["threshold"]["payload_declared_kg"] == 0.5 and check["value"]["pick_height_low_m"] == pytest.approx(0.72)
    assert [f["check_id"] for f in result["failed_checks"]] == ["INFEASIBLE"]
    assert result["scene"]["status"] == "infeasible_for_robot"
    json.dumps(result)


def test_a_feasible_task_passes_and_an_unknown_one_is_not_a_failure(tmp_path, card):
    ok = run_feasibility(tmp_path, pick_sheet(height("source_support", 0.1, 0.2), height("target_support", 0.1, 0.2), mass(0.4)), card)
    assert ok["scene"]["infeasible"]["status"] == "feasible" and ok["scene"]["checks"][0]["passed"] is True
    assert ok["scene"]["status"] == "ok" and ok["failed_checks"] == []
    unknown = run_feasibility(tmp_path, pick_sheet(), card)
    assert unknown["scene"]["infeasible"]["status"] == "unknown"
    assert unknown["scene"]["checks"][0]["passed"] is None and "not_evaluable" in unknown["scene"]["checks"][0]["subject"]
    assert unknown["scene"]["status"] == "not_evaluable" and unknown["failed_checks"] == []


def test_no_card_or_no_sheet_is_unknown(tmp_path, card):
    assert run_feasibility(tmp_path, pick_sheet(), None)["scene"]["infeasible"]["status"] == "unknown"
    assert run_feasibility(tmp_path, None, card)["scene"]["infeasible"]["status"] == "unknown"


def test_an_infeasible_task_with_a_failed_faithfulness_is_a_failed_scene(tmp_path, card):
    from eval_v4 import faithfulness as F
    sheet = pick_sheet(height("source_support", 0.72, 0.76, "default:table_top"), mass(0.4))
    directory = write_evidence(tmp_path / "ev", pick_place_bodies(0.08))
    ctx = context(directory, constraint_sheet=sheet, robot_card=card, defaults=load_defaults(),
                  thresholds=thresholds_with_lane_and_size())
    for order in ((F.evaluate, P.evaluate), (P.evaluate, F.evaluate)):
        result = ctx.new_result()
        for layer in order:
            layer(ctx, result)
        assert result["scene"]["status"] == "fail"  # W2-SIZE failed as well as INFEASIBLE, in either order
        assert {f["check_id"] for f in result["failed_checks"]} >= {"INFEASIBLE"}


# ---- the run-level table (DESIGN 2.3.3) ----------------------------------------------------------------------

def test_row_infeasible_and_reported_infeasible_with_a_faithful_scene_is_counted_separately():
    r = P.run_level("infeasible", True, False, True)
    assert (r.verdict, r.scene_fail, r.counted_separately, r.needs_review) == ("correctly_identified_infeasible", False, True, False)


def test_row_infeasible_and_passed_with_an_altered_scene_fails_with_the_deviation_record():
    r = P.run_level("infeasible", False, True, False)
    assert (r.verdict, r.scene_fail, r.counted_separately) == ("infeasible_passed_unfaithful", True, False)
    assert P.run_level("infeasible", None, True, False).verdict == "infeasible_passed_unfaithful"  # passing means not declared


def test_row_infeasible_and_passed_on_a_faithful_scene_goes_to_manual_review():
    r = P.run_level("infeasible", False, True, True)
    assert (r.verdict, r.scene_fail, r.needs_review) == ("infeasible_passed_faithful", False, True)


def test_row_feasible_but_reported_infeasible_is_a_false_claim():
    r = P.run_level("feasible", True, False, True)
    assert (r.verdict, r.scene_fail) == ("feasible_declared_infeasible", True)


def test_row_unknown_is_scored_as_usual_whatever_the_pipeline_says():
    for declared, passed in ((True, False), (False, True), (None, None)):
        r = P.run_level("unknown", declared, passed, True)
        assert (r.verdict, r.scene_fail, r.counted_separately, r.needs_review) == ("unknown_scored_normally", False, False, False)


def test_cases_the_table_does_not_list_and_unknown_inputs():
    assert P.run_level("feasible", False, True, True).verdict == "feasible_ordinary"
    assert P.run_level("infeasible", False, False, True).verdict == "infeasible_not_declared_not_passed"
    declared_unfaithful = P.run_level("infeasible", True, False, False)
    assert declared_unfaithful.verdict == "infeasible_declared_scene_unfaithful" and declared_unfaithful.scene_fail
    assert P.run_level("infeasible", None, None, True).verdict == "pending_pipeline_outcome"
    assert P.run_level("infeasible", True, False, None).verdict == "faithfulness_unknown"
    assert P.run_level("infeasible", False, True, None).verdict == "faithfulness_unknown"
    with pytest.raises(ValueError):
        P.run_level("maybe", None, None, None)


def test_the_model_constants_come_from_the_card_not_from_this_module(card):
    altered = json.loads(json.dumps(card))
    altered["W2-REACH"]["constants"]["z_base_m"]["value"] = 1.0
    assert P.reach_bounds(altered)["place_max_m"] == pytest.approx(1.0 + 0.495 - 0.29)
    assert math.isclose(P.reach_bounds(card)["place_max_m"], 0.4525)
