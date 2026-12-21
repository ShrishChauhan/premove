"""Even piece trades a move makes or newly offers, and the bishop pair (c16f).

On study moves of authors kept back for the test, `trades` fires on 27% of the moves whose comment
names a trade and on 5% of the others. `pair_change` fires on 20% and 3%. Both state board facts.
Neither says why the trade is good.
"""

from dataclasses import dataclass
from typing import Literal

import chess

from premove_chess.relations import win

TRADE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 99,
}
"""A bishop and a knight count as an even trade."""


@dataclass(frozen=True)
class Trade:
    """One even trade: our man for theirs on a square."""

    kind: Literal["takes", "offers", "challenges"]
    ours: chess.PieceType
    theirs: chess.PieceType
    square: chess.Square


PairChange = Literal["takes_their_pair", "gives_our_pair", "only_we_have_pair"]


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _even(board: chess.Board, move: chess.Move) -> tuple[chess.PieceType, chess.PieceType] | None:
    """The men an even capture trades (the mover's, the other side's), if it can be retaken."""
    if not board.is_capture(move) or move.promotion:
        return None
    taker = board.piece_type_at(move.from_square) or chess.PAWN
    taken = board.piece_type_at(move.to_square) or chess.PAWN
    if TRADE_VALUES[taker] != TRADE_VALUES[taken]:
        return None
    replies = _pushed(board, move).legal_moves
    return (taker, taken) if any(r.to_square == move.to_square for r in replies) else None


def _open_trades(
    board: chess.Board,
) -> dict[tuple[chess.Square, chess.Square], tuple[chess.PieceType, chess.PieceType]]:
    """Every even trade the side to move can start, by the squares of the capture."""
    return {
        (move.from_square, move.to_square): men
        for move in board.legal_moves
        if (men := _even(board, move))
    }


def trades(board: chess.Board, move: chess.Move) -> list[Trade]:
    """Even trades of pieces, not pawns, that the move makes or newly makes possible.

    - takes: the move captures a man of equal value and can be retaken.
    - offers: a man of equal value can now take the moved man, at no loss for the mover.
    - challenges: the moved man can now take a defended man of its own kind.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
    """
    start, target = move.from_square, move.to_square
    men = _even(board, move)
    if men:
        return [Trade("takes", *men, target)] if men[0] != chess.PAWN else []
    if board.is_capture(move):
        return []
    found = []
    after = _pushed(board, move)
    before: set[tuple[chess.Square, chess.Square]] = set()
    if not board.is_check():
        before = set(_open_trades(_pushed(board, chess.Move.null())))
    if win(after, target) <= 0:
        found += [
            Trade("offers", ours, theirs, target)
            for (taker, square), (theirs, ours) in _open_trades(after).items()
            if square == target and ours != chess.PAWN and (taker, start) not in before
        ]
    if not after.is_check():
        free = _pushed(after, chess.Move.null())
        mine = _open_trades(board)
        found += [
            Trade("challenges", ours, theirs, square)
            for (taker, square), (ours, theirs) in _open_trades(free).items()
            if taker == target
            and ours == theirs != chess.PAWN
            and (start, square) not in mine
            and win(free, square) <= 0
        ]
    return found


def pair_change(board: chess.Board, move: chess.Move) -> PairChange | None:
    """What a capture says about the two bishops of each side.

    `only_we_have_pair` states who has two bishops after the capture. The capture need not be the
    cause, so a sentence must not say that the move wins the pair.
    """
    if not board.is_capture(move):
        return None
    after = _pushed(board, move)
    us, them = board.turn, not board.turn

    def pair(position: chess.Board, color: chess.Color) -> bool:
        return len(position.pieces(chess.BISHOP, color)) == 2

    taken = board.piece_type_at(move.to_square)
    if taken == chess.BISHOP and pair(board, them) and pair(after, us):
        return "takes_their_pair"
    mover = board.piece_type_at(move.from_square)
    if mover == chess.BISHOP and taken == chess.KNIGHT and pair(board, us):
        return "gives_our_pair"
    if pair(after, us) and not pair(after, them):
        return "only_we_have_pair"
    return None
