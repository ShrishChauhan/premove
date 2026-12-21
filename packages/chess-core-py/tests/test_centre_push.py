"""Tests for moves that make our centre pawn push safe, or make theirs lose material."""

import chess

from premove_chess.centre_push import centre_push, stopped_push
from premove_chess.stops import Search

HOME = "rnbqkbnr/pp1ppppp/8/2p5/8/5N2/PPPPPPPP/RNBQKB1R"
READY = f"{HOME} w KQkq - 0 1"
"""White wants d4 or e4. Nf3 already guards d4, so e3 changes nothing there."""
E4 = "rnbqkb1r/pppppppp/5n2/8/8/5N2/PPPPPPPP/RNBQKB1R w KQkq - 0 1"
"""e4 now loses the pawn to Nxe4. After Nc3 or d3 the knight can be taken back."""


def engine(lost: set[str], cost: float = 20.0, safe: float = 0.0) -> Search:
    """White's win chance. A pawn lost in `lost` costs its owner, and the answer takes it."""

    def run(board: chess.Board) -> tuple[float, list[str]]:
        placed = board.board_fen()
        if placed in lost:
            takes = [m.uci() for m in board.legal_moves if board.is_capture(m)]
            return (50.0 + cost if board.turn == chess.WHITE else 50.0 - cost), takes[:1]
        return 50.0 - (safe if board.piece_at(chess.E4) else 0.0), []

    return run


def placed_after(fen: str, *moves: str) -> str:
    board = chess.Board(fen)
    for san in moves:
        board.push(chess.Move.null()) if san == "--" else board.push_san(san)
    return board.board_fen()


def test_a_guard_makes_the_push_safe() -> None:
    board = chess.Board(E4)
    good = engine({placed_after(E4, "e4")})
    found = centre_push(board, board.parse_san("Nc3"), [good, good])
    assert found == "e4"


def test_the_push_must_cost_before_at_every_depth() -> None:
    board = chess.Board(E4)
    move, lost = board.parse_san("Nc3"), {placed_after(E4, "e4")}
    assert centre_push(board, move, [engine(lost), engine(lost, 3.0)]) is None
    assert centre_push(board, move, []) is None


def test_the_push_must_be_safe_afterwards() -> None:
    board = chess.Board(E4)
    risky = engine({placed_after(E4, "e4")}, safe=9.0)
    assert centre_push(board, board.parse_san("Nc3"), [risky]) is None


def test_the_answer_must_take_the_pawn() -> None:
    board = chess.Board(E4)

    def elsewhere(position: chess.Board) -> tuple[float, list[str]]:
        lost = position.board_fen() == placed_after(E4, "e4")
        return (30.0, ["a7a6"]) if lost else (50.0, [])

    assert centre_push(board, board.parse_san("Nc3"), [elsewhere]) is None


def test_an_unrelated_move_prepares_nothing() -> None:
    board = chess.Board(E4)
    assert centre_push(board, board.parse_san("a3"), [engine({placed_after(E4, "e4")})]) is None
    ready = chess.Board(READY)
    assert centre_push(ready, ready.parse_san("a3"), [engine(set())]) is None


def test_the_rule_is_silent_late_and_in_check() -> None:
    late = chess.Board("4k3/8/5n2/8/8/8/4P3/1N2K3 w - - 0 1")
    assert centre_push(late, late.parse_san("Nc3"), [engine(set())]) is None
    check = chess.Board("rnb1kbnr/pppp1ppp/8/8/7q/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 1")
    assert centre_push(check, check.parse_san("g3"), [engine(set())]) is None


def their_push(spent: float = 0.0, lost: float = 20.0) -> Search:
    """White's win chance when Black plays e5: `spent` for Black before Nf3, `lost` after it."""

    def run(board: chess.Board) -> tuple[float, list[str]]:
        if not board.piece_at(chess.E5):
            return 50.0, []
        return (50.0 + lost, ["f3e5"]) if board.piece_at(chess.F3) else (50.0 + spent, [])

    return run


def test_a_knight_move_stops_their_push() -> None:
    board = chess.Board()
    knight = board.parse_san("Nf3")
    assert stopped_push(board, knight, [their_push(), their_push()]) == "e5"
    assert stopped_push(board, knight, []) is None
    assert stopped_push(board, board.parse_san("Nc3"), [their_push()]) is None


def test_their_push_must_be_sound_before_and_costly_after() -> None:
    board = chess.Board()
    knight = board.parse_san("Nf3")
    assert stopped_push(board, knight, [their_push(), their_push(spent=3.0)]) is None
    assert stopped_push(board, knight, [their_push(), their_push(lost=5.0)]) is None
