"""At-least-once event publication and exactly-once consumer application (plan T06).

The publisher may retry, so the transport is at least once. Consumers apply each immutable event ID
once: :class:`OutboxConsumer` writes a ``consumer_receipts`` row in the same transaction as the
handler's mutations, so a crash between the mutation and the receipt cannot happen and a duplicate
delivery is skipped.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from scenelab.models.redact import redact
from scenelab.storage.models import ConsumerReceiptRow, EventRow, OutboxRow


class OutboxPublisher:
    def __init__(
        self, sessions: sessionmaker[Session], send: Callable[[str, dict[str, Any]], None]
    ):
        # The transport must enforce its own network timeout; there is no implicit broker call.
        self.sessions, self.send = sessions, send

    def publish_batch(self, limit: int = 100) -> int:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        published = 0
        with self.sessions.begin() as tx:
            rows = list(
                tx.scalars(
                    select(OutboxRow)
                    .join(EventRow, EventRow.id == OutboxRow.event_id)
                    .where(OutboxRow.published_at.is_(None))
                    .order_by(EventRow.created_at, EventRow.id)
                    .limit(limit)
                    .with_for_update(skip_locked=True, of=OutboxRow)
                )
            )
            for row in rows:
                row.attempts += 1
                try:
                    self.send(row.topic, row.payload_json)
                except Exception as exc:
                    row.last_error = redact(f"{type(exc).__name__}: {exc}", limit=1000)
                    continue
                row.published_at = tx.scalar(select(func.clock_timestamp()))
                row.last_error = None
                published += 1
        return published


class OutboxConsumer:
    """Applies unprocessed events exactly once per consumer id."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions

    def pending(self, consumer_id: str, *, run_id: Any = None, limit: int = 100) -> list[EventRow]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self.sessions() as tx:
            query = (
                select(EventRow)
                .outerjoin(
                    ConsumerReceiptRow,
                    (ConsumerReceiptRow.event_id == EventRow.id)
                    & (ConsumerReceiptRow.consumer_id == consumer_id),
                )
                .where(ConsumerReceiptRow.event_id.is_(None))
                .order_by(EventRow.created_at, EventRow.id)
                .limit(limit)
            )
            if run_id is not None:
                query = query.where(EventRow.run_id == run_id)
            return list(tx.scalars(query))

    def consume(
        self,
        consumer_id: str,
        apply: Callable[[Session, EventRow], None],
        *,
        run_id: Any = None,
        limit: int = 100,
    ) -> int:
        """Apply pending events; a handler exception rolls back that event and stops the batch.

        The receipt is inserted after the handler returns, in the same transaction, so a handler
        failure leaves the event pending for a retry and a success can never be applied twice.
        """
        applied = 0
        while applied < limit:
            with self.sessions.begin() as tx:
                query = (
                    select(EventRow)
                    .outerjoin(
                        ConsumerReceiptRow,
                        (ConsumerReceiptRow.event_id == EventRow.id)
                        & (ConsumerReceiptRow.consumer_id == consumer_id),
                    )
                    .where(ConsumerReceiptRow.event_id.is_(None))
                    .order_by(EventRow.created_at, EventRow.id)
                    .limit(1)
                    .with_for_update(skip_locked=True, of=EventRow)
                )
                if run_id is not None:
                    query = query.where(EventRow.run_id == run_id)
                event = tx.scalar(query)
                if event is None:
                    return applied
                apply(tx, event)
                tx.add(ConsumerReceiptRow(consumer_id=consumer_id, event_id=event.id))
                applied += 1
        return applied
