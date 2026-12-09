"""Exactly-once event application receipts (plan T06)."""

from alembic import op

revision = "0002_consumer_receipts"
down_revision = "0001_core"
branch_labels = None
depends_on = None

_SQL = """
CREATE TABLE consumer_receipts (
    consumer_id VARCHAR(128) NOT NULL,
    event_id UUID NOT NULL,
    applied_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
    PRIMARY KEY (consumer_id, event_id),
    FOREIGN KEY (event_id) REFERENCES events (id)
);
"""


def upgrade():
    op.get_bind().exec_driver_sql(_SQL)


def downgrade():
    raise RuntimeError("The append-only research ledger has no destructive automatic downgrade")
