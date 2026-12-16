"""Retest cards.

Add `retest_cards` (row G9): the FSRS card of one theme a user missed. A miss opens the
card, a later first try at an item with the theme reviews it, and the planner re-tests a
due card with a sibling puzzle.

Revision ID: a4f9c3e7d218
Revises: c8d4e1f7a2b6
Create Date: 2026-12-17 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4f9c3e7d218"
down_revision: str | Sequence[str] | None = "c8d4e1f7a2b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table and its seed index."""
    op.create_table(
        "retest_cards",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("theme", sa.Text(), nullable=False),
        sa.Column("seed_item_id", sa.Uuid(), nullable=False),
        sa.Column("stability", sa.Double(), nullable=False),
        sa.Column("difficulty", sa.Double(), nullable=False),
        sa.Column("reviews", sa.Integer(), nullable=False),
        sa.Column("lapses", sa.Integer(), nullable=False),
        sa.Column("reviewed_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.CheckConstraint("stability > 0", name=op.f("ck_retest_cards_stability_positive")),
        sa.CheckConstraint(
            "difficulty BETWEEN 1 AND 10", name=op.f("ck_retest_cards_difficulty_range")
        ),
        sa.CheckConstraint("reviews >= 0", name=op.f("ck_retest_cards_reviews_not_negative")),
        sa.CheckConstraint("lapses >= 0", name=op.f("ck_retest_cards_lapses_not_negative")),
        sa.CheckConstraint("due_on > reviewed_on", name=op.f("ck_retest_cards_due_after_review")),
        sa.ForeignKeyConstraint(
            ["seed_item_id"],
            ["items.id"],
            name=op.f("fk_retest_cards_seed_item_id_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_retest_cards_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "theme", name=op.f("pk_retest_cards")),
    )
    op.create_index(
        op.f("ix_retest_cards_seed_item_id"), "retest_cards", ["seed_item_id"], unique=False
    )


def downgrade() -> None:
    """Drop the index, then the table."""
    op.drop_index(op.f("ix_retest_cards_seed_item_id"), table_name="retest_cards")
    op.drop_table("retest_cards")
