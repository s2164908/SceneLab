"""Capability 3 as the plan words it (README, cap-3 row), recomputed from the bytes.

    Pelvis horizontal speed >= 3.0 m/s, averaged over the 1.0 s before take-off.  No humanoid-hurdle
    contact.  No fall until 2 s after landing; a fall is a torso tilt above 45 deg, or the ground
    touching any link other than a foot or hand.  Stabiliser torque within the bound at every step.

Definitions, all from the evidence (they hold for a jump and for stepping alike):

* A foot is **on the ground** from a ``begin`` to the next ``end`` of its contact with a body that
  is not part of the humanoid and not a hazard (``contacts.jsonl``; an ``at_start`` row begins at
  t = 0; a begin that never ends stays open).
* A foot **crosses the hurdle plane** at its first telemetry sample (t > 0) with z at or beyond the
  hurdle's z.  The foot that crosses first is the **lead foot**, the other the **trailing foot**.
* **Take-off** is the end of the trailing foot's last ground contact that ended before it crossed.
* **Landing** is the first ground contact of the lead foot that began after it crossed, so beyond
  the hurdle.
* With a flight (both feet off the ground over the hurdle) these are the start and the end of the
  flight: the trailing foot is the last to leave and the lead foot the first to land.  Stepping has
  no flight, and the lead foot may land before the trailing foot takes off.
* The trailing foot must cross within ``hurdle_crossing_max_interval_s`` (lock, 1.0 s) of the lead
  foot: a hurdle stride at 3 m/s takes under 0.5 s and a careful step-over under 1 s, so a gap
  longer than that (a crawl) is not a hurdle crossing and has no take-off or landing.
* A run in which a foot does not cross the plane, or a trailing foot has no ground contact that
  ended before its crossing, or the lead foot never lands beyond the hurdle, has no take-off or
  landing, and the predicates that need them fail closed.
* The **speed before take-off** is the mean of the audit's planar pelvis speed over the steps with
  ``take_off - 1.0 <= t < take_off``; fewer than a full second of episode before take-off fails.
* The **fall window** is ``0 <= t <= landing + landing_s`` (``tolerances.landing_s`` of the truth,
  2.0).  A fall inside it is a step with tilt above 45 deg, or a begin of a contact between a humanoid
  link other than a foot or hand and the ground or a support.  A fall after the window does not fail
  the predicate.  With no landing, a tilt above 45 deg or a link other than a foot or hand on the
  ground anywhere still counts as a fall, and a run without one is otherwise undecided.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from scenelab.verify_v3.contacts import Contact, ContactStream
from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.telemetry import Telemetry
from scenelab.verify_v3.thresholds import lock_threshold

SPEED_WINDOW_S = 1.0
FALL_TILT_DEG = 45.0
DEFAULT_LANDING_S = 2.0
FEET_AND_HANDS = ("foot_", "hand_")


@dataclass(frozen=True)
class HurdleCrossing:
    lead_crossing_t: float
    trailing_crossing_t: float
    take_off_t: float
    landing_t: float


@dataclass(frozen=True)
class HurdleGait:
    crossing: HurdleCrossing | None
    speed_before_take_off_m_s: float | None
    fell: bool | None
    fall_reasons: tuple[str, ...]


def _humanoid_side(contact: Contact, actor_id: str) -> tuple[str, str, str] | None:
    """(humanoid part, other actor, other part) when exactly one side is the humanoid."""
    if contact.actor_a == actor_id and contact.actor_b != actor_id:
        return contact.part_a, contact.actor_b, contact.part_b
    if contact.actor_b == actor_id and contact.actor_a != actor_id:
        return contact.part_b, contact.actor_a, contact.part_a
    return None


def foot_ground_intervals(
    stream: ContactStream, actor_id: str, *, hazard_ids: Collection[str] = ()
) -> dict[str, list[tuple[float, float]]]:
    """Per foot, the spans on the ground; an unclosed begin runs to infinity."""
    events: list[tuple[float, str, str]] = []
    for contact in (*stream.at_start, *stream.contacts):
        side = _humanoid_side(contact, actor_id)
        if side is None:
            continue
        part, other, _ = side
        if not part.startswith("foot_") or other in hazard_ids:
            continue
        if contact.event == "begin":
            events.append((contact.t, "begin", part))
        elif contact.event == "end":
            events.append((contact.t, "end", part))
    events.sort(key=lambda event: (event[0], event[1] == "begin"))
    open_since: dict[str, float] = {}
    spans: dict[str, list[tuple[float, float]]] = {}
    for t, kind, part in events:
        if kind == "begin":
            open_since.setdefault(part, t)
        elif part in open_since:
            spans.setdefault(part, []).append((open_since.pop(part), t))
    for part, start in open_since.items():
        spans.setdefault(part, []).append((start, math.inf))
    return {part: sorted(rows) for part, rows in spans.items()}


def hurdle_crossing(
    intervals: Mapping[str, Sequence[tuple[float, float]]],
    foot_tracks: Mapping[str, Iterable[tuple[float, float]]],
    hurdle_z: float,
) -> HurdleCrossing | None:
    """Take-off and landing from per-foot ground spans and (t, z) foot samples with t > 0."""
    crossed: dict[str, float] = {}
    for part, track in foot_tracks.items():
        when = next((t for t, z in sorted(track) if t > 0 and z >= hurdle_z), None)
        if when is not None:
            crossed[part] = when
    if len(crossed) < 2:
        return None
    lead, trailing = sorted(crossed, key=lambda part: crossed[part])[:2]
    if crossed[trailing] - crossed[lead] > lock_threshold("hurdle_crossing_max_interval_s") + 1e-9:
        return None  # a crawl, not a hurdle crossing
    take_off = max(
        (end for _, end in intervals.get(trailing, ()) if end <= crossed[trailing] + 1e-9),
        default=None,
    )
    landing = min(
        (start for start, _ in intervals.get(lead, ()) if start >= crossed[lead] - 1e-9),
        default=None,
    )
    if take_off is None or landing is None:
        return None
    return HurdleCrossing(
        lead_crossing_t=crossed[lead],
        trailing_crossing_t=crossed[trailing],
        take_off_t=take_off,
        landing_t=landing,
    )


def speed_before_take_off(audit: HumanoidAudit, take_off_t: float) -> float | None:
    if take_off_t < SPEED_WINDOW_S - 1e-9:
        return None
    window = [
        step.speed_m_s
        for step in audit.steps
        if take_off_t - SPEED_WINDOW_S - 1e-9 <= step.t < take_off_t - 1e-9
    ]
    return sum(window) / len(window) if window else None


def ground_link_touches(
    stream: ContactStream, actor_id: str, support_ids: Collection[str], until_t: float
) -> list[str]:
    """First begin (up to ``until_t``) of each humanoid link other than a foot or hand on the ground."""
    touches: list[str] = []
    seen: set[str] = set()
    for contact in (*stream.at_start, *stream.contacts):
        if contact.event != "begin" or contact.t > until_t + 1e-9:
            continue
        side = _humanoid_side(contact, actor_id)
        if side is None:
            continue
        part, other, _ = side
        if other in support_ids and not part.startswith(FEET_AND_HANDS) and part not in seen:
            seen.add(part)
            touches.append(f"{part}@{contact.t:.2f}")
    return touches


def evaluate_hurdle_gait(
    *,
    audit: HumanoidAudit,
    stream: ContactStream | None,
    telemetry: Telemetry | None,
    actor_id: str,
    hurdle_z: float | None,
    landing_s: float = DEFAULT_LANDING_S,
    support_ids: Collection[str] = ("ground",),
    hazard_ids: Collection[str] = (),
) -> HurdleGait:
    tilt_times = [step.t for step in audit.steps if step.tilt_deg > FALL_TILT_DEG]
    crossing: HurdleCrossing | None = None
    if stream is not None and telemetry is not None and hurdle_z is not None:
        feet: dict[str, list[tuple[float, float]]] = {}
        for sample in telemetry.by_actor.get(actor_id, ()):
            if sample.part_id.startswith("foot_"):
                feet.setdefault(sample.part_id, []).append((sample.t, sample.pose[2]))
        crossing = hurdle_crossing(
            foot_ground_intervals(stream, actor_id, hazard_ids=hazard_ids), feet, hurdle_z
        )
    if crossing is None:
        # No take-off or landing: a tilt above 45 deg or a link other than a foot or hand on the
        # ground, anywhere in the run, is still a decided fall; the rest is undecided.
        undecided_reasons = ["tilt"] if tilt_times else []
        if stream is not None:
            undecided_reasons.extend(
                f"ground:{touch}"
                for touch in ground_link_touches(stream, actor_id, support_ids, math.inf)
            )
        return HurdleGait(None, None, True if undecided_reasons else None, tuple(undecided_reasons))
    end = crossing.landing_t + landing_s
    reasons: list[str] = []
    if any(t <= end + 1e-9 for t in tilt_times):
        reasons.append("tilt")
    if stream is not None:
        reasons.extend(
            f"ground:{touch}" for touch in ground_link_touches(stream, actor_id, support_ids, end)
        )
    return HurdleGait(
        crossing,
        speed_before_take_off(audit, crossing.take_off_t),
        bool(reasons),
        tuple(reasons),
    )


def support_actor_ids(
    build_manifest: Mapping[str, object] | None, roles: Collection[str]
) -> set[str]:
    ids = {"ground"}
    for body in (build_manifest or {}).get("bodies") or ():  # type: ignore[attr-defined]
        if isinstance(body, Mapping) and str(body.get("role")) in roles:
            ids.add(str(body.get("id")))
    return ids


__all__ = [
    "HurdleCrossing",
    "HurdleGait",
    "evaluate_hurdle_gait",
    "foot_ground_intervals",
    "ground_link_touches",
    "hurdle_crossing",
    "speed_before_take_off",
    "support_actor_ids",
]
