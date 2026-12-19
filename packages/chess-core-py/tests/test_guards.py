"""Tests for moves that defend a piece or pawn."""

import chess
import pytest

from premove_chess.guards import guarded, proven

# The knight on c6 attacks e5, and nothing guards it.
LOOSE = "4k3/8/2n5/4P3/8/8/8/4KBNR w - - 0 1"


def names(fen: str, uci: str) -> list[str]:
    found = guarded(chess.Board(fen), chess.Move.from_uci(uci))
    return [chess.square_name(s) for s in found]


@pytest.mark.parametrize(
    ("fen", "uci", "found"),
    [
        (LOOSE, "g1f3", ["e5"]),
        (LOOSE, "f1b5", []),
        (LOOSE, "e1e2", []),
        # Nobody attacks the pawn.
        ("4k3/8/8/4P3/8/8/8/4KBNR w - - 0 1", "g1f3", []),
        # A pawn guards it already, one attacker.
        ("4k3/8/2n5/4P3/5P2/8/8/4KBNR w - - 0 1", "g1f3", []),
        # A king move never counts.
        ("4k3/8/2n5/4P3/8/4K3/8/8 w - - 0 1", "e3e4", []),
        # The bishop cuts the rook's file. It blocks and does not defend.
        ("3rk3/8/8/8/8/2B5/8/3QK3 w - - 0 1", "c3d2", []),
        # Black to move: the queen guards the pawn on e5.
        ("3qk3/8/8/4p3/8/5N2/8/4K3 b - - 0 1", "d8e7", ["e5"]),
    ],
)
def test_guarded(fen: str, uci: str, found: list[str]) -> None:
    assert names(fen, uci) == found


def test_a_capture_or_check_is_not_a_defending_move() -> None:
    assert names("4k3/8/2n5/4P3/8/6p1/8/4KBNR w - - 0 1", "h1h8") == []
    assert names("4k3/8/2n5/4P3/8/5p2/8/4KBNR w - - 0 1", "g1f3") == []


@pytest.mark.parametrize(
    ("base", "free", "kept", "ok"),
    [(40.0, 55.0, 41.0, True), (40.0, 44.0, 30.0, False), (40.0, 55.0, 50.0, False)],
)
def test_the_engine_proves_the_threat_and_the_defence(
    base: float, free: float, kept: float, ok: bool
) -> None:
    board, move = chess.Board(LOOSE), chess.Move.from_uci("g1f3")

    def chance(position: chess.Board) -> float:
        if position == board:
            return base
        return kept if position.piece_at(chess.F3) else free

    assert proven(board, move, chess.E5, chance) is ok


def test_no_proof_without_a_capture() -> None:
    board = chess.Board("4k3/8/8/4P3/8/8/8/4KBNR w - - 0 1")
    assert not proven(board, chess.Move.from_uci("g1f3"), chess.E5, lambda _: 40.0)
