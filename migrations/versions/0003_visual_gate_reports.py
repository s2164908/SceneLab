"""Persisted frozen-V assessments per replay manifest (plan T16)."""

from alembic import op

revision = "0003_visual_gate_reports"
down_revision = "0002_consumer_receipts"
branch_labels = None
depends_on = None

_SQL = """
CREATE TABLE visual_gate_reports (
    manifest_sha256 VARCHAR(64) NOT NULL,
    run_id UUID NOT NULL,
    candidate_id UUID NOT NULL,
    job_id UUID NOT NULL,
    seed INTEGER NOT NULL,
    status VARCHAR(32) NOT NULL,
    complete BOOLEAN NOT NULL,
    rubric_sha256 VARCHAR(64) NOT NULL,
    calibration_sha256 VARCHAR(64) NOT NULL,
    report_json JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
    PRIMARY KEY (manifest_sha256),
    FOREIGN KEY (run_id) REFERENCES runs (id)
);
"""


def upgrade():
    op.get_bind().exec_driver_sql(_SQL)


def downgrade():
    raise RuntimeError("The append-only research ledger has no destructive automatic downgrade")
