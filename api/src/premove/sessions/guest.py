"""Guest sessions (D3 follow-up): a guest upload's attempts become rows once.

The guest plays before sign-in, so the server stores the attempts as JSONB in
`guest_uploads`. Each attempt names its game and ply. The report names the site: Lichess
or Chess.com. Once those games are stored, the attempts become one completed session with
`items` and `attempts` rows. Both imports and the guest upload call
`convert_guest_uploads`, which locks the user, so whichever lands second converts.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, tzinfo
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import exists, func, literal, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Attempt, Game, GuestUpload, Item, LinkedAccount, User
from premove.db.models import TrainingSession as Session
from premove.importer.sync import PROVIDER

type _ItemKey = tuple[UUID, int, str]
"""An own-game item: game id, ply and kind. The `ix_items_user_game_move` key."""

type _GameKey = tuple[str, str]
"""A site game: provider and provider game id."""


async def lock_user(conn: AsyncConnection, user_id: UUID) -> None:
    """Makes the user's guest upload and game import run one after the other.

    Lock order: user, linked account, games, items. An account deletion uses the same order,
    since it deletes the user row and the rest cascades. Sign-in updates the linked account
    first, but it updates the user only until the first 18+ tick, before any import.

    FOR NO KEY UPDATE, not FOR UPDATE. Each insert of a user's row holds FOR KEY SHARE on the
    user through its foreign key. Two requests that both held it would wait on each other.

    Args:
        conn: A connection in a transaction. The lock ends with it.
        user_id: The user.
    """
    await conn.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))


async def convert_guest_uploads(conn: AsyncConnection, user_id: UUID) -> int:
    """Turns the user's unconverted guest uploads into completed sessions.

    An attempt whose game is not stored drops. An upload with no stored game at all waits
    for the next import. Item rows are shared, so a known move reuses its row. The close
    attempt replays the warm-up item, so only the first attempt per item is stored.

    Args:
        conn: A connection in a transaction. The caller commits or rolls back.
        user_id: The user.

    Returns:
        The number of sessions made.
    """
    # Without the lock, an upload and an import at the same time each miss the other's
    # uncommitted rows, and neither converts.
    await lock_user(conn, user_id)
    uploads = (
        await conn.execute(
            select(
                GuestUpload.id,
                GuestUpload.attempts,
                GuestUpload.created_at,
                # A report from before Chess.com has no provider.
                func.coalesce(GuestUpload.report["provider"].astext, literal(PROVIDER)).label(
                    "provider"
                ),
            )
            .where(
                GuestUpload.user_id == user_id,
                func.jsonb_array_length(GuestUpload.attempts) > 0,
                ~exists().where(Session.guest_upload_id == GuestUpload.id),
            )
            .order_by(GuestUpload.created_at, GuestUpload.id)
        )
    ).all()
    if not uploads:
        return 0
    wanted = {(u.provider, a["game_id"]) for u in uploads for a in u.attempts}
    stored = await _stored_games(conn, user_id, wanted)
    zone = await _zone(conn, user_id)
    made = 0
    for upload in uploads:
        games = {
            game_id: stored[(provider, game_id)]
            for provider, game_id in wanted
            if provider == upload.provider and (provider, game_id) in stored
        }
        kept = [a for a in upload.attempts if a["game_id"] in games]
        if kept and await _convert(conn, user_id, upload.id, upload.created_at, kept, games, zone):
            made += 1
    return made


async def _convert(
    conn: AsyncConnection,
    user_id: UUID,
    upload_id: UUID,
    played_at: datetime,
    attempts: Sequence[dict[str, Any]],
    games: dict[str, UUID],
    zone: tzinfo,
) -> bool:
    """Stores one upload as a session. False when another request converted it first."""
    keys = [(games[a["game_id"]], a["ply"], a["kind"]) for a in attempts]
    ids = await _item_ids(conn, dict(zip(keys, attempts, strict=True)))
    item_ids = [ids[key] for key in keys]
    session_id = (
        await conn.execute(
            insert(Session)
            .values(
                user_id=user_id,
                scheduled_for=_local_day(played_at, zone),
                status="completed",
                item_ids=item_ids,
                item_roles=[a["role"] for a in attempts],
                completed_at=played_at,
                guest_upload_id=upload_id,
            )
            .on_conflict_do_nothing(index_elements=[Session.guest_upload_id])
            .returning(Session.id)
        )
    ).scalar_one_or_none()
    if session_id is None:
        return False
    # The first attempt per item counts. The close item replays the warm-up item.
    first: dict[UUID, dict[str, Any]] = {}
    for item_id, attempt in zip(item_ids, attempts, strict=True):
        first.setdefault(item_id, attempt)
    rows = [
        {
            "user_id": user_id,
            "session_id": session_id,
            "item_id": item_id,
            "correct": a["correct"],
            "hints_used": a["hints_used"],
            "time_ms": a["time_ms"],
            "skipped": a["skipped"],
            "created_at": played_at,
        }
        for item_id, a in first.items()
    ]
    await conn.execute(
        insert(Attempt)
        .values(rows)
        .on_conflict_do_nothing(index_elements=[Attempt.session_id, Attempt.item_id])
    )
    return True


async def _stored_games(
    conn: AsyncConnection, user_id: UUID, wanted: set[_GameKey]
) -> dict[_GameKey, UUID]:
    """The user's stored games among `wanted` site games. Returns the game id per site game."""
    result = await conn.execute(
        select(LinkedAccount.provider, Game.provider_game_id, Game.id)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(
            LinkedAccount.user_id == user_id,
            tuple_(LinkedAccount.provider, Game.provider_game_id).in_(sorted(wanted)),
        )
    )
    return {(row.provider, row.provider_game_id): row.id for row in result}


async def _zone(conn: AsyncConnection, user_id: UUID) -> tzinfo:
    """The user's zone. UTC when Python cannot read it."""
    name = (await conn.execute(select(User.timezone).where(User.id == user_id))).scalar_one()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def _local_day(at: datetime, zone: tzinfo) -> date:
    return at.astimezone(zone).date()


async def _item_ids(
    conn: AsyncConnection, attempts: dict[_ItemKey, dict[str, Any]]
) -> dict[_ItemKey, UUID]:
    """Inserts the missing own-game items. Returns the item id per key."""
    keys = sorted(attempts, key=lambda k: (str(k[0]), k[1], k[2]))
    rows = [
        {
            "source": "user_game",
            "kind": kind,
            "epd": attempts[(game_id, ply, kind)]["epd"],
            "solution_uci": attempts[(game_id, ply, kind)]["solution_uci"],
            "origin_game_id": game_id,
            "origin_ply": ply,
        }
        for game_id, ply, kind in keys
    ]
    # Sorted rows: shared rows plus ON CONFLICT DO NOTHING deadlock in different orders.
    key = (Item.origin_game_id, Item.origin_ply, Item.kind)
    # Literal SQL: with a bind parameter, Postgres cannot match the partial index in a generic plan.
    await conn.execute(
        insert(Item)
        .values(rows)
        .on_conflict_do_nothing(index_elements=list(key), index_where=text("source = 'user_game'"))
    )
    result = await conn.execute(
        select(*key, Item.id).where(Item.source == "user_game", tuple_(*key).in_(keys))
    )
    return {(row.origin_game_id, row.origin_ply, row.kind): row.id for row in result}
