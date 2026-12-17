"""Attempts score.

Add `attempts.score` (c9 PR A): the graded score of an own-game solve, from 0 to 1. The
server stores it only with `graded_scoring_enabled` on. A score above 0 needs `correct`.

Revision ID: d2a7c9e4b815
Revises: a4f9c3e7d218
Create Date: 2026-12-17 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2a7c9e4b815"
down_revision: str | Sequence[str] | None = "a4f9c3e7d218"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column and its checks."""
    op.add_column("attempts", sa.Column("score", sa.Double(), nullable=True))
    op.create_check_constraint(op.f("ck_attempts_score_range"), "attempts", "score BETWEEN 0 AND 1")
    op.create_check_constraint(
        op.f("ck_attempts_score_needs_correct"),
        "attempts",
        "score IS NULL OR score = 0 OR correct",
    )


def downgrade() -> None:
    """Drop the checks, then the column."""
    op.drop_constraint(op.f("ck_attempts_score_needs_correct"), "attempts", type_="check")
    op.drop_constraint(op.f("ck_attempts_score_range"), "attempts", type_="check")
    op.drop_column("attempts", "score")
