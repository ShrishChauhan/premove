import json
from datetime import UTC, datetime
from typing import Any

import pytest

from premove.importer.chesscom import STORED_KEYS, chesscom_row
from premove.importer.sync import GameRow

# 2026-12-01 10:00:00 UTC in seconds, as Chess.com sends it.
END_TIME = 1_796_119_200
PGN = '[Event "Live Chess"]\n[White "Fixture_Alpha"]\n[Black "fixture-bravo"]\n\n1. e4 e5 1-0'


def line(**overrides: Any) -> str:
    """One archive game: Fixture_Alpha plays white against fixture-bravo and wins."""
    game: dict[str, Any] = {
        "uuid": "f1c7a000-0000-4000-8000-000000000001",
        "url": "https://www.chess.com/game/live/150000000000",
        "pgn": PGN,
        "time_control": "180+2",
        "time_class": "blitz",
        "rated": True,
        "rules": "chess",
        "initial_setup": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "end_time": END_TIME,
        "tcn": "mC0K",
        "fen": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        "accuracies": {"white": 91.2, "black": 63.4},
        "white": {"username": "Fixture_Alpha", "rating": 1512, "result": "win", "uuid": "w"},
        "black": {"username": "fixture-bravo", "rating": 1498, "result": "resigned", "uuid": "b"},
    } | overrides
    return json.dumps({k: v for k, v in game.items() if v is not None})


def side(result: str, username: str = "Fixture_Alpha", rating: Any = 1512) -> dict[str, Any]:
    return {"username": username, "rating": rating, "result": result}


def test_white_win_from_the_owner_view() -> None:
    row = chesscom_row(line(), "fixture_alpha")

    assert row is not None
    assert row == GameRow(
        provider_game_id="f1c7a000-0000-4000-8000-000000000001",
        played_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        speed="blitz",
        color="white",
        result="win",
        rating=1512,
        line=row.line,
    )


def test_owner_matches_by_case_insensitive_name() -> None:
    row = chesscom_row(line(), "fixture-bravo")

    assert row is not None
    assert (row.color, row.result, row.rating) == ("black", "loss", 1498)


@pytest.mark.parametrize(
    "result",
    ["agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"],
)
def test_draw_codes_give_draw(result: str) -> None:
    raw = line(white=side(result), black=side(result, "fixture-bravo"))

    row = chesscom_row(raw, "fixture_alpha")

    assert row is not None and row.result == "draw"


@pytest.mark.parametrize(
    "result", ["checkmated", "resigned", "timeout", "abandoned", "lose", "bughousepartnerlose"]
)
def test_other_codes_give_loss(result: str) -> None:
    raw = line(white=side(result), black=side("win", "fixture-bravo"))

    row = chesscom_row(raw, "fixture_alpha")

    assert row is not None and row.result == "loss"


@pytest.mark.parametrize(
    ("time_class", "speed"),
    [("bullet", "bullet"), ("blitz", "blitz"), ("rapid", "rapid"), ("daily", "correspondence")],
)
def test_speeds(time_class: str, speed: str) -> None:
    row = chesscom_row(line(time_class=time_class), "fixture_alpha")

    assert row is not None and row.speed == speed


@pytest.mark.parametrize(("rating", "stored"), [(4001, None), (-1, None), ("1500", None), (0, 0)])
def test_rating_clamp(rating: Any, stored: int | None) -> None:
    row = chesscom_row(line(white=side("win", rating=rating)), "fixture_alpha")

    assert row is not None and row.rating == stored


def test_stored_line_keeps_only_whitelisted_keys() -> None:
    row = chesscom_row(line(), "fixture_alpha")

    assert row is not None
    stored = json.loads(row.line)
    assert set(stored) == STORED_KEYS
    assert "accuracies" not in stored
    assert set(stored["white"]) == {"username", "rating", "result"}
    assert stored["pgn"] == PGN


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("not json", id="bad JSON"),
        pytest.param("[1, 2]", id="not an object"),
        pytest.param(line(uuid=None), id="no uuid"),
        pytest.param(line(pgn=None), id="no PGN"),
        pytest.param(line(rules="chess960"), id="variant"),
        pytest.param(line(initial_setup="8/8/8/8/8/8/8/K6k w - - 0 1"), id="from position"),
        pytest.param(
            line(pgn='[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n\n1. Kb1 1-0'), id="FEN header"
        ),
        pytest.param(line(pgn='[Event "x"]\n\n1-0'), id="no moves"),
        pytest.param(line(time_class="hyper"), id="unknown speed"),
        pytest.param(line(end_time=None), id="no end time"),
        pytest.param(
            line(white=side("win", "someone"), black=side("lose", "other")),
            id="owner did not play",
        ),
    ],
)
def test_skips(raw: str) -> None:
    assert chesscom_row(raw, "fixture_alpha") is None
