"""Tests for tablebase outcomes."""

import chess

from premove_chess.tablebase import DictTablebase, flip, in_range, outcome, probe

KPK = "8/8/8/8/8/4k3/4P3/4K3 w - - 0 1"


def test_categories_map_to_game_outcomes() -> None:
    assert [outcome(c) for c in ("win", "loss", "draw")] == ["win", "loss", "draw"]
    assert outcome("cursed-win") == "draw"
    assert outcome("blessed-loss") == "draw"
    assert outcome("maybe-win") is None
    assert outcome("unknown") is None


def test_range_needs_few_pieces_and_no_castling() -> None:
    assert in_range(chess.Board(KPK))
    assert not in_range(chess.Board())
    assert not in_range(chess.Board("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1"))
    assert in_range(chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1"))


def test_probe_skips_positions_out_of_range() -> None:
    table = DictTablebase({KPK: "draw", chess.STARTING_FEN: "draw"})
    assert probe(table, chess.Board(KPK)) == "draw"
    assert probe(table, chess.Board()) is None
    assert probe(None, chess.Board(KPK)) is None
    assert probe(DictTablebase({}), chess.Board(KPK)) is None


def test_flip() -> None:
    assert [flip("win"), flip("loss"), flip("draw")] == ["loss", "win", "draw"]
