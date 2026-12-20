"""The player's own king: a pawn leaves its cover, or the king steps to the side (c18).

Held-out study authors spoke of opening the king 8.6 times as often when the cover rule fired,
and of king safety 3.6 times as often when the step rule fired. The same test found no link for
pieces that aim at squares next to the enemy king, so there is no rule for that.
"""

import chess

WING_PAWNS = (1, 6)
"""The b-file and the g-file: even one step there opens squares next to a castled king."""
SIDE_FILES = (0, 1, 6, 7)


def loosens_cover(board: chess.Board, move: chess.Move) -> bool:
    """A quiet pawn move leaves the cover of the own king on its back rank.

    The king must stand away from the d-file and the e-file. The pawn stands on the king's file
    or beside it, within two squares. It goes two steps, or it is the b-pawn or g-pawn.
    """
    us, start = board.turn, move.from_square
    king = board.king(us)
    if king is None or board.is_capture(move) or board.piece_type_at(start) != chess.PAWN:
        return False
    if chess.square_rank(king) != (0 if us else 7) or chess.square_file(king) in (3, 4):
        return False
    beside = abs(chess.square_file(start) - chess.square_file(king)) <= 1
    if not beside or chess.square_distance(start, king) > 2:
        return False
    return abs(move.to_square - start) == 16 or chess.square_file(start) in WING_PAWNS


def king_to_side(board: chess.Board, move: chess.Move) -> bool:
    """The king steps to the a, b, g or h file. It is not in check and does not castle."""
    if board.piece_type_at(move.from_square) != chess.KING or board.is_castling(move):
        return False
    return not board.is_check() and chess.square_file(move.to_square) in SIDE_FILES
