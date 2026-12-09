from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.buoyancy_statics import equilibrium_from_manifest_body, predict_equilibrium


def _box(centre: tuple[float, float, float], size: tuple[float, float, float]) -> dict[str, Any]:
    return {
        "shape": "box",
        "centre_m": list(centre),
        "size_m": list(size),
        "rotation_xyzw": [0, 0, 0, 1],
    }


def test_a_symmetric_floating_slab_sits_level_with_the_archimedes_fraction() -> None:
    # A 0.6 m3 slab (0.5 x 0.4 x 3 m) of 300 kg floats half submerged and level. (A 1 m cube would
    # float unstably, so the solver would rightly not call it level.)
    result = predict_equilibrium(
        [_box((0.0, 0.0, 0.0), (0.5, 0.4, 3.0))],
        [{"mass_kg": 300.0, "com_m": [0.0, 0.0, 0.0]}],
    )
    assert result.floats
    assert result.submerged_fraction == pytest.approx(0.5)
    assert result.pitch_nose_down_deg == pytest.approx(0.0, abs=0.3)
    assert result.stable is True


def test_a_body_that_outweighs_its_displacement_sinks() -> None:
    result = predict_equilibrium(
        [_box((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))],
        [{"mass_kg": 1200.0, "com_m": [0.0, 0.0, 0.0]}],
    )
    assert not result.floats
    assert result.submerged_fraction == 1.0
    assert result.pitch_nose_down_deg is None


def test_weight_forward_of_the_buoyancy_centre_pitches_the_bow_down() -> None:
    parts = [_box((0.0, 0.0, 0.0), (0.5, 0.4, 3.0))]
    forward = [
        {"mass_kg": 270.0, "com_m": [0.0, 0.0, 0.0]},
        {"mass_kg": 30.0, "com_m": [0.0, 0.0, 1.2]},
    ]
    result = predict_equilibrium(parts, forward)
    assert result.floats and result.pitch_nose_down_deg is not None
    assert result.pitch_nose_down_deg > 1.0
    assert result.stable is True
    aft = [
        {"mass_kg": 270.0, "com_m": [0.0, 0.0, 0.0]},
        {"mass_kg": 30.0, "com_m": [0.0, 0.0, -1.2]},
    ]
    mirrored = predict_equilibrium(parts, aft)
    assert mirrored.pitch_nose_down_deg == pytest.approx(-result.pitch_nose_down_deg, abs=0.3)


def test_a_load_the_buoyancy_centre_cannot_follow_has_no_equilibrium() -> None:
    # 200 of 500 kg sits 1.2 m forward of a nearly submerged slab: the centre of buoyancy cannot move
    # that far, so there is no floating attitude within +-60 degrees.
    result = predict_equilibrium(
        [_box((0.0, 0.0, 0.0), (0.5, 0.4, 3.0))],
        [
            {"mass_kg": 300.0, "com_m": [0.0, 0.0, 0.0]},
            {"mass_kg": 200.0, "com_m": [0.0, 0.0, 1.2]},
        ],
    )
    assert result.floats
    assert result.pitch_nose_down_deg is None


def test_the_submerged_fraction_is_the_mass_over_the_displaced_volume() -> None:
    parts = [
        _box((0.0, 0.092, 0.0), (0.31, 0.184, 0.42)),
        {
            "shape": "sphere",
            "centre_m": [0.0, 0.0, 0.0],
            "radius_m": 0.05,
            "rotation_xyzw": [0, 0, 0, 1],
        },
    ]
    volume = 0.31 * 0.184 * 0.42 + 4.0 / 3.0 * math.pi * 0.05**3
    result = predict_equilibrium(parts, [{"mass_kg": 18.0, "com_m": [0.0, 0.05, 0.0]}])
    assert result.submerged_fraction == pytest.approx(18.0 / (1000.0 * volume), rel=0.01)


def test_an_unsupported_shape_is_refused() -> None:
    with pytest.raises(NotImplementedError):
        predict_equilibrium(
            [{"shape": "capsule", "centre_m": [0, 0, 0], "radius_m": 0.1, "height_m": 0.5}],
            [{"mass_kg": 1.0, "com_m": [0, 0, 0]}],
        )


def test_the_offline_pitch_matches_the_retained_unity_float() -> None:
    """The cap-7 run in artifacts/stage31-pitch-c7-r1 (real Unity, wheeled as-built Jackal)."""
    bundle = Path(repo_root()) / "artifacts" / "stage31-pitch-c7-r1"
    if not (bundle / "build_manifest.json").is_file():
        pytest.skip("the retained pitch bundle is not in this checkout")
    manifest = json.loads((bundle / "build_manifest.json").read_text(encoding="utf-8"))
    metrics = json.loads((bundle / "forced_entry" / "metrics.json").read_text(encoding="utf-8"))
    body = next(b for b in manifest["forced_entry_bodies"] if b["id"] == "jackal")
    predicted = equilibrium_from_manifest_body(body)
    assert predicted.floats and predicted.stable is True
    assert predicted.submerged_fraction == pytest.approx(
        metrics["predicted_submerged_fraction"], abs=2e-3
    )
    assert predicted.pitch_nose_down_deg == pytest.approx(
        metrics["equilibrium_pitch_nose_down_deg"], abs=2.0
    )
