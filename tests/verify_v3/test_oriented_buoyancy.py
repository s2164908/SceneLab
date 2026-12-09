from __future__ import annotations

import math
import shutil
from pathlib import Path

import pytest

from scenelab.contracts.common import loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.closure import load_task
from scenelab.verify_v3.predicates import _oriented_share
from scenelab.verify_v3.rotations import Rotations

LEVEL = (0.0, 0.0, 0.0, 1.0)


def _about(axis: str, degrees: float) -> tuple[float, float, float, float]:
    half = math.radians(degrees) / 2
    vector = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis]
    return (
        vector[0] * math.sin(half),
        vector[1] * math.sin(half),
        vector[2] * math.sin(half),
        math.cos(half),
    )


def test_a_level_box_is_submerged_in_proportion_to_the_water_height() -> None:
    share = _oriented_share(
        LEVEL, LEVEL, [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], chassis_y=0.0, surface_y=-0.25
    )
    assert share == pytest.approx(0.25, abs=1e-9)


def test_a_tilted_box_with_the_surface_through_its_centre_is_half_submerged() -> None:
    share = _oriented_share(
        _about("z", 45.0), LEVEL, [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], chassis_y=0.0, surface_y=0.0
    )
    assert share == pytest.approx(0.5, abs=1e-9)


def test_pitch_moves_a_part_that_sits_ahead_of_the_chassis_origin() -> None:
    # A part 1 m ahead (local z) of the chassis origin goes down when the bow pitches down.
    level = _oriented_share(
        LEVEL, LEVEL, [0.0, 0.0, 1.0], [0.1, 0.1, 0.1], chassis_y=0.05, surface_y=0.0
    )
    pitched = _oriented_share(
        _about("x", 30.0), LEVEL, [0.0, 0.0, 1.0], [0.1, 0.1, 0.1], chassis_y=0.05, surface_y=0.0
    )
    assert level == 0.0
    assert pitched == pytest.approx(1.0, abs=1e-9)


def test_unit_quaternions_are_required(tmp_path: Path) -> None:
    path = tmp_path / "rotations.csv"
    path.write_text("frame,t,actor_id,part_id,qx,qy,qz,qw\n1,0.02,a,b,0,0,0,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unit quaternion"):
        Rotations.parse(path)


def _bundle(tmp_path: Path) -> Path:
    source = repo_root() / "artifacts" / "stage31-rotations-c7-r1"
    if not (source / "forced_entry" / "telemetry" / "rotations.csv").is_file():
        pytest.skip("the pitched cap-7 float bundle is not in this checkout")
    target = tmp_path / "bundle"
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("*.log", "*.xml"))
    return target


def _forced_entry_verification(directory: Path):
    job = loads_strict((directory / "job.json").read_bytes())
    summary = loads_strict((directory / "summary.json").read_bytes())
    return verify_episode(
        task=load_task(job["task_id"]),
        candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        evidence_dir=directory,
        summary=summary,
        goal=job["goal"],
        # this bundle predates the main episode's rotations.csv; the forced-entry one is the subject
        require_capability_files=False,
    )


def _forced_entry_metrics(directory: Path) -> dict[str, float]:
    return _forced_entry_verification(directory).metrics


def test_the_pitched_float_matches_the_prediction_only_with_its_rotations(tmp_path: Path) -> None:
    directory = _bundle(tmp_path)
    measured = _forced_entry_metrics(directory)
    assert measured["forced_entry_buoyancy_orientation_measured"] == 1.0
    assert measured["forced_entry_buoyancy_matches_prediction"] == 1.0
    assert (
        abs(
            measured["forced_entry_observed_submerged_fraction"]
            - measured["forced_entry_predicted_submerged_fraction"]
        )
        <= 0.03
    )

    (directory / "forced_entry" / "telemetry" / "rotations.csv").unlink()
    # Legacy path (rotations not required): the float is judged level.
    level = _forced_entry_metrics(directory)
    assert level["forced_entry_buoyancy_orientation_measured"] == 0.0
    assert level["forced_entry_buoyancy_matches_prediction"] == 0.0


def test_a_cap7_bundle_without_rotations_is_not_evidence(tmp_path: Path) -> None:
    """X3: rotations.csv is a required file of capability 7; there is no level fallback."""
    directory = _bundle(tmp_path)
    (directory / "telemetry" / "rotations.csv").unlink(missing_ok=True)
    job = loads_strict((directory / "job.json").read_bytes())
    verification = verify_episode(
        task=load_task(job["task_id"]),
        candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        evidence_dir=directory,
        summary=loads_strict((directory / "summary.json").read_bytes()),
        goal=job["goal"],
    )
    assert not verification.passed
    assert verification.predicates["evidence_integrity"] is False
    assert "rotations.csv" in str(verification.error)
