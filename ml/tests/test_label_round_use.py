"""Tests for label round 2: findings to parse for the use test, and the use score."""

import chess

from premove_ml.label_round_use import finding_of, scores

BOARD = "r1bq1rk1/pp2bppp/2n1pn2/3p4/3P4/2NBPN2/PP3PPP/R2QK2R w KQ - 0 1"


def test_a_lever_names_its_target_square() -> None:
    f = finding_of(chess.Board(BOARD), "lever", "White lever e3-e4")
    assert f is not None and f.where == chess.E4 and f.color == chess.WHITE


def test_a_hole_names_its_square_and_other_kinds_have_no_use_rule() -> None:
    board = chess.Board(BOARD)
    f = finding_of(board, "hole", "Black hole e5")
    assert f is not None and f.where == chess.E5 and f.color == chess.BLACK
    assert finding_of(board, "diagonal", "White bishop d3 on open diagonal b1-h7") is None


def test_a_line_that_lands_on_the_hole_scores() -> None:
    board = chess.Board(BOARD)
    line = [chess.Move.from_uci("f3e5")]
    rows = [
        {"kind": "hole", "claim": "Black hole e5"},
        {"kind": "diagonal", "claim": "White bishop d3 on open diagonal b1-h7"},
    ]
    assert scores(board, [line], rows) == ["1", ""]
