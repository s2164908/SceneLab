"""EpisodeProtocol v2 and the central sampling of episode perturbations (05 §13; 03 §15).

As in v1, perturbations are sampled here, in Python, with ``random.Random(seed)`` (MT19937) in a fixed
draw order, and the builder receives the sampled values (``in/episode.json``) and never resamples.
They never change the candidate or its hash.

* In-loop episodes: seed 0, no perturbation (seed 0 is never a replay seed).
* DVC replays, seeds 11, 22, 33: each robot's spawn moved up to 0.05 m sideways and turned up to
  3 degrees; every light and the sun scaled by one gain within 5%; each mover's schedule shifted by up
  to 0.25 s.
* DVC-heldout replays, seeds 44, 55, 66 (never seen in-loop or in DVC replays): 0.2 m, 10 degrees,
  10% and 1.0 s; seed 66 also swaps the reference controller and, when DM1a is promoted, adds the
  held-out camera (05 §13: "seed 66 swaps the reference controller ... and adds the held-out camera
  if DM1a is promoted"; 05 §12.1: "used only in DVC-heldout replays and only if DM1a is promoted").
  Seeds 44 and 55 are jitter only (the manager's reading, 22 Oct, HANDOFF §7; until then every
  held-out seed carried the camera).

Draw order for a seed: for each robot in id order, the lateral offset then the yaw offset; then the
light gain; then, for each mover (object with motion) in id order, its time offset.

How the template applies them (S3-B35, ``EpisodePerturbation.cs``, before the pre-roll): a robot's body moves
``lateral_m`` along its spawn's right and turns ``yaw_deg``; every light of the spec is multiplied by ``light_gain``;
a mover's offset d moves its schedule d seconds later (its pose at t is the keyframes' pose at t - d, held through the
pre-roll at its t = 0 pose); ``controller`` and ``heldout_camera`` as above.  ``config/heldout_replay_v1.json``
(``scenelab.runs_v2.heldout``) is the held-out replay config built on these values.
"""

from __future__ import annotations

import math
import random
from typing import Annotated, Final, Literal

from pydantic import Field

from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex
from scenelab.contracts.v2.common import EntityId, PlanarPose, SchemaVersionV2
from scenelab.contracts.v2.scene import SceneSpec

IN_LOOP_SEED: Final = 0
DVC_SEEDS: Final[tuple[int, ...]] = (11, 22, 33)
HELDOUT_SEEDS: Final[tuple[int, ...]] = (44, 55, 66)
CONTROLLER_SWAP_SEED: Final = 66
# The seeds whose inputs carry the held-out camera when DM1a is promoted (05 §13: seed 66 only).
HELDOUT_CAMERA_SEEDS: Final[tuple[int, ...]] = (CONTROLLER_SWAP_SEED,)

SeedSet = Literal["in_loop", "dvc", "heldout"]


class Jitter(ContractModel):
    lateral_m: FiniteFloat
    yaw_deg: FiniteFloat
    light_gain: FiniteFloat  # a fraction: 0.05 means within 5%
    mover_start_s: FiniteFloat


JITTER: Final[dict[str, Jitter]] = {
    "in_loop": Jitter(lateral_m=0.0, yaw_deg=0.0, light_gain=0.0, mover_start_s=0.0),
    "dvc": Jitter(lateral_m=0.05, yaw_deg=3.0, light_gain=0.05, mover_start_s=0.25),
    "heldout": Jitter(lateral_m=0.2, yaw_deg=10.0, light_gain=0.10, mover_start_s=1.0),
}


