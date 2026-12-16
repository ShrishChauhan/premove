"""Card sessions.

Add `sessions.concept_key`, set on a card session (design row D10). The daily unique key
gains the column, so one card row per card may share a day with the daily row.

Revision ID: c6d1f9a2e847
Revises: b5e2d8f4a613
Create Date: 2026-12-16 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c6d1f9a2e847"
down_revision: str | Sequence[str] | None = "b5e2d8f4a613"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KEY = "uq_sessions_user_id_scheduled_for_guest_upload_id"
NEW_KEY = "uq_sessions_user_id_scheduled_for_guest_upload_id_concept_key"


def upgrade() -> None:
    """Add the column and its check, then swap the unique key."""
    op.add_column("sessions", sa.Column("concept_key", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_sessions_one_kind"), "sessions", "guest_upload_id IS NULL OR concept_key IS NULL"
    )
    op.drop_constraint(op.f(OLD_KEY), "sessions", type_="unique")
    op.create_unique_constraint(
        op.f(NEW_KEY),
        "sessions",
        ["user_id", "scheduled_for", "guest_upload_id", "concept_key"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    """Delete card sessions first, so the old key holds again."""
    # Their attempts go with them through the attempts FK cascade.
    op.execute("DELETE FROM sessions WHERE concept_key IS NOT NULL")
    op.drop_constraint(op.f(NEW_KEY), "sessions", type_="unique")
    op.create_unique_constraint(
        op.f(OLD_KEY),
        "sessions",
        ["user_id", "scheduled_for", "guest_upload_id"],
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint(op.f("ck_sessions_one_kind"), "sessions", type_="check")
    op.drop_column("sessions", "concept_key")
