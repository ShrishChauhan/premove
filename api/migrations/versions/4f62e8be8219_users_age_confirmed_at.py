"""Users age confirmed at.

Add `users.age_confirmed_at`, the first time the user ticked "I am 18 or older".
Existing users stay NULL until their next sign-in.

Revision ID: 4f62e8be8219
Revises: 82a75133edfe
Create Date: 2026-12-02 23:53:00.591017

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4f62e8be8219"
down_revision: str | Sequence[str] | None = "82a75133edfe"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable column."""
    op.add_column("users", sa.Column("age_confirmed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Drop the column."""
    op.drop_column("users", "age_confirmed_at")
