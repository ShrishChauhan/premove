"""Users google sub.

Add `users.google_sub`, Google's stable account id for Google sign-in. Unique and
nullable: Lichess users keep NULL.

Revision ID: 217aebac92cf
Revises: 4f62e8be8219
Create Date: 2026-12-05 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "217aebac92cf"
down_revision: str | Sequence[str] | None = "4f62e8be8219"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable column and its unique key."""
    op.add_column("users", sa.Column("google_sub", sa.Text(), nullable=True))
    op.create_unique_constraint(op.f("uq_users_google_sub"), "users", ["google_sub"])


def downgrade() -> None:
    """Drop the unique key and the column."""
    op.drop_constraint(op.f("uq_users_google_sub"), "users", type_="unique")
    op.drop_column("users", "google_sub")
