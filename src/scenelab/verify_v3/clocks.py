"""Every timestamped stream sits on telemetry's clock (integrity does not rest on a stream's word).

Telemetry is the reference: one row set per 20 ms frame with ``t = 0`` on its grid.  The other
streams are checked against it:

* frame-stamped streams (contacts, joint events, rotations) lie on the telemetry frame grid and
  inside its time range; rotations also pair each of their rows with a telemetry row of the same
  frame and time;
* 5 ms streams (safety decisions, the humanoid audit) are non-decreasing, begin at the stream's
  expected start and end within a frame of telemetry's last row.  A stream stamped with a clock
  that starts at the pre-roll instead of the episode ends one pre-roll early and fails here.

The per-step comparison of a safety row with the telemetry row of its frame is
``step_safety.step_rows_match_telemetry``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Any, Final

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.joint import JointEvents
from scenelab.verify_v3.rotations import Rotations
from scenelab.verify_v3.telemetry import FRAME_SECONDS, Telemetry

GRID_TOLERANCE_S: Final = 1e-6
SUBSTEP_S: Final = 0.005
SUBSTEPS_PER_FRAME: Final = 4
# A 5 ms stream may start or end up to one frame from where its clock says it should (the
# humanoid controller's accumulated step time drifts about 2 ms over 30 s, measured).
EDGE_TOLERANCE_S: Final = FRAME_SECONDS


def _on_grid(t: float, origin: float) -> bool:
    steps = (t - origin) / FRAME_SECONDS
    return abs(steps - round(steps)) * FRAME_SECONDS <= GRID_TOLERANCE_S


def clock_failures(
    telemetry: Telemetry,
    *,
    safety_events: Sequence[Mapping[str, Any]] = (),
    contacts: ContactStream | None = None,
    joint_events: JointEvents | None = None,
    rotations: Rotations | None = None,
    humanoid: HumanoidAudit | None = None,
) -> list[str]:
    times = sorted({sample.t for sample in telemetry.samples})
    first, last = times[0], times[-1]
    failures: list[str] = []
    if not any(abs(t) <= GRID_TOLERANCE_S for t in times):
        failures.append("telemetry_has_no_frame_at_t0")
    if not all(_on_grid(t, 0.0) for t in times):
        failures.append("telemetry_off_the_frame_grid")

    def frame_stream(name: str, stamps: Sequence[float]) -> None:
        if not stamps:
            return
        if not all(_on_grid(t, 0.0) for t in stamps):
            failures.append(f"{name}_off_the_frame_grid")
        if min(stamps) < first - GRID_TOLERANCE_S or max(stamps) > last + GRID_TOLERANCE_S:
            failures.append(f"{name}_outside_telemetry_range")

    if contacts is not None:
        frame_stream("contacts", [c.t for c in (*contacts.at_start, *contacts.contacts)])
    if joint_events is not None:
        frame_stream("joint_events", [e.t for e in joint_events.events])
    if rotations is not None:
        frame_stream(
            "rotations", [t for frames in rotations.by_part.values() for t, _ in frames.values()]
        )
        known = {(sample.frame, round(sample.t, 6)) for sample in telemetry.samples}
        for frames in rotations.by_part.values():
            for frame, (t, _q) in frames.items():
                if (frame, round(t, 6)) not in known:
                    failures.append("rotations_row_without_telemetry_frame")
                    break
            else:
                continue
            break

    def substep_stream(
        name: str, stamps: Sequence[float], expected_firsts: Sequence[float]
    ) -> None:
        if not stamps:
            return
        if any(b < a for a, b in pairwise(stamps)):
            failures.append(f"{name}_time_goes_backwards")
        if all(abs(stamps[0] - expected) > EDGE_TOLERANCE_S for expected in expected_firsts):
            failures.append(f"{name}_starts_off_the_telemetry_clock")
        if abs(stamps[-1] - last) > EDGE_TOLERANCE_S:
            failures.append(f"{name}_ends_off_the_telemetry_clock")

    decisions = [
        float(event["t"])
        for event in safety_events
        if event.get("type") == "safety_decision" and isinstance(event.get("t"), (int, float))
    ]
    # A safety stream starts with the pre-roll's first sub-step, or with the episode's (the
    # runner steps controllers only after the pre-roll); the audit covers the episode only.
    substep_stream(
        "safety_events", decisions, (first - (SUBSTEPS_PER_FRAME - 1) * SUBSTEP_S, SUBSTEP_S)
    )
    if humanoid is not None:
        substep_stream("humanoid_audit", [step.t for step in humanoid.steps], (SUBSTEP_S,))
    return failures


__all__ = ["clock_failures"]
