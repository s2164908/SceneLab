"""Contacts that already stand when an episode starts (``at_start: true`` rows, t = 0).

They are the contact state at the start, not events: wheels on the ground and an object on its
support are declared contacts and never trigger first-contact or new-contact logic.  A body that
is spawned touching a protected actor, a hazard body or the obstruction is not declared, and fails.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.hazard_ids import hazard_actor_ids

SUPPORT_ROLES = frozenset({"support", "static", "furniture_top", "shelf", "bridge"})


def at_start_contact_failures(
    stream: ContactStream | None,
    *,
    protected_ids: Collection[str],
    build_manifest: Mapping[str, Any] | None,
    scene: Mapping[str, Any] | None = None,
) -> list[str]:
    if stream is None or not stream.at_start:
        return []
    roles = {
        str(body.get("id")): str(body.get("role"))
        for body in (build_manifest or {}).get("bodies") or ()
        if isinstance(body, Mapping)
    }
    hazards = hazard_actor_ids(scene, build_manifest)
    failures: list[str] = []

    def supported(actor: str) -> bool:
        return actor == "ground" or roles.get(actor) in SUPPORT_ROLES

    for contact in stream.at_start:
        sides = (contact.actor_a, contact.actor_b)
        if any(supported(actor) for actor in sides) and not any(
            actor in hazards for actor in sides
        ):
            # Standing on the ground or a support is a declared contact, a protected actor's too.
            continue
        if any(actor in protected_ids for actor in sides):
            failures.append(f"at_start_protected:{contact.actor_a}/{contact.actor_b}")
        elif any(actor in hazards for actor in sides):
            failures.append(f"at_start_hazard:{contact.actor_a}/{contact.actor_b}")
        elif contact.actor_a != contact.actor_b and not any(
            roles.get(actor) in SUPPORT_ROLES or actor == "ground" for actor in sides
        ):
            failures.append(f"at_start_undeclared:{contact.actor_a}/{contact.actor_b}")
    return failures


__all__ = ["at_start_contact_failures"]
