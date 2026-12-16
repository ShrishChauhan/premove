"""Card rules.

Add the user's own rule for a met card to `user_concepts` (design row D17): its text, when
it was saved, and when the prompt was first offered.

Revision ID: d17a4c2e9b51
Revises: d2a7e4c9b815
Create Date: 2026-12-16 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d17a4c2e9b51"
down_revision: str | Sequence[str] | None = "d2a7e4c9b815"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = ("rule_text", "rule_saved_at", "rule_offered_at")


def upgrade() -> None:
    """Add the three columns and their two checks."""
    op.add_column("user_concepts", sa.Column("rule_text", sa.Text(), nullable=True))
    op.add_column(
        "user_concepts", sa.Column("rule_saved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "user_concepts", sa.Column("rule_offered_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_user_concepts_rule_length"),
        "user_concepts",
        "rule_text IS NULL OR char_length(rule_text) BETWEEN 1 AND 140",
    )
    op.create_check_constraint(
        op.f("ck_user_concepts_rule_dated"),
        "user_concepts",
        "(rule_text IS NULL) = (rule_saved_at IS NULL)",
    )


def downgrade() -> None:
    """Drop the checks, then the columns. Saved rules go with them."""
    op.drop_constraint(op.f("ck_user_concepts_rule_dated"), "user_concepts", type_="check")
    op.drop_constraint(op.f("ck_user_concepts_rule_length"), "user_concepts", type_="check")
    for column in reversed(COLUMNS):
        op.drop_column("user_concepts", column)
