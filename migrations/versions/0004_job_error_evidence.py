"""Add ``jobs.error_json`` for typed failure evidence (T09/T18).

Revision ID: 0004_job_error_evidence
Revises: 0003_visual_gate_reports
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_job_error_evidence"
down_revision = "0003_visual_gate_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("error_json", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "error_json")
