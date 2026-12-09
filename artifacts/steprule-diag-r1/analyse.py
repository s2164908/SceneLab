"""Summarise the step-rule test's per-step trace (lane B, steprule-diag-r1): python3 analyse.py runs/d1/jackal_drive.json."""

import itertools
import json
import sys

BAND_M = 0.098 + 0.03  # JackalBody.WheelRadiusM + StepClearanceM
TYRE_REACH_M = (
    0.098**2 - (0.098 - 0.03) ** 2
) ** 0.5  # a 0.098 m tyre's horizontal reach at the 3 cm step's height


def main(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        report = json.load(f)["step_rule"]
    trace = report["trace"]
    rotating = [r for r in trace if r["rotating"]]
    counted = [r for r in rotating if abs(r["yaw_deg_s"]) > 15 and r["wheel_on_step"]]
    first_turn = next(r for r in rotating if abs(r["yaw_deg_s"]) > 15)
    after = [r for r in rotating if r["step"] >= first_turn["step"]]
    return {
        "turn_steps_with_a_wheel_on_the_step": report["turn_steps_with_a_wheel_on_the_step"],
        "engagements": report["engagements"],
        "arrived": report["arrived"],
        "min_up_y": report["min_up_y"],
        "deferral_starts_at": {"step": rotating[0]["step"], "x": rotating[0]["x"]},
        "turn_first_starts_at": {
            "step": first_turn["step"],
            "x": first_turn["x"],
            "heading_deg": first_turn["heading_deg"],
        },
        "rotate_state_steps": len(rotating),
        "counted_steps": {
            "n": len(counted),
            "first": counted[0]["step"],
            "last": counted[-1]["step"],
            "heading_from_deg": counted[0]["heading_deg"],
            "heading_to_deg": counted[-1]["heading_deg"],
        }
        if counted
        else {"n": 0},
        "wheel_on_step_toggles_after_the_first_turn": sum(
            a["wheel_on_step"] != b["wheel_on_step"] for a, b in itertools.pairwise(after)
        ),
        "closest_wheel_after_the_first_turn_m": min(min(r["wheel_plan_distance_m"]) for r in after),
        "deepest_into_the_band_mm": round(
            (BAND_M - min(min(r["wheel_plan_distance_m"]) for r in after)) * 1000, 1
        ),
        "band_m": BAND_M,
        "tyre_reach_m": round(TYRE_REACH_M, 4),
        "x_travel_from_deferral_to_turn_m": round(first_turn["x"] - rotating[0]["x"], 4),
        "x_when_the_turn_ends": rotating[-1]["x"],
        "turn_steps": rotating[-1]["step"] - first_turn["step"] + 1,
    }


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1]), indent=2))
