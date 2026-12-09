"""DEC-78: pre-roll impacts, with the narrow exemption for a quiet body's own support contact."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3 import api
from scenelab.verify_v3.preroll import preroll_findings, preroll_passes
from scenelab.verify_v3.telemetry import Telemetry

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"
MANIFEST = {"bodies": [{"id": "shelf", "role": "furniture_top"}]}


def _telemetry(path: Path, actor: str, part: str, vy: dict[int, float]) -> Telemetry:
    """One body sampled every 0.02 s from t = -2.0 to 0; vy maps a sample index (t = k * 0.02,
    k = -100..0) to a vertical speed, every other sample is at rest."""
    lines = [HEADER]
    for frame, k in enumerate(range(-100, 1), start=1):
        t = round(k * 0.02, 2)
        speed = vy.get(k, 0.0)
        lines.append(f"{frame},{t},{actor},{part},dynamic_actor,0,0.1,0,0,{speed},0,0,0,0,active")
    file = path / "actors.csv"
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Telemetry.parse(file)


def _rows(path: Path, rows: list[tuple[str, str, str, str, float]]) -> None:
    lines = [
        json.dumps(
            {
                "type": "preroll_begin",
                "t": -1.98,
                "actor_a": a,
                "part_a": pa,
                "actor_b": b,
                "part_b": pb,
                "relative_normal_speed_mps": speed,
            }
        )
        for a, pa, b, pb, speed in rows
    ]
    header = json.dumps(
        {"type": "header", "schema_version": "stage31-preroll-contacts/v1", "seed": 11}
    )
    (path / "preroll_contacts.jsonl").write_text(
        "\n".join([header, *lines]) + "\n", encoding="utf-8"
    )


def _find(tmp_path: Path, telemetry: Telemetry, capability: int):
    return preroll_findings(tmp_path, telemetry, capability=capability, build_manifest=MANIFEST)


def test_the_cap1_ball_landing_in_the_preroll_fails_even_when_quiet_at_zero(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "pvc_ball_v1", "ball", {-100: -4.3})
    _rows(tmp_path, [("ground", "pad", "pvc_ball_v1", "ball", 4.3)])
    found = _find(tmp_path, telemetry, 1)
    assert len(found.impacts) == 1 and not found.exempt
    assert not preroll_passes(found, 1, required=False)


def test_a_settled_humanoid_foot_landing_is_exempt_and_reported(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "humanoid", "foot_l", {-100: -0.2, -95: 0.01, -5: 0.004})
    _rows(tmp_path, [("ground", "pad", "humanoid", "foot_l", 0.2)])
    found = _find(tmp_path, telemetry, 6)
    assert not found.impacts and len(found.exempt) == 1
    assert found.metrics == {
        "preroll_impacts_exempt": 1.0,
        "preroll_impacts_exempt_peak_m_s": pytest.approx(0.2),
        "preroll_impacts_unexempt": 0.0,
    }
    assert preroll_passes(found, 1, required=True)


def test_a_support_body_still_moving_at_minus_0_05_is_not_exempt(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "humanoid", "foot_l", {-100: -0.2, -3: 0.08})
    _rows(tmp_path, [("ground", "pad", "humanoid", "foot_l", 0.2)])
    found = _find(tmp_path, telemetry, 6)
    assert len(found.impacts) == 1 and not found.exempt
    assert not preroll_passes(found, 1, required=True)


def test_a_contact_between_two_dynamic_bodies_is_never_exempt(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "pick_box", "body", {-100: -0.2})
    _rows(tmp_path, [("pick_box", "body", "humanoid", "hand_r", 0.2)])
    assert len(_find(tmp_path, telemetry, 4).impacts) == 1


def test_a_body_without_telemetry_in_the_window_is_not_quiet(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "humanoid", "foot_r", {})
    _rows(tmp_path, [("ground", "pad", "humanoid", "foot_l", 0.2)])
    assert len(_find(tmp_path, telemetry, 6).impacts) == 1


def test_a_slow_settle_is_not_an_impact(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "humanoid", "foot_l", {})
    _rows(tmp_path, [("ground", "pad", "humanoid", "foot_l", 0.03)])
    found = _find(tmp_path, telemetry, 6)
    assert found.raw_count == 0 and not found.impacts and not found.exempt
    assert preroll_passes(found, 0, required=True)


def test_the_raw_count_must_equal_the_metric(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "humanoid", "foot_l", {-100: -0.2})
    _rows(tmp_path, [("ground", "pad", "humanoid", "foot_l", 0.2)])
    found = _find(tmp_path, telemetry, 6)
    assert preroll_passes(found, 1, required=True)
    assert not preroll_passes(found, 0, required=True)
    assert not preroll_passes(found, 2, required=True)
    assert not preroll_passes(found, None, required=True)


def test_a_missing_file_passes_until_required_then_fails_closed(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, "humanoid", "foot_l", {})
    found = _find(tmp_path, telemetry, 6)
    assert not found.present
    assert preroll_passes(found, None, required=False)
    assert not preroll_passes(found, None, required=True)
    assert not preroll_passes(found, 0, required=True)


def test_the_predicate_is_off_in_the_verifier_until_the_flag_flips(monkeypatch) -> None:
    from scenelab.paths import repo_root
    from scenelab.verify_v3.closure import LEGACY_VERIFY, load_task
    from scenelab.verify_v3.mutations import Case, run_case

    source = repo_root() / "artifacts" / "stage31-cap1-e2e-r1"
    if not (source / "job.json").is_file():
        pytest.skip("retained artifact is not in this checkout")

    def verify():
        return run_case(
            Case("preroll", 1, "preroll", lambda bundle: None),
            source,
            load_task("s31-c1"),
            LEGACY_VERIFY,
        )

    assert (
        THRESHOLDS["strictness"]["REQUIRE_PREROLL_IMPACT_METRIC"]
        == api.REQUIRE_PREROLL_IMPACT_METRIC
    )
    monkeypatch.setattr(api, "REQUIRE_PREROLL_IMPACT_METRIC", False)  # the lenient path
    assert verify().predicates["no_preroll_impact"] is True
    monkeypatch.setattr(api, "REQUIRE_PREROLL_IMPACT_METRIC", True)
    closed = verify()
    assert closed.predicates["no_preroll_impact"] is False
    assert closed.metrics["preroll_impacts_recorded"] == 0.0
