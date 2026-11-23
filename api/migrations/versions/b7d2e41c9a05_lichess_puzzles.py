"""Lichess puzzles: the filtered puzzle catalog for the session generator.

Revision ID: b7d2e41c9a05
Revises: 6cdcaddb0e03
Create Date: 2026-11-23 15:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b7d2e41c9a05"
down_revision: str | Sequence[str] | None = "6cdcaddb0e03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UCI_MOVE = "[a-h][1-8][a-h][1-8][qrbn]?"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "lichess_puzzles",
        sa.Column("puzzle_id", sa.Text(), nullable=False),
        sa.Column("fen", sa.Text(), nullable=False),
        sa.Column("moves", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("rating_deviation", sa.Integer(), nullable=False),
        sa.Column("popularity", sa.Integer(), nullable=False),
        sa.Column("nb_plays", sa.Integer(), nullable=False),
        sa.Column("themes", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.CheckConstraint(
            f"array_to_string(moves, ' ') ~ '^{UCI_MOVE}( {UCI_MOVE})+$'",
            name=op.f("ck_lichess_puzzles_moves_line"),
        ),
        sa.PrimaryKeyConstraint("puzzle_id", name=op.f("pk_lichess_puzzles")),
    )
    op.create_index(op.f("ix_lichess_puzzles_rating"), "lichess_puzzles", ["rating"], unique=False)
    op.create_index(
        "ix_lichess_puzzles_themes",
        "lichess_puzzles",
        ["themes"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_lichess_puzzles_themes", table_name="lichess_puzzles", postgresql_using="gin")
    op.drop_index(op.f("ix_lichess_puzzles_rating"), table_name="lichess_puzzles")
    op.drop_table("lichess_puzzles")
