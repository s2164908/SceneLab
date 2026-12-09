"""Persist the local artifact root a run actually uses.

Revision ID: 0005_run_artifact_store_root
Revises: 0004_job_error_evidence
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_run_artifact_store_root"
down_revision = "0004_job_error_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("artifact_store_root", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "artifact_store_root")
