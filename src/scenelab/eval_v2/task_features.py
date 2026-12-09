"""Track G task features and the easy-block rule for H-C, and H-K's moderator (06 §6.3; 05 §8.3).

06 §6.3: "an easy block for H-C is a Track G block in the lowest hazard-load bin on at least three of the four axes of
05 (1 mover, 8-13 objects, no shadow requirement, no curb or ramp), fixed from the frozen task features before any run
(design judgment; final rule in Prereg-1)"; "The H-K moderator is S*-struct's first-candidate visible-valid rate per
family x robot stratum; H-K compares MA - S*-struct in strata above vs below 45%".  05 §8.3: "E1 computes the features
from each frozen GoalSpec in W4 and OP signs them off at G3".

**PROPOSED, operator decision at G3 (gap 6).**  Every constant below is lane A's proposal, put in the manager's
operator bundle as written; if the operator changes the rule, only the constants move.  The features come from each
frozen GoalSpec alone, before any run:

* movers: the distinct subject ids of the OB-MOVE obligations; lowest bin at most ``MOVERS_LOWEST``;
* objects: the required entities of collection ``objects``; lowest bin at most ``OBJECTS_LOWEST``;
* shadow requirement: an OB-SHADOW obligation or a ``shadow_visible`` dynamic requirement; lowest bin: none;
* curb or ramp: a required entity of collection ``features`` whose id starts with a ``CURB_OR_RAMP_PREFIXES`` prefix
  (a GoalSpec names a feature, not its kind; thresholds do not count, as 05 says "curb or ramp"); lowest bin: none.
  A required feature with neither a curb-or-ramp nor a ``THRESHOLD_PREFIXES`` prefix is listed as unclassified for
  OP's sign-off.

A block is easy when at least ``EASY_AXES`` of the four are in the lowest bin.  H-K: S*-struct's first candidate is
its first in-loop execution (exec_index 0); visible-valid is the record's ``eligible`` flag (S*-struct sees every gate);
the rate is per family x robot stratum over Track G only; a stratum is above when its rate exceeds ``H_K_THRESHOLD``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.v2.goal import GoalSpec

RULE_STATUS: Final = "PROPOSED, operator decision at G3 (gap 6)"
MOVERS_LOWEST: Final = 1  # PROPOSED: 05 §8.3's "Movers 1 vs >= 2"
OBJECTS_LOWEST: Final = 13  # PROPOSED: 05 §8.3's "objects 8-13 vs 14-20"
CURB_OR_RAMP_PREFIXES: Final = ("curb", "ramp")  # PROPOSED
THRESHOLD_PREFIXES: Final = ("thr", "threshold")  # PROPOSED: not a curb or ramp
EASY_AXES: Final = 3  # PROPOSED: 06 §6.3's "at least three of the four axes"
H_K_THRESHOLD: Final = 0.45  # PROPOSED: Kim's ceiling (06 §6.3); exactly 0.45 is below
H_K_FIRST_CANDIDATE: Final = "the first in-loop execution (exec_index 0)"  # PROPOSED
H_K_TRACK: Final = "G"  # PROPOSED: on Track R the first candidate repairs the shared seeded defect


def rule() -> dict[str, Any]:
    body = {
        "status": RULE_STATUS,
        "movers_lowest": MOVERS_LOWEST,
        "objects_lowest": OBJECTS_LOWEST,
        "curb_or_ramp_prefixes": list(CURB_OR_RAMP_PREFIXES),
        "threshold_prefixes": list(THRESHOLD_PREFIXES),
        "easy_axes": EASY_AXES,
        "h_k_threshold": H_K_THRESHOLD,
        "h_k_first_candidate": H_K_FIRST_CANDIDATE,
        "h_k_track": H_K_TRACK,
    }
    return body | {"sha256": sha256_hex(canonical_json_bytes(body))}


def features(goal: GoalSpec) -> dict[str, Any]:
    """The four hazard-load axes of one frozen GoalSpec, their lowest-bin flags and whether the block is easy."""
    movers = {s for ob in goal.obligations if ob.id == "OB-MOVE" for s in ob.subject_ids}
    objects = [h.id for h in goal.hard_constraints if h.collection == "objects"]
    shadow = any(ob.id == "OB-SHADOW" for ob in goal.obligations) or any(
        d.kind == "shadow_visible" for d in goal.dynamic_requirements
    )
    feature_ids = [h.id for h in goal.hard_constraints if h.collection == "features"]
    curb_or_ramp = [f for f in feature_ids if f.lower().startswith(CURB_OR_RAMP_PREFIXES)]
    unclassified = [
        f
        for f in feature_ids
        if f not in curb_or_ramp and not f.lower().startswith(THRESHOLD_PREFIXES)
    ]
    lowest = {
        "movers": len(movers) <= MOVERS_LOWEST,
        "objects": len(objects) <= OBJECTS_LOWEST,
        "shadow_requirement": not shadow,
        "curb_or_ramp": not curb_or_ramp,
    }
    return {
        "movers": len(movers),
        "objects": len(objects),
        "shadow_requirement": shadow,
        "curb_or_ramp": curb_or_ramp,
        "features_unclassified": unclassified,
        "lowest_bin": lowest,
        "easy": sum(lowest.values()) >= EASY_AXES,
    }


def task_features(tasks: Mapping[str, tuple[GoalSpec, str, str]]) -> dict[str, Any]:
    """``tasks``: Track G task id -> (its frozen GoalSpec, family, robot).  The file Prereg-1 hashes."""
    return {
        "rule": rule(),
        "tasks": {
            task_id: {"family": family, "robot": robot} | features(goal)
            for task_id, (goal, family, robot) in sorted(tasks.items())
        },
    }
