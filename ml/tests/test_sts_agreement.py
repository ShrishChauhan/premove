"""Tests for the STS agreement check and the label sheet (G5d)."""

import chess
import pytest

from premove_ml.sts_agreement import (
    GATED,
    describe,
    gains,
    parse_line,
    sheet_rows,
    theme_of,
    theme_rates,
)

LINE = (
    '1kr5/3n4/q3p2p/p2n2p1/PppB1P2/5BP1/1P2Q2P/3R2K1 w - - bm f5; id "STS(v1.0) Undermine.001"; '
    'c0 "f5=100, Bf2=46"; c7 "f5 Bf2"; c8 "100 46"; c9 "f4f5 d4f2"; Ae "Stockish 15";'
)

ROOK_OPEN = "6k1/pp4pp/8/8/8/8/PP4PP/R5K1 w - - 0 1"
"""a1 rook. Rd1 reaches the open d-file. Ra1 is on a file with its own pawn."""
SEVENTH = "6k1/pp3ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
"""Rd1-d7 puts the rook on the 7th, with Black pawns there."""


def test_parse_line() -> None:
    p = parse_line(LINE)
    assert p.theme == "STS1"
    assert p.moves == ("f4f5", "d4f2")
    assert p.points == (100, 46)
    assert p.best == "f4f5"
    assert chess.Board(p.fen).turn == chess.WHITE


def test_theme_of_reads_the_suite_number() -> None:
    assert theme_of("STS(v2.2) Open Files and Diagonals.004") == "STS2"
    assert theme_of("STS(v14.0) 7th Rank.010") == "STS14"
    with pytest.raises(ValueError):
        theme_of("WAC.001")


def test_gains_rook_on_open_file() -> None:
    board = chess.Board(ROOK_OPEN)
    assert gains(board, "a1d1", "STS2")
    assert not gains(board, "g1f1", "STS2")


def test_gains_rook_on_seventh() -> None:
    board = chess.Board(SEVENTH)
    assert gains(board, "d1d7", "STS14")
    assert not gains(board, "d1d2", "STS14")


def test_gains_knight_outpost() -> None:
    # The e5 knight square: d4 pawn defends it, no Black pawn on d or f files can reach it.
    board = chess.Board("6k1/pp4pp/8/8/3P4/5N2/PP3PPP/6K1 w - - 0 1")
    assert gains(board, "f3e5", "STS3")
    assert not gains(board, "f3h4", "STS3")


def test_theme_rates_and_lift() -> None:
    rows = [
        {"theme": "STS2", "best": True, "others": 0.1},
        {"theme": "STS2", "best": False, "others": 0.1},
    ]
    out = theme_rates(rows)
    assert out["STS2"]["positions"] == 2
    assert out["STS2"]["best_rate"] == 0.5
    assert out["STS2"]["other_rate"] == pytest.approx(0.1)
    assert out["STS2"]["lift"] == pytest.approx(5.0)
    assert set(GATED) == {"STS2", "STS3", "STS14"}


def test_describe_names_findings_in_words() -> None:
    lines = describe(chess.Board(SEVENTH))
    assert any("open file" in s for s in lines) or any("half-open" in s for s in lines)
    assert all(isinstance(s, str) for s in lines)


def test_sheet_has_one_row_per_position() -> None:
    rows = sheet_rows([SEVENTH, ROOK_OPEN])
    assert [r["position"] for r in rows] == ["1", "2"]
    assert rows[0]["findings"].startswith("1. ")
    assert rows[0]["board"].endswith("_w")
    assert rows[0]["wrong findings (numbers)"] == ""
