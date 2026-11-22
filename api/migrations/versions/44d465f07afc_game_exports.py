"""Game exports, and rename games.pgn_key to game_key.

Revision ID: 44d465f07afc
Revises: c95321dec506
Create Date: 2026-11-23 01:25:41.489238

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "44d465f07afc"
down_revision: str | Sequence[str] | None = "c95321dec506"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "game_exports",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_game_exports")),
    )
    # Autogenerate sees a drop and an add. A rename keeps existing rows.
    op.alter_column("games", "pgn_key", new_column_name="game_key")


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("games", "game_key", new_column_name="pgn_key")
    op.drop_table("game_exports")
