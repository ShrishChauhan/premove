"""Session store: game ratings, item kinds and origins, session roles.

Revision ID: e3a91c5f7b20
Revises: b7d2e41c9a05
Create Date: 2026-11-24 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e3a91c5f7b20"
down_revision: str | Sequence[str] | None = "b7d2e41c9a05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The owner's rating from the raw export. Only whole numbers from 0 to 4000 count, as in
# `importer.sync._owner_rating`. The nested CASE checks the text before any cast.
BACKFILL_RATINGS = """
UPDATE games AS g
SET rating = CASE WHEN r.value ~ '^[0-9]{1,4}$' THEN
    CASE WHEN r.value::int <= 4000 THEN r.value::smallint END
END
FROM (
    SELECT g2.id, e.body::jsonb -> 'players' -> g2.color ->> 'rating' AS value
    FROM games AS g2
    JOIN game_exports AS e ON e.key = g2.game_key
    WHERE jsonb_typeof(e.body::jsonb -> 'players' -> g2.color -> 'rating') = 'number'
) AS r
WHERE r.id = g.id
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("games", sa.Column("rating", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(op.f("ck_games_rating_range"), "games", "rating BETWEEN 0 AND 4000")
    op.execute(BACKFILL_RATINGS)

    # Nothing writes items or sessions yet, so the NOT NULL columns need no default.
    op.add_column("items", sa.Column("kind", sa.Text(), nullable=False))
    op.add_column("items", sa.Column("rating", sa.SmallInteger(), nullable=True))
    op.add_column("items", sa.Column("puzzle_id", sa.Text(), nullable=True))
    op.add_column("items", sa.Column("origin_ply", sa.SmallInteger(), nullable=True))
    op.create_unique_constraint(op.f("uq_items_puzzle_id"), "items", ["puzzle_id"])
    op.create_foreign_key(
        op.f("fk_items_puzzle_id_lichess_puzzles"),
        "items",
        "lichess_puzzles",
        ["puzzle_id"],
        ["puzzle_id"],
    )
    op.create_check_constraint(
        op.f("ck_items_kind_known"),
        "items",
        "kind IN ('better_move', 'which_blunder', 'anything_here', 'conversion', 'puzzle')",
    )
    op.create_check_constraint(
        op.f("ck_items_kind_matches_source"),
        "items",
        "(kind = 'puzzle') = (source = 'lichess_puzzle')",
    )
    op.create_check_constraint(
        op.f("ck_items_puzzle_id_matches_source"),
        "items",
        "(source = 'lichess_puzzle') = (puzzle_id IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_items_rating_matches_source"),
        "items",
        "(source = 'lichess_puzzle') = (rating IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_items_origin_ply_matches_source"),
        "items",
        "(source = 'user_game') = (origin_ply IS NOT NULL)",
    )
    op.create_index(
        "ix_items_user_game_move",
        "items",
        ["origin_game_id", "origin_ply", "kind"],
        unique=True,
        postgresql_where=sa.text("source = 'user_game'"),
    )

    op.add_column("sessions", sa.Column("item_roles", postgresql.ARRAY(sa.Text()), nullable=False))
    op.create_check_constraint(
        op.f("ck_sessions_item_roles_match_items"),
        "sessions",
        "cardinality(item_roles) = cardinality(item_ids)",
    )
    op.create_check_constraint(
        op.f("ck_sessions_item_roles_known"),
        "sessions",
        "item_roles <@ ARRAY['warm_up', 'core', 'stretch', 'close']",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("sessions", "item_roles")
    op.drop_index(
        "ix_items_user_game_move",
        table_name="items",
        postgresql_where=sa.text("source = 'user_game'"),
    )
    op.drop_constraint(op.f("fk_items_puzzle_id_lichess_puzzles"), "items", type_="foreignkey")
    op.drop_constraint(op.f("uq_items_puzzle_id"), "items", type_="unique")
    op.drop_column("items", "origin_ply")
    op.drop_column("items", "puzzle_id")
    op.drop_column("items", "rating")
    op.drop_column("items", "kind")
    op.drop_column("games", "rating")
