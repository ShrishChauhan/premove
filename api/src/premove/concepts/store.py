"""Ladder reads for the Collection: solves per card and held moments in rated games.

Each function runs inside the caller's transaction and filters by the caller's user id.
"""

import json
from collections import defaultdict
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts.ladder import reached_steps
from premove.concepts.match import concepts_for
from premove.concepts.rules import RuleRow
from premove.db.models import Attempt, Item, User, UserConcept
from premove.focus.receipt import Moment, moment
from premove.focus.store import card_moves, game_keys
from premove.importer.store import PostgresGameStore

LADDER_GAMES = 20
"""Held moments come from this many of the newest analyzed games after the card was met."""


async def solve_days(
    conn: AsyncConnection, user_id: UUID, before_session: UUID | None = None
) -> dict[str, list[date]]:
    """The local day of each solve, per card the solved item shows.

    A solve is a correct attempt: no hint and no skip. Days use `users.timezone`.
    `before_session` leaves out that session's attempts (design row D17).
    """
    timezone = ZoneInfo(
        (await conn.execute(select(User.timezone).where(User.id == user_id))).scalar_one()
    )
    statement = (
        select(Item.id, Item.epd, Item.solution_uci, Item.themes, Item.kind, Attempt.created_at)
        .join(Item, Item.id == Attempt.item_id)
        .where(Attempt.user_id == user_id, Attempt.correct)
    )
    if before_session is not None:
        statement = statement.where(Attempt.session_id != before_session)
    shown: dict[UUID, list[str]] = {}
    days: dict[str, list[date]] = defaultdict(list)
    for row in await conn.execute(statement):
        if row.id not in shown:
            shown[row.id] = concepts_for(row.epd, row.solution_uci, row.themes, row.kind)
        for key in shown[row.id]:
            days[key].append(row.created_at.astimezone(timezone).date())
    return days


async def practised_keys(conn: AsyncConnection, user_id: UUID, before_session: UUID) -> set[str]:
    """Cards practised from solves before this session, so load and save read the same state."""
    days = await solve_days(conn, user_id, before_session)
    return {key for key, solved in days.items() if "practised" in reached_steps(True, solved, 0)}


async def rule_rows(conn: AsyncConnection, user_id: UUID, keys: set[str]) -> dict[str, RuleRow]:
    """The rule columns of the user's met cards among `keys` (design row D17)."""
    if not keys:
        return {}
    statement = select(
        UserConcept.concept_key,
        UserConcept.rule_text,
        UserConcept.rule_saved_at,
        UserConcept.rule_offered_at,
    ).where(UserConcept.user_id == user_id, UserConcept.concept_key.in_(keys))
    return {
        row.concept_key: RuleRow(row.rule_text, row.rule_saved_at, row.rule_offered_at)
        for row in await conn.execute(statement)
    }


async def rated_held_moments(conn: AsyncConnection, user_id: UUID, after: datetime) -> list[Moment]:
    """Held moments in the user's rated games played after `after`, newest first."""
    held = [
        found
        for found in map(moment, await card_moves(conn, user_id, after, LADDER_GAMES))
        if found is not None and found.outcome == "held"
    ]
    if not held:
        return []
    rated = await rated_games(conn, user_id, {found.move.game_id for found in held})
    return [found for found in held if found.move.game_id in rated]


async def rated_games(conn: AsyncConnection, user_id: UUID, game_ids: set[UUID]) -> set[UUID]:
    """The user's games among `game_ids` whose stored export line says rated.

    `games` stores no rated flag, so it comes from the stored export line. A line
    without `"rated": true` does not count.
    """
    if not game_ids:
        return set()
    keys = await game_keys(conn, user_id, list(game_ids))
    lines = await PostgresGameStore(conn).get_many(list(keys.values()))
    return {game_id for game_id, key in keys.items() if _rated(lines.get(key))}


def _rated(line: str | None) -> bool:
    if line is None:
        return False
    try:
        raw = json.loads(line)
    except json.JSONDecodeError:
        return False
    return isinstance(raw, dict) and raw.get("rated") is True
