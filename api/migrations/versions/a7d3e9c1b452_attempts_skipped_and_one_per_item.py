"""Attempts skipped and one per item: a skip flag and one attempt row per session item.

Revision ID: a7d3e9c1b452
Revises: f4b8c2d6e913
Create Date: 2026-11-24 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d3e9c1b452"
down_revision: str | Sequence[str] | None = "f4b8c2d6e913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "attempts",
        sa.Column("skipped", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint("skipped_not_correct", "attempts", "NOT (skipped AND correct)")
    op.create_unique_constraint(
        op.f("uq_attempts_session_id_item_id"), "attempts", ["session_id", "item_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("uq_attempts_session_id_item_id"), "attempts", type_="unique")
    op.drop_constraint(op.f("ck_attempts_skipped_not_correct"), "attempts", type_="check")
    op.drop_column("attempts", "skipped")
