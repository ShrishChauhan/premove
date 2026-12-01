"""Lichess import: new export lines become `game_exports` and `games` rows.

The lines come from the browser (`POST /games/import`) or from the nightly server export.

The server reads only the JSON fields a `games` row needs. The browser replays the moves later.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Game, LinkedAccount
from premove.importer.lichess import (
    LichessExportError,
    LichessRateLimited,
    Sleep,
    export_lines,
)
from premove.importer.store import PostgresGameStore, game_key

logger = logging.getLogger(__name__)

PROVIDER = "lichess"
# One export line can reach about 50 KB with clocks and evals. 200 lines stay near 10 MB.
CHUNK_SIZE = 200
FIRST_SYNC_MAX_GAMES = 100
# Later imports cap at 200 games, one request. Training needs recent games, not all of them.
NEXT_SYNC_MAX_GAMES = 200
# Lichess sets createdAt at the game start. The overlap catches games still running at sync time.
SINCE_OVERLAP = timedelta(hours=24)
# Lichess asks for one request at a time. A short pause between accounts keeps the run polite.
ACCOUNT_PAUSE_S = 2
# The values the `games.speed` check accepts.
KNOWN_SPEEDS = frozenset(
    {"ultra_bullet", "bullet", "blitz", "rapid", "classical", "correspondence"}
)
# Lichess statuses of games that did not finish. They have no winner, so they are not draws.
UNFINISHED_STATUSES = frozenset({"aborted", "noStart", "created", "started", "unknownFinish"})
# Owner ratings outside this range are read as missing. The `games.rating` check matches it.
RATING_MIN = 0
RATING_MAX = 4000


@dataclass(frozen=True)
class GameRow:
    """The fields of one `games` row, read from one export line."""

    provider_game_id: str
    played_at: datetime
    speed: str
    color: str
    result: str
    rating: int | None
    line: str


@dataclass(frozen=True)
class AccountToSync:
    """One linked Lichess account and when it last synced."""

    id: UUID
    username: str
    provider_user_id: str
    last_synced_at: datetime | None


@dataclass(frozen=True)
class SyncResult:
    """What one account's sync did."""

    new_games: int
    skipped: int


@dataclass
class SyncSummary:
    """What one nightly run did, in counts only."""

    accounts: int = 0
    failed: int = 0
    new_games: int = 0
    skipped: int = 0
    rate_limited: bool = False


def game_row(line: str, lichess_user_id: str) -> GameRow | None:
    """Read one export line into a `games` row from the account owner's view.

    The skip rules match `premove_chess.parse_game`, without replaying moves.
    It also skips unfinished games, which `parse_game` still keeps (issues log).

    Args:
        line: One JSON game from the export.
        lichess_user_id: The owner's Lichess id (lowercase), not the display name.

    Returns:
        The row, or None for bad JSON, a non-standard start, no moves, an unknown speed,
        an unfinished game, or a game the owner did not play.
    """
    try:
        raw = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict):
        return None
    game_id = raw.get("id")
    created_at = raw.get("createdAt")
    speed = raw.get("speed")
    if not isinstance(game_id, str) or not isinstance(created_at, int):
        return None
    if raw.get("variant") != "standard" or raw.get("initialFen") is not None:
        return None
    if not raw.get("moves") or speed not in KNOWN_SPEEDS:
        return None
    if raw.get("status") in UNFINISHED_STATUSES:
        return None
    color = _owner_color(raw.get("players"), lichess_user_id)
    if color is None:
        return None
    winner = raw.get("winner")
    result = "draw" if winner is None else "win" if winner == color else "loss"
    return GameRow(
        provider_game_id=game_id,
        played_at=datetime.fromtimestamp(created_at / 1000, tz=UTC),
        speed=speed,
        color=color,
        result=result,
        rating=_owner_rating(raw["players"], color),
        line=line,
    )


def _owner_color(players: Any, lichess_user_id: str) -> str | None:
    if not isinstance(players, dict):
        return None
    for color in ("white", "black"):
        player = players.get(color)
        user = player.get("user") if isinstance(player, dict) else None
        if isinstance(user, dict) and user.get("id") == lichess_user_id:
            return color
    return None


def _owner_rating(players: dict[str, Any], color: str) -> int | None:
    """The owner's rating at game time, or None when missing, not an integer or out of range."""
    player = players.get(color)
    rating = player.get("rating") if isinstance(player, dict) else None
    if isinstance(rating, bool) or not isinstance(rating, int):
        return None
    return rating if RATING_MIN <= rating <= RATING_MAX else None


async def chunks(lines: AsyncIterator[str], size: int) -> AsyncIterator[list[str]]:
    """Group a stream of lines into lists of at most `size` lines."""
    chunk: list[str] = []
    async for line in lines:
        chunk.append(line)
        if len(chunk) == size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def since_for(account: AccountToSync) -> datetime | None:
    """The export start for an account: `last_synced_at` minus the overlap, or None at first."""
    if account.last_synced_at is None:
        return None
    return account.last_synced_at - SINCE_OVERLAP


def max_for(account: AccountToSync) -> int:
    """The export cap for an account: 100 games at first, 200 later."""
    return FIRST_SYNC_MAX_GAMES if account.last_synced_at is None else NEXT_SYNC_MAX_GAMES


