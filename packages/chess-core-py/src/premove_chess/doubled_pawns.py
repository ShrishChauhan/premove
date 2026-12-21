"""Captures that double pawns (c16f).

Study authors who name doubled pawns mostly speak of an exchange: a pawn takes back and accepts
them, or a piece takes and a pawn that takes back gets them. On held-out authors these two rules
fired 11.6 times as often on such moves (95% range 4.6 to 20.8, 32 named moves). A move that
merely stands near doubled pawns has no such link.
"""

import chess


def _on_file(board: chess.Board, color: chess.Color, square: chess.Square) -> list[chess.Square]:
    """Pawns of `color` on the file of `square`."""
    file = chess.BB_FILES[chess.square_file(square)]
    return list(chess.SquareSet(board.pieces_mask(chess.PAWN, color) & file))


def accepts_doubled(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """The mover's pawns that share a file because a pawn captured onto it.

    Returns:
        The pawn that stood there and the capture square. Empty when no pair appears,
        or when the file held doubled pawns already.
    """
    us = board.turn
    if board.piece_type_at(move.from_square) != chess.PAWN or not board.is_capture(move):
        return []
    if move.promotion:
        return []
    standing = _on_file(board, us, move.to_square)
    if len(standing) != 1:
        return []
    return [standing[0], move.to_square]


def inflicts_doubled(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """The other side's pawns that share a file when a pawn takes back after a piece captures.

    The pawn must be able to take legally. The rule does not say that it is the best reply.

    Returns:
        The pawn that already stood on the file and the capture square.
    """
    if board.piece_type_at(move.from_square) == chess.PAWN or not board.is_capture(move):
        return []
    after = board.copy(stack=False)
    after.push(move)
    for reply in after.generate_legal_moves(after.pawns, chess.BB_SQUARES[move.to_square]):
        pair = accepts_doubled(after, reply)
        if pair:
            return pair
    return []
