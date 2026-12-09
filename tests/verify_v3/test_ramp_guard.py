"""A bridge deck at ground level has no approach ramp (the builder's own rule), not a zero division.

``SceneBuilderV3.AddBridgeRamp`` returns without a ramp when ``rise < 1e-3`` (``rise`` is the deck
end's top height).  The Python mirror (DEC-118, ``ramp_boxes``) divided by the ramp length, which is
zero for a deck whose top is at y = 0 (``deck_top_y_m`` 0 is allowed by the contract), so
``_step_proximity`` raised ``ZeroDivisionError`` and the cell was a verifier crash.  The mirror now
builds no ramp under the same threshold; a deck at 0.10 m (the factories' height) gets the same two
ramps as before.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from scenelab.verify_v3.humanoid import HumanoidAudit, HumanoidStep
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    _step_proximity,
    verify_predicates,
)
from scenelab.verify_v3.rotations import Rotations
from scenelab.verify_v3.support_proximity import Box, ramp_boxes
from scenelab.verify_v3.telemetry import ActorSample, Telemetry

ROOT = Path(__file__).resolve().parents[2]
IDENTITY = (0.0, 0.0, 0.0, 1.0)
DECK_THICKNESS_M = 0.1


def _public_truth(task_id: str) -> dict[str, Any]:
    document = json.loads((ROOT / "benchmarks" / "stage31" / "C.json").read_text(encoding="utf-8"))
    tasks = document["tasks"] if isinstance(document, dict) else document
    return next(task["truth"] for task in tasks if task["task_id"] == task_id)


def _deck(top: float, *, slope_deg: float = 0.0) -> dict[str, Any]:
    """A cap 6 bridge deck (1.2 m wide, 12 m long, 0.1 m thick) whose top face is at ``top``."""
    return {
        "id": "hazard_1",
        "collection": "hazards",
        "role": "bridge",
        "collider_type": "BoxCollider",
        "collider_size_m": [1.2, DECK_THICKNESS_M, 12.0],
        "initial_position": [0.0, top - DECK_THICKNESS_M / 2, 23.0],
        "initial_yaw_deg": 0.0,
        "mass_kg": 0.0,
        "parts": [{"rotation_xyzw": [0, 0, 0, 1], "offset_m": [0, 0, 0]}],
    }


def _manifest(top: float, *, slope_deg: float = 0.0) -> dict[str, Any]:
    return {
        "bodies": [
            _deck(top),
            {
                "id": "humanoid",
                "collection": "actors",
                "role": "robot",
                "parts": [
                    {
                        "part_id": f"foot_{side}",
                        "collider_type": "BoxCollider",
                        "offset_m": [0.0, -0.0375, 0.045],
                        "size_m": [0.19, 0.075, 0.28],
                    }
                    for side in ("l", "r")
                ],
            },
        ],
        "as_built": {
            "hazards": [
                {"id": "bridge:hazard_1", "kind": "bridge", "slope_deg": slope_deg},
            ]
        },
    }


def _ramps(top: float) -> list[Box]:
    return ramp_boxes(_manifest(top), slope_deg=8.0, thickness_m=0.06)


# ---- the geometry ---------------------------------------------------------------------------


def test_a_deck_at_ground_level_gets_no_ramp_and_no_exception() -> None:
    assert _ramps(0.0) == []


def test_a_deck_below_ground_level_gets_no_ramp() -> None:
    assert _ramps(-0.02) == []


def test_a_deck_at_the_factories_height_keeps_its_two_ramps_exactly() -> None:
    # captured from stage31-rc2 (before the guard) with repr(): the boxes must not move by one bit
    near, far = _ramps(0.1)
    assert near == Box(
        center=(0.0, 0.020291957937752892, 16.648406706909594),
        half=(0.6, 0.03, 0.35926482671638593),
        kind="ramp",
        rot=(
            (1.0000000000000002, -0.0, 0.0),
            (0.0, 0.9902680687415704, 0.13917310096006547),
            (-0.0, -0.13917310096006547, 0.9902680687415704),
        ),
        slope_sin=0.13917310096006544,
    )
    assert far == Box(
        center=(0.0, 0.020291957937752892, 29.351593293090406),
        half=(0.6, 0.03, 0.35926482671638593),
        kind="ramp",
        rot=(
            (-1.0000000000000002, 0.0, -0.0),
            (0.0, 0.9902680687415704, 0.13917310096006547),
            (0.0, 0.13917310096006547, -0.9902680687415704),
        ),
        slope_sin=0.13917310096006544,
    )


def test_the_builders_threshold_is_exact_a_rise_at_one_millimetre_still_gets_ramps() -> None:
    # the builder's test is `rise < 1e-3f`: 0.001 is not below it
    assert len(_ramps(0.001)) == 2


def test_a_rise_just_below_the_threshold_gets_none() -> None:
    assert _ramps(0.0009999) == []


def test_a_rise_just_above_the_threshold_gets_two_finite_ramps() -> None:
    boxes = _ramps(0.0010001)
    assert len(boxes) == 2
    for box in boxes:
        assert all(math.isfinite(value) for value in (*box.center, *box.half))
        assert box.slope_sin == pytest.approx(math.sin(math.radians(8.0)))


def test_a_sloped_deck_still_gets_no_ramp_record() -> None:
    manifest = _manifest(0.1, slope_deg=20.0)
    assert ramp_boxes(manifest, slope_deg=8.0, thickness_m=0.06) == []


# ---- the verifier end to end ----------------------------------------------------------------

STEP_S = 0.005
STEPS = 8


def _humanoid() -> HumanoidAudit:
    weight_ns = 78.4 * 9.81 * STEP_S
    return HumanoidAudit(
        tuple(
            HumanoidStep(
                t=round(STEP_S * (index + 1), 6),
                dt=STEP_S,
                speed_m_s=0.5,
                allowed_speed_m_s=1.0,
                stabiliser_nm=1.0,
                distance_m=0.0,
                tilt_deg=0.0,
                vy=0.0,
                momentum_ns=(0.0, 0.0, 0.0),
                contact_impulse_ns=(0.0, weight_ns, 0.0),
                stabiliser_force_n=(0.0, 0.0, 0.0),
            )
            for index in range(STEPS)
        )
    )


def _telemetry_and_rotations() -> tuple[Telemetry, Rotations]:
    samples = tuple(
        ActorSample(
            frame=frame,
            t=round(STEP_S * frame, 6),
            actor_id="humanoid",
            part_id=f"foot_{side}",
            role="robot",
            # the soles rest on the ground in front of the deck
            pose=(0.1 if side == "l" else -0.1, 0.075, 5.0),
            velocity=(0.0, 0.0, 0.0),
            angular_velocity=(0.0, 0.0, 0.0),
            state="walk",
        )
        for frame in range(STEPS + 1)
        for side in ("l", "r")
    )
    rotations = Rotations(
        by_part={
            ("humanoid", f"foot_{side}"): {
                frame: (round(STEP_S * frame, 6), IDENTITY) for frame in range(STEPS + 1)
            }
            for side in ("l", "r")
        }
    )
    return Telemetry(samples=samples, by_actor={"humanoid": samples}, episode_samples=()), rotations


def _inputs(top: float) -> PredicateInputs:
    telemetry, rotations = _telemetry_and_rotations()
    return PredicateInputs(
        task_id="s31-c6",
        capability=6,
        truth=_public_truth("s31-c6"),
        metrics={},
        telemetry=telemetry,
        humanoid=_humanoid(),
        scene={"actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}]},
        build_manifest=_manifest(top),
        humanoid_manifest={"mass_kg": 78.4, "friction_mu_max": 1.0},
        humanoid_summary={"add_force_calls": 0, "stabiliser_max_nm": 1.0},
        rotations=rotations,
    )


def test_step_proximity_runs_on_a_ground_level_deck() -> None:
    proximity = _step_proximity(_inputs(0.0))
    assert proximity is not None
    # no sloped surface was built, so the record carries no slope flags (the audit reads that as none)
    assert proximity.slope_sin == ()
    assert len(proximity.support) == STEPS


def test_step_proximity_on_the_factories_deck_still_builds_the_ramps() -> None:
    assert _step_proximity(_inputs(0.1)) is not None
    ramps = _ramps(0.1)
    assert [box.kind for box in ramps] == ["ramp", "ramp"]


def test_verify_predicates_runs_on_a_ground_level_deck() -> None:
    result = verify_predicates(_inputs(0.0))
    assert result.error is None
    assert result.metrics["momentum_proximity_available"] == 1.0
    assert "momentum_balance" in result.predicates


def test_a_foot_on_the_approach_ramp_reads_the_slope_only_with_a_raised_deck() -> None:
    # the sole's lowest point at the near ramp's mid-run top surface: y = 0.05, z = 16.64
    def slope_at_ramp(top: float) -> float:
        inputs = _inputs(top)
        telemetry, rotations = _telemetry_and_rotations()
        samples = tuple(
            ActorSample(
                frame=sample.frame,
                t=sample.t,
                actor_id=sample.actor_id,
                part_id=sample.part_id,
                role=sample.role,
                pose=(sample.pose[0], 0.05 + 0.075, 16.64 - 0.045),
                velocity=sample.velocity,
                angular_velocity=sample.angular_velocity,
                state=sample.state,
            )
            for sample in telemetry.samples
        )
        moved = PredicateInputs(
            **{
                **inputs.__dict__,
                "telemetry": Telemetry(
                    samples=samples, by_actor={"humanoid": samples}, episode_samples=()
                ),
                "rotations": rotations,
            }
        )
        proximity = _step_proximity(moved)
        assert proximity is not None
        return max(proximity.slope_sin, default=0.0)

    assert slope_at_ramp(0.1) == pytest.approx(math.sin(math.radians(8.0)))
    assert slope_at_ramp(0.0) == 0.0
