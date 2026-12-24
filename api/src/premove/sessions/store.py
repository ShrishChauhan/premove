"""The session store: fills `PlannerInput` from the database and saves a planned session.

Each function runs inside the caller's transaction and a fixed number of queries. Item rows
are shared between users, so every attempt and session read filters by `user_id`.
`recent_moves` and `active_focus` also serve the focus check-in.
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy import (
    CTE,
    ColumnElement,
    Date,
    Select,
    Uuid,
    and_,
    case,
    exists,
    false,
    func,
    or_,
    select,
    text,
    true,
    tuple_,
    union_all,
)
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts.worked import EVENT as WORKED
from premove.db.models import (
    Attempt,
    Event,
    FocusOffer,
    Game,
    Item,
    LichessPuzzle,
    LinkedAccount,
    MoveAnalysis,
    PuzzleKeys,
    User,
    UserConcept,
    UserFocus,
)
from premove.db.models import TrainingSession as Session
from premove.sessions import end_card
from premove.sessions.compose import Targets, targets
from premove.sessions.difficulty import WINDOW, user_rating
from premove.sessions.end_card import EVENT as END_CARD
from premove.sessions.how_sure import EVENT as HOW_SURE
from premove.sessions.rating_map import lichess_scale
from premove.sessions.retest_store import due_seeds
from premove.sessions.retests import motif_of
from premove.sessions.returns import MOVE_STEP, LastAttempt, due_returns
from premove.sessions.schemas import Calibration, EndCard, TomorrowCard
from premove.sessions.slide_items import slide_items
from premove.sessions.slide_mix import slide_share
from premove.sessions.success_target import success_target
from premove.sessions.themes import puzzle_themes
from premove.sessions.types import (
    DueRetest,
    Focus,
    MoveRow,
    PlannedItem,
    PlannerInput,
    PuzzleRow,
    SolvedItem,
)
from premove_chess import Cp, Eval, Mate
from premove_chess.similarity import MOTIFS, Keys

RECENT_GAMES = 20
"""Analyzed games the moves come from, newest first."""

USED_DAYS = 14
"""A move that sat in a session this many days before the session date stays out."""

USED_PUZZLE_DAYS = 180
"""A puzzle that sat in a session this many days before the session date stays out."""

POOL_ABOVE = 30
POOL_BELOW = 30
"""Puzzles nearest each target, at or above it and below it."""

POOL_THEMED = 20
"""Puzzles per target with a preferred theme, within `POOL_THEMED_WITHIN` of it."""

POOL_THEMED_WITHIN = 100


type _PoolSelect = Select[str, str, list[str], int, list[str], float | None]
"""Puzzle id, FEN, moves, rating and themes."""


@dataclass(frozen=True, slots=True)
class PendingLeftOff:
    """The last end card's item, not played since, and its coach question (design row D18)."""

    item: PlannedItem
    question: str


class SessionExists(Exception):
    """The user already has a session for that day. The caller rolls back and reads it."""


@dataclass(frozen=True, slots=True)
class RecentMoves:
    """The owner's analyzed moves of the newest analyzed games, and how many games.

    `games` comes from the same query as the moves, so both read one set of games.
    """

    games: int
    moves: tuple[MoveRow, ...]


