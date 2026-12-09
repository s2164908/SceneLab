from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from scenelab.paths import repo_root
from scenelab.verify_v3.step_safety import ActorEnvelope, step_safety

_spec = importlib.util.spec_from_file_location(
    "stage31_envelope", repo_root() / "scripts" / "stage31_envelope.py"
)
assert _spec is not None and _spec.loader is not None
envelope = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = envelope
_spec.loader.exec_module(envelope)


def _run(speed: float, latency: float, stop_time: float, fell: bool = False):
    return envelope.Run(speed, latency, stop_time, fell)


def test_a_cal_is_the_fifth_percentile_of_post_latency_mean_deceleration() -> None:
    # twenty runs: decel (0.97 v - 0.1) / (t_stop - t_lat) = 1.0 .. 2.9 in steps of 0.1 for v = 1
    runs = [_run(1.0, 0.4, 0.4 + 0.87 / (1.0 + 0.1 * i)) for i in range(20)]
    result = envelope.calibrate(runs)
    assert result.a_cal_m_s2 == pytest.approx(1.0, abs=1e-3)  # nearest rank of 20 -> index 0
    assert result.t_lat_s == 0.4
    assert result.runs == 20


def test_t_lat_is_the_largest_latency_rounded_up_and_the_domain_is_the_speed_range() -> None:
    runs = [_run(0.9, 0.3, 1.5), _run(1.6, 0.4421, 2.5)]
    result = envelope.calibrate(runs)
    assert result.t_lat_s == 0.443
    assert (result.speed_min_m_s, result.speed_max_m_s) == (0.9, 1.6)


def test_a_set_with_a_fall_is_refused() -> None:
    with pytest.raises(ValueError, match="fall"):
        envelope.calibrate([_run(1.0, 0.3, 1.5), _run(1.2, 0.3, 1.6, fell=True)])


def test_the_entry_cites_the_input_and_the_script_by_hash(tmp_path: Path) -> None:
    runs = [
        {
            "name": "br2.0_v1.2",
            "trigger_speed": 1.1,
            "latency_s": 0.3,
            "stop_time_s": 1.5,
            "fell": False,
        }
        for _ in range(5)
    ]
    path = tmp_path / "runs.json"
    path.write_text(json.dumps(runs), encoding="utf-8")
    calibration = envelope.calibrate(envelope.humanoid_runs(path, ramp=2.0))
    result = envelope.entry(
        "humanoid_phys_v1",
        calibration,
        source=path,
        domain={"brake_ramp_m_s2": 2.0, "stabiliser_clamp_nm": 80.0},
    )
    assert result["source_sha256"] == envelope.sha256_file(path)
    assert result["script_sha256"] == envelope.sha256_file(
        repo_root() / "scripts" / "stage31_envelope.py"
    )
    assert result["domain"]["speed_max_m_s"] == 1.1


def _decision(speed: float) -> dict:
    return {
        "type": "safety_decision",
        "t": 5.0,
        "hazard": "cliff",
        "gap_m": 9.0,
        "policy_m": 1.0,
        "speed_m_s": speed,
        "latency_s": 0.44,
        "calibrated_decel_m_s2": 1.036,
        "forced_entry_control": False,
    }


def test_a_run_above_the_calibrated_speed_or_clamp_fails_closed() -> None:
    entry = ActorEnvelope(0.44, 1.036, speed_max_m_s=1.6, stabiliser_clamp_nm=80.0)
    envelopes = {"humanoid_phys_v1": entry}
    within = step_safety(
        [_decision(1.4)],
        actor_type="humanoid_phys_v1",
        envelopes=envelopes,
        stabiliser_bound_nm=80.0,
    )
    too_fast = step_safety(
        [_decision(1.9)],
        actor_type="humanoid_phys_v1",
        envelopes=envelopes,
        stabiliser_bound_nm=80.0,
    )
    wider_clamp = step_safety(
        [_decision(1.4)],
        actor_type="humanoid_phys_v1",
        envelopes=envelopes,
        stabiliser_bound_nm=85.0,
    )
    assert within is not None and within.predicates["inside_calibrated_domain"] is True
    assert too_fast is not None and too_fast.predicates["inside_calibrated_domain"] is False
    assert wider_clamp is not None and wider_clamp.predicates["inside_calibrated_domain"] is False
