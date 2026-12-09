"""The contract-layer verdict on a (scene, goal) pair, with the rejection rule of ``v4_dfail_rejudge.py``."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from scenelab.contracts.errors import SceneLabError
from scenelab.stage31.contracts import validate_scene_with_grammar

ERROR_LIMIT = 500
# Only the types the validators raise to reject a scene count as a rejection: ValueError (the ``_validated``
# wrapper) and SceneLabError (SpecInvalidError, CapabilityRejection, GoalObligationError from ``validate_root``).
# Anything else (TypeError, KeyError, ContractUnavailable, ImportError ...) is a bug or a broken environment.
# This is the same rule as ``CONTRACT_REJECTIONS`` in ``scripts/v4_dfail_rejudge.py``; that script keeps its own
# copy because its tests patch ``validate_scene_with_grammar`` on the script module.
CONTRACT_REJECTIONS = (ValueError, SceneLabError)


def describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc)[:ERROR_LIMIT]}"


def contract_verdict(scene: Mapping[str, Any], goal: Mapping[str, Any]) -> dict[str, Any]:
    """``{"rejected": bool|None, "error": str|None}``; never raises.

    ``rejected`` is True when the contract layer rejects the pair (``error`` says why) and False when it accepts.
    It is None when the check itself failed for a reason that is not a rejection (``error`` says what)."""
    try:
        validate_scene_with_grammar(scene, goal)
    except CONTRACT_REJECTIONS as exc:
        return {"rejected": True, "error": describe(exc)}
    except Exception as exc:
        return {"rejected": None, "error": describe(exc)}
    return {"rejected": False, "error": None}
