"""Games analyzed index: serves the stale check of today's session.

Revision ID: f4b8c2d6e913
Revises: e3a91c5f7b20
Create Date: 2026-11-24 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4b8c2d6e913"
down_revision: str | Sequence[str] | None = "e3a91c5f7b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_games_analyzed",
        "games",
        ["linked_account_id", "analyzed_at"],
        unique=False,
        postgresql_where=sa.text("analyzed_at IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_games_analyzed",
        table_name="games",
        postgresql_where=sa.text("analyzed_at IS NOT NULL"),
    )
