"""Items and users Elo.

Add `users.elo_offset` and `users.elo_attempts`, and `items.elo` and `items.elo_attempts`
(row G8). The user's rating is the game-rating prior plus the offset. An item's rating is
`elo`, else its puzzle rating. An item has `elo` exactly when a rated attempt moved it.

Revision ID: c8d4e1f7a2b6
Revises: b7e2d5a9c341
Create Date: 2026-12-17 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8d4e1f7a2b6"
down_revision: str | Sequence[str] | None = "b7e2d5a9c341"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns and their checks."""
    zero = sa.text("0")
    op.add_column(
        "users", sa.Column("elo_offset", sa.Double(), server_default=zero, nullable=False)
    )
    op.add_column(
        "users", sa.Column("elo_attempts", sa.Integer(), server_default=zero, nullable=False)
    )
    op.add_column("items", sa.Column("elo", sa.Double(), nullable=True))
    op.add_column(
        "items", sa.Column("elo_attempts", sa.Integer(), server_default=zero, nullable=False)
    )
    op.create_check_constraint(
        op.f("ck_users_elo_attempts_not_negative"), "users", "elo_attempts >= 0"
    )
    op.create_check_constraint(
        op.f("ck_items_elo_attempts_not_negative"), "items", "elo_attempts >= 0"
    )
    op.create_check_constraint(
        op.f("ck_items_elo_matches_attempts"), "items", "(elo IS NULL) = (elo_attempts = 0)"
    )


def downgrade() -> None:
    """Drop the checks, then the columns."""
    op.drop_constraint(op.f("ck_items_elo_matches_attempts"), "items", type_="check")
    op.drop_constraint(op.f("ck_items_elo_attempts_not_negative"), "items", type_="check")
    op.drop_constraint(op.f("ck_users_elo_attempts_not_negative"), "users", type_="check")
    op.drop_column("items", "elo_attempts")
    op.drop_column("items", "elo")
    op.drop_column("users", "elo_attempts")
    op.drop_column("users", "elo_offset")
