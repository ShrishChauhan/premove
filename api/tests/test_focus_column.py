"""The Monday column (design row D25): `focus.column` and `GET /focus/column`."""

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_focus_receipt import QUIET, THREAT, move
from test_games import account_of
from test_session_store import insert_game, insert_move

from premove.focus import router as focus_router
from premove.focus.column import (
    CUE_WATCH,
    TRIAL_DAYS,
    ColumnArm,
    build_column,
    column_arm,
    column_shown,
    headline,
    in_trial,
    watch_text,
    week_bounds,
)
from premove.focus.receipt import Moment, moment
from premove.sessions.router import utc_now
from premove_chess import ErrorClass

pytestmark = pytest.mark.anyio

# White to move. The e4 pawn attacks the queen on f3. h3 is safe.
QUEEN_THREAT = "4k3/8/8/8/4p3/5Q2/8/4K3 w - -"
# White to move. The e4 pawn attacks the knight on f3. The e5 pawn is free to take.
FREE_PAWN = "4k3/8/8/4p3/4p3/5N2/8/4K3 w - -"
# White to move. Be3-g5 walks onto the h6 pawn's attack.
BISHOP_QUIET = "4k3/8/7p/8/8/4B3/8/4K3 w - -"

MONDAY = date(2026, 12, 14)
PLAYED = datetime(2026, 12, 10, 18, tzinfo=UTC)


def found(
    epd: str, uci: str, error: ErrorClass = "good", *, ply: int = 27, game_id: UUID | None = None
) -> Moment:
    """The certified moment of one move. Fails when the move is not a moment."""
    certified = moment(move(epd, uci, error, ply=ply, game_id=game_id))
    assert certified is not None
    return certified


def knight_held(game_id: UUID | None = None) -> Moment:
    return found(THREAT, "f3d4", game_id=game_id)


def knight_missed() -> Moment:
    return found(QUIET, "f3g5", "mistake")


def bishop_missed() -> Moment:
    return found(BISHOP_QUIET, "e3g5", "mistake")


# The week window


def test_a_monday_reads_last_monday_to_sunday_in_local_time() -> None:
    bounds = week_bounds(MONDAY, "Asia/Kolkata")

    assert bounds is not None
    start, end = bounds
    assert start == datetime(2026, 12, 6, 18, 30, tzinfo=UTC)
    assert end == datetime(2026, 12, 13, 18, 30, tzinfo=UTC)


def test_the_week_follows_a_dst_change() -> None:
    # New York leaves summer time on 1 November 2026.
    bounds = week_bounds(date(2026, 11, 2), "America/New_York")

    assert bounds is not None
    start, end = bounds
    assert start == datetime(2026, 10, 26, 4, tzinfo=UTC)
    assert end == datetime(2026, 11, 2, 5, tzinfo=UTC)


@pytest.mark.parametrize("offset", range(1, 7))
def test_other_days_have_no_week(offset: int) -> None:
    assert week_bounds(MONDAY + timedelta(days=offset), "UTC") is None


# The headline pick


def test_the_headline_is_a_certified_held_move() -> None:
    best = headline([knight_held()])

    assert best is not None
    assert best.outcome == "held"
    assert best.move.error == "good"
    assert moment(best.move) == best


def test_the_most_valuable_piece_kept_safe_heads() -> None:
    newer = knight_held()
    queen = found(QUEEN_THREAT, "f3h3")

    assert headline([newer, queen]) == queen


def test_a_free_piece_breaks_a_tie() -> None:
    plain = knight_held()
    took = found(FREE_PAWN, "f3e5")
    assert took.took == "pawn"

    assert headline([plain, took]) == took


def test_the_newest_game_breaks_the_rest() -> None:
    newest, older = knight_held(), knight_held()

    assert headline([newest, older]) is newest


def test_a_miss_never_heads() -> None:
    assert headline([knight_missed(), bishop_missed()]) is None
    assert headline([]) is None


# The column and its copy


def test_a_week_with_a_held_move_gets_a_headline() -> None:
    week = [knight_missed(), found(QUEEN_THREAT, "f3h3"), knight_held()]

    column = build_column(week, 2, earlier=None)

    assert column is not None
    assert (column.kind, column.title) == ("headline", "Your move of the week")
    assert column.moment.piece == "queen"
    assert column.paragraph == (
        "Move 14. Your queen on f3 was under attack. You played Qh3 and left no piece loose."
        " Across 2 rated games last week, a piece of yours was under attack or left loose"
        " 3 times. You held 2 of them."
    )
    assert (column.games, column.came_up, column.held) == (2, 3, 2)