async def sync_account(
    conn: AsyncConnection,
    client: httpx.AsyncClient,
    account: AccountToSync,
    *,
    now: datetime,
    chunk_size: int = CHUNK_SIZE,
    sleep: Sleep = asyncio.sleep,
) -> SyncResult:
    """Export one account's new games from Lichess and import them in the caller's transaction.

    `since_for` and `max_for` set the export window, as for a browser import.

    Args:
        conn: A connection in a transaction. The caller commits or rolls back.
        client: A client from `export_client`, or a mocked one in tests.
        account: The account to sync.
        now: Taken before the export starts. It becomes the new `last_synced_at`.
        chunk_size: Export lines per insert statement.
        sleep: Passed to `export_lines` for the 429 retry. Tests pass a fake.

    Returns:
        The count of new `games` rows and of skipped lines.

    Raises:
        LichessExportError: The export failed. Subclasses name 404 and 429.
        httpx.HTTPError: The connection dropped or timed out.
    """
    lines = export_lines(
        client,
        account.username,
        since=since_for(account),
        max_games=max_for(account),
        sleep=sleep,
    )
    return await import_lines(conn, account, lines, now=now, chunk_size=chunk_size)


async def import_lines(
    conn: AsyncConnection,
    account: AccountToSync,
    lines: AsyncIterator[str],
    *,
    now: datetime,
    chunk_size: int = CHUNK_SIZE,
) -> SyncResult:
    """Store an account's export lines as `games` and `game_exports` rows, then set `last_synced_at`.

    Runs in the caller's transaction. A game the account already has is not new: its row and
    its stored line stay as they are, whatever key the row holds. A game id repeated within
    one chunk keeps its first line and counts the rest as skipped.

    Args:
        conn: A connection in a transaction. The caller commits or rolls back.
        account: The owner of the lines.
        lines: Export lines from the server export or from a browser upload.
        now: The new `last_synced_at`.
        chunk_size: Lines per insert statement.

    Returns:
        The count of new `games` rows and of skipped lines.
    """
    store = PostgresGameStore(conn)
    new_games = 0
    skipped = 0
    async for chunk in chunks(lines, chunk_size):
        kept: dict[str, GameRow] = {}
        for line in chunk:
            row = game_row(line, account.provider_user_id)
            if row is None or row.provider_game_id in kept:
                skipped += 1
            else:
                kept[row.provider_game_id] = row
        if not kept:
            continue
        statement = (
            insert(Game)
            .values([_game_values(account.id, row) for row in kept.values()])
            .on_conflict_do_nothing(index_elements=[Game.linked_account_id, Game.provider_game_id])
            .returning(Game.provider_game_id)
        )
        new_ids = set((await conn.execute(statement)).scalars())
        # Only new games get a line. An old row may point to the shared key of before Dec 2026.
        await store.put_many(
            {
                game_key(PROVIDER, row.provider_game_id, account.id): row.line
                for row in kept.values()
                if row.provider_game_id in new_ids
            }
        )
        new_games += len(new_ids)
    await conn.execute(
        update(LinkedAccount).where(LinkedAccount.id == account.id).values(last_synced_at=now)
    )
    return SyncResult(new_games=new_games, skipped=skipped)


def _game_values(linked_account_id: UUID, row: GameRow) -> dict[str, Any]:
    return {
        "linked_account_id": linked_account_id,
        "provider_game_id": row.provider_game_id,
        "played_at": row.played_at,
        "speed": row.speed,
        "color": row.color,
        "result": row.result,
        "rating": row.rating,
        "game_key": game_key(PROVIDER, row.provider_game_id, linked_account_id),
    }


Connect = Callable[[], AbstractAsyncContextManager[AsyncConnection]]


async def sync_all(
    connect: Connect,
    client: httpx.AsyncClient,
    *,
    now_fn: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Sleep = asyncio.sleep,
    chunk_size: int = CHUNK_SIZE,
) -> SyncSummary:
    """Sync every Lichess account, one after another, one transaction per account.

    A failed account rolls back and keeps its `last_synced_at`, so the next night retries it.
    A second 429 stops the run. Logs hold counts and account ids only.

    Args:
        connect: Opens a connection in its own transaction (`engine.begin` in production).
        client: A client from `export_client`, or a mocked one in tests.
        now_fn: The clock. Tests pass a fixed one.
        sleep: Waits between accounts and before a 429 retry. Tests pass a fake.
        chunk_size: Export lines per insert statement.

    Returns:
        Counts for the whole run.
    """
    async with connect() as conn:
        result = await conn.execute(
            select(
                LinkedAccount.id,
                LinkedAccount.username,
                LinkedAccount.provider_user_id,
                LinkedAccount.last_synced_at,
            )
            .where(LinkedAccount.provider == PROVIDER)
            .order_by(LinkedAccount.last_synced_at.asc().nulls_first(), LinkedAccount.id)
        )
        accounts = [AccountToSync(*row) for row in result.all()]

    summary = SyncSummary()
    for index, account in enumerate(accounts):
        if index > 0:
            await sleep(ACCOUNT_PAUSE_S)
        summary.accounts += 1
        try:
            async with connect() as conn:
                done = await sync_account(
                    conn, client, account, now=now_fn(), chunk_size=chunk_size, sleep=sleep
                )
        except LichessRateLimited:
            logger.warning("nightly sync: rate limited on account %s, run stopped", account.id)
            summary.failed += 1
            summary.rate_limited = True
            break
        except (LichessExportError, httpx.HTTPError) as error:
            # Only the error type: messages can carry the username.
            logger.warning("nightly sync: account %s failed: %s", account.id, type(error).__name__)
            summary.failed += 1
            continue
        summary.new_games += done.new_games
        summary.skipped += done.skipped
        logger.info(
            "nightly sync: account %s new_games=%d skipped=%d",
            account.id,
            done.new_games,
            done.skipped,
        )
    return summary
