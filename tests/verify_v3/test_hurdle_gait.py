"""Capability 3 as the plan words it: speed before take-off, fall window, fall definition."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.hurdle import evaluate_hurdle_gait
from scenelab.verify_v3.predicates import PredicateInputs, verify_predicates
from scenelab.verify_v3.telemetry import Telemetry

HURDLE_Z = 12.0
RUN = 3.4
CROSS_T = 3.2  # the pelvis reaches the hurdle
TAKE_OFF = 3.0
LANDING = 3.4
EPISODE_S = 8.0
HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"


def _speed(t: float) -> float:
    return RUN


def _audit(
    tmp: Path, *, speed=_speed, tilt=lambda t: 1.0, seconds: float = EPISODE_S
) -> HumanoidAudit:
    rows = []
    for k in range(1, int(seconds / 0.005) + 1):
        t = round(k * 0.005, 3)
        rows.append(
            {
                "t": t,
                "dt": 0.005,
                "speed_m_s": speed(t),
                "allowed_speed_m_s": 3.4,
                "stabiliser_nm": 20.0,
                "distance_m": RUN * t,
                "tilt_deg": tilt(t),
                "vy": 0.0,
            }
        )
    path = tmp / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return HumanoidAudit.parse(path)


def _telemetry(
    tmp: Path, crossings: dict[str, float | None] | None = None, seconds: float = EPISODE_S
) -> Telemetry:
    """Pelvis and both feet moving at RUN; each foot reaches the hurdle's z at its crossing time
    (None: it stays behind the hurdle)."""
    crossings = crossings or {"pelvis": CROSS_T, "foot_l": CROSS_T - 0.05, "foot_r": CROSS_T + 0.05}
    lines = [HEADER]
    for frame, k in enumerate(range(1, int(seconds / 0.02) + 1), start=1):
        t = round(k * 0.02, 2)
        for part, when in crossings.items():
            z = HURDLE_Z + RUN * (t - when) if when is not None else HURDLE_Z - 5.0
            vz = RUN if when is not None else 0.0
            lines.append(
                f"{frame},{t},humanoid,{part},dynamic_actor,0,0.9,{z},0,0,{vz},0,0,0,active"
            )
    path = tmp / "actors.csv"
    path.write_text("\n".join(lines) + "\n")
    return Telemetry.parse(path)


def _stream(tmp: Path, rows: list[tuple[str, float, str, str]]) -> ContactStream:
    """rows: (event, t, humanoid part, other actor)."""
    out = [{"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}]
    for event, t, part, other in rows:
        out.append(
            {
                "type": "contact",
                "event": event,
                "t": t,
                "actor_a": other,
                "part_a": "pad",
                "actor_b": "humanoid",
                "part_b": part,
                "point": [0, 0, 0],
                "normal": [0, 1, 0],
                "impulse": 0.0,
                "relative_speed": 0.0,
                **({"at_start": True} if t == 0 and event == "begin" else {}),
            }
        )
    path = tmp / "contacts.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in out) + "\n")
    return ContactStream.parse(path)


def _run_contacts(extra: list[tuple[str, float, str, str]] | None = None, *, landing=LANDING):
    """Feet alternate on the ground until take-off at 3.0 s, fly, land at ``landing``."""
    rows = [("begin", 0.0, "foot_l", "ground"), ("begin", 0.0, "foot_r", "ground")]
    rows += [("end", 0.5, "foot_l", "ground"), ("begin", 0.7, "foot_l", "ground")]
    rows += [("end", 1.0, "foot_r", "ground"), ("begin", 1.2, "foot_r", "ground")]
    rows += [("end", 2.9, "foot_l", "ground"), ("end", TAKE_OFF, "foot_r", "ground")]
    if landing is not None:
        rows += [("begin", landing, "foot_l", "ground")]
    rows += extra or []
    return sorted(rows, key=lambda r: r[1])


def _gait(tmp: Path, contacts, *, speed=_speed, tilt=lambda t: 1.0):
    return evaluate_hurdle_gait(
        audit=_audit(tmp, speed=speed, tilt=tilt),
        stream=_stream(tmp, contacts),
        telemetry=_telemetry(tmp),
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )


def test_a_clean_crossing_has_take_off_landing_and_the_speed_before_take_off(
    tmp_path: Path,
) -> None:
    gait = _gait(tmp_path, _run_contacts())
    assert gait.crossing is not None
    assert gait.crossing.take_off_t == pytest.approx(TAKE_OFF)
    assert gait.crossing.landing_t == pytest.approx(LANDING)
    assert gait.crossing.lead_crossing_t < gait.crossing.trailing_crossing_t
    assert gait.speed_before_take_off_m_s == pytest.approx(RUN, abs=1e-6)
    assert gait.fell is False


def test_a_speed_peak_elsewhere_does_not_rescue_a_slow_run_up(tmp_path: Path) -> None:
    # 3.4 m/s early and again after landing, 2.5 m/s in the second before take-off.
    def speed(t: float) -> float:
        return 2.5 if TAKE_OFF - 1.0 <= t < TAKE_OFF else 3.6

    gait = _gait(tmp_path, _run_contacts(), speed=speed)
    assert gait.speed_before_take_off_m_s == pytest.approx(2.5, abs=1e-6)


def test_a_fall_at_landing_plus_2_5_s_is_outside_the_window(tmp_path: Path) -> None:
    gait = _gait(tmp_path, _run_contacts(), tilt=lambda t: 80.0 if t >= LANDING + 2.5 else 1.0)
    assert gait.fell is False


def test_a_fall_inside_the_window_fails(tmp_path: Path) -> None:
    gait = _gait(tmp_path, _run_contacts(), tilt=lambda t: 80.0 if t >= LANDING + 1.5 else 1.0)
    assert gait.fell is True and "tilt" in gait.fall_reasons


def test_a_fall_before_take_off_fails(tmp_path: Path) -> None:
    gait = _gait(tmp_path, _run_contacts(), tilt=lambda t: 80.0 if 1.0 <= t < 1.1 else 1.0)
    assert gait.fell is True


def test_a_knee_touching_the_ground_one_second_after_landing_fails(tmp_path: Path) -> None:
    contacts = _run_contacts([("begin", LANDING + 1.0, "shin_r", "ground")])
    gait = _gait(tmp_path, contacts)
    assert gait.fell is True
    assert any(reason.startswith("ground:shin_r") for reason in gait.fall_reasons)


def test_a_hand_or_foot_touching_the_ground_is_not_a_fall(tmp_path: Path) -> None:
    contacts = _run_contacts(
        [("begin", LANDING + 1.0, "hand_r", "ground"), ("begin", LANDING + 1.1, "foot_r", "ground")]
    )
    assert _gait(tmp_path, contacts).fell is False


def test_a_link_touch_after_the_window_is_not_counted(tmp_path: Path) -> None:
    contacts = _run_contacts([("begin", LANDING + 2.5, "shin_r", "ground")])
    assert _gait(tmp_path, contacts).fell is False


def test_a_missing_landing_fails_closed(tmp_path: Path) -> None:
    gait = _gait(tmp_path, _run_contacts(landing=None))
    assert gait.crossing is None
    assert gait.speed_before_take_off_m_s is None
    assert gait.fell is None  # undecided


def test_a_missing_landing_still_reports_a_tilt_fall(tmp_path: Path) -> None:
    gait = _gait(tmp_path, _run_contacts(landing=None), tilt=lambda t: 80.0 if t > 2.0 else 1.0)
    assert gait.crossing is None and gait.fell is True


def test_a_flight_reduces_to_the_start_and_end_of_the_flight(tmp_path: Path) -> None:
    gait = _gait(tmp_path, _run_contacts())
    assert gait.crossing is not None
    assert (gait.crossing.take_off_t, gait.crossing.landing_t) == (TAKE_OFF, LANDING)


def _stepping_contacts() -> list[tuple[str, float, str, str]]:
    """No flight: foot_l (lead) steps over and lands at 3.3 s while foot_r (trailing) is still on
    the ground until 3.4 s, then crosses and lands at 3.9 s."""
    rows = [("begin", 0.0, "foot_l", "ground"), ("begin", 0.0, "foot_r", "ground")]
    rows += [("end", 2.6, "foot_l", "ground"), ("begin", 3.3, "foot_l", "ground")]
    rows += [("end", 3.4, "foot_r", "ground"), ("begin", 3.9, "foot_r", "ground")]
    return sorted(rows, key=lambda r: r[1])


def test_a_stepping_crossing_has_a_take_off_and_a_landing_without_a_flight(tmp_path: Path) -> None:
    # foot_l crosses the plane at 3.0, foot_r at 3.6.
    telemetry = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": 3.0, "foot_r": 3.6})
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, _stepping_contacts()),
        telemetry=telemetry,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is not None
    assert gait.crossing.take_off_t == pytest.approx(3.4)  # trailing foot leaves the ground
    assert gait.crossing.landing_t == pytest.approx(3.3)  # lead foot lands beyond the hurdle
    assert gait.speed_before_take_off_m_s == pytest.approx(RUN, abs=1e-6)
    assert gait.fell is False


def test_a_stepping_fall_two_and_a_half_seconds_after_the_lead_foot_lands_is_outside(
    tmp_path: Path,
) -> None:
    telemetry = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": 3.0, "foot_r": 3.6})
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path, tilt=lambda t: 80.0 if t >= 3.3 + 2.5 else 1.0),
        stream=_stream(tmp_path, _stepping_contacts()),
        telemetry=telemetry,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.fell is False


def test_no_foot_crossing_the_plane_fails_closed(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": None, "foot_r": None})
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, _stepping_contacts()),
        telemetry=telemetry,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is None and gait.speed_before_take_off_m_s is None


def test_one_foot_crossing_leaves_no_take_off_and_fails_closed(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": 3.0, "foot_r": None})
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, _stepping_contacts()),
        telemetry=telemetry,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is None


def test_less_than_a_second_before_take_off_fails_closed(tmp_path: Path) -> None:
    contacts = [("begin", 0.0, "foot_l", "ground"), ("begin", 0.0, "foot_r", "ground")]
    contacts += [("end", 0.6, "foot_l", "ground"), ("end", 0.6, "foot_r", "ground")]
    contacts += [("begin", 1.0, "foot_l", "ground")]
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, contacts),
        telemetry=_telemetry(tmp_path, {"pelvis": 0.8, "foot_l": 0.75, "foot_r": 0.85}),
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is not None and gait.crossing.take_off_t == pytest.approx(0.6)
    assert gait.speed_before_take_off_m_s is None


def test_the_predicates_use_the_plan_definitions_and_the_truth_window(tmp_path: Path) -> None:
    def run(tilt, landing_s):
        return verify_predicates(
            PredicateInputs(
                task_id="c3",
                capability=3,
                truth={"tolerances": {"landing_s": landing_s}},
                metrics={},
                humanoid=_audit(tmp_path, tilt=tilt),
                contacts=_stream(tmp_path, _run_contacts()),
                telemetry=_telemetry(tmp_path),
                scene={
                    "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
                    "hazards": [
                        {
                            "kind": "hurdle",
                            "position": {"x": 0.0, "z": HURDLE_Z},
                            "height_m": 0.25,
                            "depth_m": 0.3,
                            "width_m": 4.0,
                        }
                    ],
                    "stabiliser": {"bound_nm": 80.0},
                },
            )
        )

    late = lambda t: 80.0 if t >= LANDING + 2.5 else 1.0  # noqa: E731
    assert run(late, 2.0).predicates["no_fall_after_landing"] is True
    assert run(late, 3.0).predicates["no_fall_after_landing"] is False  # the truth sets the window
    assert run(late, 2.0).predicates["pelvis_speed"] is True
    slow = verify_predicates(
        PredicateInputs(
            task_id="c3",
            capability=3,
            truth={},
            metrics={},
            humanoid=_audit(tmp_path),
            contacts=_stream(tmp_path, _run_contacts(landing=None)),
            telemetry=_telemetry(tmp_path),
            scene={"actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}]},
        )
    )
    assert (
        slow.predicates["no_fall_after_landing"] is False
        and slow.predicates["pelvis_speed"] is False
    )


def test_a_missing_landing_still_reports_a_link_on_the_ground_as_a_fall(tmp_path: Path) -> None:
    """Real bundle shape (a stepping gait that never gets over the hurdle and lies down)."""
    contacts = _run_contacts(landing=None, extra=[("begin", 15.0, "thigh_l", "ground")])
    gait = _gait(tmp_path, contacts)
    assert gait.crossing is None and gait.fell is True
    assert any(reason.startswith("ground:thigh_l") for reason in gait.fall_reasons)


def test_a_crawl_is_not_a_hurdle_crossing(tmp_path: Path) -> None:
    """Lane B's s13 bundle: the lead foot crosses at 4.98 s, the trailing foot at 23.08 s."""
    telemetry = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": 23.0, "foot_r": 3.0})
    contacts = _stepping_contacts()
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, contacts),
        telemetry=telemetry,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is None
    assert gait.speed_before_take_off_m_s is None


