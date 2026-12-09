"""S3-B35: the template's reader of ``in/episode.json`` (``EpisodeInputs.cs``) against the bytes Python writes.

``make_episode_inputs_v2`` samples every perturbation; the episode applies what the C# reader returns. Run through
``tools/SceneSpecV2Check episode-inputs``: every value the reader returns is Python's, bit for bit, for every seed set and
for the three references of the held-out dry run; a seed-only file is the nominal episode; a whole file with a value the
episode cannot apply is refused.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.episode import make_episode_inputs_v2
from scenelab.contracts.v2.scene import SceneSpec

REPO = Path(__file__).resolve().parents[2]
SPECS = (
    "catalogue/apartment_v1/reference/scene.json",
    "fixtures/v2/apartment_v1/variants/humanoid/scene.json",
    "catalogue/street_yard_v1/reference/scene.json",
)


def _read(check: Any, path: Path) -> dict[str, Any]:
    result = check("episode-inputs", str(path))
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)  # type: ignore[no-any-return]


@pytest.mark.parametrize("spec_path", SPECS)
@pytest.mark.parametrize("seed", [0, 11, 44, 66])
def test_the_reader_returns_pythons_values(
    check: Any, tmp_path: Path, spec_path: str, seed: int
) -> None:
    spec = SceneSpec.model_validate_json((REPO / spec_path).read_bytes())
    inputs = make_episode_inputs_v2(spec, seed, dm1a_promoted=True)
    path = tmp_path / "episode.json"
    path.write_bytes(inputs.canonical_json())
    read = _read(check, path)
    assert read["form"] == "episode_v2"
    assert (read["seed"], read["seed_set"]) == (inputs.seed, inputs.seed_set)
    assert (read["spec_sha256"], read["protocol_sha256"]) == (
        inputs.spec_sha256,
        inputs.protocol_sha256,
    )
    assert read["light_gain"] == inputs.light_gain
    assert read["mover_time_offsets_s"] == inputs.mover_time_offsets_s
    assert (read["controller"], read["heldout_camera"]) == (
        inputs.controller,
        inputs.heldout_camera,
    )
    assert set(read["robots"]) == set(inputs.robots)
    for rid, robot in inputs.robots.items():
        got = read["robots"][rid]
        spawn = robot.effective_spawn
        assert (got["lateral_m"], got["yaw_deg"]) == (robot.lateral_m, robot.yaw_deg)
        assert got["effective_spawn"] == {
            "x": spawn.position.x,
            "y": spawn.position.y,
            "z": spawn.position.z,
            "yaw_deg": spawn.yaw_deg,
        }


def test_a_seed_only_file_is_the_nominal_episode(check: Any, tmp_path: Path) -> None:
    path = tmp_path / "episode.json"
    path.write_bytes(
        canonical_json_bytes({"seed": 66, "seed_set": "replay", "spec_sha256": "a" * 64})
    )
    read = _read(check, path)
    assert read["form"] == "seed_only" and read["seed"] == 66
    assert (read["controller"], read["heldout_camera"], read["light_gain"]) == (
        "reference",
        False,
        1.0,
    )
    assert read["robots"] == {} and read["mover_time_offsets_s"] == {}
    path.write_bytes(b"{}")
    assert _read(check, path)["seed_set"] == "in_loop"


@pytest.mark.parametrize(
    "change",
    [
        {"controller": "other"},
        {"light_gain": 0.0},
        {"seed_set": "replay"},
        {"heldout_camera": "yes"},
    ],
)
def test_a_whole_file_with_a_value_the_episode_cannot_apply_is_refused(
    check: Any, tmp_path: Path, change: dict[str, Any]
) -> None:
    spec = SceneSpec.model_validate_json((REPO / SPECS[0]).read_bytes())
    document = json.loads(make_episode_inputs_v2(spec, 66).canonical_json())
    document.update(change)
    path = tmp_path / "episode.json"
    path.write_bytes(canonical_json_bytes(document))
    assert check("episode-inputs", str(path)).returncode == 1


def test_a_whole_file_missing_a_field_is_refused(check: Any, tmp_path: Path) -> None:
    spec = SceneSpec.model_validate_json((REPO / SPECS[0]).read_bytes())
    document = json.loads(make_episode_inputs_v2(spec, 44).canonical_json())
    del document["mover_time_offsets_s"]
    path = tmp_path / "episode.json"
    path.write_bytes(canonical_json_bytes(document))
    result = check("episode-inputs", str(path))
    assert result.returncode == 1 and "mover_time_offsets_s" in result.stderr
