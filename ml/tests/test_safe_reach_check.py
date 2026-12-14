"""Tests for the safe reach checks: routes and the boards the engine compares (G5i)."""

import chess

from premove_ml.safe_reach_check import boards, route

STOP = "4k3/8/8/5p2/4n3/8/8/1N2K3 w - - 0 1"
ROOK = "k7/8/8/4n3/8/7R/8/K7 w - - 0 1"


def test_a_safe_route_avoids_a_stop_the_enemy_takes() -> None:
    board, d5 = chess.Board(STOP), chess.BB_SQUARES[chess.D5]
    assert route(board, chess.B1, d5, safe=False) == [
        chess.Move.from_uci(m) for m in ("b1c3", "c3d5")
    ]
    assert route(board, chess.B1, d5, safe=True) == []


def test_a_safe_route_to_a_file_skips_the_square_a_knight_hits() -> None:
    board, d_file = chess.Board(ROOK), chess.BB_FILES[3]
    assert route(board, chess.H3, d_file, safe=False) == [chess.Move.from_uci("h3d3")]
    moves = route(board, chess.H3, d_file, safe=True)
    assert moves is not None and len(moves) == 2 and moves[-1].to_square != chess.D3


def test_the_opponent_passes_and_is_to_move_at_both_ends() -> None:
    board = chess.Board(ROOK)
    moves = [chess.Move.from_uci("h3h1"), chess.Move.from_uci("h1d1")]
    pair = boards(board, chess.WHITE, moves)
    assert pair is not None
    start, end = pair
    assert start.turn == end.turn == chess.BLACK
    assert end.piece_at(chess.D1) == chess.Piece(chess.ROOK, chess.WHITE)
    assert boards(chess.Board(STOP), chess.WHITE, [chess.Move.from_uci("b1d5")]) is None
