"""The RC1 momentum bounds, the slope switch and the lookahead rule in the lock (31 Oct draft, DEC-132).

Each bound is ``max(2 x the largest honest value, floor)`` over the 36-bundle honest set of the FINAL gait (the RC0 re-count
cap 5/6 bundles, S1's cap6v9dv, S-DET rc0 cap 4/5/6; every predicate but ``momentum_balance`` passes, no fall), with the
slope allowance on (the tighter consistent pair); the lock values are rounded up.  S1's d6-1 s51/s52 crossings are the
binding cases: they pass the derived bounds through the production verifier, and a hidden push beyond each bound fails.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.humanoid import GRAVITY, HumanoidAudit, HumanoidStep

MASS = 78.4
DT = 0.005
WEIGHT_NS = MASS * GRAVITY * DT


def test_the_lock_holds_the_derived_bounds_and_the_geometric_rule() -> None:
    assert THRESHOLDS["momentum_epsilon_vertical_ns"] == 0.59
    assert THRESHOLDS["momentum_epsilon_horizontal_ns"] == 1.2
    assert THRESHOLDS["momentum_cumulative_vertical_ns"] == 6.05
    assert THRESHOLDS["momentum_cumulative_horizontal_ns"] == 357.9
    assert THRESHOLDS["momentum_lookahead_rule"] == "geometric"
    assert THRESHOLDS["momentum_slope_friction_allowance"] is True  # the tighter consistent pair


def test_each_bound_is_at_least_twice_its_honest_maximum() -> None:
    honest = {
        "momentum_epsilon_vertical_ns": 0.29494,
        "momentum_epsilon_horizontal_ns": 0.59759,
        "momentum_cumulative_vertical_ns": 3.02411,
        "momentum_cumulative_horizontal_ns": 178.90732,
    }
    for key, largest in honest.items():
        bound = THRESHOLDS[key]
        assert isinstance(bound, float)
        assert 2.0 * largest <= bound <= 2.0 * largest + 0.1 + 1e-9


def _stance(n: int) -> list[tuple[float, float]]:
    return [(WEIGHT_NS, 0.0)] * n


def _audit(plan: list[tuple[float, float]]) -> HumanoidAudit:
    steps = []
    py = 0.0
    for index, (j_y, hidden) in enumerate(plan):
        py += j_y - WEIGHT_NS + hidden
        steps.append(
            HumanoidStep(
                t=round(DT * (index + 1), 6),
                dt=DT,
                speed_m_s=0.5,
                allowed_speed_m_s=1.0,
                stabiliser_nm=1.0,
                distance_m=0.0,
                tilt_deg=0.0,
                vy=0.0,
                momentum_ns=(0.0, py, 0.0),
                contact_impulse_ns=(0.0, j_y, 0.0),
                stabiliser_force_n=(0.0, 0.0, 0.0),
            )
        )
    return HumanoidAudit(tuple(steps))


def test_a_vertical_push_just_under_the_bound_passes_and_just_over_fails() -> None:
    bound = float(THRESHOLDS["momentum_epsilon_vertical_ns"])
    assert (
        _audit([*_stance(30), (WEIGHT_NS, bound * 0.95), *_stance(30)])
        .momentum_balance(MASS)
        .passed
    )
    assert (
        not _audit([*_stance(30), (WEIGHT_NS, bound + 0.05), *_stance(30)])
        .momentum_balance(MASS)
        .passed
    )


def test_a_sustained_vertical_force_over_the_cumulative_bound_fails() -> None:
    # 0.2 N s every step is under the per-step bound; 200 steps (1 s) sum to 40 N s, far over 6.05
    plan = [*_stance(30), *[(WEIGHT_NS, 0.2)] * 60, *_stance(30)]
    balance = _audit(plan).momentum_balance(MASS)
    assert max(balance.vertical) <= float(THRESHOLDS["momentum_epsilon_vertical_ns"])
    assert not balance.passed


FINAL_GAIT = Path("/data/scenelab-tmp/s1/cap6v9dv/d6-1")
REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("seed", ["s51", "s52", "s53"])
def test_the_binding_final_gait_crossings_pass_the_derived_bounds_through_the_verifier(
    seed: str,
) -> None:
    import sys

    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.core import Candidate
    from scenelab.verify_v3 import api

    bundle = FINAL_GAIT / f"s31-d6-1-{seed}"
    if not (bundle / "humanoid_steps.jsonl").is_file():
        pytest.skip("S1's retained cap6v9dv bundle is absent")
    sys.path.insert(0, str(REPO / "scripts"))
    try:
        import verify_stage31_job as job_module
    finally:
        sys.path.remove(str(REPO / "scripts"))
    job = loads_strict((bundle / "job.json").read_bytes())
    summary = loads_strict((bundle / "summary.json").read_bytes())
    candidate = Candidate(candidate_id=str(job.get("candidate_id") or ""), scene=job["scene"])
    verdict = api.verify_episode(
        task=job_module._task(str(job["task_id"])),
        candidate=candidate,
        evidence_dir=bundle.resolve(),
        summary=summary,
        goal=job.get("goal") if isinstance(job.get("goal"), dict) else None,
        require_capability_files=False,
    )
    assert "momentum_balance" not in verdict.failed, verdict.failed
    metrics = verdict.metrics
    # s51 is the binding case of the cumulative vertical bound: 3.024 with the slope allowance (3.485 without, which the
    # earlier 3.03 draft would have false-failed), against 6.05
    assert (
        metrics["momentum_cumulative_vertical_ns"] <= THRESHOLDS["momentum_cumulative_vertical_ns"]
    )
    assert (
        metrics["momentum_horizontal_excess_max_ns"] <= THRESHOLDS["momentum_epsilon_horizontal_ns"]
    )
    assert metrics["momentum_vertical_max_ns"] <= THRESHOLDS["momentum_epsilon_vertical_ns"]
    if seed == "s51":
        assert metrics["momentum_cumulative_vertical_ns"] == pytest.approx(3.0241, abs=1e-3)