async def load_inputs(conn: AsyncConnection, user_id: UUID, day: date) -> PlannerInput:
    """Reads everything the planner needs for one user, in ten queries plus one per due card.

    Moves come from the newest 20 analyzed games. A move is left out when its item sat in
    one of the user's sessions in the 14 days before `day`, or the user ever solved it. The
    puzzle pool holds the puzzles nearest each target rating, minus the puzzles in the
    user's sessions of the 180 days before `day`. The focus is the one active on `day`,
    else the theme the user chose or was assigned for `day` (design row D13).
    Return items follow `due_returns`: hint step 3, a sure miss or a guessed solve.
    The left-off item is the last end card's position, while unplayed (design row D18).
    The user's rating is the game-rating prior plus `users.elo_offset`. The core target is
    the user's G8 success arm. Up to 2 due re-test cards (row G9) each get their siblings at
    the core target. The slide candidate is the first unused, unsolved slide item (c8 PR 4).
    The slide share reads the same unfiltered moves (c9 shape D).

    Args:
        conn: A connection in a transaction. The caller commits or rolls back.
        user_id: The user.
        day: The session date, the user's local today.

    Returns:
        The planner input. `focus` is None when no agreed focus covers `day`.
    """
    ratings = await _game_ratings(conn, user_id)
    moves = (await recent_moves(conn, user_id)).moves
    offset = await _elo_offset(conn, user_id)
    success = success_target(user_id)
    solved, solved_moves = await _solved(conn, user_id)
    returning = due_returns(await _return_attempts(conn, user_id), day)
    puzzles_since = day - timedelta(days=USED_PUZZLE_DAYS)
    used_puzzles, used_moves = await _used(
        conn, user_id, puzzles_since, day - timedelta(days=USED_DAYS)
    )
    left_out = solved_moves | used_moves
    # Slides need the unfiltered runs. The used filter then applies to the items.
    slides = [i for i in slide_items(moves) if (i.game_id, i.ply) not in left_out]
    mix = slide_share(moves)
    moves = tuple(move for move in moves if (move.game_id, move.ply) not in left_out)
    focus = await session_focus(conn, user_id, day)
    left_off = await pending_left_off(conn, user_id)
    target = targets(user_rating(ratings, offset), success)
    puzzles = await _pool(
        conn, target, puzzle_themes(moves, focus), _recent_entries(user_id, puzzles_since)
    )
    retests = [
        DueRetest(
            seed.theme,
            seed.epd,
            seed.puzzle_id,
            await sibling_puzzles(
                conn,
                user_id,
                seed.keys,
                target.core,
                day,
                seed.puzzle_id,
                motif_of(seed.theme),
                seed.motifs,
            ),
        )
        for seed in await due_seeds(conn, user_id, day)
    ]
    return PlannerInput(
        moves=moves,
        game_ratings=ratings,
        puzzles=puzzles,
        elo_offset=offset,
        success=success,
        solved=solved,
        returning=returning,
        used_puzzle_ids=used_puzzles,
        focus=focus,
        left_off=None if left_off is None else left_off.item,
        retests=tuple(retests),
        slide=slides[0] if slides else None,
        mix=mix,
    )


async def session_focus(conn: AsyncConnection, user_id: UUID, day: date) -> Focus | None:
    """The focus that steers the session of `day`, in one query.

    The active weekly focus wins. Without one, the theme chosen from today's focus offer
    steers (design row D13). None when neither exists.
    """
    weekly = _covering_focus(user_id, day).scalar_subquery()
    daily = (
        select(FocusOffer.chosen)
        .where(FocusOffer.user_id == user_id, FocusOffer.day == day)
        .scalar_subquery()
    )
    focus = (await conn.execute(select(func.coalesce(weekly, daily)))).scalar_one()
    # The `focus_known` and `chosen_offered` checks keep the value one of the four kinds.
    return cast(Focus | None, focus)


async def active_focus(conn: AsyncConnection, user_id: UUID, day: date) -> Focus | None:
    """The user's focus on `day`: the newest agreed row that covers it, or None.

    `ix_user_focus_user_agreed` serves the read.
    """
    focus = (await conn.execute(_covering_focus(user_id, day))).scalar_one_or_none()
    # The `focus_known` check keeps the value one of the four kinds.
    return cast(Focus | None, focus)


def _covering_focus(user_id: UUID, day: date) -> Select[str]:
    """The newest agreed focus that covers `day`, as one row at most."""
    return (
        select(UserFocus.focus)
        .where(
            UserFocus.user_id == user_id,
            UserFocus.starts_on <= day,
            UserFocus.ends_on >= day,
        )
        .order_by(UserFocus.agreed_at.desc(), UserFocus.id.desc())
        .limit(1)
    )


