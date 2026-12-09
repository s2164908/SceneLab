"""joint_torque_within_limits: the total applied torque of every logged joint against the lock."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.verify_v3 import api
from scenelab.verify_v3.humanoid import HumanoidAudit, HumanoidAuditError
from scenelab.verify_v3.joint_torque import joint_torque_findings, limit_key


def _audit(tmp: Path, torque=None, *, steps: int = 20, extra: dict | None = None) -> HumanoidAudit:
    rows = []
    for k in range(1, steps + 1):
        row = {
            "t": round(k * 0.005, 3),
            "dt": 0.005,
            "speed_m_s": 1.0,
            "allowed_speed_m_s": 1.0,
            "stabiliser_nm": 5.0,
            "distance_m": 0.0,
            "tilt_deg": 1.0,
            "vy": 0.0,
        }
        if torque is not None:
            row.update(torque(k))
        if extra:
            row.update(extra)
        rows.append(row)
    path = tmp / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return HumanoidAudit.parse(path)


def _within(k: int) -> dict:
    return {
        "joint_torque_nm": {"hip_l": 200.0, "hip_r": -250.0, "knee_l": 230.0, "ankle_l": 150.0},
        "joint_torque_readback_nm": {
            "hip_l": [199.0, 10.0, 0.0],
            "hip_r": [-249.0, 20.0, 0.0],
            "knee_l": [229.0],
        },
        "joint_torque_preclamp_nm": {"hip_l": 320.0, "hip_r": -250.0},
    }


def test_torques_within_the_limits_pass_and_the_preclamp_excess_is_only_reported(
    tmp_path: Path,
) -> None:
    found = joint_torque_findings(_audit(tmp_path, _within))
    assert found.logged and found.passed
    assert found.preclamp_excess_max_nm == pytest.approx(60.0)  # 320 against 260
    assert set(found.uncovered) >= {"shoulder_pitch", "elbow", "wrist"}  # arms not logged yet


def test_a_commanded_total_over_the_limit_fails(tmp_path: Path) -> None:
    def torque(k: int) -> dict:
        return {"joint_torque_nm": {"hip_l": 310.0 if k == 7 else 100.0}}

    found = joint_torque_findings(_audit(tmp_path, torque))
    assert not found.passed and found.exceed_steps == {"hip_l": 1}
    assert found.max_ratio == pytest.approx(310.0 / 260.0)


def test_a_solver_readback_over_the_limit_fails_although_the_command_was_clamped(
    tmp_path: Path,
) -> None:
    def torque(k: int) -> dict:
        return {
            "joint_torque_nm": {"ankle_r": 160.0},
            "joint_torque_readback_nm": {"ankle_r": [198.0, 5.0]},
        }

    found = joint_torque_findings(_audit(tmp_path, torque))
    assert not found.passed and found.exceed_steps["ankle_r"] == 20


def test_the_hip_readback_is_judged_by_the_norm_of_all_its_dofs(tmp_path: Path) -> None:
    def hip(pitch: float, yaw: float):
        return lambda k: {"joint_torque_readback_nm": {"hip_l": [pitch, yaw, 0.0]}}

    assert joint_torque_findings(_audit(tmp_path, hip(247.0, 80.0))).passed  # norm 259.7
    assert not joint_torque_findings(_audit(tmp_path, hip(250.0, 80.0))).passed  # norm 262.5


def test_an_all_zero_readback_with_a_nonzero_command_is_dead_not_a_pass(tmp_path: Path) -> None:
    def torque(k: int) -> dict:
        return {
            "joint_torque_nm": {"knee_l": 120.0},
            "joint_torque_readback_nm": {"knee_l": [0.0]},
        }

    found = joint_torque_findings(_audit(tmp_path, torque))
    assert found.dead_readback == ["knee_l"] and not found.passed
    # a joint that is genuinely at rest (zero command, zero read-back) is not dead
    rest = joint_torque_findings(
        _audit(
            tmp_path,
            lambda k: {
                "joint_torque_nm": {"knee_l": 0.0},
                "joint_torque_readback_nm": {"knee_l": [0.0]},
            },
        )
    )
    assert rest.passed


def test_the_relative_tolerance_is_a_thousandth(tmp_path: Path) -> None:
    def torque(limit_scale: float):
        return lambda k: {"joint_torque_nm": {"knee_l": 240.0 * limit_scale}}

    assert joint_torque_findings(_audit(tmp_path, torque(1.0005))).passed
    assert not joint_torque_findings(_audit(tmp_path, torque(1.01))).passed


def test_arm_limits_are_read_from_the_lock(tmp_path: Path) -> None:
    def torque(k: int) -> dict:
        return {"joint_torque_nm": {"wrist_l": 30.0, "elbow_r": 44.0, "shoulder_pitch_l": 50.0}}

    found = joint_torque_findings(_audit(tmp_path, torque))
    assert found.exceed_steps == {"wrist_l": 20}  # the cap-4 wrist drive at 30 against 20
    assert limit_key("shoulder_pitch_l") == "shoulder_pitch" and limit_key("hip_r") == "hip"


def test_a_group_without_a_limit_fails_closed(tmp_path: Path) -> None:
    found = joint_torque_findings(_audit(tmp_path, lambda k: {"joint_torque_nm": {"tail_l": 1.0}}))
    assert found.unknown_groups == ["tail_l"] and not found.passed


def test_no_torque_columns_is_reported_and_fails_closed_once_required(
    tmp_path: Path, monkeypatch
) -> None:
    audit = _audit(tmp_path)
    monkeypatch.setattr(api, "REQUIRE_JOINT_TORQUE_LOG", False)  # the lenient path (pre-RC0)
    ok, metrics = api._joint_torque_metrics(5, audit)
    assert ok is True and metrics["joint_torque_logged"] == 0.0  # reported until RC0
    monkeypatch.setattr(api, "REQUIRE_JOINT_TORQUE_LOG", True)
    assert api._joint_torque_metrics(5, audit)[0] is False
    assert api._joint_torque_metrics(2, audit) == (None, {})  # not a humanoid capability


def test_a_torque_row_with_a_bad_value_or_an_unknown_field_is_refused(tmp_path: Path) -> None:
    with pytest.raises(HumanoidAuditError):
        _audit(tmp_path, lambda k: {"joint_torque_nm": {"hip_l": "big"}})
    with pytest.raises(HumanoidAuditError, match="unexpected audit fields"):
        _audit(tmp_path, lambda k: {"joint_torque_total": {"hip_l": 1.0}})
    with pytest.raises(HumanoidAuditError):
        _audit(tmp_path, lambda k: {"joint_torque_readback_nm": {"hip_l": []}})


def test_each_shoulder_group_is_judged_on_its_own_axis_of_the_shared_list(tmp_path: Path) -> None:
    """Lane B's real shape: the three shoulder groups carry the same [pitch, axial, abduction] list."""
    shared = [
        -45.0,
        -0.5,
        7.0,
    ]  # a constraint reading on the undriven axes is not an actuator torque

    def torque(k: int) -> dict:
        return {
            "joint_torque_readback_nm": {
                "shoulder_pitch_r": shared,
                "shoulder_axial_r": shared,
                "shoulder_abduction_r": shared,
            }
        }

    found = joint_torque_findings(_audit(tmp_path, torque))
    assert found.passed, found.exceed_steps
    over = [-46.0, 0.0, 0.0]  # pitch 46 against 55 passes; axial reads 0; abduction 0
    assert joint_torque_findings(
        _audit(tmp_path, lambda k: {"joint_torque_readback_nm": {"shoulder_pitch_r": over}})
    ).passed
    axial_over = [0.0, 46.0, 0.0]  # axial limit 45
    assert not joint_torque_findings(
        _audit(tmp_path, lambda k: {"joint_torque_readback_nm": {"shoulder_axial_l": axial_over}})
    ).passed


