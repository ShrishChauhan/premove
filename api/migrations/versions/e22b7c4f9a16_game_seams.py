"""Game seams.

Add `game_seams`, one row per seam of design row D22: a Not yet move in an old game and
the later Held move that mends it. Rows are never updated, so a seam never fades.

Revision ID: e22b7c4f9a16
Revises: d17a4c2e9b51
Create Date: 2026-12-16 23:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e22b7c4f9a16"
down_revision: str | Sequence[str] | None = "d17a4c2e9b51"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table and its user index."""
    op.create_table(
        "game_seams",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("missed_game_id", sa.Uuid(), nullable=False),
        sa.Column("missed_ply", sa.Integer(), nullable=False),
        sa.Column("held_game_id", sa.Uuid(), nullable=False),
        sa.Column("held_ply", sa.Integer(), nullable=False),
        sa.Column("piece", sa.Text(), nullable=False),
        sa.Column("missed_text", sa.Text(), nullable=False),
        sa.Column("held_text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "piece IN ('knight', 'bishop', 'rook', 'queen')",
            name=op.f("ck_game_seams_piece_known"),
        ),
        sa.CheckConstraint("missed_game_id <> held_game_id", name=op.f("ck_game_seams_two_games")),
        sa.ForeignKeyConstraint(
            ["held_game_id", "held_ply"],
            ["move_analysis.game_id", "move_analysis.ply"],
            name=op.f("fk_game_seams_held_game_id_move_analysis"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["missed_game_id", "missed_ply"],
            ["move_analysis.game_id", "move_analysis.ply"],
            name=op.f("fk_game_seams_missed_game_id_move_analysis"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_game_seams_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_game_seams")),
        sa.UniqueConstraint(
            "held_game_id", "held_ply", name=op.f("uq_game_seams_held_game_id_held_ply")
        ),
        sa.UniqueConstraint(
            "missed_game_id", "missed_ply", name=op.f("uq_game_seams_missed_game_id_missed_ply")
        ),
    )
    op.create_index("ix_game_seams_user_id", "game_seams", ["user_id"], unique=False)


def downgrade() -> None:
    """Drop the table. Every seam goes with it."""
    op.drop_index("ix_game_seams_user_id", table_name="game_seams")
    op.drop_table("game_seams")
