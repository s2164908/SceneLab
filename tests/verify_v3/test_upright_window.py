"""Caps 5 and 6: upright over the truth's upright_s window after stopping, not the last step."""

from __future__ import annotations

import json
from pathlib import Path

from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.predicates import PredicateInputs, _humanoid_upright_at_end


def _audit(tmp: Path, *, end: float, stop: float | None, tilt=lambda t: 1.0) -> HumanoidAudit:
    rows = []
    for k in range(1, int(end / 0.005) + 1):
        t = round(k * 0.005, 3)
        moving = stop is None or t < stop
        rows.append(
            {
                "t": t,
                "dt": 0.005,
                "speed_m_s": 1.2 if moving else 0.0,
                "allowed_speed_m_s": 1.2 if moving else 0.0,
                "stabiliser_nm": 5.0,
                "distance_m": 0.0,
                "tilt_deg": tilt(t),
                "vy": 0.0,
            }
        )
    path = tmp / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return HumanoidAudit.parse(path)


def _upright(audit: HumanoidAudit, truth: dict | None = None) -> bool | None:
    return _humanoid_upright_at_end(
        PredicateInputs(
            task_id="t", capability=5, truth=truth or {}, metrics={}, humanoid=audit, scene={}
        )
    )


def test_standing_for_longer_than_the_window_is_upright(tmp_path: Path) -> None:
    assert _upright(_audit(tmp_path, end=10.0, stop=6.0)) is True


def test_stopping_inside_the_window_is_not_enough(tmp_path: Path) -> None:
    # the last step is at rest and upright, but the stop was only 2 s ago
    assert _upright(_audit(tmp_path, end=10.0, stop=8.0)) is False


def test_the_truth_sets_the_window(tmp_path: Path) -> None:
    audit = _audit(tmp_path, end=10.0, stop=8.0)
    assert _upright(audit, {"tolerances": {"upright_s": 1.5}}) is True
    assert _upright(audit, {"tolerances": {"upright_s": 4.0}}) is False


def test_a_tilt_over_45_degrees_during_the_window_fails_although_the_last_step_is_upright(
    tmp_path: Path,
) -> None:
    audit = _audit(tmp_path, end=10.0, stop=5.0, tilt=lambda t: 70.0 if 7.0 <= t < 7.5 else 1.0)
    assert _upright(audit) is False


def test_a_humanoid_that_never_stops_is_not_upright(tmp_path: Path) -> None:
    assert _upright(_audit(tmp_path, end=10.0, stop=None)) is False
