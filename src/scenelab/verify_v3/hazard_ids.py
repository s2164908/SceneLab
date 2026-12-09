"""Which logged actor ids are hazard bodies, from the scene's semantics (not from their names).

A predicate that needs "the hurdle" or "the obstruction" must not look for a substring in an actor
or part name: a compiled scene can name a body anything.  The hazards are identified as built:

* the build manifest's ``bodies`` with ``collection == "hazards"``; their ``role`` is the hazard
  kind (set by the builder from the declared kind).  The contact logger writes such a body as
  ``<role>:<id>`` (``hurdle:hazard_0``), so both spellings are returned;
* the obstruction is a scene body named by the ``object_id`` of a hazard of kind ``obstruction``.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any


def hazard_actor_ids(
    scene: Mapping[str, Any] | None,
    manifest: Mapping[str, Any] | None,
    kinds: Collection[str] | None = None,
) -> frozenset[str]:
    """Actor ids of the hazard bodies of the given kinds (all kinds when ``kinds`` is None)."""
    ids: set[str] = set()
    for body in (manifest or {}).get("bodies") or ():
        if not isinstance(body, Mapping) or body.get("collection") != "hazards":
            continue
        role, body_id = body.get("role"), body.get("id")
        if isinstance(role, str) and isinstance(body_id, str) and (kinds is None or role in kinds):
            ids.update({body_id, f"{role}:{body_id}"})
    if kinds is None or "obstruction" in kinds:
        for hazard in (scene or {}).get("hazards") or ():
            if (
                isinstance(hazard, Mapping)
                and hazard.get("kind") == "obstruction"
                and isinstance(hazard.get("object_id"), str)
            ):
                ids.add(hazard["object_id"])
    return frozenset(ids)


__all__ = ["hazard_actor_ids"]
