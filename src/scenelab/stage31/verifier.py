"""The Stage 3.1 evidence verifier with the frozen vehicle envelope.

``verify_v3.api.make_evidence_verifier`` has no envelope, and without one the per-step
``no_predicted_impact_recomputed`` predicate is absent.  The CLI's default ``--verifier-factory``
is this module's ``make_verifier``, which loads ``config/stage31_vehicle_envelope.json``.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from scenelab.stage31.core import Candidate, Purpose, Task, Verification
from scenelab.stage31.vehicle_envelope import load_actor_envelopes, load_vehicle_envelope
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.physical import VehicleEnvelope
from scenelab.verify_v3.step_safety import ActorEnvelope


def make_verifier(root: Path | None = None) -> Any:
    config = load_vehicle_envelope(root)
    envelope = (
        VehicleEnvelope(t_lat_s=config.t_lat_s, a_cal_m_s2=config.a_cal_m_s2)
        if config is not None
        else None
    )

    actor_envelopes = {
        actor_type: ActorEnvelope(
            t_lat_s=t_lat,
            a_cal_m_s2=a_cal,
            pending=pending,
            speed_max_m_s=speed_max,
            stabiliser_clamp_nm=clamp,
        )
        for actor_type, (t_lat, a_cal, pending, speed_max, clamp) in load_actor_envelopes(
            root
        ).items()
    }

    # The executor passes ``goal`` only to a verifier that names it, so the parameters are explicit.
    def verifier(
        *,
        task: Task,
        candidate: Candidate,
        purpose: Purpose,
        evidence_dir: Path,
        summary: Mapping[str, Any],
        goal: Mapping[str, Any] | None = None,
    ) -> Verification:
        return verify_episode(
            task=task,
            candidate=candidate,
            purpose=purpose,
            evidence_dir=evidence_dir,
            summary=summary,
            goal=goal,
            vehicle_envelope=envelope,
            actor_envelopes=actor_envelopes,
        )

    return verifier


__all__ = ["make_verifier"]
