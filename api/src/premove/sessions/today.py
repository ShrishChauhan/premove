"""Today's session: read the saved row, or build one when the user opens the app (D4 part 3b).

A saved row goes stale when one of the user's games was analyzed after the build, the
user agreed to a focus after it, or chose the day's theme after it (design row D13), and
the row is still `scheduled` with no attempts. The
next open deletes it and builds again. A started row never changes.

`card_session` reads or builds the extra session of one card (design row D10).
"""

import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import (
    ColumnElement,
    Select,
    String,
    and_,
    cast,
    delete,
    exists,
    insert,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts.match import concepts_for
from premove.db.models import (
    Attempt,
    Event,
    FocusOffer,
    Game,
    Item,
    LinkedAccount,
    MoveAnalysis,
    TrainingSettings,
    User,
    UserFocus,
)
from premove.db.models import TrainingSession as Session
from premove.sessions.card import CARD_THEMES, card_items
from premove.sessions.compose import compose
from premove.sessions.ghost import has_ghost
from premove.sessions.loss_review import critical_moments, review_key
from premove.sessions.play_it_out import mark_slides
from premove.sessions.schemas import LeftOff, TodayEntry, TodayItem, TodaySession
from premove.sessions.slide_items import EVENT as SLIDE_EVENT
from premove.sessions.slide_items import slide_arm, with_ideas
from premove.sessions.slide_mix import EVENT as MIX_EVENT
from premove.sessions.slide_mix import mix_arm, positional_count
from premove.sessions.store import (
    SessionExists,
    card_puzzles,
    fresh_moves,
    load_inputs,
    pending_left_off,
    recent_moves,
    save_session,
)
from premove.sessions.types import PlannedItem, PuzzleRow
from premove_chess.slide_ideas import SlideIdea

BUILD_TRIES = 3
"""Builds per call. A parallel open that wins makes this call read its row and try again."""


class SetupMissing(Exception):
    """The user has no training settings yet, so the session length is unknown."""


@dataclass(frozen=True, slots=True)
class _Saved:
    id: UUID
    status: str
    item_ids: list[UUID]
    item_roles: list[str]
    stale: bool


def local_day(timezone: str, now: datetime) -> date:
    """The date in `timezone` at the instant `now`. `now` must carry a timezone."""
    return now.astimezone(ZoneInfo(timezone)).date()


def session_seed(user_id: UUID, day: date) -> int:
    """A seed for `compose` that is the same in every process for one user and day.

    Python's `hash()` of a string changes per process, so the seed comes from SHA-256.
    """
    digest = hashlib.sha256(f"{user_id}/{day.isoformat()}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


async def today_session(
    conn: AsyncConnection, user_id: UUID, now: datetime, slides: bool = False
) -> TodayEntry:
    """Returns the user's session for their local today. Builds and saves it on first open.

    A saved row comes back as stored, unless it is stale. A stale row is deleted and
    rebuilt in one savepoint. When two opens build at once, the second one's save finds
    the first one's row and returns it. With nothing to train, the answer has status
    `empty` and nothing is saved. When the first item is the last end card's unplayed
    position, the answer names it in `left_off` (design row D18). The day's shown slide item
    carries its G16 play-it-out arm and its c12c idea.

    Args:
        conn: A connection in a READ COMMITTED transaction. The caller commits.
        user_id: The user.
        now: The current instant, with a timezone.
        slides: The `slide_items_enabled` flag (c8 PR 4, c9 shape D). The build logs the G14
            and G15 arms either way.

    Returns:
        The session plus the timezone that chose its day, for the cache.

    Raises:
        SetupMissing: The user has no training settings.
    """
    timezone, minutes = await _settings(conn, user_id)
    day = local_day(timezone, now)
    for _ in range(BUILD_TRIES):
        saved = await _read(
            conn,
            Session.user_id == user_id,
            Session.scheduled_for == day,
            # A converted guest session or a card session may share the day. Today is the
            # daily row.
            Session.guest_upload_id.is_(None),
            Session.concept_key.is_(None),
        )
        if saved is not None and not saved.stale:
            session = await _answer(conn, day, saved)
        else:
            built = await _build(conn, user_id, day, minutes, saved, slides)
            if built is None:
                continue
            session = built
        shown = await _shown_slides(conn, user_id, day, [i.item_id for i in session.items])
        session = with_ideas(mark_slides(session, user_id, shown), shown)
        left = await pending_left_off(conn, user_id)
        first = session.items[0].item_id if session.items else None
        if left is not None and first is not None and first == left.item.item_id:
            session.left_off = LeftOff(item_id=first, question=left.question)
        return TodayEntry(**dict(session), timezone=timezone)
    raise RuntimeError(f"Could not build or read the session of {day}.")


async def card_session(
    conn: AsyncConnection, user_id: UUID, key: str, now: datetime
) -> TodaySession:
    """Returns the user's session of one card for their local today. Builds it on first call.

    A saved card row comes back as stored, in any status, so one card trains once a day.
    With fewer than 4 matching positions the answer is `empty` and nothing is saved.

    Raises:
        SetupMissing: The user has no training settings.
    """

    async def build(day: date) -> list[PlannedItem]:
        moves = await fresh_moves(conn, user_id, day)
        target: float = 0
        puzzles: tuple[PuzzleRow, ...] = ()
        if key in CARD_THEMES:
            target, puzzles = await card_puzzles(conn, user_id, CARD_THEMES[key], day)
        return card_items(key, moves, puzzles, target)

    return await _extra_session(conn, user_id, key, now, build)


async def loss_review_session(
    conn: AsyncConnection, user_id: UUID, game_id: UUID, now: datetime
) -> TodaySession:
    """Returns the review of one lost game for the user's local today (row G13).

    Up to 2 critical moments of the game. The caller checks that the game is the user's
    analyzed loss. With no mistake or blunder the answer is `empty` and nothing is saved.

    Raises:
        SetupMissing: The user has no training settings.
    """

    async def build(_: date) -> list[PlannedItem]:
        moves = (await recent_moves(conn, user_id)).moves
        return critical_moments(move for move in moves if move.game_id == game_id)

    return await _extra_session(conn, user_id, review_key(game_id), now, build)


async def _extra_session(
    conn: AsyncConnection,
    user_id: UUID,
    key: str,
    now: datetime,
    build: Callable[[date], Awaitable[list[PlannedItem]]],
) -> TodaySession:
    """Reads or builds the extra session stored with `key` on the user's local today.

    A saved row comes back as stored, in any status. An empty build saves nothing. A
    parallel build that wins is read back.
    """
    timezone, _ = await _settings(conn, user_id)
    day = local_day(timezone, now)
    mine = (Session.user_id == user_id, Session.scheduled_for == day, Session.concept_key == key)
    for _ in range(BUILD_TRIES):
        saved = await _read(conn, *mine)
        if saved is not None:
            return await _answer(conn, day, saved)
        items = await build(day)
        if not items:
            return TodaySession(day=day, session_id=None, status="empty", items=[])
        savepoint = await conn.begin_nested()
        try:
            await save_session(conn, user_id, day, items, concept_key=key)
        except SessionExists:
            await savepoint.rollback()
            continue
        except BaseException:
            await savepoint.rollback()
            raise
        await savepoint.commit()
    raise RuntimeError(f"Could not build or read the {key} session of {day}.")


async def _settings(conn: AsyncConnection, user_id: UUID) -> tuple[str, int]:
    statement = (
        select(User.timezone, TrainingSettings.session_minutes)
        .outerjoin(TrainingSettings, TrainingSettings.user_id == User.id)
        .where(User.id == user_id)
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None or row.session_minutes is None:
        raise SetupMissing("Setup not done")
    return row.timezone, row.session_minutes


def unstarted() -> ColumnElement[bool]:
    """The session is `scheduled` and has no attempts."""
    return and_(Session.status == "scheduled", ~exists().where(Attempt.session_id == Session.id))


async def _read(conn: AsyncConnection, *where: ColumnElement[bool]) -> _Saved | None:
    """One session row and its stale flag, in one query."""
    row = (await conn.execute(_read_statement(*where))).one_or_none()
    if row is None:
        return None
    return _Saved(row.id, row.status, row.item_ids, row.item_roles, row.stale)


def _read_statement(*where: ColumnElement[bool]) -> Select[UUID, str, list[UUID], list[str], bool]:
    """The session read. The `games`, `user_focus` and `focus_offers` indexes serve stale."""
    analyzed_since_build = (
        exists()
        .where(
            LinkedAccount.user_id == Session.user_id,
            Game.linked_account_id == LinkedAccount.id,
            Game.analyzed_at > Session.created_at,
        )
        .correlate(Session)
    )
    focus_since_build = (
        exists()
        .where(UserFocus.user_id == Session.user_id, UserFocus.agreed_at > Session.created_at)
        .correlate(Session)
    )
    theme_since_build = (
        exists()
        .where(
            FocusOffer.user_id == Session.user_id,
            FocusOffer.day == Session.scheduled_for,
            FocusOffer.chosen_at > Session.created_at,
        )
        .correlate(Session)
    )
    changed = or_(analyzed_since_build, focus_since_build, theme_since_build)
    return select(
        Session.id,
        Session.status,
        Session.item_ids,
        Session.item_roles,
        and_(unstarted(), changed).label("stale"),
    ).where(*where)


async def _build(
    conn: AsyncConnection,
    user_id: UUID,
    day: date,
    minutes: int,
    stale: _Saved | None,
    slides: bool,
) -> TodaySession | None:
    """Deletes a stale row, then plans and saves a session, in one savepoint.

    A slide candidate stays only with the flag on, in the G14 slide arm. A build with a
    candidate logs `slide_item` in both arms. The slide share stays only with the flag on, in
    the G15 mix arm. A build with analyzed games logs `slide_mix` in both arms. Returns None
    when a parallel open got there first. The caller then reads its row.
    """
    savepoint = await conn.begin_nested()
    try:
        if stale is not None:
            # The guard sits in the DELETE: attempts cascade, so a started row must not match.
            deleted = await conn.execute(
                delete(Session).where(Session.id == stale.id, unstarted()).returning(Session.id)
            )
            if deleted.scalar_one_or_none() is None:
                await savepoint.rollback()
                return None
        inputs = await load_inputs(conn, user_id, day)
        candidate, share = inputs.slide, inputs.mix
        arm, mixed = slide_arm(user_id), mix_arm(user_id)
        if not (slides and arm == "slide"):
            inputs = replace(inputs, slide=None)
        if not (slides and mixed == "mix"):
            inputs = replace(inputs, mix=None)
        plan = compose(inputs, minutes, session_seed(user_id, day))
        if share is not None and share.games > 0:
            applied = inputs.mix is not None and inputs.focus is None
            mix_props = {
                "day": day.isoformat(),
                "arm": mixed,
                "flag": slides,
                "applied": applied and share.positional is not None,
                "games": share.games,
                "slide_games": share.slide_games,
                "sudden_games": share.sudden_games,
                "positional": positional_count(plan, inputs.slide),
            }
            await conn.execute(
                insert(Event).values(user_id=user_id, name=MIX_EVENT, props=mix_props)
            )
        if candidate is not None:
            shown = inputs.slide is not None and inputs.slide in plan
            props = {
                "day": day.isoformat(),
                "arm": arm,
                "flag": slides,
                "shown": shown,
                "game_id": str(candidate.game_id),
                "ply": candidate.ply,
                "idea": candidate.slide_idea,
            }
            await conn.execute(insert(Event).values(user_id=user_id, name=SLIDE_EVENT, props=props))
        if not plan:
            await savepoint.rollback()
            # A stale row stays when a rebuild finds nothing to train.
            if stale is not None:
                return await _answer(conn, day, stale)
            return TodaySession(day=day, session_id=None, status="empty", items=[])
        session_id = await save_session(conn, user_id, day, plan)
    except SessionExists:
        # Removes the item rows this build added. In READ COMMITTED the next read sees
        # the other build's committed row.
        await savepoint.rollback()
        return None
    except BaseException:
        await savepoint.rollback()
        raise
    await savepoint.commit()
    saved = await _read(conn, Session.id == session_id)
    assert saved is not None  # Saved in this transaction.
    return await _answer(conn, day, saved)


async def _shown_slides(
    conn: AsyncConnection, user_id: UUID, day: date, item_ids: list[UUID]
) -> dict[UUID, SlideIdea | None]:
    """The items that a shown `slide_item` event of the day names by game and ply, with their idea.

    Events logged before c12c have no idea.
    """
    if not item_ids:
        return {}
    props = Event.props
    statement = (
        select(Item.id, props["idea"].astext)
        .join(
            Event,
            and_(
                Event.user_id == user_id,
                Event.name == SLIDE_EVENT,
                props["day"].astext == day.isoformat(),
                props["shown"].as_boolean(),
                cast(Item.origin_game_id, String) == props["game_id"].astext,
                Item.origin_ply == props["ply"].as_integer(),
            ),
        )
        .where(Item.id.in_(item_ids))
    )
    return {item_id: idea for item_id, idea in await conn.execute(statement)}


async def _answer(conn: AsyncConnection, day: date, saved: _Saved) -> TodaySession:
    """Reads the session's items in one query and returns them in play order.

    Each item carries its concept cards. Our detector and the item's tags decide them. An
    own-game item also carries its game move and date when the move differs from the answer
    (D11). The route clears it on none-arm items.
    """
    statement = (
        select(
            Item.id,
            Item.kind,
            Item.source,
            Item.epd,
            Item.solution_uci,
            Item.themes,
            Item.rating,
            MoveAnalysis.move_uci,
            Game.played_at,
        )
        .outerjoin(
            MoveAnalysis,
            and_(
                MoveAnalysis.game_id == Item.origin_game_id,
                MoveAnalysis.ply == Item.origin_ply,
            ),
        )
        .outerjoin(Game, Game.id == Item.origin_game_id)
        .where(Item.id.in_(saved.item_ids))
    )
    rows = {row.id: row for row in await conn.execute(statement)}
    items = [
        TodayItem.model_validate(
            {
                "item_id": item_id,
                "role": role,
                "kind": rows[item_id].kind,
                "source": rows[item_id].source,
                "epd": rows[item_id].epd,
                "solution_uci": rows[item_id].solution_uci,
                "themes": rows[item_id].themes,
                "rating": rows[item_id].rating,
                "concepts": concepts_for(
                    rows[item_id].epd,
                    rows[item_id].solution_uci,
                    rows[item_id].themes,
                    rows[item_id].kind,
                ),
                "ghost": _ghost(
                    rows[item_id].source,
                    rows[item_id].move_uci,
                    rows[item_id].solution_uci,
                    rows[item_id].played_at,
                ),
            }
        )
        for item_id, role in zip(saved.item_ids, saved.item_roles, strict=True)
    ]
    return TodaySession.model_validate(
        {"day": day, "session_id": saved.id, "status": saved.status, "items": items}
    )


def _ghost(
    source: str, move_uci: str | None, solution: list[str], played_at: datetime | None
) -> dict[str, Any] | None:
    """The item's game move and date, or None when there is nothing to show."""
    if not has_ghost(source, move_uci, solution):
        return None
    return {"uci": move_uci, "played_at": played_at}
