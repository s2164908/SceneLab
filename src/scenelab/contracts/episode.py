"""EpisodeProtocol v1 and central generation of episode perturbations (plan §2.1/§2.2, T04).

Episode inputs are generated here, centrally, with ``random.Random(seed)`` drawing x offset, yaw
offset and lamp gain *in that order*.  Unity receives the sampled values and never resamples.
Perturbations never mutate the candidate or its hash: geometry, y, centreline, radii, waypoints
and goal geometry stay unchanged.
"""

from __future__ import annotations

import random
from typing import Annotated, Final, Literal

from pydantic import Field, ValidationError, field_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, Seed, Sha256Hex
from scenelab.contracts.errors import (
    ErrorCode,
    SceneLabError,
    SpecInvalidError,
    field_errors_from_validation_error,
)
from scenelab.contracts.scene import Pose, SceneSpec

LATERAL_X_RANGE_M: Final[tuple[float, float]] = (-0.05, 0.05)
HEADING_YAW_RANGE_DEG: Final[tuple[float, float]] = (-2.0, 2.0)
LAMP_GAIN_RANGE: Final[tuple[float, float]] = (0.95, 1.05)

_Range = Annotated[list[FiniteFloat], Field(min_length=2, max_length=2)]


def _locked(name: str, value: list[float], expected: tuple[float, float]) -> list[float]:
    if tuple(float(v) for v in value) != expected:
        raise ValueError(f"{name} is locked to {list(expected)} for episode_v1")
    return [float(v) for v in value]


class EpisodeProtocol(ContractModel):
    protocol_id: Literal["episode_v1"] = "episode_v1"
    rng: Literal["python_random_mt19937_v1"] = "python_random_mt19937_v1"
    lateral_x_range_m: _Range = Field(default_factory=lambda: list(LATERAL_X_RANGE_M))
    heading_yaw_range_deg: _Range = Field(default_factory=lambda: list(HEADING_YAW_RANGE_DEG))
    lamp_gain_range: _Range = Field(default_factory=lambda: list(LAMP_GAIN_RANGE))
    geometry_fixed: Literal[True] = True
    vertical_pose_fixed: Literal[True] = True

    @field_validator("lateral_x_range_m")
    @classmethod
    def _x(cls, v: list[float]) -> list[float]:
        return _locked("lateral_x_range_m", v, LATERAL_X_RANGE_M)

    @field_validator("heading_yaw_range_deg")
    @classmethod
    def _yaw(cls, v: list[float]) -> list[float]:
        return _locked("heading_yaw_range_deg", v, HEADING_YAW_RANGE_DEG)

    @field_validator("lamp_gain_range")
    @classmethod
    def _gain(cls, v: list[float]) -> list[float]:
        return _locked("lamp_gain_range", v, LAMP_GAIN_RANGE)


EPISODE_V1: Final[EpisodeProtocol] = EpisodeProtocol()
EPISODE_V1_SHA256: Final[str] = EPISODE_V1.sha256()


class EpisodeInputs(ContractModel):
    protocol_sha256: Sha256Hex
    seed: Seed
    lateral_x_offset_m: Annotated[
        FiniteFloat, Field(ge=LATERAL_X_RANGE_M[0], le=LATERAL_X_RANGE_M[1])
    ]
    heading_yaw_offset_deg: Annotated[
        FiniteFloat, Field(ge=HEADING_YAW_RANGE_DEG[0], le=HEADING_YAW_RANGE_DEG[1])
    ]
    lamp_gain: Annotated[FiniteFloat, Field(ge=LAMP_GAIN_RANGE[0], le=LAMP_GAIN_RANGE[1])]
    effective_robot_pose: Pose
    effective_lamp_intensity: Annotated[FiniteFloat, Field(ge=0, le=5000 * LAMP_GAIN_RANGE[1])]


def make_episode_inputs(spec: SceneSpec, protocol: EpisodeProtocol, seed: int) -> EpisodeInputs:
    """Sample the episode perturbations for ``seed`` (byte-identical on repeat calls).

    Draw order is x offset, yaw offset, lamp gain, each ``Random.uniform`` over its protocol
    range.  The effective pose adds the x and yaw offsets to the spawn pose; y, z, pitch and roll
    are unchanged (``geometry_fixed`` / ``vertical_pose_fixed``).
    """
    if protocol.protocol_id != "episode_v1" or protocol.sha256() != EPISODE_V1_SHA256:
        raise SceneLabError(
            "only the locked EpisodeProtocol v1 may be used", code=ErrorCode.POLICY_DENIED
        )
    rng = random.Random(seed)
    x_offset = rng.uniform(*protocol.lateral_x_range_m)
    yaw_offset = rng.uniform(*protocol.heading_yaw_range_deg)
    lamp_gain = rng.uniform(*protocol.lamp_gain_range)
    spawn = spec.robot.spawn
    try:
        return EpisodeInputs(
            protocol_sha256=protocol.sha256(),
            seed=seed,
            lateral_x_offset_m=x_offset,
            heading_yaw_offset_deg=yaw_offset,
            lamp_gain=lamp_gain,
            effective_robot_pose=Pose(
                x=spawn.x + x_offset,
                y=spawn.y,
                z=spawn.z,
                yaw_deg=spawn.yaw_deg + yaw_offset,
                pitch_deg=spawn.pitch_deg,
                roll_deg=spawn.roll_deg,
            ),
            effective_lamp_intensity=spec.robot.headlight_intensity * lamp_gain,
        )
    except ValidationError as exc:
        raise SpecInvalidError(
            field_errors_from_validation_error(exc), what="episode inputs"
        ) from None
