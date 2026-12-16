"""Thin data feels like a start (design row D24): `focus.start` and `GET /focus/start`."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_focus_receipt import BLACK_THREAT, QUIET, THREAT, move
from test_games import account_of
from test_session_store import insert_game, insert_move

from premove.focus.start import START_CARD, THIN_GAMES, start_bar, start_moment

pytestmark = pytest.mark.anyio

PLAYED = datetime(2026, 12, 10, 18, tzinfo=UTC)


# The under-5 rule and the bar


@pytest.mark.parametrize(("games", "left"), [(0, 5), (1, 4), (2, 3), (4, 1)])
def test_under_5_games_gives_a_bar(games: int, left: int) -> None:
    bar = start_bar(games)

    assert bar is not None
    assert (bar.games, bar.left) == (games, left)


@pytest.mark.parametrize("games", [THIN_GAMES, THIN_GAMES + 1, 40])
def test_5_or_more_games_gives_no_bar(games: int) -> None:
    assert start_bar(games) is None


@pytest.mark.parametrize(
    ("games", "line"),
    [
        (2, "3 more games and they lead every session."),
        (4, "1 more game and they lead every session."),
    ],
)
def test_the_bar_text_counts_the_games_left(games: int, line: str) -> None:
    bar = start_bar(games)

    assert bar is not None
    assert bar.text == line


# The moment pick


def test_no_moment_gives_none() -> None:
    assert start_moment([]) is None
    assert start_moment([move(QUIET, "e1d1")]) is None


def test_a_held_moment_beats_a_newer_miss() -> None:
    newest, older = uuid4(), uuid4()
    missed = move(QUIET, "f3g5", "mistake", game_id=newest)
    held = move(THREAT, "f3d4", game_id=older, played_at=PLAYED - timedelta(days=1))

    start = start_moment([missed, held])

    assert start is not None
    assert start.shown.move == held


def test_the_newest_held_moment_leads() -> None:
    newest, older = uuid4(), uuid4()
    first = move(BLACK_THREAT, "f6d5", ply=28, game_id=newest)
    second = move(THREAT, "f3d4", game_id=older, played_at=PLAYED - timedelta(days=1))

    start = start_moment([first, second])

    assert start is not None
    assert start.shown.move == first


def test_a_miss_leads_when_nothing_held() -> None:
    missed = move(QUIET, "f3g5", "mistake")

    start = start_moment([move(QUIET, "e1d1"), missed])

    assert start is not None
    assert start.shown.move == missed


def test_the_sample_counts_every_game_and_moment() -> None:
    first, second = uuid4(), uuid4()
    moves = [
        move(QUIET, "f3g5", "mistake", ply=21, game_id=first),
        move(THREAT, "f3d4", ply=27, game_id=first),
        move(QUIET, "e1d1", game_id=second),
    ]

    start = start_moment(moves)

    assert start is not None
    assert (start.games, start.came_up, start.held) == (2, 2, 1)


# GET /focus/start and the Collection lead, real database


async def _events(db: AsyncConnection, user_id: UUID) -> list[str | None]:
    rows = await db.execute(
        text(
            "SELECT props->>'concept_key' FROM events"
            " WHERE user_id = :user_id AND name = 'thin_start' ORDER BY created_at, id"
        ),
        {"user_id": user_id},
    )
    return list(rows.scalars())


async def test_start_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/focus/start")).status_code == 401


async def test_a_thin_start_leads_with_a_held_moment(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await sign_in(db, api, username="Hikaru")
    for day in range(5):
        await insert_game(db, await account_of(db, other), PLAYED - timedelta(days=day))

    user_id = await sign_in(db, api)
    account = await account_of(db, user_id)
    older = await insert_game(db, account, PLAYED - timedelta(days=1))
    await insert_move(db, older, 27, epd=QUIET, move="f3g5", classification="mistake")
    game = await insert_game(db, account, PLAYED)
    await insert_move(db, game, 27, epd=THREAT, move="f3d4", classification="good")
    await insert_game(db, account, PLAYED + timedelta(hours=1), analyzed=False)

    response = await api.get("/focus/start")

    assert response.status_code == 200
    assert response.json() == {
        "start": {
            "games": 3,
            "left": 2,
            "bar": "2 more games and they lead every session.",
            "moment": {
                "played_at": PLAYED.isoformat().replace("+00:00", "Z"),
                "speed": "blitz",
                "color": "white",
                "outcome": "held",
                "move_number": 14,
                "move_uci": "f3d4",
                "fen": "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
                "text": (
                    "Move 14. Your knight on f3 was under attack."
                    " You played Nd4 and left no piece loose."
                ),
                "sample": "In your last 2 games, it came up 2 times. Held: 1 of 2.",
            },
        }
    }
    assert await _events(db, user_id) == [START_CARD]
    await api.get("/focus/start")
    assert await _events(db, user_id) == [START_CARD]

    collection = (await api.get("/concepts")).json()
    assert collection["lead"] == START_CARD
    lead = next(card for card in collection["cards"] if card["key"] == START_CARD)
    assert (lead["unlocked"], lead["step"]) == (True, "met")


async def test_no_analyzed_game_gives_a_bar_without_a_moment(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await insert_game(db, await account_of(db, user_id), PLAYED, analyzed=False)

    response = await api.get("/focus/start")

    assert response.json() == {
        "start": {
            "games": 1,
            "left": 4,
            "bar": "4 more games and they lead every session.",
            "moment": None,
        }
    }
    assert await _events(db, user_id) == [None]
    assert (await api.get("/concepts")).json()["lead"] is None


async def test_5_games_give_no_start(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    account = await account_of(db, user_id)
    for day in range(THIN_GAMES):
        game = await insert_game(db, account, PLAYED - timedelta(days=day))
        await insert_move(db, game, 27, epd=THREAT, move="f3d4", classification="good")

    response = await api.get("/focus/start")

    assert response.json() == {"start": None}
    assert await _events(db, user_id) == []
    assert (await api.get("/concepts")).json()["lead"] is None