async def save_session(
    conn: AsyncConnection,
    user_id: UUID,
    day: date,
    items: Sequence[PlannedItem],
    concept_key: str | None = None,
) -> UUID:
    """Stores a planned session and its items, in play order.

    A puzzle or own-game move that already has an item row reuses it. The close item
    reuses its `item_id`. New item rows stay when the caller commits, even if a later
    build fails, because other sessions can share them.

    Args:
        conn: A connection in a transaction. The caller commits or rolls back.
        user_id: The user.
        day: The session date, the user's local today.
        items: The planned items, as `compose` or `card_items` returns them.
        concept_key: The card of a card session (design row D10). None for the daily one.

    Returns:
        The new session's id.

    Raises:
        ValueError: `items` is empty, or a review item has no `item_id`.
        SessionExists: The user already has a session of this kind for `day`. The caller rolls back,
            which removes the item rows this call added.
    """
    if not items:
        raise ValueError("A session needs at least one item.")
    puzzle_ids = await _puzzle_item_ids(conn, [i for i in items if _is_new_puzzle(i)])
    move_ids = await _move_item_ids(conn, [i for i in items if _is_new_move(i)])
    item_ids: list[UUID] = []
    for item in items:
        if item.item_id is not None:
            item_ids.append(item.item_id)
        elif _is_new_puzzle(item) and item.puzzle_id is not None:
            item_ids.append(puzzle_ids[item.puzzle_id])
        elif _is_new_move(item):
            item_ids.append(move_ids[(item.game_id, item.ply, item.kind)])
        else:
            raise ValueError(f"A {item.kind} item needs an item_id or an origin.")
    statement = (
        insert(Session)
        .values(
            user_id=user_id,
            scheduled_for=day,
            status="scheduled",
            item_ids=item_ids,
            item_roles=[item.role for item in items],
            concept_key=concept_key,
        )
        # NULLS NOT DISTINCT: a second daily row or card row conflicts. A guest row does not.
        .on_conflict_do_nothing(
            index_elements=[
                Session.user_id,
                Session.scheduled_for,
                Session.guest_upload_id,
                Session.concept_key,
            ]
        )
        .returning(Session.id)
    )
    session_id = (await conn.execute(statement)).scalar_one_or_none()
    if session_id is None:
        raise SessionExists(f"The user already has a session on {day}.")
    return session_id


# Card session query (design row D10)

CARD_POOL = 20
"""Puzzles with the card's theme nearest the core target."""


async def card_puzzles(
    conn: AsyncConnection, user_id: UUID, theme: str, day: date
) -> tuple[float, tuple[PuzzleRow, ...]]:
    """The core target, and the puzzles with `theme` nearest it, in three queries.

    A puzzle in one of the user's sessions of the 180 days before `day` stays out. The
    `themes` GIN index serves the read.
    """
    rating = user_rating(await _game_ratings(conn, user_id), await _elo_offset(conn, user_id))
    target = targets(rating, success_target(user_id)).core
    recent = _recent_entries(user_id, day - timedelta(days=USED_PUZZLE_DAYS))
    fresh = _fresh_puzzle(recent)
    statement = (
        _pool_part(fresh, LichessPuzzle.themes.contains([theme]))
        .order_by(func.abs(LichessPuzzle.rating - target), LichessPuzzle.puzzle_id)
        .limit(CARD_POOL)
    )
    puzzles = tuple(
        PuzzleRow(
            puzzle_id=row.puzzle_id,
            fen=row.fen,
            moves=tuple(row.moves),
            rating=row.rating,
            themes=tuple(row.themes),
        )
        for row in await conn.execute(statement)
    )
    return target, puzzles


# Sibling query (G7)

SIBLINGS = 10
"""Siblings one call returns."""

SIBLING_WINDOW = 200
"""Rating points either side of the target."""


