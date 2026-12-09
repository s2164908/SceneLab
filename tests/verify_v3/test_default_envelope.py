"""A caller that passes no vehicle envelope gets the committed one (caps 8 and 9)."""

from __future__ import annotations

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate
from scenelab.stage31.verifier import make_verifier
from scenelab.verify_v3 import api
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.closure import load_task

SOURCE = repo_root() / "artifacts" / "stage31-cap8-e2e-r5"


def _inputs() -> dict:
    if not (SOURCE / "job.json").is_file():
        pytest.skip("the retained cap 8 artifact is not in this checkout")
    job = loads_strict((SOURCE / "job.json").read_bytes())
    return {
        "task": load_task("s31-c8"),
        "candidate": Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        "evidence_dir": SOURCE,
        "summary": loads_strict((SOURCE / "summary.json").read_bytes()),
        "goal": job["goal"],
        "require_forced_entry": False,
        "require_capability_files": False,
    }


def test_no_envelope_gives_the_same_verdict_as_the_explicit_committed_one() -> None:
    """What ``make_verifier`` passes (the committed vehicle and actor envelopes) is the default."""
    from scenelab.stage31.vehicle_envelope import load_actor_envelopes, load_vehicle_envelope
    from scenelab.verify_v3.physical import VehicleEnvelope
    from scenelab.verify_v3.step_safety import ActorEnvelope

    kwargs = _inputs()
    config = load_vehicle_envelope()
    assert config is not None
    explicit = verify_episode(
        **kwargs,
        vehicle_envelope=VehicleEnvelope(t_lat_s=config.t_lat_s, a_cal_m_s2=config.a_cal_m_s2),
        actor_envelopes={
            actor_type: ActorEnvelope(
                t_lat_s=t_lat,
                a_cal_m_s2=a_cal,
                pending=pending,
                speed_max_m_s=speed_max,
                stabiliser_clamp_nm=clamp,
            )
            for actor_type, (
                t_lat,
                a_cal,
                pending,
                speed_max,
                clamp,
            ) in load_actor_envelopes().items()
        },
    )
    bare = verify_episode(**kwargs)
    assert "no_predicted_impact_recomputed" in bare.predicates
    assert bare.predicates == explicit.predicates
    assert bare.outcome_code == explicit.outcome_code
    # and make_verifier is exactly that wiring
    assert make_verifier() is not None


def test_without_the_committed_envelope_the_check_fails_closed(monkeypatch) -> None:
    monkeypatch.setattr(api, "load_vehicle_envelope", lambda root=None: None)
    verification = verify_episode(**_inputs())
    assert verification.predicates["no_predicted_impact"] is False
    assert not verification.passed