def test_one_game_and_one_moment_read_singular() -> None:
    column = build_column([knight_held()], 1, earlier=None)

    assert column is not None
    assert column.paragraph.endswith(
        "Across 1 rated game last week, a piece of yours was under attack or left loose once."
        " You held it."
    )


def test_a_quiet_week_shows_an_earlier_held_moment() -> None:
    earlier = knight_held()

    column = build_column([knight_missed()], 1, earlier=earlier)

    assert column is not None
    assert (column.kind, column.title, column.moment) == ("quiet", "One you held", earlier)
    assert column.paragraph == (
        "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose."
    )
    assert column.watch == (
        "One idea to watch: your knights. Last week's one loose piece was a knight."
    )


def test_no_held_moment_anywhere_gives_no_column() -> None:
    assert build_column([knight_missed()], 1, earlier=None) is None
    assert build_column([], 0, earlier=None) is None


def test_the_watch_line_without_misses_is_the_cue() -> None:
    assert watch_text([knight_held()]) == CUE_WATCH
    assert CUE_WATCH == "One idea to watch: when they move, ask what it attacks."


@pytest.mark.parametrize(
    ("misses", "line"),
    [
        (["knight"], "One idea to watch: your knights. Last week's one loose piece was a knight."),
        (
            ["knight", "knight"],
            "One idea to watch: your knights. All 2 loose pieces last week were knights.",
        ),
        (
            ["knight", "bishop", "knight"],
            "One idea to watch: your knights. 2 of last week's 3 loose pieces were knights.",
        ),
        (
            ["knight", "bishop"],
            "One idea to watch: your knights. 1 of last week's 2 loose pieces was a knight.",
        ),
        (
            ["bishop", "knight"],
            "One idea to watch: your bishops. 1 of last week's 2 loose pieces was a bishop.",
        ),
    ],
)
def test_the_watch_line_names_the_piece_left_loose_most(misses: list[str], line: str) -> None:
    # Knight and bishop are worth the same, so the first one in the week wins the tie.
    week = [knight_missed() if piece == "knight" else bishop_missed() for piece in misses]

    assert watch_text([knight_held(), *week]) == line


def test_the_column_watch_line_reads_the_week() -> None:
    column = build_column([knight_held(), bishop_missed()], 1, earlier=None)

    assert column is not None
    assert column.watch == (
        "One idea to watch: your bishops. Last week's one loose piece was a bishop."
    )


# The arm and the trial


def test_the_arm_is_stable_and_both_arms_occur() -> None:
    ids = [uuid4() for _ in range(200)]

    arms = [column_arm(user_id) for user_id in ids]

    assert arms == [column_arm(user_id) for user_id in ids]
    assert set(arms) == {"column", "plain"}


def test_the_trial_lasts_4_weeks() -> None:
    assert in_trial(None, MONDAY)
    assert in_trial(MONDAY, MONDAY + timedelta(days=TRIAL_DAYS - 1))
    assert not in_trial(MONDAY, MONDAY + timedelta(days=TRIAL_DAYS))


def test_the_plain_arm_sees_the_column_after_the_trial() -> None:
    after = MONDAY + timedelta(days=TRIAL_DAYS)

    assert column_shown("column", MONDAY, MONDAY)
    assert not column_shown("plain", MONDAY, MONDAY)
    assert column_shown("plain", MONDAY, after)


# GET /focus/column, real database

NOW = datetime(2026, 12, 14, 9, tzinfo=UTC)
LAST_WEEK = datetime(2026, 12, 10, 18, tzinfo=UTC)


@pytest.fixture
def clock(app: FastAPI) -> list[datetime]:
    """The instant the routes see. A test moves it by replacing the first entry."""
    now = [NOW]
    app.dependency_overrides[utc_now] = lambda: now[0]
    return now


def use_arm(monkeypatch: pytest.MonkeyPatch, arm: ColumnArm) -> None:
    monkeypatch.setattr(focus_router, "column_arm", lambda _: arm)


