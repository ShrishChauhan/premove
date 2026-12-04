"""The Chess.com to Lichess rating map. The planner reads ratings on the Lichess scale."""

import json
from importlib.resources import files
from itertools import pairwise

import pytest

from premove.sessions.rating_map import TIME_CLASSES, lichess_scale, pairs


def test_lichess_ratings_pass_through() -> None:
    for speed in ("bullet", "blitz", "rapid", "classical", "correspondence"):
        assert lichess_scale("lichess", speed, 1234) == 1234


@pytest.mark.parametrize(
    ("speed", "chesscom", "lichess"),
    [
        # One published row per time class, from the ChessGoals tables.
        ("blitz", 500, 1090),
        ("blitz", 1500, 1755),
        ("blitz", 3000, 2745),
        ("bullet", 550, 1060),
        ("bullet", 1385, 1735),
        ("rapid", 815, 1290),
        ("rapid", 1655, 1905),
        ("rapid", 2430, 2615),
    ],
)
def test_published_rows_map_exactly(speed: str, chesscom: int, lichess: int) -> None:
    assert lichess_scale("chesscom", speed, chesscom) == lichess


def test_midpoints_interpolate() -> None:
    # Blitz 500 -> 1090 and 600 -> 1160. Rapid 815 -> 1290 and 905 -> 1360.
    assert lichess_scale("chesscom", "blitz", 550) == 1125
    assert lichess_scale("chesscom", "rapid", 860) == 1325


def test_ratings_past_the_table_shift_by_the_edge_offset() -> None:
    # Blitz 500 -> 1090 is +590. Blitz 3000 -> 2745 is -255.
    assert lichess_scale("chesscom", "blitz", 400) == 990
    assert lichess_scale("chesscom", "blitz", 3100) == 2845
    # Bullet 550 -> 1060 is +510.
    assert lichess_scale("chesscom", "bullet", 300) == 810


def test_daily_uses_the_rapid_pairs() -> None:
    for rating in (700, 860, 1500, 2600):
        assert lichess_scale("chesscom", "correspondence", rating) == lichess_scale(
            "chesscom", "rapid", rating
        )


@pytest.mark.parametrize("speed", TIME_CLASSES)
def test_each_class_rises_strictly(speed: str) -> None:
    points = pairs(speed)
    assert len(points) >= 30
    for (x0, y0), (x1, y1) in pairwise(points):
        assert x1 > x0
        assert y1 > y0


def test_unknown_inputs_raise() -> None:
    with pytest.raises(ValueError, match="provider"):
        lichess_scale("fics", "blitz", 1500)
    with pytest.raises(ValueError, match="speed"):
        lichess_scale("chesscom", "classical", 1500)


def test_the_data_file_names_its_source() -> None:
    raw = json.loads(
        files("premove.sessions").joinpath("chesscom_ratings.json").read_text(encoding="utf-8")
    )
    assert raw["source"] == "ChessGoals rating comparison"
    assert raw["url"] == "https://chessgoals.com/rating-comparison/"
    assert raw["page_updated"] == "July 2026"
    assert raw["retrieved"] == "2026-12-05"