class EpisodeProtocolV2(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    protocol_id: Literal["episode_v2"] = "episode_v2"
    rng: Literal["python_random_mt19937_v1"] = "python_random_mt19937_v1"
    in_loop_seed: Literal[0] = 0
    dvc_seeds: list[int] = Field(default_factory=lambda: list(DVC_SEEDS))
    heldout_seeds: list[int] = Field(default_factory=lambda: list(HELDOUT_SEEDS))
    controller_swap_seed: Literal[66] = 66
    jitter: dict[SeedSet, Jitter] = Field(default_factory=lambda: dict(JITTER))  # type: ignore[arg-type]
    episode_s: Literal[30] = 30
    pre_roll_s: Literal[2] = 2
    fixed_delta_s: FiniteFloat = 0.02


EPISODE_V2: Final[EpisodeProtocolV2] = EpisodeProtocolV2()
EPISODE_V2_SHA256: Final[str] = EPISODE_V2.sha256()


class RobotPerturbation(ContractModel):
    lateral_m: FiniteFloat
    yaw_deg: FiniteFloat
    effective_spawn: PlanarPose


class EpisodeInputsV2(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    protocol_sha256: Sha256Hex
    spec_sha256: Sha256Hex
    seed: Annotated[int, Field(strict=True, ge=0)]
    seed_set: SeedSet
    robots: dict[EntityId, RobotPerturbation]
    light_gain: Annotated[FiniteFloat, Field(gt=0)]
    mover_time_offsets_s: dict[EntityId, FiniteFloat]
    controller: Literal["reference", "swapped"]
    heldout_camera: bool


def seed_set(seed: int) -> SeedSet:
    if seed == IN_LOOP_SEED:
        return "in_loop"
    if seed in DVC_SEEDS:
        return "dvc"
    if seed in HELDOUT_SEEDS:
        return "heldout"
    raise ValueError(f"seed {seed} belongs to no seed set of episode_v2")


def make_episode_inputs_v2(
    spec: SceneSpec,
    seed: int,
    *,
    dm1a_promoted: bool = False,
    protocol: EpisodeProtocolV2 = EPISODE_V2,
) -> EpisodeInputsV2:
    """The perturbations for one execution of ``spec`` (byte-identical on repeat calls)."""
    if protocol.sha256() != EPISODE_V2_SHA256:
        raise ValueError("only the locked EpisodeProtocol v2 may be used")
    which = seed_set(seed)
    j = protocol.jitter[which]
    rng = random.Random(seed)
    robots: dict[str, RobotPerturbation] = {}
    for rid in sorted(spec.robots):
        lateral = rng.uniform(-j.lateral_m, j.lateral_m) if j.lateral_m else 0.0
        yaw = rng.uniform(-j.yaw_deg, j.yaw_deg) if j.yaw_deg else 0.0
        spawn = spec.robots[rid].spawn
        r = math.radians(spawn.yaw_deg)
        right = (math.cos(r), -math.sin(r))  # the body's local +x (Unity yaw)
        p = spawn.position
        robots[rid] = RobotPerturbation(
            lateral_m=lateral,
            yaw_deg=yaw,
            effective_spawn=PlanarPose.model_validate(
                {
                    "position": {
                        "x": p.x + lateral * right[0],
                        "y": p.y,
                        "z": p.z + lateral * right[1],
                    },
                    "yaw_deg": spawn.yaw_deg + yaw,
                }
            ),
        )
    gain = 1.0 + (rng.uniform(-j.light_gain, j.light_gain) if j.light_gain else 0.0)
    movers = sorted(oid for oid, o in spec.objects.items() if o.motion.kind != "none")
    offsets = {
        oid: (rng.uniform(-j.mover_start_s, j.mover_start_s) if j.mover_start_s else 0.0)
        for oid in movers
    }
    swapped = seed == protocol.controller_swap_seed
    return EpisodeInputsV2(
        protocol_sha256=protocol.sha256(),
        spec_sha256=spec.sha256(),
        seed=seed,
        seed_set=which,
        robots=robots,
        light_gain=gain,
        mover_time_offsets_s=offsets,
        controller="swapped" if swapped else "reference",
        heldout_camera=seed in HELDOUT_CAMERA_SEEDS and dm1a_promoted,
    )
