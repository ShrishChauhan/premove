"""Moves that avoid an even trade (register of dropped rules, c22).

A first rule from the trade family was right on 15% of the moves it named and was closed. This one
looks only at the man that moves: an enemy man of equal worth could take it, and after the move
none can.
"""

import chess

from premove_chess.trades import TRADE_VALUES


def _worth(board: chess.Board, square: chess.Square) -> int:
    return TRADE_VALUES[board.piece_type_at(square) or chess.PAWN]


def _takers(board: chess.Board, square: chess.Square) -> list[chess.Square]:
    """Squares of the men of the side to move that can legally take on `square`."""
    return [m.from_square for m in board.generate_legal_moves(to_mask=chess.BB_SQUARES[square])]


def avoided_trade(board: chess.Board, move: chess.Move) -> tuple[chess.Square, chess.Square] | None:
    """The man that moves away and the enemy man it could have been traded for.

    The man must be guarded, or the enemy would win it. No cheaper enemy man may attack it.

    Returns:
        The square the man left and the square of the enemy man. None when no even trade was
        on offer, when one is still on offer after the move, or when the side to move is in check.
    """
    start, us = move.from_square, board.turn
    if board.piece_type_at(start) in (chess.PAWN, chess.KING):
        return None
    if board.is_capture(move) or board.is_check() or not board.is_attacked_by(us, start):
        return None
    worth = _worth(board, start)
    before = board.copy(stack=False)
    before.push(chess.Move.null())
    takers = _takers(before, start)
    equal = [s for s in takers if _worth(before, s) == worth]
    if not equal or any(_worth(before, s) < worth for s in takers):
        return None
    after = board.copy(stack=False)
    after.push(move)
    if any(_worth(after, s) == worth for s in _takers(after, move.to_square)):
        return None
    return start, equal[0]