def test_a_careful_step_over_within_a_second_is_a_crossing(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": 3.0, "foot_r": 3.9})
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, _stepping_contacts()),
        telemetry=telemetry,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is not None
    too_slow = _telemetry(tmp_path, {"pelvis": 3.2, "foot_l": 3.0, "foot_r": 4.1})
    gait = evaluate_hurdle_gait(
        audit=_audit(tmp_path),
        stream=_stream(tmp_path, _stepping_contacts()),
        telemetry=too_slow,
        actor_id="humanoid",
        hurdle_z=HURDLE_Z,
    )
    assert gait.crossing is None


# --- the hurdle is found by what it is, not by its name ---------------------------------------


def _hurdle_inputs(tmp: Path, body_id: str, *, built: bool = True, actor_in_log: str | None = None):
    from scenelab.verify_v3.predicates import PredicateInputs

    rows = [("begin", 2.0, "foot_l", actor_in_log or body_id)]
    manifest = {"bodies": [{"collection": "hazards", "id": body_id, "role": "hurdle"}]}
    return PredicateInputs(
        task_id="c3",
        capability=3,
        truth={},
        metrics={},
        contacts=_stream(tmp, rows),
        scene={
            "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
            "hazards": [{"kind": "hurdle", "position": {"x": 0.0, "z": 12.0}, "height_m": 0.25}],
        },
        build_manifest=manifest if built else {"bodies": []},
    )


