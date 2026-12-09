"""The frozen perturbation profile is complete, bounded and pinned."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.paths import repo_root
from scenelab.stage31 import perturbation_profile as profile_module
from scenelab.stage31.lock import lock_document


def test_the_committed_profile_validates() -> None:
    profile = profile_module.load_profile()
    assert set(profile) == {str(c) for c in range(1, 10)}
    for row in profile.values():
        assert set(row) == set(profile_module.CEILINGS)


def test_every_capability_perturbs_something() -> None:
    """A capability whose profile is all zeros would make its seeds identical again."""
    for capability, row in profile_module.load_profile().items():
        assert any(value > 0.0 for value in row.values()), capability


def test_an_out_of_bounds_magnitude_is_refused(tmp_path: Path) -> None:
    document = json.loads((repo_root() / profile_module.PROFILE_PATH).read_text("utf-8"))
    document["capabilities"]["2"]["actor_lateral_m"] = 1.0
    target = tmp_path / profile_module.PROFILE_PATH
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(profile_module.PerturbationProfileError):
        profile_module.load_profile(tmp_path)


def test_a_missing_capability_is_refused(tmp_path: Path) -> None:
    document = json.loads((repo_root() / profile_module.PROFILE_PATH).read_text("utf-8"))
    del document["capabilities"]["9"]
    target = tmp_path / profile_module.PROFILE_PATH
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(profile_module.PerturbationProfileError):
        profile_module.load_profile(tmp_path)


def test_the_lock_pins_the_profile_hash() -> None:
    document = lock_document()
    assert document["locks"]["perturbation_profile_sha256"] == profile_module.profile_sha256()