def test_the_hip_norm_ignores_the_held_third_axis_and_a_short_list_fails(tmp_path: Path) -> None:
    ok = joint_torque_findings(
        _audit(tmp_path, lambda k: {"joint_torque_readback_nm": {"hip_l": [247.0, 80.0, 30.0]}})
    )
    assert ok.passed  # the z entry (30) is not driven
    short = joint_torque_findings(
        _audit(tmp_path, lambda k: {"joint_torque_readback_nm": {"shoulder_abduction_l": [1.0]}})
    )
    assert short.unknown_groups == ["shoulder_abduction_l"] and not short.passed


# --- rows of lane B's real cap-5 bundle (s31-b/joint-torque-cap e140ddb4) ------------------------


def _real_windows() -> dict:
    path = Path(__file__).parent / "fixtures" / "torquecap_cap5_s11b_windows.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("window", "group", "pre_clamp_nm", "limit_nm"),
    [
        ("shoulder_pitch_preclamp", "shoulder_pitch_r", 53.111, 55.0),  # below its own limit
        ("shoulder_axial_preclamp", "shoulder_axial_l", 53.202, 45.0),
        ("wrist_preclamp", "wrist_r", 30.561, 20.0),
    ],
)
def test_real_rows_the_gait_asked_for_more_but_the_clamp_held(
    tmp_path: Path, window: str, group: str, pre_clamp_nm: float, limit_nm: float
) -> None:
    """The pre-clamp column is above the limit on these rows (the unclamped gait would have asked
    for it); the clamped command and the solver read-back are within it.  Pass or fail uses only the
    clamped command and the read-back; the pre-clamp excess is reported."""
    rows = _real_windows()[window]
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    audit = HumanoidAudit.parse(path)
    assert max(abs(step.joint_torque_preclamp_nm[group]) for step in audit.steps) == pytest.approx(
        pre_clamp_nm, abs=1e-3
    )
    found = joint_torque_findings(audit)
    assert found.passed, (found.exceed_steps, found.max_ratio, found.max_ratio_group)
    assert found.max_ratio <= 1.0 + 1e-3
    if pre_clamp_nm > limit_nm:
        assert found.preclamp_excess_max_nm > 0.0  # reported, not failed


def test_the_hip_yaw_axis_has_a_limit_of_its_own(tmp_path: Path) -> None:
    def hip(pitch: float, yaw: float):
        return lambda k: {"joint_torque_readback_nm": {"hip_r": [pitch, yaw, 0.0]}}

    assert joint_torque_findings(_audit(tmp_path, hip(247.4, 80.0))).passed
    over = joint_torque_findings(_audit(tmp_path, hip(100.0, 81.0)))  # the norm is fine, yaw is not
    assert over.exceed_steps == {"hip_r:yaw": 20} and not over.passed
    assert "hip_yaw" not in joint_torque_findings(_audit(tmp_path, hip(10.0, 1.0))).uncovered
