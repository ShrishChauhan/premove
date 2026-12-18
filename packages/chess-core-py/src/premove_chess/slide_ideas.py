"""Ideas the coach may name on a slow slide. Each one passed a blind trust check (c12).

- pair: the mover gave up the bishop pair. That move cost points, the engine's line kept the
  pair, and the opponent ends with more bishops.
- development: the mover fell behind. Two or more costly moves did not develop when the
  engine's line did, and the mover ends behind with two or more pieces at home.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import chess

from premove_chess.plan_terms import undeveloped

type SlideIdea = Literal["pair", "development"]

COST = 3.0
"""Win-chance points a move must cost to count against the mover."""
WASTED = 2
"""Costly moves that did not develop, at least, to name development."""
HOME = 2
"""Knights and bishops still at home at the end, at least, to name development."""
LINE_PLIES = 4
"""Plies of the engine's line that count. The trust check read lines of this length."""


@dataclass(frozen=True)
class IdeaMove:
    """One own move of a slide: the FEN before it, the move, its drop, the engine's line."""

    fen: str
    uci: str
    drop: float
    line: tuple[str, ...]


def has_pair(board: chess.Board, color: chess.Color) -> bool:
    """Bishops on both square colors."""
    bishops = board.pieces(chess.BISHOP, color)
    return bool(bishops & chess.BB_LIGHT_SQUARES) and bool(bishops & chess.BB_DARK_SQUARES)


def give_up(moves: Sequence[IdeaMove], end_fen: str) -> int | None:
    """The index of the own move that gave up the pair for good. None when none did."""
    mover = chess.Board(moves[0].fen).turn
    if has_pair(chess.Board(end_fen), mover):
        return None
    held = [i for i, m in enumerate(moves) if has_pair(chess.Board(m.fen), mover)]
    return held[-1] if held else None


def gave_up_pair(moves: Sequence[IdeaMove], end_fen: str) -> bool:
    """The bishop pair rule."""
    index = give_up(moves, end_fen)
    if index is None or moves[index].drop < COST or not moves[index].line:
        return False
    kept, end = chess.Board(moves[index].fen), chess.Board(end_fen)
    mover = kept.turn
    for uci in moves[index].line[:LINE_PLIES]:
        kept.push_uci(uci)
    own, other = (len(end.pieces(chess.BISHOP, c)) for c in (mover, not mover))
    return has_pair(kept, mover) and own < other


def develops(board: chess.Board, move: chess.Move) -> bool:
    """A knight or bishop leaves home, or the king castles."""
    if board.is_castling(move):
        return True
    after = board.copy(stack=False)
    after.push(move)
    return undeveloped(after, board.turn) < undeveloped(board, board.turn)


def line_develops(fen: str, line: Sequence[str]) -> bool:
    """The side to move develops within the first `LINE_PLIES` plies of the line."""
    board = chess.Board(fen)
    mover = board.turn
    for uci in line[:LINE_PLIES]:
        move = board.parse_uci(uci)
        if board.turn == mover and develops(board, move):
            return True
        board.push(move)
    return False


def wasted(moves: Sequence[IdeaMove]) -> int:
    """Own moves that cost `COST` or more and did not develop when the engine's line did."""
    count = 0
    for m in moves:
        board = chess.Board(m.fen)
        idle = m.drop >= COST and not develops(board, board.parse_uci(m.uci))
        count += idle and line_develops(m.fen, m.line)
    return count


def home_lag(fen: str, color: chess.Color) -> int:
    """Knights and bishops at home, the color's minus the opponent's."""
    board = chess.Board(fen)
    return undeveloped(board, color) - undeveloped(board, not color)


def fell_behind(moves: Sequence[IdeaMove], end_fen: str) -> bool:
    """The development rule."""
    mover = chess.Board(moves[0].fen).turn
    after = home_lag(end_fen, mover)
    return (
        undeveloped(chess.Board(end_fen), mover) >= HOME
        and after >= max(1, home_lag(moves[0].fen, mover))
        and wasted(moves) >= WASTED
    )


def slide_idea(moves: Sequence[IdeaMove], end_fen: str) -> SlideIdea | None:
    """The idea to name on a slide, the rarer one first. None when no rule holds.

    Args:
        moves: The slide's own moves in order.
        end_fen: The position before the own move after the slide.
    """
    if not moves:
        return None
    if gave_up_pair(moves, end_fen):
        return "pair"
    return "development" if fell_behind(moves, end_fen) else None
