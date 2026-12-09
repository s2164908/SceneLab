"""The verifier's RC0/RC1 strictness switches, and the refusal to run or sign while any is lenient.

Nine module switches make the verifier lenient until RC0/RC1 (a record may be absent, a threshold
unfrozen, a stopping envelope still a placeholder).  A lenient verifier must never produce an official or
rehearsal result: S1's loophole review (H4, 30 Oct) found the switches off and pinned nowhere, with
nothing refusing a matrix while any was lenient.  Now:

* ``THRESHOLDS["strictness"]`` (the lock) pins every switch's value and each module reads its value from
  there, so RC1 flips them with a data-only change;
* :func:`strictness_problems` names every switch whose effective value is lenient (or differs from the
  lock: a monkeypatched module) and every stopping envelope that is still ``pending``;
* the benchmark and rehearsal runners, and the signing of a gate record, refuse while it is not empty.

Strict means ``REQUIRE_*`` true and ``ALLOW_*`` false.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping

from scenelab.stage31.lock import THRESHOLDS
from scenelab.stage31.vehicle_envelope import load_actor_envelopes

# switch -> module that defines it
FLAGS: dict[str, str] = {
    "ALLOW_PENDING_ENVELOPES": "scenelab.verify_v3.step_safety",
    "REQUIRE_CALIBRATED_UNINTENDED_CONTACT": "scenelab.verify_v3.contact_classes",
    "REQUIRE_COVERAGE": "scenelab.verify_v3.obligations",
    "REQUIRE_GRASP_SEPARATION": "scenelab.verify_v3.grasp_contact",
    "REQUIRE_JOINT_TORQUE_LOG": "scenelab.verify_v3.api",
    "REQUIRE_LIBRARY_CACHE_RECORD": "scenelab.verify_v3.api",
    "REQUIRE_PART_MATERIALS": "scenelab.verify_v3.physical",
    "REQUIRE_PREROLL_IMPACT_METRIC": "scenelab.verify_v3.api",
    "REQUIRE_RUNTIME_PHYSICS_SETTINGS": "scenelab.verify_v3.runtime_physics",
}


class VerifierNotStrict(ValueError):
    """The verifier is lenient or an envelope is pending: no official or rehearsal result."""


def strict_value(flag: str) -> bool:
    """The value of a switch when the verifier is strict."""
    return not flag.startswith("ALLOW_")


def effective_flags() -> dict[str, bool]:
    """The value each switch has in its module right now."""
    return {
        flag: bool(getattr(importlib.import_module(module), flag)) for flag, module in FLAGS.items()
    }


def pinned_flags() -> Mapping[str, bool]:
    table = THRESHOLDS["strictness"]
    assert isinstance(table, Mapping)
    return {flag: bool(value) for flag, value in table.items()}


def pending_envelopes() -> list[str]:
    """Stopping envelopes (by actor type) that still use a placeholder a_cal and t_lat."""
    return sorted(actor for actor, row in load_actor_envelopes().items() if row[2])


def strictness_problems() -> list[str]:
    problems: list[str] = []
    pinned = pinned_flags()
    effective = effective_flags()
    if set(pinned) != set(FLAGS):
        problems.append(
            f"lock.strictness keys differ from the switches: {sorted(set(pinned) ^ set(FLAGS))}"
        )
    for flag, value in effective.items():
        if flag in pinned and pinned[flag] != value:
            problems.append(f"{flag}: module {value} differs from the lock {pinned[flag]}")
        if value != strict_value(flag):
            problems.append(f"{flag}: lenient ({value})")
    problems.extend(f"envelope pending: {actor}" for actor in pending_envelopes())
    return problems


def require_strict(action: str) -> None:
    problems = strictness_problems()
    if problems:
        raise VerifierNotStrict(
            f"{action} refused, the verifier is not strict: " + "; ".join(problems)
        )


__all__ = [
    "FLAGS",
    "VerifierNotStrict",
    "effective_flags",
    "pending_envelopes",
    "pinned_flags",
    "require_strict",
    "strict_value",
    "strictness_problems",
]
