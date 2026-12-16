"""Cue reminders.

Add `cue_reminders`, the daily reminder log per user and local day (design row D7). Each
row logs the drawn arm, send or hold, the message and the cue instant.

Revision ID: a7c3e9d1b524
Revises: c7d13a5e2f90
Create Date: 2026-12-16 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e9d1b524"
down_revision: str | Sequence[str] | None = "c7d13a5e2f90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table. The unique key serves the day read."""
    op.create_table(
        "cue_reminders",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("arm", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("cue_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "logged_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("opted_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("arm IN ('send', 'hold')", name=op.f("ck_cue_reminders_arm_known")),
        sa.CheckConstraint(
            "message IN ('plain', 'held', 'missed')", name=op.f("ck_cue_reminders_message_known")
        ),
        sa.CheckConstraint(
            "arm = 'send' OR opted_out_at IS NULL",
            name=op.f("ck_cue_reminders_opt_out_after_send"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_cue_reminders_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cue_reminders")),
        sa.UniqueConstraint("user_id", "day", name=op.f("uq_cue_reminders_user_id_day")),
    )


def downgrade() -> None:
    """Drop the table. The reminder log goes with it."""
    op.drop_table("cue_reminders")
