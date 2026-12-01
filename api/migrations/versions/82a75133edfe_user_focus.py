"""User focus.

Add `user_focus`, the training focus each user agreed to for 7 local days.

Revision ID: 82a75133edfe
Revises: b06cac2d0b03
Create Date: 2026-12-01 19:37:00.789474

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "82a75133edfe"
down_revision: str | Sequence[str] | None = "b06cac2d0b03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table and its index."""
    op.create_table(
        "user_focus",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("focus", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("misses", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column(
            "agreed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "focus IN ('conversion', 'better_move', 'which_blunder', 'anything_here')",
            name=op.f("ck_user_focus_focus_known"),
        ),
        sa.CheckConstraint(
            "source IN ('proposed', 'alternative', 'chosen')",
            name=op.f("ck_user_focus_source_known"),
        ),
        sa.CheckConstraint("ends_on >= starts_on", name=op.f("ck_user_focus_ends_after_starts")),
        sa.CheckConstraint("misses >= 0", name=op.f("ck_user_focus_misses_not_negative")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_focus_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_focus")),
    )
    op.create_index(
        "ix_user_focus_user_agreed", "user_focus", ["user_id", "agreed_at"], unique=False
    )


def downgrade() -> None:
    """Drop the table. Agreed focus history goes with it."""
    op.drop_index("ix_user_focus_user_agreed", table_name="user_focus")
    op.drop_table("user_focus")
