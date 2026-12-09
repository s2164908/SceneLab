"""Two gate values corrected on 22 Oct after the perturbed re-validation (HANDOFF §7).

LPI (``H.dyn_light_pose``) reports the worst normalised excess, max(moved / 0.01 m, turned / 0.5
degrees), against 1.0 as a ratio; its verdict rule is unchanged.  ``H.static_penetration`` reads the
larger of the built scene's box overlap before any physics step (the pre-check's rule (1), robots at
the episode's effective spawn) and the pre-roll's measured depth."""

from __future__ import annotations

import dataclasses
import math
import random
import uuid
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import PlanarPose
from scenelab.contracts.v2.episode import EPISODE_V2_SHA256, EpisodeInputsV2, RobotPerturbation
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.precheck import deepest_overlap, precheck_errors
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.ma_roles import metric_vector
from scenelab.verify_v2.obligations import angle_deg, forward
from scenelab.verify_v2.registry import DYNAMIC
from scenelab.verify_v2.telemetry import Telemetry
from scenelab.verify_v2.traces import EpisodeTrace, LightSample
from scenelab.verify_v2.verifier import light_pose_extent, verify_episode
from tests.verify_v2.test_dm_verifier import OK_BUILD, family, verify, with_rows
from tests.verify_v2.trace_support import kinematic_telemetry, kinematic_trace

LAMP = "lamp_hall"


# --- LPI --------------------------------------------------------------------------------------------
def test_the_registry_entry_keeps_metres_and_degrees() -> None:
    """The C# lighting test (``TestProfiles.Threshold``) and the lint suite's L-sim read these."""
    lpi = next(g for g in DYNAMIC if g.gate == "H.dyn_light_pose")
    assert (lpi.threshold, lpi.unit, lpi.params) == (0.01, "m", {"max_deg": 0.5})


def _sun_on_the_robot() -> tuple[SceneSpec, GoalSpec, Catalogue]:
    spec, goal, cat = family("apartment")
    doc = spec.model_dump(mode="json")
    doc["lighting"]["sun"]["attach_to"] = "jackal_0"
    return SceneSpec.model_validate(doc), goal, cat


def test_a_turning_sun_reads_its_turn_as_a_ratio() -> None:
    """D3: the sun's displacement is 0 by design, so the value in metres read 0 on the seeded root,
    inside the clean control's [0, 0] band.  The ratio carries the turn."""
    d3, goal, cat = _sun_on_the_robot()
    trace = kinematic_trace(d3, cat)
    worst_m, worst_deg = light_pose_extent(goal, trace)["sun"]  # type: ignore[misc]
    assert worst_m == 0.0 and worst_deg > 0.5
    g = verify(d3, goal, cat, trace=trace)["H.dyn_light_pose"]
    assert g.passed is False and g.subject_ids == ["sun"]
    assert (g.threshold, g.unit) == (1.0, "ratio")
    assert g.value == pytest.approx(worst_deg / 0.5, abs=1e-6) and g.value > 1.0
    assert g.soft_margin == pytest.approx(max(-1.0, 1.0 - g.value))


def test_a_still_sun_reads_zero_with_a_full_margin() -> None:
    spec, goal, cat = family("apartment")
    g = verify(spec, goal, cat)["H.dyn_light_pose"]
    assert g.passed is True and g.value == 0.0
    assert (g.threshold, g.unit, g.soft_margin) == (1.0, "ratio", 1.0)


def _lamp_goal(goal: GoalSpec) -> GoalSpec:
    doc = goal.model_dump(mode="json")
    doc["dynamic_requirements"].append({"kind": "light_fixed", "light_ids": [LAMP]})
    return GoalSpec.model_validate(doc)


def _lamp_moving(trace: EpisodeTrace, steps: list[tuple[float, float]]) -> EpisodeTrace:
    """The lamp's episode samples replaced: the i-th sample (t >= 0) shifted by ``steps[i][0]``
    metres along x and turned ``steps[i][1]`` degrees of yaw from its first sample."""
    lamp = sorted((s for s in trace.lights if s.light_id == LAMP and s.t >= 0), key=lambda s: s.t)
    moved: dict[float, LightSample] = {}
    for s, (dx, dyaw) in zip(lamp, steps, strict=False):
        moved[s.t] = LightSample.model_validate(
            {
                **s.model_dump(),
                "position": {**s.position.model_dump(), "x": s.position.x + dx},
                "yaw_deg": ((s.yaw_deg + dyaw + 180.0) % 360.0) - 180.0,
            }
        )
    lights = tuple(
        moved.get(s.t, s) if s.light_id == LAMP and s.t >= 0 else s for s in trace.lights
    )
    return dataclasses.replace(trace, lights=lights)


