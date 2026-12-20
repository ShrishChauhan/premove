"""What a move does for the pawns: a new passed pawn, its advance, and a pawn contact (c16h).

On held-out study moves the authors named a passed pawn 11 times as often when `new_passers` fired,
and 12 times as often when `advances_passer` fired. They named a pawn lever 5 times as often when
`contacts` fired.
"""

from collections.abc import Sequence

import chess

KEEP_PLIES = 4
"""A new passed pawn counts only when it still stands, and is still passed, after this many plies."""
MIN_RANK = 4
"""The advance of a passed pawn counts from its own fifth rank, counted from 0."""


def _rank(square: chess.Square, color: chess.Color) -> int:
    """The rank from the pawn's own side, from 0."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def passed_pawns(board: chess.Board, color: chess.Color) -> set[chess.Square]:
    """Pawns with no enemy pawn ahead on their file or a file beside it, and no own pawn ahead."""

    def ahead(other: chess.Square, pawn: chess.Square, files: int) -> bool:
        near = abs(chess.square_file(other) - chess.square_file(pawn)) <= files
        return near and _rank(other, color) > _rank(pawn, color)

    own, enemy = board.pieces(chess.PAWN, color), board.pieces(chess.PAWN, not color)
    return {
        p
        for p in own
        if not any(ahead(q, p, 1) for q in enemy) and not any(ahead(q, p, 0) for q in own)
    }


def _survives(after: chess.Board, pawn: chess.Square, line: Sequence[str]) -> bool:
    board, color, square = after.copy(stack=False), not after.turn, pawn
    for uci in line[:KEEP_PLIES]:
        move = chess.Move.from_uci(uci)
        if move.from_square == square:
            if move.promotion:
                return True
            square = move.to_square
        elif move.to_square == square:
            return False
        board.push(move)
    return square in passed_pawns(board, color)


def new_passers(
    board: chess.Board, move: chess.Move, lines: Sequence[Sequence[str]]
) -> list[chess.Square]:
    """Own pawns that are passed after the move, were not before, and stay so in every line.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        lines: The engine's line after the move at each depth, in UCI. None gives no pawn.
    """
    if not lines or any(not line for line in lines):
        return []
    after = board.copy(stack=False)
    after.push(move)
    old = {move.to_square if s == move.from_square else s for s in passed_pawns(board, board.turn)}
    new = passed_pawns(after, board.turn) - old
    return sorted(p for p in new if all(_survives(after, p, line) for line in lines))


def advances_passer(board: chess.Board, move: chess.Move) -> bool:
    """A passed pawn steps forward to its own fifth rank or beyond, short of promotion."""
    return (
        move.from_square in passed_pawns(board, board.turn)
        and not board.is_capture(move)
        and not move.promotion
        and _rank(move.to_square, board.turn) >= MIN_RANK
    )


def contacts(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Enemy pawns that a quiet pawn move attacks."""
    if board.piece_type_at(move.from_square) != chess.PAWN or board.is_capture(move):
        return []
    if move.promotion:
        return []
    after = board.copy(stack=False)
    after.push(move)
    targets = after.attacks(move.to_square) & after.pieces(chess.PAWN, not board.turn)
    return sorted(targets)
