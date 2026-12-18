"""The bishop pair and development rules on hand-built slides."""

from dataclasses import replace

import chess
import pytest

from premove_chess.slide_ideas import (
    IdeaMove,
    develops,
    give_up,
    has_pair,
    line_develops,
    slide_idea,
    wasted,
)

SPANISH = "r1bqkb1r/1ppp1ppp/p1n2n2/1B2p3/4P3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 0 5"
KEEPS = "5. Ba4 Be7 6. Re1 b5"
TRADES = "5. Bxc6 dxc6 6. d3 Bd6"


def slide(start: str, line: str, best: list[tuple[float, str]]) -> tuple[list[IdeaMove], str]:
    """The own moves and end FEN of a SAN line, with a drop and an engine line per own move."""
    board, moves = chess.Board(start), []
    for i, san in enumerate(line.split()):
        move = board.parse_san(san)
        if i % 2 == 0:
            drop, pv = best[i // 2]
            moves.append(IdeaMove(board.fen(), move.uci(), drop, ucis(board, pv)))
        board.push(move)
    return moves, board.fen()


def ucis(board: chess.Board, line: str) -> tuple[str, ...]:
    at = board.copy(stack=False)
    return tuple(at.push_san(t).uci() for t in line.split() if not t.endswith("."))


def spanish(drop: float, best: str = KEEPS) -> tuple[list[IdeaMove], str]:
    return slide(SPANISH, "Bxc6 dxc6 d3 Bd6", [(drop, best), (0.0, "6. d3 Bd6")])


def test_pair_needs_both_square_colors() -> None:
    assert has_pair(chess.Board(), chess.WHITE)
    # c1 and e3 are both dark.
    assert not has_pair(chess.Board("4k3/8/8/8/8/4B3/8/2B1K3 w - - 0 1"), chess.WHITE)


def test_give_up_finds_the_trade() -> None:
    moves, end = spanish(5)
    assert give_up(moves, end) == 0
    assert give_up(moves, SPANISH) is None


@pytest.mark.parametrize(
    ("drop", "best", "idea"), [(5.0, KEEPS, "pair"), (5.0, TRADES, None), (2.0, KEEPS, None)]
)
def test_the_pair_rule(drop: float, best: str, idea: str | None) -> None:
    assert slide_idea(*spanish(drop, best)) == idea


def test_an_even_bishop_trade_names_nothing() -> None:
    moves, end = spanish(5)
    board = chess.Board(end)
    board.remove_piece_at(chess.C8)
    assert slide_idea(moves, board.fen()) is None


def test_only_the_first_four_plies_of_a_line_count() -> None:
    moves, end = spanish(5, f"{KEEPS} 7. Bxb5 axb5")
    assert len(moves[0].line) == 6
    assert slide_idea(moves, end) == "pair"
    assert not line_develops(chess.STARTING_FEN, ("e2e4", "e7e5", "d2d4", "d7d5", "g1f3"))


def test_castling_and_first_minor_moves_develop() -> None:
    board = chess.Board()
    assert develops(board, board.parse_san("Nf3"))
    assert not develops(board, board.parse_san("e4"))
    castle = chess.Board(SPANISH.replace("RNBQ1RK1 w kq", "RNBQK2R w KQkq"))
    assert develops(castle, castle.parse_san("O-O"))
    # The reply develops, not the mover.
    assert not line_develops(chess.STARTING_FEN, ("e2e4", "g8f6", "e4e5"))


LAZY = "a3 Nf6 h3 Nc6 c3 e5"
COSTLY = [(4.0, "1. Nf3 d5"), (4.0, "2. Nf3 d5"), (0.0, "3. e4 e5")]


def test_the_development_rule() -> None:
    moves, end = slide(chess.STARTING_FEN, LAZY, COSTLY)
    assert wasted(moves) == 2
    assert slide_idea(moves, end) == "development"
    # One costly idle move is not enough.
    assert slide_idea([replace(moves[0], drop=1.0), *moves[1:]], end) is None
    # Idle moves by a side that is not behind name nothing.
    level = "a3 a6 h3 h6 c3 c6"
    assert slide_idea(*slide(chess.STARTING_FEN, level, COSTLY)) is None


def test_missing_moves_and_lines_name_nothing() -> None:
    moves, end = spanish(5)
    assert slide_idea([], end) is None
    assert slide_idea([replace(m, line=()) for m in moves], end) is None