def test_a_lamp_reads_its_larger_excess_and_passes_under_both_limits() -> None:
    spec, goal, cat = family("apartment")
    goal = _lamp_goal(goal)
    n = sum(1 for s in kinematic_trace(spec, cat).lights if s.light_id == LAMP and s.t >= 0)
    trace = _lamp_moving(kinematic_trace(spec, cat), [(0.0, 0.0)] + [(0.004, 0.3)] * (n - 1))
    worst_m, worst_deg = light_pose_extent(goal, trace)[LAMP]  # type: ignore[misc]
    assert worst_m == pytest.approx(0.004)
    g = verify(spec, goal, cat, trace=trace)["H.dyn_light_pose"]
    assert g.passed is True
    assert g.value == pytest.approx(max(worst_m / 0.01, worst_deg / 0.5), abs=1e-6)
    assert g.value == pytest.approx(worst_deg / 0.5, abs=1e-6)  # the turn is the larger excess here


def _old_lpi(trace: EpisodeTrace) -> tuple[bool, float | None]:
    """The verdict rule before 22 Oct, restated: lights in id order, the first sample that moved
    >= 0.01 m or turned >= 0.5 degrees from its light's first episode sample (the sun's position
    never counts) fails the gate and gives ``t_first``."""
    first: float | None = None
    for lid in sorted({"sun", LAMP}):
        samples = sorted(
            (s for s in trace.lights if s.light_id == lid and s.t >= 0), key=lambda s: s.t
        )
        p0 = samples[0].position
        f0 = forward(samples[0].yaw_deg, samples[0].pitch_deg)
        for s in samples[1:]:
            moved = (
                0.0
                if lid == "sun"
                else math.dist((s.position.x, s.position.y, s.position.z), (p0.x, p0.y, p0.z))
            )
            turned = angle_deg(f0, forward(s.yaw_deg, s.pitch_deg))
            if first is None and (moved >= 0.01 or turned >= 0.5):
                first = s.t
    return first is None, first


def test_the_verdict_rule_is_unchanged_on_random_lamp_motion() -> None:
    """Around both limits, the verdict and the first failing time equal the old rule's."""
    spec, goal, cat = family("apartment")
    goal = _lamp_goal(goal)
    base = kinematic_trace(spec, cat)
    n = sum(1 for s in base.lights if s.light_id == LAMP and s.t >= 0)
    rng = random.Random(22)
    flips = {True: 0, False: 0}
    for _ in range(60):
        scale_m, scale_deg = rng.uniform(0.0, 0.012), rng.uniform(0.0, 0.6)
        steps = [(0.0, 0.0)] + [
            (rng.uniform(-scale_m, scale_m), rng.uniform(-scale_deg, scale_deg))
            for _ in range(n - 1)
        ]
        trace = _lamp_moving(base, steps)
        g = verify(spec, goal, cat, trace=trace)["H.dyn_light_pose"]
        passed, first = _old_lpi(trace)
        assert (g.passed, g.t_first_s) == (passed, first)
        flips[passed] += 1
    assert flips[True] and flips[False]  # both outcomes were exercised


@pytest.mark.parametrize(("dx", "passes"), [(0.0099, True), (0.01, False)])
def test_the_displacement_limit_is_exclusive_as_before(dx: float, passes: bool) -> None:
    spec, goal, cat = family("apartment")
    goal = _lamp_goal(goal)
    base = kinematic_trace(spec, cat)
    n = sum(1 for s in base.lights if s.light_id == LAMP and s.t >= 0)
    trace = _lamp_moving(base, [(0.0, 0.0)] + [(dx, 0.0)] * (n - 1))
    assert verify(spec, goal, cat, trace=trace)["H.dyn_light_pose"].passed is passes


def test_the_ranker_sees_lpi_as_a_ratio_with_its_unit() -> None:
    """PR #110's metric vector carries value, unit and soft margin; MA-verdict sees the verdict only."""
    d3, goal, cat = _sun_on_the_robot()
    report = verify(d3, goal, cat)["report"]
    rows = {r["gate"]: r for r in metric_vector(report, "MA")["gates"]}
    lpi = rows["H.dyn_light_pose"]
    assert lpi["unit"] == "ratio" and lpi["value"] > 1.0 and lpi["soft_margin"] == -1.0
    assert lpi["passed"] is False and "threshold" not in lpi
    verdict_only = {r["gate"]: r for r in metric_vector(report, "MA-verdict")["gates"]}
    assert set(verdict_only["H.dyn_light_pose"]) == {"gate", "kind", "hard", "passed"}


# --- H.static_penetration ---------------------------------------------------------------------------
# The yard's humanoid (footprint 0.50 m across x, 0.30 m along z at yaw 0) beside the parked car (x from
# 5.6 m, z from 0.4 to 4.6 m, 1.5 m high): a spawn at x = CAR_FACE - 0.25 + depth overlaps it by depth.
CAR_FACE = 5.6


def _yard_with_spawn(x: float) -> tuple[SceneSpec, GoalSpec, Catalogue]:
    spec, goal, cat = family("street_yard")
    doc = spec.model_dump(mode="json")
    doc["robots"]["hum_0"]["spawn"]["position"].update(x=x, z=2.5)
    doc["robots"]["hum_0"]["spawn"]["yaw_deg"] = 0.0
    return SceneSpec.model_validate(doc), goal, cat


