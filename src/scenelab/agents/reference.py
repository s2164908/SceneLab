"""Shared helpers for the deterministic reference fixtures behind an explicit fallback (plan T07).

The reference mapping is the canonical benchmark fixture (``fixtures/goals/<id>.json`` and
``fixtures/scenes/<id>.json``).  It is never a model interpretation; callers that use it must say so
in their provenance (see :mod:`scenelab.agents.provenance`).
"""

from __future__ import annotations

import re
from typing import Final

from scenelab.contracts.errors import ErrorCode, FieldError, SpecInvalidError

_FIXTURE_ID = re.compile(r"^[a-z0-9_]{1,64}$")

# Failures that say "the model did not deliver a usable goal/scene".  Budget, policy and internal
# errors are deliberately absent: they must stop the caller, never be answered with a fallback.
FALLBACK_CODES: Final[frozenset[str]] = frozenset(
    {
        str(ErrorCode.MODEL_SCHEMA_INVALID),
        str(ErrorCode.MODEL_PROVIDER_ERROR),
        str(ErrorCode.SPEC_INVALID),
    }
)


def validate_fixture_id(fixture_id: object) -> str:
    """Accept only a lower-case slug, so an id can never name another path or depend on the host's
    case sensitivity (``PIPE20`` would load on Windows and fail on Linux)."""
    if not isinstance(fixture_id, str) or not _FIXTURE_ID.match(fixture_id):
        raise SpecInvalidError(
            [
                FieldError(
                    field="benchmark_fixture",
                    pointer="/benchmark_fixture",
                    code="unsafe_fixture_id",
                    message="a fixture id is a lower-case slug of letters, digits and underscores",
                    observed=fixture_id if isinstance(fixture_id, str) else None,
                    limit=64,
                )
            ],
            what="reference fixture",
        )
    return fixture_id
