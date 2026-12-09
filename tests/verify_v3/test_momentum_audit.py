from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.humanoid import HumanoidAudit, HumanoidAuditError
from scenelab.verify_v3.predicates import PredicateInputs, verify_predicates

MASS = 60.0
DT = 0.005
G = 9.81


def _rows(
    *,
    steps: int = 40,
    force: list[float] | None = None,
    kick_ns: float = 0.0,
    columns: bool = True,
) -> list[dict[str, object]]:
    """A standing humanoid: contact impulse cancels gravity, so momentum stays zero."""
    rows: list[dict[str, object]] = []
    momentum = [0.0, 0.0, 0.0]
    for index in range(steps):
        impulse = [0.0, MASS * G * DT, 0.0]
        if index == steps // 2 and kick_ns:
            momentum[2] += kick_ns  # a push that no contact impulse accounts for
        row: dict[str, object] = {
            "t": round(DT * (index + 1), 6),
            "dt": DT,
            "speed_m_s": 0.0,
            "allowed_speed_m_s": 0.0,
            "stabiliser_nm": 12.0,
            "distance_m": 0.0,
            "tilt_deg": 1.0,
            "vy": 0.0,
        }
        if columns:
            row.update(
                momentum_ns=list(momentum),
                contact_impulse_ns=impulse,
                stabiliser_force_n=force or [0.0, 0.0, 0.0],
            )
        rows.append(row)
    return rows


def _audit(tmp_path: Path, rows: list[dict[str, object]]) -> HumanoidAudit:
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    return HumanoidAudit.parse(path)


def _verify(
    audit: HumanoidAudit,
    manifest: dict | None = None,
    *,
    with_mass: bool = True,
    summary: dict | None = None,
):
    manifest = {"mass_kg": MASS} if with_mass and manifest is None else manifest
    summary = {"add_force_calls": 0, "stabiliser_max_nm": 12.0} if summary is None else summary
    return verify_predicates(
        PredicateInputs(
            task_id="c5",
            capability=3,
            truth={},
            metrics={},
            humanoid=audit,
            contacts=ContactStream(11, ()),
            scene={"stabiliser": {"bound_nm": 100.0}, "actors": []},
            humanoid_manifest=manifest,
            humanoid_summary=summary,
        )
    )


def test_a_balanced_audit_proves_the_stabiliser_is_a_pure_torque(tmp_path: Path) -> None:
    result = _verify(_audit(tmp_path, _rows()))
    assert result.predicates["stabiliser_pure_torque"] is True
    assert result.predicates["momentum_balance"] is True
    assert result.metrics["momentum_vertical_max_ns"] < 1e-9


def test_a_force_on_the_pelvis_is_caught_by_the_force_column(tmp_path: Path) -> None:
    result = _verify(_audit(tmp_path, _rows(force=[0.0, 0.0, 30.0])))
    assert result.predicates["stabiliser_pure_torque"] is False


@pytest.mark.usefixtures("pre_rc1_momentum")
def test_a_hidden_push_is_caught_by_the_momentum_balance(tmp_path: Path) -> None:
    """Zero declared force but momentum that no contact or gravity explains (a cheating push)."""
    result = _verify(_audit(tmp_path, _rows(kick_ns=5.0)))
    assert result.predicates["stabiliser_pure_torque"] is True
    assert result.predicates["momentum_balance"] is False
    # 5 N s of horizontal momentum, minus the friction cone mu |J_y| = M g dt = 2.94 N s.
    assert result.metrics["momentum_horizontal_excess_max_ns"] == pytest.approx(
        5.0 - MASS * G * DT, abs=1e-6
    )


def test_the_balance_cannot_be_checked_without_the_mass(tmp_path: Path) -> None:
    result = _verify(_audit(tmp_path, _rows()), with_mass=False)
    assert result.predicates["momentum_balance"] is False


def test_legacy_audits_without_the_columns_still_parse_and_add_no_predicate(tmp_path: Path) -> None:
    audit = _audit(tmp_path, _rows(columns=False))
    assert not audit.has_momentum_columns
    result = _verify(audit)
    assert "momentum_balance" not in result.predicates


def test_columns_on_only_some_rows_are_rejected(tmp_path: Path) -> None:
    rows = _rows()
    for key in ("momentum_ns", "contact_impulse_ns", "stabiliser_force_n"):
        rows[3].pop(key)
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    with pytest.raises(HumanoidAuditError):
        HumanoidAudit.parse(path)


