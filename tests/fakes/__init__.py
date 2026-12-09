"""Deterministic test doubles for the ports declared in ``scenelab.contracts``.

No fake reaches a provider, a GPU or a production database.  Fixture payloads that leave a fake
are wrapped in :class:`FixtureEnvelope` (``is_test_fixture=true``); production endpoints reject
that wrapper (``reject_fixture_wrapper``).  The enclosed typed outputs keep the production schema.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from scenelab.contracts.evidence import FixtureEnvelope

FIXTURE_VERSION = "fixtures-v1"


def wrap_fixture(fixture_id: str, payload: Any) -> FixtureEnvelope:
    data = payload.model_dump(mode="json") if hasattr(payload, "model_dump") else payload
    return FixtureEnvelope(fixture_id=f"{FIXTURE_VERSION}.{fixture_id}", payload=data)


class FakeClock:
    """Controllable UTC clock (the scheduler/lease tests never sleep)."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 10, 4, 12, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> datetime:
        self._now += timedelta(seconds=seconds)
        return self._now