def _static(
    spec: SceneSpec,
    goal: GoalSpec,
    cat: Catalogue,
    *,
    tel: Telemetry | None = None,
    inputs: EpisodeInputsV2 | None = None,
) -> Any:
    report = verify_episode(
        profile=goal.test_profile,
        spec=spec,
        goal=goal,
        catalogue=cat,
        trace=kinematic_trace(spec, cat),
        telemetry={"hum_0": tel or kinematic_telemetry(spec, cat)},
        build=OK_BUILD,
        candidate_id=uuid.uuid4(),
        episode_seed=11,
        worker_seconds=110.0,
        episode_inputs=inputs,
    )
    return next(r for r in report.results if r.gate == "H.static_penetration")


def _inputs(spec: SceneSpec, lateral_m: float) -> EpisodeInputsV2:
    """A DVC seed's inputs moving hum_0 ``lateral_m`` along its local +x (yaw 0: world +x)."""
    p = spec.robots["hum_0"].spawn.position
    return EpisodeInputsV2(
        protocol_sha256=EPISODE_V2_SHA256,
        spec_sha256=spec.sha256(),
        seed=11,
        seed_set="dvc",
        robots={
            "hum_0": RobotPerturbation(
                lateral_m=lateral_m,
                yaw_deg=0.0,
                effective_spawn=PlanarPose.model_validate(
                    {"position": {"x": p.x + lateral_m, "y": p.y, "z": p.z}, "yaw_deg": 0.0}
                ),
            )
        },
        light_gain=1.0,
        mover_time_offsets_s={},
        controller="reference",
        heldout_camera=False,
    )


def test_deepest_overlap_is_the_precheck_rule_as_a_measure() -> None:
    spec, _, cat = _yard_with_spawn(CAR_FACE - 0.25 + 0.2)
    depth, pair = deepest_overlap(spec, cat)
    assert depth == pytest.approx(0.2) and pair == ("car_01", "hum_0")
    assert any(e.code == "overlap" for e in precheck_errors(spec, cat))  # the same rule refuses it
    clean, _, cat = family("street_yard")
    assert deepest_overlap(clean, cat) == (0.0, None)


def test_a_seeded_spawn_overlap_fails_even_when_physics_resolved_it_before_the_first_row() -> None:
    """CAL3 on the perturbed seeds: the first pre-roll row follows a physics step that had already
    pushed the robot out (17.6 mm left of 0.26 m on seed 11).  The built overlap is read whatever the
    first step does."""
    spec, goal, cat = _yard_with_spawn(CAR_FACE - 0.25 + 0.26)
    resolved = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: (
            r.update(robot_max_pen_m=0.004 if r["t"] == -2.0 else 0.0) if r["t"] < 0 else None
        ),
    )
    g = _static(spec, goal, cat, tel=resolved)
    assert g.passed is False and g.value == pytest.approx(0.26)


def test_a_perturbed_spawn_that_creates_a_small_overlap_fails() -> None:
    """The spec's spawn stands 5 mm clear of the car; the seed's lateral jitter (DVC: up to 0.05 m)
    moves it 30 mm into it, 25 mm deep.  Read at the spec's spawn the same scene passes."""
    spec, goal, cat = _yard_with_spawn(CAR_FACE - 0.25 - 0.005)
    assert _static(spec, goal, cat).passed is True
    g = _static(spec, goal, cat, inputs=_inputs(spec, 0.03))
    assert g.passed is False and g.value == pytest.approx(0.025)


def test_a_clean_tight_spawn_just_under_the_limit_passes() -> None:
    spec, goal, cat = _yard_with_spawn(CAR_FACE - 0.25 + 0.009)
    g = _static(spec, goal, cat, inputs=_inputs(spec, 0.0))
    assert g.passed is True and g.value == pytest.approx(0.009)


def test_a_prop_settling_into_something_is_still_caught_by_the_measured_part() -> None:
    spec, goal, cat = family("street_yard")
    assert deepest_overlap(spec, cat) == (0.0, None)
    sunk = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(prop_max_pen_m=0.03) if -1.0 <= r["t"] < 0 else None,
    )
    g = _static(spec, goal, cat, tel=sunk)
    assert g.passed is False and g.value == pytest.approx(0.03)


def test_the_gate_is_scene_wide_and_needs_telemetry() -> None:
    spec, goal, cat = family("street_yard")
    report = verify_episode(
        profile=goal.test_profile,
        spec=spec,
        goal=goal,
        catalogue=cat,
        trace=kinematic_trace(spec, cat),
        telemetry={},
        build=OK_BUILD,
        candidate_id=uuid.uuid4(),
        episode_seed=0,
        worker_seconds=1.0,
    )
    g = next(r for r in report.results if r.gate == "H.static_penetration")
    assert g.passed is False and g.value is None
