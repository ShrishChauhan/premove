"""Focus offers.

Add `focus_offers`, today's focus offer per user and local day (design row D13). Each row
logs the trial arm, the coach's pick, the other theme, the reason and the choice.

Revision ID: c7d13a5e2f90
Revises: fbe12e487962
Create Date: 2026-12-15 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d13a5e2f90"
down_revision: str | Sequence[str] | None = "fbe12e487962"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = "('conversion', 'better_move', 'which_blunder', 'anything_here')"


def upgrade() -> None:
    """Create the table. The unique key serves every read."""
    op.create_table(
        "focus_offers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("arm", sa.Text(), nullable=False),
        sa.Column("pick", sa.Text(), nullable=False),
        sa.Column("other", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("chosen", sa.Text(), nullable=True),
        sa.Column(
            "offered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("chosen_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("arm IN ('choice', 'assigned')", name=op.f("ck_focus_offers_arm_known")),
        sa.CheckConstraint(f"pick IN {KINDS}", name=op.f("ck_focus_offers_pick_known")),
        sa.CheckConstraint(f"other IN {KINDS}", name=op.f("ck_focus_offers_other_known")),
        sa.CheckConstraint("pick <> other", name=op.f("ck_focus_offers_pick_not_other")),
        sa.CheckConstraint("chosen IN (pick, other)", name=op.f("ck_focus_offers_chosen_offered")),
        sa.CheckConstraint(
            "arm = 'choice' OR chosen IS NOT DISTINCT FROM pick",
            name=op.f("ck_focus_offers_assigned_is_pick"),
        ),
        sa.CheckConstraint(
            "(chosen IS NULL) = (chosen_at IS NULL)",
            name=op.f("ck_focus_offers_chosen_with_time"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_focus_offers_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_focus_offers")),
        sa.UniqueConstraint("user_id", "day", name=op.f("uq_focus_offers_user_id_day")),
    )


def downgrade() -> None:
    """Drop the table. The trial log goes with it."""
    op.drop_table("focus_offers")
