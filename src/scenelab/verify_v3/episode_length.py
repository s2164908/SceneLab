"""The episode's length as the receipt states it, checked against the bytes (DEC-83).

An episode ends at its time limit (the default) or, for capability 3 only, early at the landing
window (``landing_window``: lane B ends the run at landing + 2.5 s).  The receipt carries
``episode_frames`` and ``episode_end_reason``; nothing in the verifier assumes a fixed length, and
the receipt is held to what the telemetry and the humanoid audit actually contain:

* ``episode_frames`` equals the number of telemetry frames after t = 0;
* ``episode_physics_steps`` equals four steps per frame, and the humanoid audit has exactly that
  many rows;
* a ``time_limit`` episode has exactly the capability's length from the lock
  (``episode_frames_by_capability``: the runtime default, not anything a bundle says); a
  ``landing_window`` episode is at most that long;
* ``landing_window`` is accepted for capability 3 only, and only when the verifier's own landing
  plus the truth's ``landing_s`` lies inside the clip (see ``hurdle_window_complete``).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.telemetry import Telemetry
from scenelab.verify_v3.thresholds import expected_episode_frames

END_REASONS: Final = ("time_limit", "landing_window")
DEFAULT_END_REASON: Final = "time_limit"
STEPS_PER_FRAME: Final = 4


def episode_end_reason(receipt: Mapping[str, Any] | None) -> str:
    value = (receipt or {}).get("episode_end_reason", DEFAULT_END_REASON)
    return value if isinstance(value, str) else "invalid"


def episode_length_failures(
    receipt: Mapping[str, Any] | None,
    telemetry: Telemetry | None,
    humanoid: HumanoidAudit | None,
    *,
    capability: int,
    require_frames: bool = True,
    sub_episode: bool = False,
) -> list[str]:
    """Why the receipt's episode length does not match the bytes (empty when it does)."""
    if receipt is None:
        return ["no_episode_receipt"]
    failures: list[str] = []
    reason = episode_end_reason(receipt)
    if reason not in END_REASONS:
        failures.append(f"episode_end_reason:{reason}")
    elif reason == "landing_window" and (capability != 3 or sub_episode):
        failures.append(f"landing_window_for_capability_{capability}")
    frames = receipt.get("episode_frames")
    if isinstance(frames, bool) or not isinstance(frames, int) or frames <= 0:
        if require_frames:
            failures.append("episode_frames_missing")
        return failures
    expected = expected_episode_frames(capability)
    if reason == "time_limit" and frames != expected:
        failures.append(f"episode_frames:{frames}!=expected:{expected}")
    elif reason == "landing_window" and frames > expected:
        failures.append(f"episode_frames:{frames}>expected:{expected}")
    if telemetry is not None:
        counted = len({sample.frame for sample in telemetry.samples if sample.t > 1e-9})
        if counted != frames:
            failures.append(f"episode_frames:{frames}!=telemetry:{counted}")
    steps = receipt.get("episode_physics_steps")
    if steps is not None and steps != frames * STEPS_PER_FRAME:
        failures.append(f"episode_physics_steps:{steps}!={frames * STEPS_PER_FRAME}")
    if humanoid is not None and len(humanoid.steps) != frames * STEPS_PER_FRAME:
        failures.append(f"humanoid_steps:{len(humanoid.steps)}!={frames * STEPS_PER_FRAME}")
    return failures


__all__ = ["END_REASONS", "episode_end_reason", "episode_length_failures"]
