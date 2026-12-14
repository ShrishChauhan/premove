"""Tests for the STS agreement check and the label sheet (G5d)."""

import csv
from pathlib import Path

import chess
import pytest

from premove_ml.audit_ui import Audit
from premove_ml.sts_agreement import (
    GATED,
    describe,
    gains,
    parse_line,
    score_audit,
    sheet_rows,
    theme_of,
    theme_rates,
    write_audit,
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


def test_gains_open_diagonal_for_sts2() -> None:
    # Bd2 adds the a5 to e1 diagonal to the open c1 to h6 one.
    board = chess.Board("6k1/pp4pp/8/8/8/8/P5PP/2B3K1 w - - 0 1")
    assert gains(board, "c1d2", "STS2")
    assert not gains(board, "g1f1", "STS2")


def test_describe_names_diagonals_and_rim_outposts() -> None:
    lines = describe(chess.Board("4k3/2p5/8/N7/1P6/8/1B6/4K3 w - - 0 1"))
    assert "White bishop b2 on open diagonal a1-h8" in lines
    assert "White outpost a5 with its knight on the rim" in lines


def test_gains_rook_on_seventh() -> None:
    board = chess.Board(SEVENTH)
    assert gains(board, "d1d7", "STS14")
    assert not gains(board, "d1d2", "STS14")


def test_gains_knight_outpost() -> None:
    # The e5 knight square: d4 pawn defends it, no Black pawn on d or f files can reach it.
    board = chess.Board("6k1/pp4pp/8/8/3P4/5N2/PP3PPP/6K1 w - - 0 1")
    assert gains(board, "f3e5", "STS3")
    assert not gains(board, "f3h4", "STS3")


def test_gains_knight_route_for_sts3() -> None:
    # e4 makes d5 an outpost. b1-c3 brings the knight one move from it.
    board = chess.Board("4k3/8/8/8/4P3/8/8/1N2K3 w - - 0 1")
    assert gains(board, "b1c3", "STS3")
    assert not gains(board, "b1d2", "STS3")


def test_gains_lever_for_sts1() -> None:
    board = chess.Board("4k3/8/8/3p4/8/4P3/8/4K3 w - - 0 1")
    assert gains(board, "e3e4", "STS1")
    assert not gains(board, "e1d2", "STS1")


KING_WALK = "8/8/8/2p5/8/8/8/K6k w - - 0 1"
"""Kings only and a Black c5 pawn. Ka2 and Kb2 bring the king nearer to b5, c5 and d5."""


def test_gains_king_route_for_sts11() -> None:
    board = chess.Board(KING_WALK)
    assert gains(board, "a1a2", "STS11")
    assert not gains(board, "a1b1", "STS11")


def test_describe_names_king_routes() -> None:
    assert "White king route a1-b2 to entry b5" in describe(chess.Board(KING_WALK))


def test_describe_names_routes_and_levers() -> None:
    lines = describe(chess.Board("4k3/8/8/3p4/8/2P1P3/1N6/4K3 w - - 0 1"))
    assert "White lever e3-e4" in lines
    assert "White knight route b2-d3 to outpost f4" in lines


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
    assert set(GATED) == {"STS2", "STS3", "STS11", "STS14"}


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


def test_audit_folder_samples_findings_per_kind(tmp_path: Path) -> None:
    fens = [SEVENTH, ROOK_OPEN]
    write_audit(fens, tmp_path, per_kind=1)
    claims = list(csv.DictReader((tmp_path / "audit-claims.csv").open(encoding="utf-8")))
    answers = list(csv.DictReader((tmp_path / "audit-completeness.csv").open(encoding="utf-8")))
    kinds = [c["kind"] for c in claims]
    assert len(kinds) == len(set(kinds))  # one per kind
    assert {a["answer_id"] for a in answers} == {"1", "2"}
    assert all(c["your_verdict"] == "" for c in claims)
    assert Audit(tmp_path).items()[0]["labels"]["claim"]
    # A second build keeps the answers already given.
    Audit(tmp_path).save(f"claim-{claims[0]['audit_id']}", "correct")
    write_audit(fens, tmp_path, per_kind=1)
    again = list(csv.DictReader((tmp_path / "audit-claims.csv").open(encoding="utf-8")))
    assert again[0]["your_verdict"] == "correct"


def test_score_audit_counts_precision_per_kind(tmp_path: Path) -> None:
    write_audit([SEVENTH, ROOK_OPEN], tmp_path, per_kind=1)
    a = Audit(tmp_path)
    for item in a.items():
        a.save(item["key"], "incorrect" if item["kind"] == "claim" else "1")
    out = score_audit(tmp_path)
    assert all(v["precision"] == 0.0 for v in out["kinds"].values())
    assert out["missed_per_position"] == 1.0
