"""Pure tests for the disposable Unity workspace helpers (no Unity run)."""

from __future__ import annotations

from scenelab.workers.unity_cli import dto_matches_canonical


def test_dto_matches_canonical_accepts_float32_and_json_utility_nulls():
    dto = {
        "near_m": 0.05000000074505806,
        "follow_target": "",
        "extension": {"source_sha256": "", "artifact_id": ""},
        "cameras": [{"pose": {"y": 0.44999998807907104}}],
    }
    canonical = {
        "near_m": 0.05,
        "follow_target": None,
        "extension": None,
        "cameras": [{"pose": {"y": 0.45}}],
    }
    assert dto_matches_canonical(dto, canonical)


def test_dto_matches_canonical_rejects_drift():
    canonical = {"inner_radius_m": 1.0, "radial_segments": 32}
    assert not dto_matches_canonical(
        {"inner_radius_m": 1.0, "radial_segments": 32, "extra": 1}, canonical
    )
    assert not dto_matches_canonical({"inner_radius_m": 1.1, "radial_segments": 32}, canonical)
    assert not dto_matches_canonical({"inner_radius_m": 1.0, "radial_segments": "32"}, canonical)
