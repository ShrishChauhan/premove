"""Reminder choices.

Add `reminder_choices`, one row per tap on the reminder control or the fade ask (design
row D14). The latest `off` or `on` row is the reminder state.

Revision ID: b5e2d8f4a613
Revises: a7c3e9d1b524
Create Date: 2026-12-16 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5e2d8f4a613"
down_revision: str | Sequence[str] | None = "a7c3e9d1b524"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table and the index the latest choice read uses."""
    op.create_table(
        "reminder_choices",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("choice", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "chosen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "choice IN ('off', 'on', 'keep')", name=op.f("ck_reminder_choices_choice_known")
        ),
        sa.CheckConstraint(
            "source IN ('fade', 'control')", name=op.f("ck_reminder_choices_source_known")
        ),
        sa.CheckConstraint(
            "(source = 'fade' AND choice IN ('off', 'keep'))"
            " OR (source = 'control' AND choice IN ('off', 'on'))",
            name=op.f("ck_reminder_choices_source_offers_choice"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_reminder_choices_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder_choices")),
    )
    op.create_index(
        "ix_reminder_choices_user_chosen",
        "reminder_choices",
        ["user_id", "chosen_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the table. The choice log goes with it, so every reminder is on again."""
    op.drop_index("ix_reminder_choices_user_chosen", table_name="reminder_choices")
    op.drop_table("reminder_choices")
