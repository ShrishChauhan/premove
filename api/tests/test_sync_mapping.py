import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest

from premove.importer.sync import GameRow, chunks, game_row

# 2026-11-22 10:00:00 UTC in milliseconds.
CREATED_AT_MS = 1_795_341_600_000


def line(**overrides: Any) -> str:
    """One export line: Magnus (id "magnus") plays white against Hikaru."""
    game = {
        "id": "abcd1234",
        "variant": "standard",
        "speed": "blitz",
        "createdAt": CREATED_AT_MS,
        "moves": "e4 e5 Nf3",
        "players": {
            "white": {"user": {"name": "Magnus", "id": "magnus"}, "rating": 2800},
            "black": {"user": {"name": "Hikaru", "id": "hikaru"}, "rating": 2790},
        },
        "winner": "white",
    } | overrides
    return json.dumps({k: v for k, v in game.items() if v is not None})


def test_white_win_from_the_owner_view() -> None:
    text = line()

    assert game_row(text, "magnus") == GameRow(
        provider_game_id="abcd1234",
        played_at=datetime(2026, 11, 22, 10, 0, tzinfo=UTC),
        speed="blitz",
        color="white",
        result="win",
        rating=2800,
        line=text,
    )


def test_black_loss_from_the_owner_view() -> None:
    row = game_row(line(), "hikaru")

    assert row is not None
    assert (row.color, row.result) == ("black", "loss")
    assert row.rating == 2790


def players_with_white_rating(rating: object) -> dict[str, Any]:
    return {
        "white": {"user": {"name": "Magnus", "id": "magnus"}, "rating": rating},
        "black": {"user": {"name": "Hikaru", "id": "hikaru"}, "rating": 2790},
    }


@pytest.mark.parametrize(
    "rating",
    [None, "2800", True, 28.5, -1, 4001],
    ids=["missing", "string", "bool", "float", "negative", "too-high"],
)
def test_an_unusable_owner_rating_gives_none(rating: object) -> None:
    players = players_with_white_rating(rating)
    if rating is None:
        del players["white"]["rating"]

    row = game_row(line(players=players), "magnus")

    assert row is not None
    assert row.rating is None


def test_rating_bounds_are_kept() -> None:
    for rating in (0, 4000):
        row = game_row(line(players=players_with_white_rating(rating)), "magnus")
        assert row is not None
        assert row.rating == rating


@pytest.mark.parametrize("status", ["draw", "stalemate"])
def test_a_finished_game_with_no_winner_is_a_draw(status: str) -> None:
    row = game_row(line(winner=None, status=status), "magnus")

    assert row is not None
    assert row.result == "draw"


@pytest.mark.parametrize("status", ["aborted", "noStart", "created", "started", "unknownFinish"])
def test_skips_an_unfinished_game(status: str) -> None:
    # These games have no winner. Without the skip they would land as draws.
    assert game_row(line(winner=None, status=status), "magnus") is None


def test_matching_uses_the_user_id_not_the_display_name() -> None:
    # The display name has capitals. The id is lowercase and matches.
    assert game_row(line(), "magnus") is not None
    assert game_row(line(), "Magnus") is None


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        "[1, 2]",
        line(id=None),
        line(variant="chess960"),
        line(variant="fromPosition"),
        line(initialFen="8/8/8/8/8/8/8/8 w - - 0 1"),
        line(moves=""),
        line(moves=None),
        line(speed="hyperbullet"),
        line(createdAt=None),
    ],
    ids=[
        "bad-json",
        "not-an-object",
        "no-id",
        "chess960",
        "from-position",
        "initial-fen",
        "empty-moves",
        "no-moves",
        "unknown-speed",
        "no-created-at",
    ],
)
def test_skips_lines_the_report_cannot_use(text: str) -> None:
    assert game_row(text, "magnus") is None


def test_skips_a_game_the_owner_did_not_play() -> None:
    assert game_row(line(), "carlsen") is None


def test_maps_a_game_against_an_anonymous_player() -> None:
    players = {"white": {"user": {"name": "Magnus", "id": "magnus"}}, "black": {}}

    row = game_row(line(players=players, winner="black"), "magnus")

    assert row is not None
    assert (row.color, row.result) == ("white", "loss")


def test_maps_a_game_against_the_ai() -> None:
    players = {"white": {"aiLevel": 8}, "black": {"user": {"name": "Magnus", "id": "magnus"}}}

    row = game_row(line(players=players), "magnus")

    assert row is not None
    assert (row.color, row.result) == ("black", "loss")


async def stream(items: list[str]) -> AsyncIterator[str]:
    for item in items:
        yield item


@pytest.mark.anyio
async def test_chunks_splits_by_size() -> None:
    got = [chunk async for chunk in chunks(stream(["a", "b", "c", "d", "e"]), 2)]

    assert got == [["a", "b"], ["c", "d"], ["e"]]


@pytest.mark.anyio
async def test_chunks_yields_nothing_for_no_lines() -> None:
    assert [chunk async for chunk in chunks(stream([]), 2)] == []
