"""Linked accounts chesscom.

Allow the `chesscom` provider. A Chess.com name has no proof, so two users may link one name:
the `(provider, provider_user_id)` key now holds for Lichess only. Each user keeps one link
per provider.

Revision ID: fbe12e487962
Revises: 217aebac92cf
Create Date: 2026-12-05 02:11:40.785875

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fbe12e487962"
down_revision: str | Sequence[str] | None = "217aebac92cf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(op.f("ck_linked_accounts_provider_known"), "linked_accounts", type_="check")
    op.create_check_constraint(
        "provider_known", "linked_accounts", "provider IN ('lichess', 'chesscom')"
    )
    op.drop_constraint(
        op.f("uq_linked_accounts_provider_provider_user_id"), "linked_accounts", type_="unique"
    )
    op.create_index(
        "uq_linked_accounts_lichess_user",
        "linked_accounts",
        ["provider", "provider_user_id"],
        unique=True,
        postgresql_where=sa.text("provider = 'lichess'"),
    )
    op.create_unique_constraint(
        op.f("uq_linked_accounts_user_id_provider"), "linked_accounts", ["user_id", "provider"]
    )


def downgrade() -> None:
    """Downgrade schema. Fails while Chess.com rows exist: delete them first."""
    op.drop_constraint(
        op.f("uq_linked_accounts_user_id_provider"), "linked_accounts", type_="unique"
    )
    op.drop_index("uq_linked_accounts_lichess_user", table_name="linked_accounts")
    op.create_unique_constraint(
        op.f("uq_linked_accounts_provider_provider_user_id"),
        "linked_accounts",
        ["provider", "provider_user_id"],
    )
    op.drop_constraint(op.f("ck_linked_accounts_provider_known"), "linked_accounts", type_="check")
    op.create_check_constraint("provider_known", "linked_accounts", "provider IN ('lichess')")
