"""The frozen per-capability perturbation profile (``config/stage31_perturbations.json``).

Plan section 1: the seed draws the spawn, timing and start-state jitter of every execution and of the
replay.  The Unity harness (``EpisodePerturbationV3``) reads this file, applies the draws before the
episode starts and writes the applied values and this file's SHA-256 into the episode receipt.  Here
the file is validated (every capability present, every magnitude finite, non-negative and under a
ceiling) and hashed; ``stage31_lock.py`` pins the hash.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Final

from scenelab.paths import repo_root

SCHEMA_VERSION: Final = "stage31-perturbations/v1"
PROFILE_PATH: Final = Path("config") / "stage31_perturbations.json"

# Ceilings: a magnitude above one of these is a new task, not robustness jitter.
CEILINGS: Final[dict[str, float]] = {
    "actor_lateral_m": 0.25,
    "actor_along_m": 0.5,
    "actor_yaw_deg": 5.0,
    "prop_lateral_m": 0.05,
    "prop_along_m": 0.05,
    "prop_yaw_deg": 5.0,
    "fixture_lateral_m": 0.05,
    "fixture_along_m": 0.05,
    "fixture_yaw_deg": 5.0,
    "ball_lateral_m": 0.01,
    "start_delay_s": 0.5,
    "release_height_m": 0.05,
    "release_speed_mps": 0.1,
}


class PerturbationProfileError(ValueError):
    """The profile file is malformed or out of bounds."""


def profile_sha256(repo: Path | None = None) -> str:
    return hashlib.sha256(((repo or repo_root()) / PROFILE_PATH).read_bytes()).hexdigest()


def load_profile(repo: Path | None = None) -> dict[str, dict[str, float]]:
    """Return ``{capability: {magnitude: value}}`` after validating the file."""
    path = (repo or repo_root()) / PROFILE_PATH
    document: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        raise PerturbationProfileError(f"{path}: schema_version is not {SCHEMA_VERSION}")
    capabilities = document.get("capabilities")
    if not isinstance(capabilities, dict):
        raise PerturbationProfileError(f"{path}: capabilities is not an object")
    expected = {str(capability) for capability in range(1, 10)}
    if set(capabilities) != expected:
        raise PerturbationProfileError(
            f"{path}: capabilities {sorted(capabilities)} are not exactly 1..9"
        )
    profile: dict[str, dict[str, float]] = {}
    for capability, row in capabilities.items():
        if not isinstance(row, dict) or set(row) != set(CEILINGS):
            raise PerturbationProfileError(f"{path}: capability {capability} keys are wrong")
        values: dict[str, float] = {}
        for key, value in row.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PerturbationProfileError(f"{path}: {capability}.{key} is not a number")
            number = float(value)
            if not math.isfinite(number) or number < 0.0 or number > CEILINGS[key]:
                raise PerturbationProfileError(
                    f"{path}: {capability}.{key}={number} is outside [0, {CEILINGS[key]}]"
                )
            values[key] = number
        profile[capability] = values
    return profile