def test_a_hurdle_named_barrier_that_a_foot_touches_fails(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import _humanoid_hurdle_contact

    assert _humanoid_hurdle_contact(_hurdle_inputs(tmp_path, "barrier")) is True
    # the contact logger spells a hazard body "<role>:<id>"
    assert _humanoid_hurdle_contact(_hurdle_inputs(tmp_path, "bar_1", actor_in_log="hurdle:bar_1"))


def test_a_contact_with_something_else_is_not_a_hurdle_contact(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import _humanoid_hurdle_contact

    inputs = _hurdle_inputs(tmp_path, "barrier", actor_in_log="table")
    assert _humanoid_hurdle_contact(inputs) is False


def test_no_built_hurdle_fails_closed(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import _humanoid_hurdle_contact

    assert _humanoid_hurdle_contact(_hurdle_inputs(tmp_path, "barrier", built=False)) is None


def test_an_obstruction_with_any_name_is_found_by_the_hazard(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import PredicateInputs, _obstruction_contact

    stream = _stream(tmp_path, [("begin", 2.0, "chassis", "crate")])
    base = {
        "task_id": "c9",
        "capability": 9,
        "truth": {"tolerances": {"contact_impulse_ns": -1.0}},
        "metrics": {},
        "contacts": stream,
    }
    declared = {"hazards": [{"kind": "obstruction", "object_id": "crate"}]}
    assert _obstruction_contact(PredicateInputs(**base, scene=declared))
    assert not _obstruction_contact(PredicateInputs(**base, scene={"hazards": []}))


# --- DEC-83: a cap-3 episode may end at the landing window ------------------------------------


def _window_inputs(tmp: Path, *, seconds: float, reason: str, capability: int = 3):
    from scenelab.verify_v3.predicates import PredicateInputs

    return PredicateInputs(
        task_id="c3",
        capability=capability,
        truth={"tolerances": {"landing_s": 2.0}},
        metrics={},
        humanoid=_audit(tmp, seconds=seconds),
        contacts=_stream(tmp, _run_contacts()),
        telemetry=_telemetry(tmp, seconds=seconds),
        scene={
            "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
            "hazards": [{"kind": "hurdle", "position": {"x": 0.0, "z": HURDLE_Z}}],
        },
        build_manifest={"bodies": [{"collection": "hazards", "id": "hazard_0", "role": "hurdle"}]},
        episode_end_reason=reason,
    )


def test_a_clip_that_ends_2_5_s_after_the_landing_holds_the_whole_window(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import _hurdle_window_complete

    # landing at 3.4 s, window to 5.4 s: a clip to 5.9 s is complete, one to 5.0 s is not
    assert _hurdle_window_complete(_window_inputs(tmp_path, seconds=5.9, reason="landing_window"))
    assert not _hurdle_window_complete(
        _window_inputs(tmp_path, seconds=5.0, reason="landing_window")
    )


def test_landing_window_is_for_capability_3_only_and_other_reasons_are_refused(
    tmp_path: Path,
) -> None:
    from scenelab.verify_v3.predicates import _hurdle_window_complete

    assert _hurdle_window_complete(_window_inputs(tmp_path, seconds=8.0, reason="time_limit"))
    assert not _hurdle_window_complete(
        _window_inputs(tmp_path, seconds=5.9, reason="landing_window", capability=5)
    )
    assert not _hurdle_window_complete(_window_inputs(tmp_path, seconds=5.9, reason="nap"))


def test_a_landing_window_clip_without_a_landing_fails_closed(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import _hurdle_window_complete

    inputs = _window_inputs(tmp_path, seconds=5.9, reason="landing_window")
    inputs = type(inputs)(
        **{**inputs.__dict__, "contacts": _stream(tmp_path, _run_contacts(landing=None))}
    )
    assert not _hurdle_window_complete(inputs)


def test_the_shortened_clip_still_gets_the_plan_verdicts(tmp_path: Path) -> None:
    from scenelab.verify_v3.predicates import verify_predicates

    result = verify_predicates(_window_inputs(tmp_path, seconds=5.9, reason="landing_window"))
    assert result.predicates["episode_window_complete"] is True
    assert result.predicates["pelvis_speed"] is True
    assert result.predicates["no_fall_after_landing"] is True


def test_the_receipt_must_match_the_bytes(tmp_path: Path) -> None:
    from scenelab.verify_v3.episode_length import episode_length_failures

    telemetry = _telemetry(tmp_path, seconds=5.9)
    audit = _audit(tmp_path, seconds=5.9)
    frames = round(5.9 / 0.02)
    receipt = {"episode_frames": frames, "episode_physics_steps": frames * 4}
    assert (
        episode_length_failures(
            {**receipt, "episode_end_reason": "landing_window"}, telemetry, audit, capability=3
        )
        == []
    )
    # the default reason is time_limit: a 5.9 s clip is not the lock's 30 s
    assert episode_length_failures(receipt, telemetry, audit, capability=3) == [
        f"episode_frames:{frames}!=expected:1500"
    ]
    bad = episode_length_failures(
        {**receipt, "episode_frames": frames + 1}, telemetry, audit, capability=3
    )
    assert any(f.startswith("episode_frames:") for f in bad)
    short_audit = _audit(tmp_path, seconds=5.0)
    assert any(
        f.startswith("humanoid_steps:")
        for f in episode_length_failures(receipt, telemetry, short_audit, capability=3)
    )
    assert episode_length_failures(
        {**receipt, "episode_end_reason": "landing_window"}, telemetry, audit, capability=2
    ) == ["landing_window_for_capability_2"]
    assert episode_length_failures(
        {**receipt, "episode_end_reason": "whenever"}, telemetry, audit, capability=3
    ) == ["episode_end_reason:whenever"]
    assert episode_length_failures({}, telemetry, audit, capability=3) == ["episode_frames_missing"]
    assert episode_length_failures({}, telemetry, audit, capability=3, require_frames=False) == []


def test_a_time_limit_clip_must_be_the_locks_length_and_a_landing_window_clip_at_most_it(
    tmp_path: Path,
) -> None:
    from scenelab.verify_v3.episode_length import episode_length_failures

    def check(seconds: float, reason: str, capability: int = 3) -> list[str]:
        frames = round(seconds / 0.02)
        return episode_length_failures(
            {
                "episode_frames": frames,
                "episode_physics_steps": frames * 4,
                "episode_end_reason": reason,
            },
            _telemetry(tmp_path, seconds=seconds),
            _audit(tmp_path, seconds=seconds),
            capability=capability,
        )

    assert check(30.0, "time_limit") == []  # exactly the lock's 1500 frames
    short = check(29.0, "time_limit")  # one second short
    assert short == ["episode_frames:1450!=expected:1500"]
    assert check(29.0, "landing_window") == []  # an early end is allowed for cap 3
    assert check(30.0, "landing_window") == []
    assert check(30.0, "time_limit", capability=5) == []
    assert check(29.0, "time_limit", capability=5) == ["episode_frames:1450!=expected:1500"]
