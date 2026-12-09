"""DM4a, the soft foot-skating gate (05 section 10; the T9 reading of 2026-10-19), on a synthetic gait.

No value here comes from a Unity run: a planted foot does not move in the world, a swinging foot moves
quickly and leaves the ground at once, and a sliding variant drags the planted foot.  The telemetry's
toe columns are the 2026-10-20 contract addition (S3-B27, before the G1c freeze).
"""

from __future__ import annotations

import math
import uuid
from typing import Any

import pytest

from scenelab.contracts.v2.blame import GATE_NAME_FAMILY
from scenelab.verify_v2.registry import gates_for
from scenelab.verify_v2.telemetry import COLUMNS, Telemetry, parse_rows
from scenelab.verify_v2.verifier import verify_episode
from tests.verify_v2.test_dm_verifier import OK_BUILD, family
from tests.verify_v2.trace_support import kinematic_telemetry, kinematic_trace

STEP = 0.02
REST = 0.02  # the toe's height above the floor while planted
TOE_COLUMNS = (
    "toe_l_x",
    "toe_l_y",
    "toe_l_z",
    "toe_r_x",
    "toe_r_y",
    "toe_r_z",
    "toe_floor_l_y",
    "toe_floor_r_y",
)


def _gait(tel: Telemetry, *, slide_m_s: float = 0.0, floor_columns: bool = True) -> Telemetry:
    """A walking gait on the telemetry's rows: stance 60 percent of a 1 s cycle (the foot is fixed in the
    world, or drags at ``slide_m_s`` for the skating variant), swing 40 percent (it moves at 2.5 times
    the walking speed and lifts at once); the feet are half a cycle apart."""
    rows = [dict(r) for r in tel.rows]
    x = {"l": 0.0, "r": 0.5}
    for row in rows:
        t = row["t"]
        speed = row.get("speed_m_s")
        walking = isinstance(speed, float) and speed > 0.1 and t >= 0  # type: ignore[operator]
        for side, offset in (("l", 0.0), ("r", 0.5)):
            phase = (t - offset) % 1.0 if walking else 0.0  # type: ignore[operator]
            if walking and phase >= 0.6:
                s = (phase - 0.6) / 0.4
                x[side] += 2.5 * speed * STEP  # type: ignore[operator]
                height = REST + 0.15 * math.sin(math.pi * s) ** 0.3
            else:
                x[side] += slide_m_s * STEP if walking else 0.0
                height = REST
            row[f"toe_{side}_x"] = x[side]
            row[f"toe_{side}_y"] = height
            row[f"toe_{side}_z"] = 0.0
            if floor_columns:
                row[f"toe_floor_{side}_y"] = 0.0
    return Telemetry(tuple(rows))


def _gate(tel: Telemetry, name: str = "H.dyn_foot_skating") -> Any:
    spec, goal, cat = family("street_yard")
    report = verify_episode(
        profile=goal.test_profile,
        spec=spec,
        goal=goal,
        catalogue=cat,
        trace=kinematic_trace(spec, cat),
        telemetry={sorted(spec.robots)[0]: tel},
        build=OK_BUILD,
        candidate_id=uuid.uuid4(),
        episode_seed=0,
        worker_seconds=110.0,
    )
    return next(g for g in report.results if g.gate == name)


def _base() -> Telemetry:
    spec, _, cat = family("street_yard")
    return kinematic_telemetry(spec, cat)


def test_the_registry_holds_dm4a_as_a_soft_humanoid_gate() -> None:
    humanoid = {g.gate: g for g in gates_for("yard/humanoid")}
    gate = humanoid["H.dyn_foot_skating"]
    assert (gate.hard, gate.promotable, gate.metric, gate.threshold) == (False, False, "DM4a", 0.10)
    assert "H.dyn_foot_skating" not in {g.gate for g in gates_for("yard/jackal")}
    assert GATE_NAME_FAMILY["H.dyn_foot_skating"] == "DM4"


def test_a_clean_gait_does_not_skate() -> None:
    gate = _gate(_gait(_base()))
    assert gate.passed is True and gate.hard is False
    assert gate.value is not None and gate.value < 0.05


def test_a_planted_foot_that_slides_is_flagged() -> None:
    gate = _gate(_gait(_base(), slide_m_s=1.0))
    assert gate.passed is False and gate.hard is False
    assert gate.value is not None and gate.value > 0.4
    assert gate.t_first_s is not None and gate.t_first_s >= 0


def test_a_slower_slide_than_the_threshold_is_not_flagged() -> None:
    assert _gate(_gait(_base(), slide_m_s=0.3)).passed is True


def test_the_gate_is_not_evaluated_without_the_toe_columns() -> None:
    gate = _gate(_base())
    assert gate.passed is None and gate.hard is False and gate.value is None


def test_the_capsule_floor_columns_stand_in_for_a_missing_toe_floor() -> None:
    with_toe_floor = _gate(_gait(_base()))
    without = _gate(_gait(_base(), floor_columns=False))
    assert without.passed is with_toe_floor.passed
    assert without.value == with_toe_floor.value


def test_the_floor_under_the_toe_is_what_the_height_is_measured_from() -> None:
    """On a rising floor (a ramp edge) the capsule-middle floor and the toe floor differ; the toe floor wins."""
    tel = _gait(_base())
    rows = [dict(r) for r in tel.rows]
    for row in rows:
        # the floor under the toe climbs with the foot, so its height above the floor stays at rest
        row["toe_floor_l_y"] = row["toe_l_y"] - REST
        row["toe_floor_r_y"] = row["toe_r_y"] - REST
    flat = _gate(Telemetry(tuple(rows)))
    # every step is then "within 0.05 m of the rest height": a clean gait now counts its fast swings
    assert flat.value is not None and flat.value > 0.5


def test_the_toe_columns_are_part_of_the_telemetry_contract() -> None:
    assert set(TOE_COLUMNS) <= set(COLUMNS) and "anim_speed" in COLUMNS
    header = ",".join(("t", "speed_m_s", *TOE_COLUMNS, "anim_speed"))
    parsed = parse_rows([header, "0.0,1.2,1,0.02,0,1,0.02,0,0,0,1.2"])
    assert parsed.rows[0]["toe_l_x"] == 1.0 and parsed.rows[0]["anim_speed"] == 1.2
    with pytest.raises(ValueError, match="unknown telemetry columns"):
        parse_rows(["t,toe_nose_x", "0.0,1.0"])


def test_old_recordings_without_the_new_columns_still_parse() -> None:
    parsed = parse_rows(["t,foot_l_y,floor_l_y", "0.0,0.0,0.0"])
    assert parsed.rows[0].get("toe_l_x") is None
