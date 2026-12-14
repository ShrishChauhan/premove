"""Tests for the concept use test (G5j): use rules, weighted score, controls, center, rank."""

import chess
import pytest

from premove_ml.concept_relevance import Finding, detected, present
from premove_ml.concept_use import beneficiary, center, control_rank, controls, use_score, uses

START = chess.STARTING_FEN
MIDDLEGAMES = [
    "r1bq1rk1/pp2bppp/2p2n2/3p4/3P4/2NBPN2/PP3PPP/R2QK2R w KQ - 0 1",
    "rnq2rk1/2pbb1pp/p2p2n1/1P1Pp3/4Pp2/1BNQ1N2/1PPB1PPP/R4RK1 w - - 1 14",
    "3r2k1/pp3ppp/2n5/2Np4/3P4/6P1/PP3P1P/2R3K1 w - - 0 25",
]
W, B = chess.WHITE, chess.BLACK


def line(board: chess.Board, sans: str) -> list[chess.Move]:
    """Moves from SAN text, played from `board`."""
    b = board.copy()
    return [b.push_san(s) for s in sans.split()]


@pytest.mark.parametrize(
    ("kind", "color", "side"),
    [
        ("hole", W, B),
        ("outpost", W, W),
        ("open_file", W, None),
        ("half_open_file", B, B),
        ("isolated", W, B),
        ("backward", B, W),
        ("lever", B, B),
    ],
)
def test_beneficiary(kind: str, color: chess.Color, side: chess.Color | None) -> None:
    assert beneficiary(Finding(kind, color, 0)) == side


def test_hole_and_outpost_need_a_piece_of_the_benefiting_side() -> None:
    board = chess.Board(START)
    moves = line(board, "Nc3 a6 Nd5")
    assert uses(board, moves, Finding("hole", B, chess.D5))
    assert uses(board, moves, Finding("outpost", W, chess.D5))
    assert not uses(board, moves, Finding("hole", W, chess.D5))
    pawn = line(board, "e4 a6 e5")
    assert not uses(board, pawn, Finding("hole", B, chess.E5))


def test_line_is_read_for_ten_plies() -> None:
    board = chess.Board(START)
    moves = line(board, "Nf3 Nf6 Ng1 Ng8 Nf3 Nf6 Ng1 Ng8 Nc3 Nf6 Nd5")
    f = Finding("outpost", W, chess.D5)
    assert not uses(board, moves, f)
    assert uses(board, moves, f, plies=11)


def test_files_need_a_rook_or_queen() -> None:
    board = chess.Board("r3k3/8/8/8/8/8/8/R3K3 b - - 0 1")
    rook = line(board, "Rd8")
    assert uses(board, rook, Finding("open_file", W, 3))
    assert not uses(board, rook, Finding("half_open_file", W, 3))
    assert uses(board, rook, Finding("half_open_file", B, 3))
    king = line(board, "Kd8")
    assert not uses(board, king, Finding("open_file", W, 3))


def test_weak_pawn_attacked_taken_or_blocked_by_the_other_side() -> None:
    f = Finding("isolated", W, chess.D4)
    attack = chess.Board("4k3/8/8/8/3P4/8/8/2n1K3 b - - 0 1")
    assert uses(attack, line(attack, "Nb3"), f)
    block = chess.Board("4k3/8/5n2/8/3P4/8/8/4K3 b - - 0 1")
    assert uses(block, line(block, "Nd5"), f)
    take = chess.Board("4k3/8/8/8/3P4/1n6/8/4K3 b - - 0 1")
    assert uses(take, line(take, "Nxd4"), f)
    own = chess.Board("4k3/8/8/8/3P4/8/8/2N1K3 w - - 0 1")
    assert not uses(own, line(own, "Nb3"), f)
    left = chess.Board("4k3/8/8/8/3P4/8/8/2n1K3 w - - 0 1")
    assert not uses(left, line(left, "d5 Nb3"), f)


def test_lever_is_used_when_its_push_is_played() -> None:
    board = chess.Board("4k3/8/8/3p4/8/8/4P3/4K3 w - - 0 1")
    f = Finding("lever", W, chess.E4)
    assert uses(board, line(board, "e4"), f)
    assert uses(board, line(board, "e3 Ke7 e4"), f)
    assert not uses(board, line(board, "Kd2 Ke7 Ke3"), f)


def test_use_score_weights_lines_by_order() -> None:
    board = chess.Board(START)
    f = Finding("outpost", W, chess.D5)
    hit, miss = line(board, "Nc3 a6 Nd5"), line(board, "a3 a6")
    assert use_score(board, [miss, hit, miss], f) == pytest.approx(2 / 6)
    assert use_score(board, [hit, miss], f) == pytest.approx(3 / 5)
    assert use_score(board, [], f) == 0.0


def test_controls_are_far_valid_and_keep_the_finding() -> None:
    seen = 0
    for fen in MIDDLEGAMES:
        board = chess.Board(fen)
        for f in detected(board):
            made = controls(board, f, 4)
            assert len(made) <= 4
            files = []
            for out in made:
                assert out.is_valid()
                assert len(out.piece_map()) == len(board.piece_map()) + 1
                assert present(out, f)
                (square,) = set(out.piece_map()) - set(board.piece_map())
                files.append(chess.square_file(square))
            assert len(set(files)) == len(files)
            target = f.where if f.kind.endswith("file") else chess.square_file(f.where)
            assert all(abs(x - target) >= 2 for x in files)
            seen += len(made)
    assert seen > 0


def test_control_rank_counts_smaller_changes_ties_half() -> None:
    assert control_rank(10, [5, 10, 20, 0]) == pytest.approx(2.5 / 4)
    assert control_rank(30, [5, 10]) == 1.0


def test_center_squares_and_files() -> None:
    assert center(Finding("hole", B, chess.D5)) == 1
    assert center(Finding("outpost", W, chess.C3)) == 1
    assert center(Finding("hole", B, chess.A3)) == 0
    assert center(Finding("isolated", W, chess.D2)) == 0
    assert center(Finding("open_file", W, 2)) == 1
    assert center(Finding("half_open_file", W, 0)) == 0
