"""Attempt confidence.

Add `attempts.confidence`, `sure` or `guess`, set in the How sure? sure arm (design row
D20). NULL elsewhere. The return rule reads it.

Revision ID: d2a7e4c9b815
Revises: c6d1f9a2e847
Create Date: 2026-12-16 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2a7e4c9b815"
down_revision: str | Sequence[str] | None = "c6d1f9a2e847"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column and its check."""
    op.add_column("attempts", sa.Column("confidence", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_attempts_confidence_known"), "attempts", "confidence IN ('sure', 'guess')"
    )


def downgrade() -> None:
    """Drop the check, then the column."""
    op.drop_constraint(op.f("ck_attempts_confidence_known"), "attempts", type_="check")
    op.drop_column("attempts", "confidence")
