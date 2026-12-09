from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.lock import lock_document
from scenelab.stage31.vehicle_envelope import ENVELOPE_SCHEMA, load_vehicle_envelope


def test_the_committed_envelope_is_the_measured_s_car1_law() -> None:
    envelope = load_vehicle_envelope()
    assert envelope is not None
    assert (envelope.actor_id, envelope.t_lat_s, envelope.a_cal_m_s2) == ("car_v1", 0.03, 6.182)


def test_the_lock_pins_the_envelope_and_its_two_numbers() -> None:
    document = lock_document()
    # every actor is measured: the car (S-CAR1), the humanoid (S-HUM1, lane B) and the Jackal (S-JACKAL, S2)
    assert document["a_cal"] == {"car_v1": 6.182, "humanoid_phys_v1": 0.843, "jackal_arm_v1": 1.926}
    assert document["t_lat"] == {"car_v1": 0.03, "humanoid_phys_v1": 0.7, "jackal_arm_v1": 0.026}
    assert document["locks"]["vehicle_envelope_sha256"]
    pending = " ".join(document["pending"])
    assert "car_v1" not in pending and "humanoid_phys_v1" not in pending
    assert "jackal_arm_v1" not in pending


def test_a_malformed_envelope_is_refused(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    path = tmp_path / "config" / "stage31_vehicle_envelope.json"
    path.write_text(json.dumps({"schema": ENVELOPE_SCHEMA, "actor_id": "car_v1", "t_lat_s": 0.03}))
    with pytest.raises(ValueError, match="a_cal_m_s2"):
        load_vehicle_envelope(tmp_path)
    assert load_vehicle_envelope(tmp_path / "missing") is None


def test_the_default_cli_verifier_names_goal_and_carries_the_envelope() -> None:
    from scenelab.commands.stage31 import _configure
    from scenelab.stage31.verifier import make_verifier

    parameters = inspect.signature(make_verifier(repo_root())).parameters
    assert "goal" in parameters  # the executor passes the goal only to a verifier that names it
    import argparse

    parser = argparse.ArgumentParser()
    _configure(parser)
    args = parser.parse_args(["benchmark", "--tasks", "x.json", "--out", "o", "--budget-usd", "1"])
    assert args.verifier_factory == "scenelab.stage31.verifier:make_verifier"


def test_the_other_actors_envelopes_are_measured_or_pending() -> None:
    from scenelab.stage31.vehicle_envelope import load_actor_envelopes

    envelopes = load_actor_envelopes()
    assert set(envelopes) == {"car_v1", "humanoid_phys_v1", "jackal_arm_v1"}
    assert envelopes["car_v1"] == (
        0.03,
        6.182,
        False,
        None,
        None,
    )  # the measured S-CAR1 record, top level
    # S-HUM1 on the clamped gait (lane B, 160 upright stops at brake ramp 1.5, provisional until K2): measured, not pending; its domain is pinned too
    assert envelopes["humanoid_phys_v1"] == (0.7, 0.843, False, 1.573, 80.0)
    # S-JACKAL (S2, 80 pre-registered stops through JackalDriveV3's braking law, provisional until K2): measured, not
    # pending, its speed domain pinned (artifacts/stage31-jackal-env-r1, docs/stage31/jackal_envelope_prereg.md)
    assert envelopes["jackal_arm_v1"] == (0.026, 1.926, False, 1.196, None)


def test_a_malformed_actor_envelope_is_refused(tmp_path: Path) -> None:
    import json

    from scenelab.stage31.vehicle_envelope import ENVELOPE_PATH, load_actor_envelopes

    target = tmp_path / ENVELOPE_PATH
    target.parent.mkdir(parents=True)
    base = {
        "schema": "scenelab.stage31.vehicle-envelope/v1",
        "actor_id": "car_v1",
        "t_lat_s": 0.03,
        "a_cal_m_s2": 6.0,
    }
    for actors in (
        {"humanoid_phys_v1": {"t_lat_s": 0, "a_cal_m_s2": 5.0, "pending": True, "source": "x"}},
        {"humanoid_phys_v1": {"t_lat_s": 0.1, "a_cal_m_s2": "5", "pending": True, "source": "x"}},
    ):
        target.write_text(json.dumps({**base, "actors": actors}))
        with pytest.raises(ValueError):
            load_actor_envelopes(tmp_path)