async def sibling_puzzles(
    conn: AsyncConnection,
    user_id: UUID,
    seed: Keys,
    target: float,
    day: date,
    exclude: str | None = None,
    motif: str | None = None,
    motifs: frozenset[str] = frozenset(),
) -> tuple[PuzzleRow, ...]:
    """Puzzles like the seed, best first, in one query. G9 re-tests a miss with them.

    A sibling shares a detector theme and the phase, and its rating is within 200 of
    `target`. Rank: exact theme set 2, same material 1, a shared structure 1, then the rating
    distance. A puzzle in one of the user's sessions of the 180 days before `day` stays out,
    and so does `exclude`, the seed puzzle. A seed with no theme has no siblings.

    With `motif`, a sibling carries that Lichess motif instead of a detector theme (c9), and
    the exact set compares the motifs with `motifs`, the seed's.
    """
    if not seed.themes and motif is None:
        return ()
    recent = _recent_entries(user_id, day - timedelta(days=USED_PUZZLE_DAYS))
    themes, structures = list(seed.themes), list(seed.structures)
    if motif is None:
        shares, exact = PuzzleKeys.themes.overlap(themes), PuzzleKeys.themes == themes
    else:
        tags = LichessPuzzle.themes
        shares = tags.contains([motif])
        exact = and_(tags.contains(sorted(motifs)), ~tags.overlap(sorted(MOTIFS - motifs)))
    score = (
        2 * _one_if(exact)
        + _one_if(PuzzleKeys.material == seed.material)
        + _one_if(PuzzleKeys.structures.overlap(structures))
    )
    statement = (
        _pool_part(
            _fresh_puzzle(recent),
            shares,
            PuzzleKeys.phase == seed.phase,
            LichessPuzzle.rating.between(target - SIBLING_WINDOW, target + SIBLING_WINDOW),
            true() if exclude is None else LichessPuzzle.puzzle_id != exclude,
        )
        .join(PuzzleKeys, PuzzleKeys.puzzle_id == LichessPuzzle.puzzle_id)
        .order_by(score.desc(), func.abs(LichessPuzzle.rating - target), LichessPuzzle.puzzle_id)
        .limit(SIBLINGS)
    )
    return tuple(
        PuzzleRow(
            puzzle_id=row.puzzle_id,
            fen=row.fen,
            moves=tuple(row.moves),
            rating=row.rating,
            themes=tuple(row.themes),
        )
        for row in await conn.execute(statement)
    )


def _one_if(condition: ColumnElement[bool]) -> ColumnElement[int]:
    """1 when the condition holds, else 0."""
    return case((condition, 1), else_=0)


# End card queries (design row D18)


async def fresh_moves(conn: AsyncConnection, user_id: UUID, day: date) -> tuple[MoveRow, ...]:
    """The moves `load_inputs` would offer on `day`: not used in 14 days, never solved."""
    moves = (await recent_moves(conn, user_id)).moves
    _, solved_moves = await _solved(conn, user_id)
    since = day - timedelta(days=USED_DAYS)
    _, used_moves = await _used(conn, user_id, since, since)
    left_out = solved_moves | used_moves
    return tuple(move for move in moves if (move.game_id, move.ply) not in left_out)


async def save_own_item(conn: AsyncConnection, item: PlannedItem) -> UUID:
    """Stores an own-game item, or finds its shared row. Returns its id."""
    return (await _move_item_ids(conn, [item]))[(item.game_id, item.ply, item.kind)]


