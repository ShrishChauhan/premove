"""Attempt why check.

Add `attempts.why_arm` (`on` or `off`) and `attempts.why_right` for the why check before
the answer (row G4). The arm is set when the browser built a check. The pick is set exactly
in the on arm.

Revision ID: b7e2d5a9c341
Revises: a3f6c8d2e417
Create Date: 2026-12-16 23:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2d5a9c341"
down_revision: str | Sequence[str] | None = "a3f6c8d2e417"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns and their checks."""
    op.add_column("attempts", sa.Column("why_arm", sa.Text(), nullable=True))
    op.add_column("attempts", sa.Column("why_right", sa.Boolean(), nullable=True))
    op.create_check_constraint(
        op.f("ck_attempts_why_arm_known"), "attempts", "why_arm IN ('on', 'off')"
    )
    op.create_check_constraint(
        op.f("ck_attempts_why_right_on_arm"),
        "attempts",
        "(why_right IS NULL) = (why_arm IS DISTINCT FROM 'on')",
    )


def downgrade() -> None:
    """Drop the checks, then the columns."""
    op.drop_constraint(op.f("ck_attempts_why_right_on_arm"), "attempts", type_="check")
    op.drop_constraint(op.f("ck_attempts_why_arm_known"), "attempts", type_="check")
    op.drop_column("attempts", "why_right")
    op.drop_column("attempts", "why_arm")
