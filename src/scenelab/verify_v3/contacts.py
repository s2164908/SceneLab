"""Stage 3.1 contact-event parser and material/contact attribution checks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from scenelab.contracts.common import loads_strict


class ContactError(ValueError):
    """The contact stream is malformed."""


@dataclass(frozen=True)
class Contact:
    event: Literal["begin", "persist", "end"]
    t: float
    actor_a: str
    part_a: str
    actor_b: str
    part_b: str
    point: tuple[float, float, float]
    normal: tuple[float, float, float]
    impulse: float
    relative_speed: float
    material_a: str | None = None
    material_b: str | None = None
    normal_speed_before: float | None = None
    normal_speed_after: float | None = None
    restitution: float | None = None
    separation_m: float | None = None
    declared_restitution: float | None = None
    at_start: bool = False
    # DEC-82: the contact's life, written on the `end` row (and on the closing `persist` row of a
    # contact still open at the end of the episode, `at_episode_end`).  Per-step normal impulses.
    impulse_peak_ns: float | None = None
    impulse_total_ns: float | None = None
    life_steps: int | None = None
    life_s: float | None = None
    first_impulse_t: float | None = None
    at_episode_end: bool = False
    # The grasp gate's own reading at the joint's creation: a `persist` row written mid-episode, with the
    # gate's ContactPoint.separation (ContactGatedGraspV3), no life quantities.
    grasp_gate: bool = False

    @property
    def has_life(self) -> bool:
        return self.impulse_peak_ns is not None

    @property
    def pair(self) -> frozenset[tuple[str, str, str]]:
        return frozenset(
            {
                (self.actor_a, self.part_a, self.material_a or ""),
                (self.actor_b, self.part_b, self.material_b or ""),
            }
        )


@dataclass(frozen=True)
class ContactStream:
    """``contacts`` are the contacts that BEGIN during the episode; ``at_start`` the pairs already
    touching when the logger opened (wheels on the ground, an object on its support), stamped at
    t = 0 with ``at_start: true``.  First-contact and new-contact logic reads only ``contacts``;
    ``at_start`` is checked on its own (``at_start.at_start_contact_failures``)."""

    seed: int
    contacts: tuple[Contact, ...]
    at_start: tuple[Contact, ...] = ()

    @property
    def has_life(self) -> bool:
        """The logger wrote contact-life impulses (DEC-82): `end` rows carry the peak."""
        return any(contact.has_life for contact in self.contacts)

    @classmethod
    def parse(cls, path: Path) -> ContactStream:
        rows = [
            loads_strict(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not rows or not isinstance(rows[0], dict) or rows[0].get("type") != "header":
            raise ContactError(f"{path}: first record is not a header")
        seed = rows[0].get("seed")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ContactError(f"{path}: header seed is not an integer")
        contacts: list[Contact] = []
        at_start: list[Contact] = []
        previous_t = -math.inf
        for index, row in enumerate(rows[1:], start=2):
            if not isinstance(row, dict) or row.get("type") != "contact":
                raise ContactError(f"{path}:{index}: expected a contact record")
            event = row.get("event")
            if event not in {"begin", "persist", "end"}:
                raise ContactError(f"{path}:{index}: unknown contact event {event!r}")
            try:
                contact = Contact(
                    event=event,
                    t=_number(row["t"], "t"),
                    actor_a=str(row["actor_a"]),
                    part_a=str(row["part_a"]),
                    actor_b=str(row["actor_b"]),
                    part_b=str(row["part_b"]),
                    point=_vector(row["point"], "point"),
                    normal=_vector(row["normal"], "normal"),
                    impulse=_number(row["impulse"], "impulse"),
                    relative_speed=_number(row["relative_speed"], "relative_speed"),
                    material_a=_optional_str(row.get("material_a")),
                    material_b=_optional_str(row.get("material_b")),
                    normal_speed_before=_optional_number(
                        row.get("normal_speed_before"), "normal_speed_before"
                    ),
                    normal_speed_after=_optional_number(
                        row.get("normal_speed_after"), "normal_speed_after"
                    ),
                    restitution=_optional_number(row.get("restitution"), "restitution"),
                    separation_m=_optional_number(row.get("separation_m"), "separation_m"),
                    declared_restitution=_optional_number(
                        row.get("declared_restitution"), "declared_restitution"
                    ),
                    at_start=row.get("at_start") is True,
                    impulse_peak_ns=_optional_number(row.get("impulse_peak_ns"), "impulse_peak_ns"),
                    impulse_total_ns=_optional_number(
                        row.get("impulse_total_ns"), "impulse_total_ns"
                    ),
                    life_steps=_optional_int(row.get("life_steps"), "life_steps"),
                    life_s=_optional_number(row.get("life_s"), "life_s"),
                    first_impulse_t=_optional_number(row.get("first_impulse_t"), "first_impulse_t"),
                    at_episode_end=row.get("at_episode_end") is True,
                    grasp_gate=row.get("grasp_gate") is True,
                )
            except (KeyError, ValueError, TypeError) as exc:
                raise ContactError(f"{path}:{index}: {exc}") from exc
            if contact.impulse < 0:
                raise ContactError(f"{path}:{index}: impulse must be non-negative")
            if contact.relative_speed < 0:
                raise ContactError(f"{path}:{index}: relative_speed must be non-negative")
            if contact.restitution is not None and not 0 <= contact.restitution <= 1:
                raise ContactError(f"{path}:{index}: restitution must be in [0, 1]")
            closing = contact.event == "persist" and contact.at_episode_end
            if contact.event == "persist" and not (contact.at_episode_end or contact.grasp_gate):
                raise ContactError(
                    f"{path}:{index}: a persist row is a closing row at episode end or the grasp gate's row"
                )
            # closing rows are written last, stamped with their contact's last step: they may be
            # earlier than rows already written
            if not closing:
                if contact.t < previous_t:
                    raise ContactError(f"{path}:{index}: contact time goes backwards")
                previous_t = contact.t
            for name in ("impulse_peak_ns", "impulse_total_ns", "life_s"):
                value = getattr(contact, name)
                if value is not None and value < 0:
                    raise ContactError(f"{path}:{index}: {name} must be non-negative")
            if contact.at_start:
                if contact.event != "begin" or abs(contact.t) > 1e-9:
                    raise ContactError(f"{path}:{index}: an at_start contact is a begin at t = 0")
                if contacts:
                    raise ContactError(f"{path}:{index}: at_start contacts come first")
                at_start.append(contact)
            else:
                contacts.append(contact)
        return ContactStream(seed=seed, contacts=tuple(contacts), at_start=tuple(at_start))


def restitution(before: float, after: float) -> float:
    if before >= 0:
        raise ValueError("normal speed before impact must be negative")
    return after / -before


def first_material_contact(
    stream: ContactStream, material_a: str, material_b: str
) -> Contact | None:
    wanted = frozenset({material_a, material_b})
    return next(
        (
            contact
            for contact in stream.contacts
            if contact.event == "begin"
            and contact.material_a is not None
            and contact.material_b is not None
            and frozenset({contact.material_a, contact.material_b}) == wanted
        ),
        None,
    )


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    out = float(value)
    if out != out or out in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    return out


def _optional_number(value: Any, name: str) -> float | None:
    return None if value is None else _number(value, name)


def _optional_int(value: Any, name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


def _vector(value: Any, name: str) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{name} must contain three numbers")
    return tuple(_number(item, name) for item in value)  # type: ignore[return-value]


def _optional_str(value: Any) -> str | None:
    return None if value is None else str(value)


__all__ = [
    "Contact",
    "ContactError",
    "ContactStream",
    "first_material_contact",
    "restitution",
]