async def pending_left_off(conn: AsyncConnection, user_id: UUID) -> PendingLeftOff | None:
    """The newest end card's item while no later session holds an attempt on it, in one query.

    No expiry: the item waits until the user plays it or a newer end card replaces it.
    """
    played = exists().where(
        Attempt.user_id == user_id,
        Attempt.item_id == Item.id,
        Attempt.session_id == Session.id,
        Session.scheduled_for > Event.props["day"].astext.cast(Date),
    )
    statement = (
        select(
            Event.props,
            Item.id,
            Item.kind,
            Item.epd,
            Item.solution_uci,
            Item.themes,
            played.label("played"),
        )
        .outerjoin(Item, Item.id == Event.props["item_id"].astext.cast(Uuid))
        .where(Event.user_id == user_id, Event.name == END_CARD)
        .order_by(Event.created_at.desc(), Event.id.desc())
        .limit(1)
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None or row.id is None or row.played:
        return None
    item = PlannedItem(
        role="warm_up",
        kind=row.kind,
        source="user_game",
        epd=row.epd,
        solution_uci=tuple(row.solution_uci),
        themes=tuple(row.themes),
        item_id=row.id,
    )
    return PendingLeftOff(item, row.props["question"])


async def read_end_card(conn: AsyncConnection, user_id: UUID, session_id: UUID) -> EndCard | None:
    """The end card of the user's session, or None when the session has none."""
    statement = select(Event.props).where(
        Event.user_id == user_id,
        Event.name == END_CARD,
        Event.props["session_id"].astext == str(session_id),
    )
    props = (await conn.execute(statement)).scalars().first()
    if props is None:
        return None
    tomorrow = None
    if props["item_id"] is not None:
        epd = (
            await conn.execute(select(Item.epd).where(Item.id == UUID(props["item_id"])))
        ).scalar_one()
        tomorrow = TomorrowCard(epd=epd, question=props["question"])
    ask = end_card.asks_rating(session_id) and not await has_end_rating(conn, user_id, session_id)
    return EndCard(arm=props["arm"], tomorrow=tomorrow, ask_rating=ask)


async def has_end_rating(conn: AsyncConnection, user_id: UUID, session_id: UUID) -> bool:
    """True when the user already rated the session (D18b)."""
    statement = select(Event.id).where(
        Event.user_id == user_id,
        Event.name == end_card.RATING_EVENT,
        Event.props["session_id"].astext == str(session_id),
    )
    return (await conn.execute(statement.limit(1))).first() is not None


async def first_how_sure_day(conn: AsyncConnection, user_id: UUID) -> date | None:
    """The day of the user's first How sure? event (D20), the start of the trial."""
    return await first_event_day(conn, user_id, HOW_SURE)


async def first_event_day(conn: AsyncConnection, user_id: UUID, name: str) -> date | None:
    """The `day` prop of the user's first event with this name. A trial starts there."""
    first = (
        await conn.execute(
            select(func.min(Event.props["day"].astext)).where(
                Event.user_id == user_id, Event.name == name
            )
        )
    ).scalar_one()
    return None if first is None else date.fromisoformat(first)


async def worked_log(conn: AsyncConnection, user_id: UUID) -> dict[str, tuple[date, int]]:
    """Each card with `worked_item` events (D23): the day of its first one, and how many."""
    # Grouped by the label: a repeated `->>` expression binds a new parameter and fails.
    card = Event.props["concept_key"].astext.label("card")
    statement = (
        select(card, func.min(Event.props["day"].astext), func.count())
        .where(Event.user_id == user_id, Event.name == WORKED)
        .group_by("card")
    )
    return {
        key: (date.fromisoformat(first), count)
        for key, first, count in await conn.execute(statement)
    }


async def met_keys(conn: AsyncConnection, user_id: UUID, keys: set[str]) -> set[str]:
    """The cards among `keys` the user has met (D9)."""
    statement = select(UserConcept.concept_key).where(
        UserConcept.user_id == user_id, UserConcept.concept_key.in_(keys)
    )
    return set((await conn.execute(statement)).scalars())


async def rating_median(conn: AsyncConnection, user_id: UUID) -> float | None:
    """The median of the newest 20 game ratings on the Lichess scale, or None with none."""
    ratings = await _game_ratings(conn, user_id)
    return float(statistics.median(ratings)) if ratings else None


async def current_rating(conn: AsyncConnection, user_id: UUID) -> float:
    """The user's rating now: the game-rating prior plus the learned offset (row G8)."""
    return user_rating(await _game_ratings(conn, user_id), await _elo_offset(conn, user_id))


async def calibration(conn: AsyncConnection, user_id: UUID) -> Calibration:
    """Counts the user's unskipped answers with a confidence, and the sure ones (D20)."""
    sure = Attempt.confidence == "sure"
    row = (
        await conn.execute(
            select(
                func.count(),
                func.count().filter(sure),
                func.count().filter(sure, Attempt.correct.is_(true())),
            ).where(
                Attempt.user_id == user_id,
                Attempt.confidence.is_not(None),
                Attempt.skipped.is_(false()),
            )
        )
    ).one()
    return Calibration(answers=row[0], sure=row[1], sure_right=row[2])


# load_inputs queries


async def _game_ratings(conn: AsyncConnection, user_id: UUID) -> tuple[int, ...]:
    """The newest 20 game ratings on the Lichess scale. Games without a rating are skipped.

    Chess.com ratings map through `rating_map`. Only the rating estimate reads them.
    """
    statement = (
        select(Game.rating, Game.speed, LinkedAccount.provider)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(LinkedAccount.user_id == user_id, Game.rating.is_not(None))
        .order_by(Game.played_at.desc(), Game.id)
        .limit(WINDOW)
    )
    # The query skips NULL ratings. The check tells mypy.
    return tuple(
        lichess_scale(row.provider, row.speed, row.rating)
        for row in await conn.execute(statement)
        if row.rating is not None
    )


async def recent_moves(conn: AsyncConnection, user_id: UUID) -> RecentMoves:
    """The owner's analyzed moves in the newest 20 analyzed games, newest game first.

    No used or solved filter applies, so the focus check-in reads the same moves.
    `eval_before` is the first engine line's eval and `eval_after` the stored eval. Both
    are from White's view, as the upload stores them.

    `games` counts the analyzed games, at most 20. It is 0 when no row comes back, even
    if games were analyzed with no owner move rows. The check-in then asks for games.
    """
    recent = (
        select(
            Game.id,
            Game.played_at,
            Game.color,
            # Window functions run before LIMIT, so the count sees every analyzed game.
            # `least` caps it at the games the moves come from.
            func.least(func.count().over(), RECENT_GAMES).label("games"),
        )
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(LinkedAccount.user_id == user_id, Game.analyzed_at.is_not(None))
        .order_by(Game.played_at.desc(), Game.id)
        .limit(RECENT_GAMES)
        .subquery()
    )
    statement = (
        select(
            MoveAnalysis.game_id,
            recent.c.played_at,
            MoveAnalysis.ply,
            MoveAnalysis.epd,
            MoveAnalysis.move_uci,
            MoveAnalysis.best_move_uci,
            MoveAnalysis.lines[0]["eval"].label("eval_before"),
            MoveAnalysis.lines[0]["pv"].label("line"),
            MoveAnalysis.eval_cp,
            MoveAnalysis.mate,
            MoveAnalysis.classification,
            MoveAnalysis.tags,
            recent.c.games,
        )
        .join(recent, recent.c.id == MoveAnalysis.game_id)
        # Only the owner's moves: the side to move in `epd` is the owner's colour.
        .where(func.split_part(MoveAnalysis.epd, " ", 2) == func.left(recent.c.color, 1))
        .order_by(recent.c.played_at.desc(), MoveAnalysis.game_id, MoveAnalysis.ply)
    )
    games = 0
    moves: list[MoveRow] = []
    for row in await conn.execute(statement):
        games = row.games
        before = _eval(row.eval_before)
        after = _stored_eval(row.eval_cp, row.mate)
        if before is None:
            continue
        moves.append(
            MoveRow(
                game_id=row.game_id,
                played_at=row.played_at,
                ply=row.ply,
                epd=row.epd,
                move_uci=row.move_uci,
                best_move_uci=row.best_move_uci,
                eval_before=before,
                eval_after=after,
                error=row.classification,
                tags=tuple(row.tags),
                line=tuple(row.line or ()),
            )
        )
    return RecentMoves(games=games, moves=tuple(moves))


async def _elo_offset(conn: AsyncConnection, user_id: UUID) -> float:
    """What the user's rated attempts taught on top of the game-rating prior (row G8)."""
    statement = select(User.elo_offset).where(User.id == user_id)
    return float((await conn.execute(statement)).scalar_one())


async def _solved(
    conn: AsyncConnection, user_id: UUID
) -> tuple[tuple[SolvedItem, ...], set[tuple[UUID, int]]]:
    """Items the user solved, and the own-game moves among them as (game id, ply)."""
    last = func.max(Attempt.created_at).label("last_solved_at")
    statement = (
        select(
            Item.id,
            Item.source,
            Item.epd,
            Item.solution_uci,
            Item.origin_game_id,
            Item.origin_ply,
            last,
        )
        .join(Item, Item.id == Attempt.item_id)
        .where(Attempt.user_id == user_id, Attempt.correct.is_(true()))
        .group_by(Item.id)
        .order_by(Item.id)
    )
    solved: list[SolvedItem] = []
    moves: set[tuple[UUID, int]] = set()
    for row in await conn.execute(statement):
        solved.append(
            SolvedItem(
                item_id=row.id,
                source=row.source,
                epd=row.epd,
                solution_uci=tuple(row.solution_uci),
                last_solved_at=row.last_solved_at,
            )
        )
        if row.origin_game_id is not None:
            moves.add((row.origin_game_id, row.origin_ply))
    return tuple(solved), moves


async def _return_attempts(conn: AsyncConnection, user_id: UUID) -> list[LastAttempt]:
    """The user's newest attempt per item, kept at hint step 3 or with a confidence (D20)."""
    newest = (
        select(
            Attempt.item_id,
            Attempt.hints_used,
            Attempt.skipped,
            Attempt.correct,
            Attempt.confidence,
            Attempt.created_at,
        )
        .where(Attempt.user_id == user_id)
        .ext(distinct_on(Attempt.item_id))
        .order_by(Attempt.item_id, Attempt.created_at.desc(), Attempt.id.desc())
        .subquery()
    )
    statement = (
        select(
            Item.id,
            Item.source,
            Item.epd,
            Item.solution_uci,
            newest.c.hints_used,
            newest.c.skipped,
            newest.c.correct,
            newest.c.confidence,
            newest.c.created_at,
        )
        .join(newest, newest.c.item_id == Item.id)
        .where(or_(newest.c.hints_used == MOVE_STEP, newest.c.confidence.is_not(None)))
    )
    return [
        LastAttempt(
            item_id=row.id,
            source=row.source,
            epd=row.epd,
            solution_uci=tuple(row.solution_uci),
            hints_used=row.hints_used,
            skipped=row.skipped,
            created_at=row.created_at,
            correct=row.correct,
            confidence=row.confidence,
        )
        for row in await conn.execute(statement)
    ]


def _recent_entries(user_id: UUID, since: date) -> CTE:
    """The user's sessions since `since`, one row per (scheduled_for, item_id).

    Guest sessions count: their items were seen. The leading `(user_id, scheduled_for)`
    columns of the sessions unique index serve the range, so the cost grows with the
    window, not with the account's age.
    """
    return (
        select(Session.scheduled_for, func.unnest(Session.item_ids).label("item_id"))
        .where(Session.user_id == user_id, Session.scheduled_for >= since)
        .cte("recent")
    )


async def _used(
    conn: AsyncConnection, user_id: UUID, puzzles_since: date, moves_since: date
) -> tuple[frozenset[str], set[tuple[UUID, int]]]:
    """Used puzzles since `puzzles_since`, and used own-game moves since `moves_since`.

    `moves_since` must not be earlier than `puzzles_since`: both read one session window.
    """
    recent = _recent_entries(user_id, puzzles_since)
    statement = (
        select(
            Item.puzzle_id,
            Item.origin_game_id,
            Item.origin_ply,
            func.max(recent.c.scheduled_for).label("last_day"),
        )
        .join(recent, recent.c.item_id == Item.id)
        .group_by(Item.id)
    )
    puzzles: set[str] = set()
    moves: set[tuple[UUID, int]] = set()
    for row in await conn.execute(statement):
        if row.puzzle_id is not None:
            puzzles.add(row.puzzle_id)
        elif row.origin_game_id is not None and row.last_day >= moves_since:
            moves.add((row.origin_game_id, row.origin_ply))
    return frozenset(puzzles), moves


async def _pool(
    conn: AsyncConnection, goal: Targets, themes: Sequence[str], recent: CTE
) -> tuple[PuzzleRow, ...]:
    """Puzzles near each target, in one query. At most 80 per target.

    The query finds puzzles by puzzle rating. Each row carries the stored item rating, which
    the planner reads first (row G8).

    Per target: the 30 nearest at or above it, the 30 nearest below it, and the 20 nearest
    with a preferred theme within 100. The `rating` btree and the `themes` GIN index serve it.
    A puzzle in one of the `recent` session entries stays out. The SQL text does not depend
    on how many puzzles the user used.
    """
    fresh = _fresh_puzzle(recent)
    parts: list[_PoolSelect] = []
    for target in (goal.warm_up, goal.core, goal.stretch, goal.close):
        distance = func.abs(LichessPuzzle.rating - target)
        parts.append(
            _pool_part(fresh, LichessPuzzle.rating >= target)
            .order_by(LichessPuzzle.rating, LichessPuzzle.puzzle_id)
            .limit(POOL_ABOVE)
        )
        parts.append(
            _pool_part(fresh, LichessPuzzle.rating < target)
            .order_by(LichessPuzzle.rating.desc(), LichessPuzzle.puzzle_id)
            .limit(POOL_BELOW)
        )
        if themes:
            near = LichessPuzzle.rating.between(
                target - POOL_THEMED_WITHIN, target + POOL_THEMED_WITHIN
            )
            parts.append(
                _pool_part(fresh, near, LichessPuzzle.themes.overlap(list(themes)))
                .order_by(distance, LichessPuzzle.puzzle_id)
                .limit(POOL_THEMED)
            )
    rows = await conn.execute(union_all(*parts))
    pool = {
        row.puzzle_id: PuzzleRow(
            puzzle_id=row.puzzle_id,
            fen=row.fen,
            moves=tuple(row.moves),
            rating=row.rating,
            themes=tuple(row.themes),
            elo=row.elo,
        )
        for row in rows
    }
    return tuple(pool[puzzle_id] for puzzle_id in sorted(pool))


def _fresh_puzzle(recent: CTE) -> ColumnElement[bool]:
    """The puzzle is in none of the `recent` session entries."""
    return ~exists(
        select(1)
        .select_from(recent)
        .join(Item, Item.id == recent.c.item_id)
        .where(Item.puzzle_id == LichessPuzzle.puzzle_id)
    )


def _pool_part(*conditions: ColumnElement[bool]) -> _PoolSelect:
    # The `items.puzzle_id` unique index serves the stored item rating.
    elo = select(Item.elo).where(Item.puzzle_id == LichessPuzzle.puzzle_id).scalar_subquery()
    return select(
        LichessPuzzle.puzzle_id,
        LichessPuzzle.fen,
        LichessPuzzle.moves,
        LichessPuzzle.rating,
        LichessPuzzle.themes,
        elo.label("elo"),
    ).where(and_(*conditions))


def _eval(value: Any) -> Eval | None:
    """Reads an uploaded eval, such as `{"kind": "cp", "cp": 30}`. None when malformed."""
    if not isinstance(value, dict):
        return None
    if value.get("kind") == "cp" and type(value.get("cp")) is int:
        return Cp(value["cp"])
    if value.get("kind") == "mate" and type(value.get("mate")) is int:
        return Mate(value["mate"])
    return None


def _stored_eval(eval_cp: int | None, mate: int | None) -> Eval:
    # The `one_score` check makes exactly one of the two set.
    return Cp(eval_cp) if eval_cp is not None else Mate(mate or 0)


# save_session queries


def _is_new_puzzle(item: PlannedItem) -> bool:
    return item.item_id is None and item.kind == "puzzle" and item.puzzle_id is not None


def _is_new_move(item: PlannedItem) -> bool:
    # A review item reuses a row, so it is never new.
    return item.item_id is None and item.source == "user_game" and item.kind != "review"


async def _puzzle_item_ids(conn: AsyncConnection, items: list[PlannedItem]) -> dict[str, UUID]:
    """Inserts the missing puzzle items. Returns the item id per puzzle id."""
    if not items:
        return {}
    rows = [
        {
            "source": "lichess_puzzle",
            "kind": "puzzle",
            "epd": item.epd,
            "solution_uci": list(item.solution_uci),
            "themes": list(item.themes),
            "puzzle_id": item.puzzle_id,
            "rating": item.rating,
        }
        for item in sorted(items, key=lambda i: str(i.puzzle_id))
    ]
    # Shared rows plus ON CONFLICT DO NOTHING deadlock if two builds insert in different orders.
    await conn.execute(
        insert(Item).values(rows).on_conflict_do_nothing(index_elements=[Item.puzzle_id])
    )
    ids = [item.puzzle_id for item in items]
    result = await conn.execute(select(Item.puzzle_id, Item.id).where(Item.puzzle_id.in_(ids)))
    return {row.puzzle_id: row.id for row in result}


async def _move_item_ids(
    conn: AsyncConnection, items: list[PlannedItem]
) -> dict[tuple[UUID | None, int | None, str], UUID]:
    """Inserts the missing own-game items. Returns the item id per (game id, ply, kind)."""
    if not items:
        return {}
    rows = [
        {
            "source": "user_game",
            "kind": item.kind,
            "epd": item.epd,
            "solution_uci": list(item.solution_uci),
            "themes": list(item.themes),
            "origin_game_id": item.game_id,
            "origin_ply": item.ply,
        }
        for item in sorted(items, key=lambda i: (str(i.game_id), i.ply or 0, i.kind))
    ]
    # Shared rows plus ON CONFLICT DO NOTHING deadlock if two builds insert in different orders.
    key = (Item.origin_game_id, Item.origin_ply, Item.kind)
    # Literal SQL: with a bind parameter, Postgres cannot match the partial index in a generic plan.
    await conn.execute(
        insert(Item)
        .values(rows)
        .on_conflict_do_nothing(index_elements=list(key), index_where=text("source = 'user_game'"))
    )
    wanted = [(item.game_id, item.ply, item.kind) for item in items]
    result = await conn.execute(
        select(*key, Item.id).where(Item.source == "user_game", tuple_(*key).in_(wanted))
    )
    return {(row.origin_game_id, row.origin_ply, row.kind): row.id for row in result}
