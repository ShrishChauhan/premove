"""Guest sessions.

Add sessions.guest_upload_id, so a converted guest upload becomes one completed session.
The daily unique moves to (user_id, scheduled_for, guest_upload_id) with NULLS NOT DISTINCT:
one daily row per day, and a guest row may share its day.

Revision ID: fb84195c81a7
Revises: d8e5a3f17c42
Create Date: 2026-12-01 13:32:24.967618

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fb84195c81a7"
down_revision: str | Sequence[str] | None = "d8e5a3f17c42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column and its constraints, then swap the daily unique."""
    op.add_column("sessions", sa.Column("guest_upload_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_sessions_guest_upload_id_guest_uploads"),
        "sessions",
        "guest_uploads",
        ["guest_upload_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        op.f("uq_sessions_guest_upload_id"), "sessions", ["guest_upload_id"]
    )
    op.drop_constraint(op.f("uq_sessions_user_id_scheduled_for"), "sessions", type_="unique")
    op.create_unique_constraint(
        op.f("uq_sessions_user_id_scheduled_for_guest_upload_id"),
        "sessions",
        ["user_id", "scheduled_for", "guest_upload_id"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    """Delete guest sessions first, so the one-per-day unique can return."""
    # Their attempts go with them through the attempts FK cascade.
    op.execute("DELETE FROM sessions WHERE guest_upload_id IS NOT NULL")
    op.drop_constraint(
        op.f("uq_sessions_user_id_scheduled_for_guest_upload_id"), "sessions", type_="unique"
    )
    op.create_unique_constraint(
        op.f("uq_sessions_user_id_scheduled_for"), "sessions", ["user_id", "scheduled_for"]
    )
    op.drop_constraint(op.f("uq_sessions_guest_upload_id"), "sessions", type_="unique")
    op.drop_constraint(
        op.f("fk_sessions_guest_upload_id_guest_uploads"), "sessions", type_="foreignkey"
    )
    op.drop_column("sessions", "guest_upload_id")
