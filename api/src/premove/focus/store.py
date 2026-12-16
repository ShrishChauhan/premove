"""The focus store: home status, timezone, focus rows, today's offer, receipt moves and the start.

Each function runs inside the caller's transaction. The active rule matches
`sessions.store.active_focus`: the newest agreed row that covers the day.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Date,
    DateTime,
    Select,
    bindparam,
    exists,
    func,
    insert,
    select,
    true,
    update,
)
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import (
    Event,
    FocusOffer,
    Game,
    LinkedAccount,
    MoveAnalysis,
    TrainingSession,
    TrainingSettings,
    User,
    UserConcept,
    UserFocus,
)
from premove.focus.proposal import FocusSource
from premove.focus.receipt import ReceiptMove
from premove.focus.schemas import FocusActive, FocusStatus
from premove.focus.start import START_CARD, START_EVENT, THIN_GAMES
from premove.focus.templates import LABELS
from premove.focus.today import Arm, TodayOffer
from premove.sessions.today import SetupMissing, unstarted
from premove.sessions.types import Focus

FOCUS_DAYS = 7
"""A focus covers this many local days, `starts_on` included."""
RECEIPT_GAMES = 5
"""The game receipt reads this many of the newest analyzed games."""


@dataclass(frozen=True, slots=True)
class FocusRow:
    """One agreed focus."""

    focus: Focus
    source: FocusSource
    starts_on: date
    ends_on: date


async def focus_status(conn: AsyncConnection, user_id: UUID, now: datetime) -> FocusStatus:
    """The home status in one query. No moves load.

    Postgres computes the user's local day from `users.timezone`. The stored timezone is
    a canonical zone that Postgres ships (see `profile.training_settings.zone_links`).

    Args:
        conn: A connection in a transaction.
        user_id: The user.
        now: The current instant, with a timezone.

    Raises:
        SetupMissing: The user has no training settings.
    """
    now_param = bindparam("now", now, type_=DateTime(timezone=True))
    # `timezone(zone, timestamptz)` gives the wall time in `zone`.
    day = sql_cast(func.timezone(User.timezone, now_param), Date)
    active = (
        _covering(UserFocus.user_id == User.id, day)
        .with_only_columns(UserFocus.focus, UserFocus.ends_on)
        .lateral("active")
    )
    statement = (
        select(TrainingSettings.user_id.label("setup"), active.c.focus, active.c.ends_on)
        .select_from(User)
        .outerjoin(TrainingSettings, TrainingSettings.user_id == User.id)
        .outerjoin(active, true())
        .where(User.id == user_id)
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None or row.setup is None:
        raise SetupMissing("Setup not done")
    if row.focus is None:
        return FocusStatus(due=True, active=None)
    focus = cast(Focus, row.focus)
    return FocusStatus(
        due=False, active=FocusActive(kind=focus, label=LABELS[focus], ends_on=row.ends_on)
    )


async def read_timezone(conn: AsyncConnection, user_id: UUID, *, lock: bool = False) -> str:
    """The user's timezone. With `lock`, the user row stays locked until the commit.

    The lock makes two parallel saves of one user run one after the other.

    Raises:
        SetupMissing: The user has no training settings.
    """
    statement = (
        select(User.timezone, TrainingSettings.user_id.label("setup"))
        .outerjoin(TrainingSettings, TrainingSettings.user_id == User.id)
        .where(User.id == user_id)
    )
    if lock:
        # OF users: the settings side of the outer join cannot be locked.
        statement = statement.with_for_update(of=User)
    row = (await conn.execute(statement)).one_or_none()
    if row is None or row.setup is None:
        raise SetupMissing("Setup not done")
    timezone: str = row.timezone
    return timezone


async def active_row(conn: AsyncConnection, user_id: UUID, day: date) -> FocusRow | None:
    """The focus that covers `day`, or None. `ix_user_focus_user_agreed` serves it."""
    statement = _covering(UserFocus.user_id == user_id, day)
    row = (await conn.execute(statement)).one_or_none()
    if row is None:
        return None
    # The `focus_known` and `source_known` checks keep both values in their literals.
    return FocusRow(
        focus=cast(Focus, row.focus),
        source=cast(FocusSource, row.source),
        starts_on=row.starts_on,
        ends_on=row.ends_on,
    )


async def insert_focus(
    conn: AsyncConnection,
    user_id: UUID,
    focus: Focus,
    source: FocusSource,
    misses: int,
    starts_on: date,
) -> FocusRow:
    """Stores an agreed focus for 7 local days from `starts_on`. `agreed_at` is the DB time."""
    ends_on = starts_on + timedelta(days=FOCUS_DAYS - 1)
    await conn.execute(
        insert(UserFocus).values(
            user_id=user_id,
            focus=focus,
            source=source,
            misses=misses,
            starts_on=starts_on,
            ends_on=ends_on,
        )
    )
    return FocusRow(focus=focus, source=source, starts_on=starts_on, ends_on=ends_on)


@dataclass(frozen=True, slots=True)
class OfferRow:
    """Today's stored offer."""

    day: date
    arm: Arm
    pick: Focus
    other: Focus
    reason: str
    chosen: Focus | None


