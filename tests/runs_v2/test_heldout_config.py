"""S3-B35: the held-out replay config (``config/heldout_replay_v1.json``) against the protocol, the replay plumbing and the template.

The file must agree with EpisodeProtocol v2 (seeds, jitter, the swap seed, the held-out camera's seeds) and with
``replay.dvc_heldout``'s components; its controller and camera settings must equal the template's C# constants, read
from the sources, so a change on either side without the other fails here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scenelab.contracts.v2.episode import HELDOUT_SEEDS, make_episode_inputs_v2
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.heldout import CONFIG_PATH, load_heldout_config
from scenelab.runs_v2.replay import dvc_heldout

REPO = Path(__file__).resolve().parents[2]
RUNTIME = REPO / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Runtime"


def _float_constant(source: Path, name: str) -> float:
    match = re.search(rf"const float {name} = ([0-9.]+)f;", source.read_text(encoding="utf-8"))
    assert match, f"{source.name} has no float constant {name}"
    return float(match.group(1))


def _method(source: Path, name: str) -> str:
    text = source.read_text(encoding="utf-8")
    start = text.index(f"public void {name}()")
    return text[start : text.index("\n        }\n", start)]


def test_the_committed_config_agrees_with_the_protocol() -> None:
    config = load_heldout_config()
    assert config.seeds == [44, 55, 66] and config.controller_swap_seed == 66
    assert config.tracks == ["G"]
    assert set(config.controller_swaps) == {"jackal_ab_v1", "humanoid_kin_v1"}


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("seeds", [44, 55, 77]),
        ("controller_swap_seed", 55),
        ("components", {"jitter_only": [44], "controller_swap": [55, 66]}),
        ("tracks", ["G", "R"]),
        ("protocol_sha256", "0" * 64),
        ("jitter", {"lateral_m": 0.05, "yaw_deg": 3.0, "light_gain": 0.05, "mover_start_s": 0.25}),
    ],
)
def test_a_config_that_disagrees_with_the_protocol_is_refused(
    tmp_path: Path, key: str, value: object
) -> None:
    document = json.loads((REPO / CONFIG_PATH).read_text(encoding="utf-8"))
    document[key] = value
    path = tmp_path / "heldout.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match=key.split("_")[0]):
        load_heldout_config(path)


def test_the_components_are_the_ones_dvc_heldout_reports() -> None:
    config = load_heldout_config()
    out = dvc_heldout({})  # no report yet: every seed is listed, as failed
    assert list(out.jitter_only.per_seed) == config.components["jitter_only"]
    assert list(out.controller_swap.per_seed) == config.components["controller_swap"]
    assert list(out.overall.per_seed) == config.seeds


def test_the_episode_inputs_swap_and_add_the_camera_on_the_configs_seeds() -> None:
    config = load_heldout_config()
    spec = SceneSpec.model_validate_json(
        (REPO / "catalogue" / "street_yard_v1" / "reference" / "scene.json").read_bytes()
    )
    for seed in (0, 11, 22, 33, *HELDOUT_SEEDS):
        promoted = make_episode_inputs_v2(spec, seed, dm1a_promoted=True)
        assert (promoted.controller == "swapped") == (seed == config.controller_swap_seed)
        assert promoted.heldout_camera == (seed in config.heldout_camera.seeds)
        assert not make_episode_inputs_v2(spec, seed).heldout_camera  # only when DM1a is promoted


def test_the_jackal_swap_settings_are_the_templates_constants() -> None:
    settings = load_heldout_config().controller_swaps["jackal_ab_v1"].settings
    body = RUNTIME / "Jackal" / "JackalBody.cs"
    assert settings["rotate_in_place_above_deg"] == _float_constant(body, "SwapRotateAboveDeg")
    assert settings["heading_gain_per_s"] == _float_constant(body, "SwapHeadingGain")
    assert settings["stopping_distance_m"] == _float_constant(body, "SwapStoppingDistanceM")
    assert settings["replan_interval_s"] == _float_constant(body, "ReplanIntervalS")
    assert settings["max_speed_cap_m_s"] == _float_constant(body, "MaxSpeedMS")
    assert settings["max_yaw_rate_rad_s"] == _float_constant(body, "MaxYawRateRadS")
    swap = _method(RUNTIME / "Jackal" / "JackalDriver.cs", "ApplyHeldOutSwap")
    assert f"ObstacleAvoidanceType.{settings['obstacle_avoidance']}" in swap
    assert "updatePosition = false" in swap and "JackalBody.SwapStoppingDistanceM" in swap
    # the speed limit is the reference follower's, from the spec (SpeedLimitMS), never the template's cap alone
    driver = (RUNTIME / "Jackal" / "JackalDriver.cs").read_text(encoding="utf-8")
    assert "public float SpeedLimitMS => Mathf.Min(maxSpeed, JackalBody.MaxSpeedMS);" in driver
    assert "_agent.speed = SpeedLimitMS;" in swap
    assert (
        driver.count("float vmax = SpeedLimitMS;") == 2
    )  # the reference's Follow and the swap's SteerByAgent


def test_the_humanoid_swap_changes_exactly_the_two_fields_of_the_config() -> None:
    settings = load_heldout_config().controller_swaps["humanoid_kin_v1"].settings
    driver = RUNTIME / "Humanoid" / "HumanoidDriver.cs"
    assert settings["replan_interval_s"] == _float_constant(driver, "HeldOutReplanIntervalS")
    swap = _method(driver, "ApplyHeldOutSwap")
    statements = [line.strip() for line in swap.splitlines()[2:] if line.strip().endswith(";")]
    assert statements == [
        f"_agent.obstacleAvoidanceType = ObstacleAvoidanceType.{settings['obstacle_avoidance']};",
        "replanIntervalS = HeldOutReplanIntervalS;",
    ]


def test_the_heldout_camera_names_are_the_captures() -> None:
    camera = load_heldout_config().heldout_camera
    capture = (RUNTIME / "Episode" / "EpisodeCapture.cs").read_text(encoding="utf-8")
    assert f'public const string HeldOutCamera = "{camera.camera}";' in capture
    assert f'public const string ShadowStream = "{camera.schedule_of_stream}";' in capture
    assert camera.kind == f"probe_{camera.camera}"