@pytest.mark.usefixtures("pre_rc1_momentum")
def test_a_hidden_vertical_force_accumulates_even_when_each_step_is_small(tmp_path: Path) -> None:
    """A 0.2 N s per step lift stays under the per-step bound but not under the 1 s window."""
    rows = _rows(steps=260)
    momentum_y = 0.0
    for row in rows:
        momentum_y += 0.2
        row["momentum_ns"] = [0.0, momentum_y, 0.0]  # type: ignore[index]
    result = _verify(_audit(tmp_path, rows))
    assert result.metrics["momentum_vertical_max_ns"] <= 0.30 + 1e-9
    assert result.metrics["momentum_cumulative_vertical_ns"] > 2.0
    assert result.predicates["momentum_balance"] is False


def test_the_structural_half_needs_the_audit_summary(tmp_path: Path) -> None:
    audit = _audit(tmp_path, _rows())
    assert _verify(audit).predicates["stabiliser_pure_torque"] is True
    assert (
        _verify(audit, summary={"add_force_calls": 3, "stabiliser_max_nm": 12.0}).predicates[
            "stabiliser_pure_torque"
        ]
        is False
    )
    assert _verify(audit, summary={}).predicates["stabiliser_pure_torque"] is False


def test_friction_inside_the_cone_is_not_a_hidden_force(tmp_path: Path) -> None:
    """Walking: a horizontal impulse of 0.8 J_y is friction; the same push at J_y = 0 is not."""
    rows = _rows(steps=10)
    rows[5]["momentum_ns"] = [0.8 * MASS * G * DT, 0.0, 0.0]
    for row in rows[6:]:
        row["momentum_ns"] = [0.8 * MASS * G * DT, 0.0, 0.0]
    assert _verify(_audit(tmp_path, rows)).predicates["momentum_balance"] is True
    # Flight: no ground contact, gravity pulls momentum down by M g dt each step.  A horizontal
    # jump of 3 N s with J_y = 0 has no friction to explain it.
    flying = _rows(steps=8)
    gravity_step = MASS * G * DT
    for index, row in enumerate(flying):
        row["contact_impulse_ns"] = [0.0, 0.0, 0.0]
        row["momentum_ns"] = [3.0 if index >= 4 else 0.0, -gravity_step * index, 0.0]
    assert _verify(_audit(tmp_path, flying)).predicates["momentum_balance"] is False


def test_a_velocity_write_or_a_force_at_a_point_is_a_forced_motion(tmp_path: Path) -> None:
    # DEC-73's second layer: the run-time counters catch what the horizontal audit cannot see.
    audit = _audit(tmp_path, _rows())
    clean = {
        "add_force_calls": 0,
        "add_force_at_position_calls": 0,
        "velocity_writes": 0,
        "stabiliser_max_nm": 12.0,
    }
    result = _verify(audit, summary=clean)
    assert result.predicates["humanoid_no_forced_motion"] is True
    assert result.metrics["humanoid_force_counters_present"] == 1.0
    for key in ("add_force_calls", "add_force_at_position_calls", "velocity_writes"):
        forged = {**clean, key: 2}
        assert _verify(audit, summary=forged).predicates["humanoid_no_forced_motion"] is False, key


def test_counters_that_are_not_written_yet_are_reported_as_absent(tmp_path: Path) -> None:
    audit = _audit(tmp_path, _rows())
    result = _verify(audit, summary={"add_force_calls": 0, "stabiliser_max_nm": 12.0})
    assert result.predicates["humanoid_no_forced_motion"] is True  # nothing contradicts it...
    assert result.metrics["humanoid_force_counters_present"] == 0.0  # ...but it is not proven


def test_the_stabiliser_bound_tolerates_float_overshoot_but_not_a_real_one() -> None:
    # counted runs peak at 80.00001 against the 80 N m clamp (float32 rounding of the clamp);
    # the comparison allows 1e-3 N m, and a 0.01 N m overshoot is a real one.
    from scenelab.verify_v3.contacts import ContactStream
    from scenelab.verify_v3.humanoid import HumanoidStep
    from scenelab.verify_v3.predicates import _humanoid_stabiliser_within_bound

    def within(peak: float) -> bool | None:
        steps = tuple(
            HumanoidStep(
                t=round(DT * (index + 1), 6),
                dt=DT,
                speed_m_s=0.0,
                allowed_speed_m_s=1.0,
                stabiliser_nm=peak if index == 3 else 1.0,
                distance_m=0.0,
                tilt_deg=0.0,
                vy=0.0,
            )
            for index in range(8)
        )
        return _humanoid_stabiliser_within_bound(
            PredicateInputs(
                task_id="c5",
                capability=5,
                truth={},
                metrics={},
                humanoid=HumanoidAudit(steps),
                contacts=ContactStream(11, ()),
                scene={"stabiliser": {"bound_nm": 80.0}, "actors": []},
            )
        )

    assert within(80.00001) is True
    assert within(80.01) is False
