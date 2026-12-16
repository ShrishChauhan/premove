"""Puzzle keys.

Add `puzzle_keys`, the similarity keys of each catalog puzzle (G7). `premove.puzzles.keys`
fills it after a catalog load.

Revision ID: a3f6c8d2e417
Revises: e22b7c4f9a16
Create Date: 2026-12-16 23:59:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a3f6c8d2e417"
down_revision: str | Sequence[str] | None = "e22b7c4f9a16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table and its two indexes."""
    op.create_table(
        "puzzle_keys",
        sa.Column("puzzle_id", sa.Text(), nullable=False),
        sa.Column("themes", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("structures", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("material", sa.Text(), nullable=False),
        sa.Column("phase", sa.Text(), nullable=False),
        sa.Column("version", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "material ~ '^Q*R*M*vQ*R*M*$'", name=op.f("ck_puzzle_keys_material_shape")
        ),
        sa.CheckConstraint(
            "phase IN ('opening', 'middlegame', 'endgame')",
            name=op.f("ck_puzzle_keys_phase_known"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_puzzle_keys_version_positive")),
        sa.ForeignKeyConstraint(
            ["puzzle_id"],
            ["lichess_puzzles.puzzle_id"],
            name=op.f("fk_puzzle_keys_puzzle_id_lichess_puzzles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("puzzle_id", name=op.f("pk_puzzle_keys")),
    )
    op.create_index(
        "ix_puzzle_keys_themes", "puzzle_keys", ["themes"], unique=False, postgresql_using="gin"
    )
    op.create_index(
        "ix_puzzle_keys_material_phase", "puzzle_keys", ["material", "phase"], unique=False
    )


def downgrade() -> None:
    """Drop the table and its indexes."""
    op.drop_index("ix_puzzle_keys_material_phase", table_name="puzzle_keys")
    op.drop_index("ix_puzzle_keys_themes", table_name="puzzle_keys", postgresql_using="gin")
    op.drop_table("puzzle_keys")
