"""Similarity keys on hand-built positions (G7). The solver is the side to move."""

import chess
import pytest

from premove_chess.similarity import (
    Keys,
    board_phase,
    material_signature,
    motif_set,
    puzzle_keys,
    similarity_keys,
)
from premove_chess.themes import puzzle_start

START = chess.STARTING_FEN
FORK = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"
# White holds an isolated d4 pawn. Queens on, so the class applies.
IQP = "3qk3/pp3ppp/4p3/8/3P4/8/PP3PPP/3QK3 w - - 0 1"


def test_material_counts_queens_rooks_and_minors_with_the_solver_first() -> None:
    board = chess.Board("r3k1n1/8/8/8/8/8/8/1Q2KB1R b - - 0 30")
    assert material_signature(board, chess.BLACK) == "RMvQRM"
    assert material_signature(board, chess.WHITE) == "QRMvRM"


def test_material_of_the_start_position() -> None:
    assert material_signature(chess.Board(START), chess.WHITE) == "QRRMMMMvQRRMMMM"


def test_material_of_bare_kings_and_pawns() -> None:
    assert material_signature(chess.Board("4k3/p7/8/8/8/8/P7/4K3 w - - 0 50"), chess.WHITE) == "v"


@pytest.mark.parametrize(
    ("fen", "phase"),
    [
        (START, "opening"),
        # Move 12 is the last opening move.
        ("r1bqkbnr/pppppppp/2n5/8/8/2N5/PPPPPPPP/R1BQKBNR w KQkq - 4 12", "opening"),
        ("r1bqkbnr/pppppppp/2n5/8/8/2N5/PPPPPPPP/R1BQKBNR w KQkq - 4 13", "middlegame"),
        # Six pieces in all is an endgame, even early.
        ("r1b1k2r/pppp1ppp/8/8/8/8/PPPP1PPP/R1B1K2R w KQkq - 0 9", "endgame"),
        ("r1b1k2r/pppp1ppp/2n5/8/8/8/PPPP1PPP/R1B1K2R w KQkq - 0 30", "middlegame"),
        (IQP, "endgame"),
    ],
)
def test_phase_from_pieces_and_move_number(fen: str, phase: str) -> None:
    assert board_phase(chess.Board(fen)) == phase


def test_keys_of_a_knight_fork() -> None:
    keys = similarity_keys(chess.Board(FORK), ["b5c7", "e8e7", "c7a8"])
    assert keys == Keys(themes=("fork",), structures=(), material="MvR", phase="endgame")


def test_structures_name_the_holder_from_the_solver_side() -> None:
    white = similarity_keys(chess.Board(IQP), [])
    assert white.structures == ("iqp:own",)
    black = chess.Board(IQP)
    black.turn = chess.BLACK
    assert similarity_keys(black, []).structures == ("iqp:enemy",)


def test_themes_are_sorted() -> None:
    # Rook mate on the back rank: three themes.
    keys = similarity_keys(chess.Board("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"), ["a1a8"])
    assert keys.themes == ("backRankMate", "mateIn1")


def test_a_quiet_line_has_no_theme() -> None:
    assert similarity_keys(chess.Board(START), ["e2e4"]).themes == ()


def test_mirrored_board_gives_the_same_keys() -> None:
    board = chess.Board(FORK)
    mirrored = board.mirror()
    line = ["b5c7", "e8e7", "c7a8"]
    flipped = [
        chess.square_name(chess.square_mirror(chess.parse_square(m[:2])))
        + chess.square_name(chess.square_mirror(chess.parse_square(m[2:4])))
        for m in line
    ]
    assert similarity_keys(mirrored, flipped) == similarity_keys(board, line)


def test_puzzle_keys_play_the_opponent_move_first() -> None:
    # Moves[0] is Black's queen move. White, the solver, then forks king and rook.
    fen = "r3k3/8/8/1N6/8/8/7q/4K3 b - - 0 1"
    moves = "h2h3 b5c7 e8e7 c7a8"
    board, line = puzzle_start(fen, moves)
    assert puzzle_keys(fen, moves) == similarity_keys(board, line)
    assert puzzle_keys(fen, moves).themes == ("fork",)


def test_an_illegal_line_raises() -> None:
    with pytest.raises(ValueError, match="illegal move"):
        similarity_keys(chess.Board(START), ["e2e5"])


def test_motif_set_keeps_motifs_and_drops_generic_themes() -> None:
    themes = ["fork", "short", "mateIn2", "crushing", "deflection", "middlegame", "master"]
    assert motif_set(themes) == {"fork", "deflection"}
