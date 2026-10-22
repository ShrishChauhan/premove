from dataclasses import dataclass
from typing import Any

import pytest
from fixture_data import names, read_cases

from premove_chess import Color, center, hanging_pieces, hangs_piece, missed_capture, split_obvious

CENTER = read_cases("board-tags.json", "center")
HANGING_PIECES = read_cases("board-tags.json", "hangingPieces")
HANGS_PIECE = read_cases("board-tags.json", "hangsPiece")
MISSED_CAPTURE = read_cases("board-tags.json", "missedCapture")
SPLIT_OBVIOUS = read_cases("board-tags.json", "splitObvious")


@dataclass(frozen=True)
class Previous:
    uci: str
    san: str


@pytest.mark.parametrize("case", CENTER, ids=names(CENTER))
def test_center(case: dict[str, Any]) -> None:
    assert center(case["fen"]) == case["expected"]


@pytest.mark.parametrize("case", HANGING_PIECES, ids=names(HANGING_PIECES))
def test_hanging_pieces(case: dict[str, Any]) -> None:
    color: Color = "white" if case["color"] == "w" else "black"
    assert hanging_pieces(case["fen"], color) == case["expected"]


@pytest.mark.parametrize("case", HANGS_PIECE, ids=names(HANGS_PIECE))
def test_hangs_piece(case: dict[str, Any]) -> None:
    assert hangs_piece(case["fenAfter"]) == case["expected"]


@pytest.mark.parametrize("case", MISSED_CAPTURE, ids=names(MISSED_CAPTURE))
def test_missed_capture(case: dict[str, Any]) -> None:
    played, best = case["playedUci"], case["bestUci"]
    assert missed_capture(case["fenBefore"], played, best) == case["expected"]


@pytest.mark.parametrize("case", SPLIT_OBVIOUS, ids=names(SPLIT_OBVIOUS))
def test_split_obvious(case: dict[str, Any]) -> None:
    raw = case.get("previous")
    previous = Previous(raw["uci"], raw["san"]) if raw else None
    result = split_obvious(case.get("position"), case["fenBefore"], case["bestUci"], previous)
    assert result == case.get("expected")
