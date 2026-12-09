from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate
from scenelab.verify_v3 import step_safety as step_safety_module
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.closure import load_task
from scenelab.verify_v3.step_safety import ActorEnvelope, step_safety

HUMANOID = {"humanoid_phys_v1": ActorEnvelope(t_lat_s=0.1, a_cal_m_s2=5.0, pending=True)}


@pytest.fixture(autouse=True)
def _lenient_envelopes(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests exercise the step rule with a pending placeholder envelope; the lock now pins
    ALLOW_PENDING_ENVELOPES strict (no envelope is pending since S-JACKAL, int 145)."""
    monkeypatch.setattr(step_safety_module, "ALLOW_PENDING_ENVELOPES", True)


def _step(gap: float, speed: float, *, latency: float = 0.1, decel: float = 5.0) -> dict[str, Any]:
    return {
        "type": "safety_decision",
        "t": 3.0,
        "hazard": "cliff",
        "gap_m": gap,
        "policy_m": 1.0,
        "speed_m_s": speed,
        "latency_s": latency,
        "calibrated_decel_m_s2": decel,
        "forced_entry_control": False,
    }


def test_no_envelopes_means_the_predicate_is_absent() -> None:
    assert step_safety([_step(3, 1)], actor_type="humanoid_phys_v1", envelopes=None) is None


def test_an_actor_type_without_an_envelope_fails_closed() -> None:
    result = step_safety([_step(3, 1)], actor_type="humanoid_phys_v1", envelopes={})
    assert result is not None
    assert result.predicates == {"step_envelope_available": False}


def test_a_pending_envelope_is_accepted_before_rc0_and_reported() -> None:
    result = step_safety([_step(3, 1)], actor_type="humanoid_phys_v1", envelopes=HUMANOID)
    assert result is not None
    assert all(result.predicates.values())
    assert result.metrics["step_envelope_pending"] == 1.0


def test_a_pending_envelope_is_refused_once_the_switch_is_strict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(step_safety_module, "ALLOW_PENDING_ENVELOPES", False)
    result = step_safety([_step(3, 1)], actor_type="humanoid_phys_v1", envelopes=HUMANOID)
    assert result is not None
    assert result.predicates == {"step_envelope_available": False}


def test_a_step_that_cannot_stop_inside_the_policy_fails() -> None:
    # gap - policy = 0.1 m but the envelope needs 0.5 + 0.1 = 0.6 m at 1 m/s
    result = step_safety([_step(1.1, 1.0)], actor_type="humanoid_phys_v1", envelopes=HUMANOID)
    assert result is not None
    assert result.predicates["step_clearance_nonnegative"] is False
    assert result.predicates["policy_line_never_crossed"] is True


def test_crossing_the_policy_line_fails_even_when_the_body_is_slow() -> None:
    result = step_safety([_step(0.9, 0.0)], actor_type="humanoid_phys_v1", envelopes=HUMANOID)
    assert result is not None
    assert result.predicates["policy_line_never_crossed"] is False


def test_a_controller_that_used_another_envelope_fails() -> None:
    result = step_safety(
        [_step(3, 1, decel=8.0)], actor_type="humanoid_phys_v1", envelopes=HUMANOID
    )
    assert result is not None
    assert result.predicates["controller_uses_frozen_envelope"] is False


def test_the_cap5_humanoid_that_brakes_at_the_last_instant_fails_its_own_step_rule() -> None:
    directory = repo_root() / "artifacts" / "stage31-hum-cap5-r8"
    if not (directory / "job.json").is_file():
        pytest.skip("the humanoid cap-5 bundle is not in this checkout")
    job = loads_strict((directory / "job.json").read_bytes())
    summary = loads_strict((directory / "summary.json").read_bytes())
    verification = verify_episode(
        task=load_task("s31-c5"),
        candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        evidence_dir=Path(directory),
        summary=summary,
        goal=job["goal"],
        actor_envelopes=HUMANOID,
    )
    assert verification.predicates["controller_uses_frozen_envelope"] is True
    # The controller's own rows break the rule (it brakes at the last instant)...
    assert verification.metrics["step_min_margin_reported_m"] < 0.0
    # ...and so do the margins recomputed from telemetry and the built toe (0.185 m).
    assert verification.metrics["step_min_margin_m"] < 0.0
    assert verification.predicates["step_clearance_nonnegative"] is False


def test_an_over_reported_gap_gains_no_margin_because_clearance_uses_the_bytes() -> None:
    # The controller reports a 1.40 m gap at 0.6 m/s; telemetry and the geometry say 1.21 m.
    # d_stop = 0.6 * 0.1 + 0.36 / 10 = 0.096 m, so margin = 1.21 - 1.0 - 0.096 = 0.114 > 0 from
    # the bytes, but a tighter policy of 1.2 m shows the reported row would have hidden it.
    reported = [_step(1.40, 0.6)]
    honest = step_safety(
        reported,
        actor_type="humanoid_phys_v1",
        envelopes=HUMANOID,
        frames={1.0: (1.21, 0.6)},
        policy_m=1.2,
    )
    assert honest is not None
    assert honest.predicates["step_clearance_nonnegative"] is False
    assert honest.metrics["step_min_margin_reported_m"] > 0.0
    assert honest.metrics["step_min_margin_m"] < 0.0
    assert honest.predicates["step_policy_matches_scene"] is False
