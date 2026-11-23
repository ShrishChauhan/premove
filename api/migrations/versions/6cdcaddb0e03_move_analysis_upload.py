"""Move analysis upload: analysis state on games, engine lines on move_analysis.

Revision ID: 6cdcaddb0e03
Revises: 44d465f07afc
Create Date: 2026-11-23 02:53:30.753921

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "6cdcaddb0e03"
down_revision: str | Sequence[str] | None = "44d465f07afc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("games", sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("games", sa.Column("engine_sha256", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_games_analysis_complete"),
        "games",
        "(analyzed_at IS NULL) = (engine_sha256 IS NULL)",
    )
    op.create_index(
        "ix_games_pending",
        "games",
        ["linked_account_id", sa.literal_column("played_at DESC")],
        unique=False,
        postgresql_where=sa.text("analyzed_at IS NULL"),
    )
    # move_analysis is empty everywhere, so NOT NULL needs no default.
    op.add_column(
        "move_analysis", sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False)
    )
    op.create_check_constraint(
        op.f("ck_move_analysis_lines_array"), "move_analysis", "jsonb_typeof(lines) = 'array'"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_move_analysis_lines_array"), "move_analysis", type_="check")
    op.drop_column("move_analysis", "lines")
    op.drop_index(
        "ix_games_pending", table_name="games", postgresql_where=sa.text("analyzed_at IS NULL")
    )
    op.drop_constraint(op.f("ck_games_analysis_complete"), "games", type_="check")
    op.drop_column("games", "engine_sha256")
    op.drop_column("games", "analyzed_at")