async def day_offer(
    conn: AsyncConnection, user_id: UUID, day: date, *, lock: bool = False
) -> OfferRow | None:
    """The offer of `day`, or None. With `lock`, the row stays locked until the commit."""
    statement = select(
        FocusOffer.day,
        FocusOffer.arm,
        FocusOffer.pick,
        FocusOffer.other,
        FocusOffer.reason,
        FocusOffer.chosen,
    ).where(FocusOffer.user_id == user_id, FocusOffer.day == day)
    if lock:
        statement = statement.with_for_update()
    row = (await conn.execute(statement)).one_or_none()
    if row is None:
        return None
    # The table checks keep every value in its literal.
    return OfferRow(
        day=row.day,
        arm=cast(Arm, row.arm),
        pick=cast(Focus, row.pick),
        other=cast(Focus, row.other),
        reason=row.reason,
        chosen=cast(Focus | None, row.chosen),
    )


async def first_offer_day(conn: AsyncConnection, user_id: UUID) -> date | None:
    """The day of the user's first offer, which starts the trial."""
    statement = select(func.min(FocusOffer.day)).where(FocusOffer.user_id == user_id)
    first: date | None = (await conn.execute(statement)).scalar_one()
    return first


async def insert_offer(
    conn: AsyncConnection, user_id: UUID, day: date, arm: Arm, offer: TodayOffer
) -> bool:
    """Stores the offer of `day`. The assigned arm stores the pick as chosen at once.

    Returns:
        False when a parallel open stored the day's row first.
    """
    assigned = arm == "assigned"
    statement = (
        pg_insert(FocusOffer)
        .values(
            user_id=user_id,
            day=day,
            arm=arm,
            pick=offer.pick,
            other=offer.other,
            reason=offer.reason,
            chosen=offer.pick if assigned else None,
            chosen_at=func.now() if assigned else None,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "day"])
        .returning(FocusOffer.id)
    )
    return (await conn.execute(statement)).scalar_one_or_none() is not None


async def choose_offer(conn: AsyncConnection, user_id: UUID, day: date, focus: Focus) -> None:
    """Stores the user's choice of `day`. `chosen_at` is the DB time."""
    await conn.execute(
        update(FocusOffer)
        .where(FocusOffer.user_id == user_id, FocusOffer.day == day)
        .values(chosen=focus, chosen_at=func.now())
    )


async def session_started(conn: AsyncConnection, user_id: UUID, day: date) -> bool:
    """Whether the daily session of `day` exists and has started."""
    statement = select(
        exists().where(
            TrainingSession.user_id == user_id,
            TrainingSession.scheduled_for == day,
            TrainingSession.guest_upload_id.is_(None),
            TrainingSession.concept_key.is_(None),
            ~unstarted(),
        )
    )
    started: bool = (await conn.execute(statement)).scalar_one()
    return started


def _covering(
    owner: ColumnElement[bool], day: ColumnElement[date] | date
) -> Select[str, str, date, date]:
    """The newest agreed row of `owner` that covers `day`, as one row at most."""
    return (
        select(UserFocus.focus, UserFocus.source, UserFocus.starts_on, UserFocus.ends_on)
        .where(owner, UserFocus.starts_on <= day, UserFocus.ends_on >= day)
        .order_by(UserFocus.agreed_at.desc(), UserFocus.id.desc())
        .limit(1)
    )


async def receipt_moves(conn: AsyncConnection, user_id: UUID) -> list[ReceiptMove]:
    """The owner's moves in the newest analyzed games played after the first completed session.

    One statement. Before that session the user never saw the focus cue. Newest game
    first, in ply order. Empty when the user has no completed session.
    """
    first = (
        select(func.min(TrainingSession.completed_at))
        .where(TrainingSession.user_id == user_id, TrainingSession.status == "completed")
        .scalar_subquery()
    )
    return await _owner_moves(conn, user_id, first, RECEIPT_GAMES)


async def card_moves(
    conn: AsyncConnection, user_id: UUID, after: datetime, limit: int
) -> list[ReceiptMove]:
    """The owner's good moves in the newest `limit` analyzed games played after `after`.

    The card ladder reads only held moments, and a held move is graded good.
    """
    return await _owner_moves(conn, user_id, after, limit, grade="good")


async def seam_moves(
    conn: AsyncConnection, user_id: UUID, after: datetime, limit: int, *, good: bool
) -> list[ReceiptMove]:
    """The owner's good or not good moves in the newest `limit` analyzed games after `after`.

    Seams (design row D22) read Held moments from good moves and Not yet moments from the rest.
    """
    return await _owner_moves(conn, user_id, after, limit, grade="good" if good else "not_good")


