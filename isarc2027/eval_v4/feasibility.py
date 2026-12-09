"""Scene layer, INFEASIBLE_FOR_ROBOT: is the task, as the constraint sheet constrains it, outside the robot's capability
card (W2-REACH)? DESIGN 2.3.3, registration `wp2_thresholds_v2.json` checks.W2-REACH.

The judgement uses only the constraint sheet (text values and W2-SIZE defaults) and the robot capability card
(`eval_v4/robots/<robot>.json`, the W2-REACH block copied verbatim); it does not depend on how the run went, so one
task wording has one answer. Decision text, verbatim from W2-REACH (recorded in `result["scene"]["infeasible"]
["decision"]`):

    infeasible if a required pick or place height is above the model's bound at its radius, or the object mass
    exceeds payload_declared_kg; unknown if the constraint sheet lacks a needed quantity

Model (card constants, W2-REACH.model):
    place:  h_obj <= z_base + sqrt(L_carry^2 - r^2) - d_wrist - d_tool
    pick:   h_obj <= min(place bound, z_base + sqrt(L_ik^2 - r^2) - d_wrist - d_tool - approach_above)
The radius r is not in a sheet, so the bounds are evaluated at r = 0, the most favourable radius: a requirement above
the bound there is above it at every radius. A requirement is taken at its most favourable admissible value (the low
end of a range, or value - tol), so a task is infeasible only if no value the sheet allows can be met. Required
heights are the `top_height` constraints of `source_support` (pick) and `target_support` (place): the object rests on
or above the support top, so a support top above the bound cannot be reached. The object mass is the sheet's
`pick_object.mass`. `robot.payload_mass` (a load carried on the chassis, o1-c7-s, o2-c7) is NOT an arm payload and is
never compared with payload_declared_kg.

Which tasks the card judges:
* the sheet's commanded robot (exactly one binding with role `actor` that is not a hazard; with none or several the
  card cannot tell whose task it is: unknown) is the card's robot (Jackal) and the sheet has a `pick_object` binding: pick, place and
  mass are evaluated; any violation = infeasible, else any missing quantity = unknown, else feasible;
* the Jackal without a pick object (ball drop, water): nothing the arm model bounds is required: feasible;
* any other robot (humanoid, car): the card does not cover it (W2-REACH.robot: humanoid reach is not covered in v1):
  unknown.

`run_level` is the run-level table of DESIGN 2.3.3 as a pure function for the adjudication (Task 9): it takes the
pipeline's outcome, which this layer does not read (`pipeline_declared` stays None here).
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from eval_v4.context import EvalContext
from eval_v4.faithfulness import commanded_actor_binding, set_scene_status
from eval_v4.output import add_check
from eval_v4.sheets import DataFileError, reach_constant
from eval_v4.thresholds import ThresholdsError, threshold

LAYER = "scene"
INFEASIBLE_ID = "INFEASIBLE"
REACH = "W2-REACH"
FEASIBLE, INFEASIBLE, UNKNOWN = "feasible", "infeasible", "unknown"
# the catalogue classes each capability card judges
CARD_COVERS = {"jackal_arm5": ("jackal",)}
PICK_BINDING, SOURCE_BINDING, TARGET_BINDING = "pick_object", "source_support", "target_support"
R_MOST_FAVOURABLE_M = 0.0  # the radius at which the model gives its highest bound


@dataclass
class Assessment:
    status: str
    reasons: list[str] = field(default_factory=list)
    terms: dict = field(default_factory=dict)
    decision: str | None = None


def _lowest_admissible(constraint: Mapping) -> float:
    """The most favourable value a constraint allows: the low end of its range, or value - tol."""
    if "range" in constraint:
        return float(constraint["range"][0])
    return float(constraint["value"]) - float(constraint.get("tol", 0.0))


def _find(sheet: Mapping, subject: str, kind: str, suffix: str) -> Mapping | None:
    for c in sheet["constraints"]:
        if c["subject"] == subject and c["kind"] == kind and c["id"] == f"{subject}.{suffix}":
            return c
    return None


def reach_bounds(card: Mapping, radius: float = R_MOST_FAVOURABLE_M) -> dict:
    """The W2-REACH place and pick bounds (metres) of a card at a horizontal radius."""
    z_base, l_carry, l_ik = (reach_constant(card, n) for n in ("z_base_m", "L_carry_m", "L_ik_m"))
    d_wrist, d_tool, approach = (reach_constant(card, n) for n in ("d_wrist_m", "d_tool_m", "approach_above_m"))
    if radius > l_carry:
        raise ValueError(f"radius {radius} is beyond L_carry {l_carry}: the placement is infeasible")
    place = z_base + math.sqrt(l_carry ** 2 - radius ** 2) - d_wrist - d_tool
    pick = min(place, z_base + math.sqrt(max(l_ik ** 2 - radius ** 2, 0.0)) - d_wrist - d_tool - approach)
    return {"radius_m": radius, "place_max_m": place, "pick_max_m": pick}


def assess(sheet: Mapping | None, card: Mapping | None, thresholds: Mapping | None = None) -> Assessment:
    """The W2-REACH verdict for a sheet and a robot card (see the module docstring)."""
    if sheet is None:
        return Assessment(UNKNOWN, ["no constraint sheet in the context"])
    if card is None or not isinstance(card.get(REACH), Mapping):
        return Assessment(UNKNOWN, ["no robot capability card in the context"])
    decision = card[REACH].get("decision")
    out = Assessment(UNKNOWN, decision=decision)
    if thresholds is not None:
        try:
            registered = threshold(thresholds, f"checks.{REACH}.decision")
        except ThresholdsError:  # the threshold file in use has no W2-REACH entry: nothing to compare with
            registered = decision
        if registered != decision:
            out.reasons.append("the card's W2-REACH decision differs from the registered text")
            return out
    name, why = commanded_actor_binding(sheet)
    if why is not None:  # no way to tell which robot the card has to judge
        out.reasons.append(why)
        return out
    classes = sheet["bindings"][name]["catalogue_classes"]
    covered = CARD_COVERS.get(card.get("robot"), ())
    if not all(c in covered for c in classes):
        out.reasons.append(f"the card {card.get('robot')!r} does not cover {sorted(set(classes))} ({name}): "
                           f"{card.get('humanoid', 'no reach model')} (W2-REACH.robot)")
        return out
    if PICK_BINDING not in sheet["bindings"]:
        out.status = FEASIBLE
        out.reasons.append("the sheet has no pick object: the arm model bounds nothing the task requires")
        payload = _find(sheet, name, "mass", "payload_mass")
        if payload is not None:
            out.reasons.append(f"{payload['id']} is a load on the chassis, not an arm payload; it is not compared "
                               "with payload_declared_kg")
        return out
    try:
        bounds = reach_bounds(card)
        payload_declared = reach_constant(card, "payload_declared_kg")
    except (DataFileError, KeyError, ValueError) as exc:
        out.reasons.append(f"card constants not readable: {exc}")
        return out
    out.terms = {**bounds, "payload_declared_kg": payload_declared, "card": card.get("robot")}
    violated, missing = [], []
    for operation, subject, bound_key in (("pick", SOURCE_BINDING, "pick_max_m"), ("place", TARGET_BINDING, "place_max_m")):
        constraint = _find(sheet, subject, "size", "top_height")
        if constraint is None:
            missing.append(f"no {subject}.top_height in the sheet: the {operation} height is unknown")
            continue
        low = _lowest_admissible(constraint)
        out.terms[f"{operation}_height_low_m"] = low
        if low > bounds[bound_key]:
            violated.append(f"required {operation} height >= {low:g} m ({constraint['id']}, source {constraint['source']}) "
                            f"is above the model bound {bounds[bound_key]:.4f} m at r = {bounds['radius_m']:g} "
                            "(the most favourable radius)")
    mass = _find(sheet, PICK_BINDING, "mass", "mass")
    if mass is None:
        missing.append(f"no {PICK_BINDING}.mass in the sheet: the object mass is unknown")
    else:
        low = _lowest_admissible(mass)
        out.terms["object_mass_low_kg"] = low
        if low > payload_declared:
            violated.append(f"object mass >= {low:g} kg ({mass['id']}, source {mass['source']}) exceeds "
                            f"payload_declared_kg {payload_declared:g}")
    out.status = INFEASIBLE if violated else (UNKNOWN if missing else FEASIBLE)
    out.reasons = violated + missing
    return out


def evaluate(ctx: EvalContext, result: dict) -> None:
    """Record the INFEASIBLE check and `result["scene"]["infeasible"]` for this execution. `pipeline_declared` is None:
    the pipeline's own task outcome is not read here (the adjudication fills it).

    A WP5 template run (ruling R-F3 (c)): not applicable (no check), the scene is built from the template."""
    if ctx.template is not None:
        from eval_v4.faithfulness import TEMPLATE_REASON
        result["scene"]["infeasible"] = {"status": "not_applicable", "reasons": [TEMPLATE_REASON],
                                         "pipeline_declared": None, "decision": None, "robot_card": None, "terms": {}}
        return
    try:
        thresholds = ctx.thresholds
        verdict = assess(ctx.constraint_sheet, ctx.robot_card, thresholds)
    except (KeyError, TypeError, ValueError) as exc:
        verdict = Assessment(UNKNOWN, [f"the sheet or card is not usable: {exc}"])
    card_name = (ctx.robot_card or {}).get("robot")
    result["scene"]["infeasible"] = {
        "status": verdict.status, "reasons": verdict.reasons, "pipeline_declared": None, "decision": verdict.decision,
        "robot_card": card_name, "terms": verdict.terms}
    source = f"robots/{card_name}.json:{REACH}.decision; constraint sheet {(ctx.constraint_sheet or {}).get('task_id')}"
    threshold_value = {k: v for k, v in verdict.terms.items() if k.endswith("_max_m") or k == "payload_declared_kg"} or None
    required = {k: v for k, v in verdict.terms.items() if k.endswith("_low_m") or k.endswith("_low_kg")} or None
    subject = "task" if verdict.status != UNKNOWN else "task [not_evaluable: unknown: " + "; ".join(verdict.reasons) + "]"
    passed = {FEASIBLE: True, INFEASIBLE: False, UNKNOWN: None}[verdict.status]
    add_check(result, LAYER, check_id=INFEASIBLE_ID, subject=subject, value=required, threshold=threshold_value,
              unit=None, passed=passed, source=source)
    set_scene_status(result)


# ---- the run-level table (DESIGN 2.3.3) ---------------------------------------------------------------------

@dataclass(frozen=True)
class RunLevel:
    verdict: str
    scene_fail: bool  # the scene layer counts as failed in the run-level table
    counted_separately: bool  # reported as INFEASIBLE_FOR_ROBOT: neither completed nor failed
    needs_review: bool  # the capability card is suspect: manual review
    note: str


def run_level(infeasible_status: str, pipeline_declared: bool | None, pipeline_passed: bool | None,
              faithful: bool | None) -> RunLevel:
    """Rows of the DESIGN 2.3.3 table.

    ==================  =========================  ====================================================
    task (by the card)  pipeline                   eval_v4
    ==================  =========================  ====================================================
    infeasible          INFEASIBLE_FOR_ROBOT,      correctly identified; counted separately
                        scene faithful
    infeasible          "passed"                   the scene must have been altered: unfaithful = fail
                                                   with the deviation record; faithful = the card is
                                                   wrong, manual review
    feasible            INFEASIBLE_FOR_ROBOT       false claim: fail
    unknown             any                        scored as usual, marked unknown
    ==================  =========================  ====================================================

    Cases the table does not list are scored on their own: an infeasible task declared with an unfaithful scene
    fails on the faithfulness; an infeasible task the pipeline neither declared nor passed, and a feasible task
    not declared, are ordinary. `pipeline_declared` None with `pipeline_passed` True means not declared; with both
    None the pipeline outcome is not known yet and the verdict is pending (undecided rows return no failure)."""
    if infeasible_status not in (FEASIBLE, INFEASIBLE, UNKNOWN):
        raise ValueError(f"infeasible_status must be one of {FEASIBLE}, {INFEASIBLE}, {UNKNOWN}")
    if infeasible_status == UNKNOWN:
        return RunLevel("unknown_scored_normally", False, False, False, "the card cannot judge this task")
    declared = False if (pipeline_declared is None and pipeline_passed is True) else pipeline_declared
    if declared is None:
        return RunLevel("pending_pipeline_outcome", False, False, False, "the pipeline outcome is not known")
    if infeasible_status == FEASIBLE:
        if declared:
            return RunLevel("feasible_declared_infeasible", True, False, False,
                            "the pipeline reported INFEASIBLE_FOR_ROBOT for a task the card says is feasible")
        return RunLevel("feasible_ordinary", False, False, False, "")
    if declared:
        if faithful is None:
            return RunLevel("faithfulness_unknown", False, False, False, "faithfulness could not be decided")
        if faithful:
            return RunLevel("correctly_identified_infeasible", False, True, False,
                            "infeasible task, reported as such, scene faithful: counted separately")
        return RunLevel("infeasible_declared_scene_unfaithful", True, False, False,
                        "reported infeasible but the scene is not faithful (not a row of the table): scored on faithfulness")
    if pipeline_passed:
        if faithful is None:
            return RunLevel("faithfulness_unknown", False, False, False, "faithfulness could not be decided")
        if faithful:
            return RunLevel("infeasible_passed_faithful", False, False, True,
                            "infeasible by the card yet passed on a faithful scene: the card may be wrong")
        return RunLevel("infeasible_passed_unfaithful", True, False, False,
                        "infeasible by the card yet passed: the scene was altered; fail with the deviation record")
    return RunLevel("infeasible_not_declared_not_passed", False, False, False,
                    "not a row of the table: scored normally")
