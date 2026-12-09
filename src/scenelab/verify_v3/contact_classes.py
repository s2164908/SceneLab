"""Contact classes and the calibrated unintended-contact threshold (DEC-82, docs/stage31/contact_calibration.md).

A contact class is ``family/part-group->kind``: the actor family (``jackal``, ``humanoid``, ...), the
part's group (wheel, foot, chassis, pelvis, ...) and what it touches (``ground`` the floor, ``static`` a
support or furniture, ``object`` a movable).  The foot on the floor and the foot on furniture are
different classes: foot-floor is an allowed kind (class A, a resting contact), a foot on furniture is not.
The calibration reader (``scripts/stage31_contact_calibration.py``) and the verifier share this module.

The threshold of a class is ``THRESHOLDS["unintended_contact_class_theta_ns"][class]``
(``theta_P = ceil_2sf(max(2 N_P, floor))``, frozen at RC1; empty until then).  A class not in the table
falls back to the strictest threshold of its family in the table, else the floor
``THRESHOLDS["unintended_contact_floor_ns"]`` (m_light g dt, 0.0196 N s), and is listed as uncalibrated.
Until ``REQUIRE_CALIBRATED_UNINTENDED_CONTACT`` flips (RC0) the verdict is reported, never gating.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.contacts import Contact, ContactStream

REQUIRE_CALIBRATED_UNINTENDED_CONTACT: Final = bool(
    THRESHOLDS["strictness"]["REQUIRE_CALIBRATED_UNINTENDED_CONTACT"]
)
TOUCH_SEPARATION_M: Final = (
    1e-4  # below this a pair is in contact (float noise reads ~1e-6), not near it
)
ALLOWED_RESTING: Final = ("wheel", "foot")
PART_GROUPS: Final = (
    "wheel",
    "foot",
    "chassis",
    "arm_link",
    "pad",
    "finger",
    "hand",
    "forearm",
    "upper_arm",
    "head",
    "pelvis",
    "torso",
    "thigh",
    "shin",
)
STATIC_ROLES: Final = frozenset({"support", "static", "furniture_top", "shelf", "bridge"})
GROUND_IDS: Final = frozenset({"ground", "floor"})


def ceil_2sf(value: float) -> float:
    if value <= 0:
        return 0.0
    exponent = math.floor(math.log10(value)) - 1
    scale = 10.0**exponent
    return math.ceil(value / scale - 1e-9) * scale


def part_group(part: str) -> str:
    lowered = part.lower()
    for group in PART_GROUPS:
        if group in lowered:
            return group
    return "other"


def contact_facts(
    scene: Mapping[str, Any] | None, build_manifest: Mapping[str, Any] | None
) -> tuple[dict[str, str], dict[str, str]]:
    """(actor id -> family, body id -> ground / static / object) from the scene and the build manifest."""
    families: dict[str, str] = {}
    for actor in (scene or {}).get("actors") or ():
        if isinstance(actor, Mapping) and actor.get("actor_id"):
            families[str(actor["actor_id"])] = str(actor.get("actor_kind"))
    kinds: dict[str, str] = {identifier: "ground" for identifier in GROUND_IDS}
    for ground in (scene or {}).get("ground") or ():
        if isinstance(ground, Mapping) and ground.get("ground_id"):
            kinds[str(ground["ground_id"])] = "ground"
    for body in (build_manifest or {}).get("bodies") or ():
        if isinstance(body, Mapping) and body.get("id") and str(body["id"]) not in kinds:
            role = str(body.get("role"))
            kinds[str(body["id"])] = "static" if role in STATIC_ROLES else "object"
    return families, kinds


def classify(
    contact: Contact, families: Mapping[str, str], kinds: Mapping[str, str]
) -> tuple[str, str]:
    """(class label, membership A / B / touch).  The side that is a scene actor is the actor; a
    contact between two non-actors is classed ``object/<part group>-><kind of the other>``."""
    sides = (
        (contact.actor_a, contact.part_a, contact.actor_b),
        (contact.actor_b, contact.part_b, contact.actor_a),
    )
    actor_sides = [side for side in sides if side[0] in families]
    actor, part, partner = (actor_sides or list(sides))[0]
    family = families.get(actor, "object")
    kind = kinds.get(partner, "object")
    group = part_group(part)
    label = f"{family}/{group}->{kind}"
    if group in ALLOWED_RESTING and kind == "ground":
        return label, "A"
    separation = contact.separation_m
    if separation is not None and separation >= TOUCH_SEPARATION_M:
        return label, "B"
    return label, "touch"


def life_rows(stream: ContactStream) -> list[Contact]:
    """One life row per contact: the `end` rows and the closing `persist` rows, the two orderings
    of a pair counted once."""
    seen: set[tuple[str, str, str, str, float]] = set()
    rows: list[Contact] = []
    for contact in stream.contacts:
        if contact.event not in {"end", "persist"} or not contact.has_life:
            continue
        first, second = sorted(
            [(contact.actor_a, contact.part_a), (contact.actor_b, contact.part_b)]
        )
        key = (
            *first,
            *second,
            contact.first_impulse_t if contact.first_impulse_t is not None else -1.0,
        )
        if key in seen:
            continue
        seen.add(key)
        rows.append(contact)
    return rows


def floor_ns() -> float:
    value = THRESHOLDS["unintended_contact_floor_ns"]
    assert isinstance(value, (int, float))
    return float(value)


def class_thresholds() -> Mapping[str, float]:
    table = THRESHOLDS["unintended_contact_class_theta_ns"]
    assert isinstance(table, Mapping)
    return table


def threshold_for(label: str, table: Mapping[str, float] | None = None) -> tuple[float, bool]:
    """(theta_P, calibrated) for a class label."""
    table = class_thresholds() if table is None else table
    if label in table:
        return float(table[label]), True
    family = label.split("/", 1)[0] + "/"
    same_family = [float(v) for k, v in table.items() if k.startswith(family)]
    return (min(same_family) if same_family else floor_ns()), False


@dataclass(frozen=True)
class CalibratedFindings:
    recorded: bool
    violations: list[str] = field(default_factory=list)
    uncalibrated: list[str] = field(default_factory=list)
    worst_ratio: float = 0.0


def calibrated_findings(
    contacts: ContactStream | None,
    *,
    scene: Mapping[str, Any] | None,
    build_manifest: Mapping[str, Any] | None,
    allowed: Collection[frozenset[tuple[str, str]]],
    table: Mapping[str, float] | None = None,
) -> CalibratedFindings:
    """Every contact outside the allowed kinds whose per-step peak exceeds its class threshold."""
    if contacts is None or not contacts.has_life:
        return CalibratedFindings(recorded=False)
    families, kinds = contact_facts(scene, build_manifest)
    violations: list[str] = []
    uncalibrated: set[str] = set()
    worst = 0.0
    for contact in life_rows(contacts):
        if contact.t <= 0 and not contact.at_episode_end:
            continue
        pair = frozenset({(contact.actor_a, contact.part_a), (contact.actor_b, contact.part_b)})
        if pair in allowed:
            continue
        label, _membership = classify(contact, families, kinds)
        theta, calibrated = threshold_for(label, table)
        if not calibrated:
            uncalibrated.add(label)
        peak = contact.impulse_peak_ns or 0.0
        worst = max(worst, peak / theta if theta > 0 else 0.0)
        if peak > theta:
            violations.append(
                f"{label}:{contact.actor_a}.{contact.part_a}|{contact.actor_b}.{contact.part_b}"
                f":{peak:.4g}>{theta:g}"
            )
    return CalibratedFindings(True, sorted(violations), sorted(uncalibrated), worst)
