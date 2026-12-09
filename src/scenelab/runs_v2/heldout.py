"""The held-out replay config (S3-B35; 05 §12.1 and §13; 06 §4.2): what a DVC-heldout replay is, in one frozen file.

``config/heldout_replay_v1.json`` names the held-out seeds and their jitter (EpisodeProtocol v2's), the cells it
applies to, the components DVC-heldout is reported by (``replay.dvc_heldout``), the controller swap of seed 66 for each
robot and the held-out camera.  :func:`load_heldout_config` reads it strictly and refuses a file that disagrees with the
locked protocol (``contracts.v2.episode``) or with the replay plumbing (``runs_v2.replay``);
``tests/runs_v2/test_heldout_config.py`` also holds its controller and camera settings equal to the template's constants
(``JackalBody.cs``, ``JackalDriver.cs``, ``HumanoidDriver.cs``, ``EpisodeCapture.cs``).  The values reach Unity as
``in/episode.json`` (``make_episode_inputs_v2``) and the template applies them before the pre-roll
(``EpisodePerturbation.cs``; docs/unity_io_contract_v2.md §16).  Prereg-1 freezes the file with the replay jitter
(``scripts/prereg1_package.py``, item 6).  Deterministic; no model.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal

from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex
from scenelab.contracts.v2.episode import (
    CONTROLLER_SWAP_SEED,
    EPISODE_V2,
    EPISODE_V2_SHA256,
    HELDOUT_CAMERA_SEEDS,
    HELDOUT_SEEDS,
    Jitter,
)
from scenelab.contracts.v2.scene import RobotDriver
from scenelab.paths import repo_root
from scenelab.runs_v2.replay import replay_seeds

CONFIG_PATH: Final = Path("config") / "heldout_replay_v1.json"


class ControllerSwap(ContractModel):
    reference_driver: RobotDriver
    reference: str
    swapped: str
    # the swapped controller's settings that the template's constants must equal (the test reads the C# sources)
    settings: dict[str, FiniteFloat | str]
    unchanged: list[str]


class HeldoutCamera(ContractModel):
    camera: Literal["heldout"]
    rule: str
    kind: Literal["probe_heldout"]
    schedule_of_stream: Literal["B"]
    seeds: list[int]
    condition: Literal["dm1a_promoted"]


class HeldoutReplayConfig(ContractModel):
    schema_version: Literal["1.0"]
    config_id: Literal["heldout_replay_v1"]
    protocol_sha256: Sha256Hex
    applies_to: str
    tracks: list[Literal["G", "R"]]
    seeds: list[int]
    jitter: Jitter
    components: dict[Literal["jitter_only", "controller_swap"], list[int]]
    controller_swap_seed: int
    controller_swaps: dict[Literal["jackal_ab_v1", "humanoid_kin_v1"], ControllerSwap]
    heldout_camera: HeldoutCamera
    episode_inputs: str


def check_heldout_config(config: HeldoutReplayConfig) -> list[str]:
    """Every disagreement between the config and the locked protocol and replay plumbing (empty when it agrees)."""
    problems: list[str] = []
    if config.protocol_sha256 != EPISODE_V2_SHA256:
        problems.append("protocol_sha256 is not the locked EpisodeProtocol v2's")
    if tuple(config.seeds) != HELDOUT_SEEDS:
        problems.append(f"seeds {config.seeds} are not the protocol's {list(HELDOUT_SEEDS)}")
    if config.jitter != EPISODE_V2.jitter["heldout"]:
        problems.append("jitter is not the protocol's held-out jitter")
    if config.controller_swap_seed != CONTROLLER_SWAP_SEED:
        problems.append(f"controller_swap_seed is not {CONTROLLER_SWAP_SEED}")
    expected_components = {
        "jitter_only": list(HELDOUT_SEEDS[:2]),
        "controller_swap": list(HELDOUT_SEEDS[2:]),
    }
    if dict(config.components) != expected_components:
        problems.append(f"components are not replay.dvc_heldout's {expected_components}")
    tracks = sorted(t for t in ("G", "R") if set(HELDOUT_SEEDS) <= set(replay_seeds(t)))
    if sorted(config.tracks) != tracks:
        problems.append(
            f"tracks {config.tracks} are not the tracks replay_seeds gives held-out seeds ({tracks})"
        )
    if tuple(config.heldout_camera.seeds) != HELDOUT_CAMERA_SEEDS:
        problems.append(
            f"the held-out camera's seeds {config.heldout_camera.seeds} are not make_episode_inputs_v2's {list(HELDOUT_CAMERA_SEEDS)}"
        )
    return problems


def load_heldout_config(path: Path | None = None) -> HeldoutReplayConfig:
    """The frozen held-out replay config; a file that disagrees with the protocol is refused."""
    file = path or repo_root() / CONFIG_PATH
    config = HeldoutReplayConfig.model_validate_json(file.read_bytes())
    problems = check_heldout_config(config)
    if problems:
        raise ValueError(f"{file}: " + "; ".join(problems))
    return config