async def week_moves(
    conn: AsyncConnection,
    user_id: UUID,
    after: datetime,
    before: datetime,
    limit: int,
    *,
    good: bool = False,
) -> list[ReceiptMove]:
    """The owner's moves in the newest `limit` analyzed games played in `[after, before)`.

    The Monday column (design row D25) reads the week with every move, and the weeks
    before it with good moves only. `after` is exclusive in the query, so it moves back
    by one microsecond.
    """
    start = after - timedelta(microseconds=1)
    grade: Literal["good"] | None = "good" if good else None
    return await _owner_moves(conn, user_id, start, limit, grade=grade, before=before)


async def imported_games(conn: AsyncConnection, user_id: UUID) -> int:
    """The user's imported games, analyzed or not, counted up to `THIN_GAMES`."""
    mine = (
        select(Game.id)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(LinkedAccount.user_id == user_id)
        .limit(THIN_GAMES)
        .subquery()
    )
    games: int = (await conn.execute(select(func.count()).select_from(mine))).scalar_one()
    return games


async def start_moves(conn: AsyncConnection, user_id: UUID) -> list[ReceiptMove]:
    """The owner's moves in the newest analyzed games, for the start (design row D24)."""
    return await _owner_moves(conn, user_id, datetime(1970, 1, 1, tzinfo=UTC), THIN_GAMES)


async def meet_start_card(conn: AsyncConnection, user_id: UUID) -> None:
    """Records the start moment's card as met. A known card stays as it is."""
    await conn.execute(
        pg_insert(UserConcept)
        .values(user_id=user_id, concept_key=START_CARD, item_id=None)
        .on_conflict_do_nothing(index_elements=[UserConcept.user_id, UserConcept.concept_key])
    )


async def log_start(
    conn: AsyncConnection, user_id: UUID, games: int, concept_key: str | None
) -> None:
    """Writes `thin_start` once per user and card key. No key marks the first start."""
    key = Event.props["concept_key"].astext
    known = exists().where(
        Event.user_id == user_id,
        Event.name == START_EVENT,
        key.is_(None) if concept_key is None else key == concept_key,
    )
    props = {"games": games, "concept_key": concept_key}
    if not (await conn.execute(select(known))).scalar_one():
        await conn.execute(insert(Event).values(user_id=user_id, name=START_EVENT, props=props))


async def start_lead(conn: AsyncConnection, user_id: UUID) -> str | None:
    """The Collection lead card: the start moment's card while the user has under 5 games."""
    shown = exists().where(
        Event.user_id == user_id,
        Event.name == START_EVENT,
        Event.props["concept_key"].astext == START_CARD,
    )
    if not (await conn.execute(select(shown))).scalar_one():
        return None
    return START_CARD if await imported_games(conn, user_id) < THIN_GAMES else None


async def game_keys(conn: AsyncConnection, user_id: UUID, game_ids: list[UUID]) -> dict[UUID, str]:
    """The store key of each of the user's games in `game_ids`."""
    statement = (
        select(Game.id, Game.game_key)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(LinkedAccount.user_id == user_id, Game.id.in_(game_ids))
    )
    return {row.id: row.game_key for row in await conn.execute(statement)}


async def _owner_moves(
    conn: AsyncConnection,
    user_id: UUID,
    after: ColumnElement[datetime | None] | datetime,
    limit: int,
    *,
    grade: Literal["good", "not_good"] | None = None,
    before: datetime | None = None,
) -> list[ReceiptMove]:
    """The owner's moves in the newest `limit` analyzed games played after `after`.

    Newest game first, in ply order. `grade` keeps only good or only not good moves.
    `before` keeps only games played before it.
    """
    recent = (
        select(Game.id, Game.played_at, Game.speed, Game.color)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(
            LinkedAccount.user_id == user_id,
            Game.analyzed_at.is_not(None),
            Game.played_at > after,
            true() if before is None else Game.played_at < before,
        )
        .order_by(Game.played_at.desc(), Game.id)
        .limit(limit)
        .subquery()
    )
    statement = (
        select(
            MoveAnalysis.game_id,
            recent.c.played_at,
            recent.c.speed,
            MoveAnalysis.ply,
            MoveAnalysis.epd,
            MoveAnalysis.move_uci,
            MoveAnalysis.classification,
        )
        .join(recent, recent.c.id == MoveAnalysis.game_id)
        # Only the owner's moves: the side to move in `epd` is the owner's colour.
        .where(func.split_part(MoveAnalysis.epd, " ", 2) == func.left(recent.c.color, 1))
        .order_by(recent.c.played_at.desc(), recent.c.id, MoveAnalysis.ply)
    )
    if grade == "good":
        statement = statement.where(MoveAnalysis.classification == "good")
    elif grade == "not_good":
        statement = statement.where(MoveAnalysis.classification != "good")
    return [
        ReceiptMove(
            game_id=row.game_id,
            played_at=row.played_at,
            speed=row.speed,
            ply=row.ply,
            epd=row.epd,
            move_uci=row.move_uci,
            error=row.classification,
        )
        for row in await conn.execute(statement)
    ]