async def game(
    db: AsyncConnection,
    user_id: UUID,
    played_at: datetime,
    *,
    epd: str = THREAT,
    uci: str = "f3d4",
    grade: str = "good",
    rated: bool = True,
) -> UUID:
    """One analyzed game with one owner move at ply 27 and its stored export line."""
    game_id = await insert_game(db, await account_of(db, user_id), played_at)
    await insert_move(db, game_id, 27, epd=epd, move=uci, classification=grade)
    await db.execute(
        text(
            "INSERT INTO game_exports (key, body) SELECT game_key, :body FROM games WHERE id = :id"
        ),
        {"id": game_id, "body": json.dumps({"id": "g", "rated": rated})},
    )
    return game_id


async def events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    rows = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :u AND name = 'monday_column'"
            " ORDER BY created_at"
        ),
        {"u": user_id},
    )
    return [row.props for row in rows]


async def test_column_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/focus/column")).status_code == 401


async def test_a_monday_opens_with_the_column(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "column")
    other = await sign_in(db, api, username="Hikaru")
    # Its own time: the store key comes from the time alone.
    await game(db, other, LAST_WEEK + timedelta(hours=2), epd=QUEEN_THREAT, uci="f3h3")

    user_id = await sign_in(db, api)
    await game(db, user_id, LAST_WEEK)
    await game(db, user_id, LAST_WEEK + timedelta(hours=1), epd=QUIET, uci="f3g5", grade="mistake")
    await game(
        db, user_id, LAST_WEEK - timedelta(hours=1), epd=QUEEN_THREAT, uci="f3h3", rated=False
    )
    await game(db, user_id, NOW - timedelta(hours=1), epd=QUEEN_THREAT, uci="f3h3")

    response = await api.get("/focus/column")

    assert response.status_code == 200
    assert response.json() == {
        "column": {
            "kind": "headline",
            "title": "Your move of the week",
            "played_at": LAST_WEEK.isoformat().replace("+00:00", "Z"),
            "speed": "blitz",
            "color": "white",
            "move_number": 14,
            "move_uci": "f3d4",
            "fen": "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
            "paragraph": (
                "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece"
                " loose. Across 2 rated games last week, a piece of yours was under attack or"
                " left loose 2 times. You held 1 of them."
            ),
            "watch": "One idea to watch: your knights. Last week's one loose piece was a knight.",
        }
    }
    logged = {
        "day": "2026-12-14",
        "arm": "column",
        "in_trial": True,
        "shown": True,
        "kind": "headline",
        "games": 2,
        "came_up": 2,
        "held": 1,
        "transfer": None,
    }
    assert await events(db, user_id) == [logged]
    await api.get("/focus/column")
    assert await events(db, user_id) == [logged]


async def test_other_days_show_nothing_and_log_nothing(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "column")
    user_id = await sign_in(db, api)
    await game(db, user_id, LAST_WEEK)
    clock[0] = NOW + timedelta(days=1)

    assert (await api.get("/focus/column")).json() == {"column": None}
    assert await events(db, user_id) == []


async def test_a_quiet_monday_shows_an_earlier_held_moment(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "column")
    user_id = await sign_in(db, api)
    await game(db, user_id, LAST_WEEK - timedelta(days=20))

    column = (await api.get("/focus/column")).json()["column"]

    assert (column["kind"], column["title"]) == ("quiet", "One you held")
    assert column["watch"] == CUE_WATCH
    (logged,) = await events(db, user_id)
    assert (logged["kind"], logged["games"], logged["came_up"]) == ("quiet", 0, 0)


async def test_the_plain_arm_sees_nothing_and_is_logged(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "plain")
    user_id = await sign_in(db, api)
    await game(db, user_id, LAST_WEEK)

    assert (await api.get("/focus/column")).json() == {"column": None}
    (logged,) = await events(db, user_id)
    assert (logged["arm"], logged["shown"], logged["kind"]) == ("plain", False, "headline")


async def test_no_certified_moment_gives_no_column(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "column")
    user_id = await sign_in(db, api)
    await game(db, user_id, LAST_WEEK, epd=QUIET, uci="f3g5", grade="mistake")

    assert (await api.get("/focus/column")).json() == {"column": None}
    (logged,) = await events(db, user_id)
    assert (logged["shown"], logged["kind"]) == (False, None)
