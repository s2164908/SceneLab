from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from scenelab.verify_v3.humanoid import GRAVITY, HumanoidAudit, HumanoidStep

# built around the pre-RC1 momentum bounds and the 9-step window (conftest.pre_rc1_momentum)
pytestmark = pytest.mark.usefixtures("pre_rc1_momentum")

MASS = 78.4
DT = 0.005


def _audit(deficit_per_step: float, side: float | None, *, steps: int = 60) -> HumanoidAudit:
    """Standing 4 s; for ``steps`` steps mid-run the ground carries ``deficit_per_step`` N s less
    than the weight (a pad pressing a box on a shelf: the shelf takes part of the arm's load
    through friction that Unity does not report)."""
    rows = []
    for index in range(800):
        squeeze = 400 <= index < 400 + steps
        rows.append(
            HumanoidStep(
                t=round(DT * (index + 1), 6),
                dt=DT,
                speed_m_s=0.0,
                allowed_speed_m_s=1.0,
                stabiliser_nm=1.0,
                distance_m=0.0,
                tilt_deg=0.0,
                vy=0.0,
                momentum_ns=(0.0, 0.0, 0.0),
                contact_impulse_ns=(
                    0.0,
                    MASS * GRAVITY * DT - (deficit_per_step if squeeze else 0.0),
                    0.0,
                ),
                stabiliser_force_n=(0.0, 0.0, 0.0),
                side_contact_normal_ns=None if side is None else (side if squeeze else 0.0),
            )
        )
    return HumanoidAudit(tuple(rows))


def test_a_squeeze_against_a_static_body_fails_without_the_side_load_and_passes_with_it() -> None:
    # 12 N less ground force for 0.3 s: 3.6 N s against the 2.0 limit (seed 22 read 3.87).
    deficit = 12.0 * DT
    without = _audit(deficit, None).momentum_balance(MASS)
    with_load = _audit(deficit, 0.2).momentum_balance(MASS)  # 40 N of squeeze, mu 1 allows 40 N
    assert without.cumulative_vertical > 2.0 and not without.passed
    assert with_load.passed


def test_a_hidden_force_larger_than_the_friction_the_squeeze_allows_still_fails() -> None:
    # 100 N missing from the ground for 0.3 s, but the squeeze only allows 40 N of friction
    result = _audit(100.0 * DT, 0.2).momentum_balance(MASS)
    assert not result.passed


def test_the_side_load_allowance_scales_with_the_friction_coefficient() -> None:
    deficit = 12.0 * DT
    assert not _audit(deficit, 0.2).momentum_balance(MASS, mu=0.1).passed
    assert _audit(deficit, 0.2).momentum_balance(MASS, mu=1.0).passed


def test_the_column_round_trips_through_the_parser(tmp_path: Path) -> None:
    audit = _audit(0.0, 0.1, steps=5)
    lines = []
    for step in audit.steps:
        row = {
            "t": step.t,
            "dt": step.dt,
            "speed_m_s": step.speed_m_s,
            "allowed_speed_m_s": step.allowed_speed_m_s,
            "stabiliser_nm": step.stabiliser_nm,
            "distance_m": step.distance_m,
            "tilt_deg": step.tilt_deg,
            "vy": step.vy,
            "momentum_ns": list(step.momentum_ns),
            "contact_impulse_ns": list(step.contact_impulse_ns),
            "side_contact_normal_ns": step.side_contact_normal_ns,
            "stabiliser_force_n": list(step.stabiliser_force_n),
        }
        lines.append(json.dumps(row))
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    parsed = HumanoidAudit.parse(path)
    assert [step.side_contact_normal_ns for step in parsed.steps[400:405]] == [0.1] * 5
    assert dataclasses.replace(parsed.steps[0]).side_contact_normal_ns == 0.0


def test_the_allowance_actually_used_is_reported_per_run() -> None:
    # 60 steps with a 12 N ground deficit (0.06 N s) under a 40 N squeeze (0.2 N s of load):
    # the whole deficit is explained by friction, so the allowance used is the deficit.
    balance = _audit(12.0 * DT, 0.2).momentum_balance(MASS)
    assert balance.allowance_steps == 60
    assert abs(balance.allowance_total_ns - 60 * 12.0 * DT) < 1e-6
    assert abs(balance.allowance_peak_n - 12.0) < 1e-6
    # a squeeze with no unexplained residual uses no allowance
    unused = _audit(0.0, 0.2).momentum_balance(MASS)
    assert (unused.allowance_total_ns, unused.allowance_steps) == (0.0, 0)
    # a hidden force above the allowance uses all of it (40 N here) and still fails
    hidden = _audit(100.0 * DT, 0.2).momentum_balance(MASS)
    assert abs(hidden.allowance_peak_n - 40.0) < 1e-6
    assert not hidden.passed


def test_the_verdict_metrics_carry_the_allowance(tmp_path: Path) -> None:
    from scenelab.verify_v3.contacts import ContactStream
    from scenelab.verify_v3.predicates import PredicateInputs, verify_predicates

    result = verify_predicates(
        PredicateInputs(
            task_id="c4",
            capability=3,
            truth={},
            metrics={},
            humanoid=_audit(12.0 * DT, 0.2),
            contacts=ContactStream(11, ()),
            scene={"stabiliser": {"bound_nm": 100.0}, "actors": []},
            humanoid_manifest={"mass_kg": MASS},
            humanoid_summary={"add_force_calls": 0, "stabiliser_max_nm": 12.0},
        )
    )
    assert result.metrics["momentum_vertical_allowance_steps"] == 60.0
    assert abs(result.metrics["momentum_vertical_allowance_peak_n"] - 12.0) < 1e-6
    assert result.metrics["momentum_vertical_allowance_total_ns"] > 0
