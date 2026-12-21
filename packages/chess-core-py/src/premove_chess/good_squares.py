"""Good squares: knight outposts, space, and rooks on the seventh rank or a half-open file (c16i).

Held-out study authors named the idea far more often when a rule fired: 29 times for the seventh
rank, 12 for the half-open file, 12 for the outpost and 3 for space. Every rule reads the board.
`stands` adds the engine: the man must not be taken within the first plies of a line.
"""

from collections.abc import Sequence

import chess

KEEP_PLIES = 4
OUTPOST_RANKS = range(3, 6)
"""The fourth to the sixth rank from the player's side, counted from 0."""
SPACE_RANK = 3
CENTRE = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5])
EARLY_MEN = 26
"""The centre rule speaks only while this many men are on the board."""


def _rank(square: chess.Square, color: chess.Color) -> int:
    """The rank from the side of `color`, from 0."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def stands(square: chess.Square, lines: Sequence[Sequence[str]]) -> bool:
    """Whether the man on the square is not taken in the first plies of any line.

    A man that moves on by itself counts as safe. No line, or an empty one, gives False.
    """
    for line in lines:
        at = square
        for uci in line[:KEEP_PLIES]:
            move = chess.Move.from_uci(uci)
            if move.to_square == at:
                return False
            if move.from_square == at:
                at = move.to_square
    return bool(lines) and all(lines)


def _pawn_can_reach(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    """Whether an enemy pawn of `color` could attack the square now or after it advances."""
    return any(
        abs(chess.square_file(p) - chess.square_file(square)) == 1
        and _rank(p, color) > _rank(square, color)
        for p in board.pieces(chess.PAWN, not color)
    )


def knight_outpost(board: chess.Board, move: chess.Move) -> bool:
    """A knight lands where an own pawn guards it and no enemy pawn can ever attack it."""
    us, to = board.turn, move.to_square
    if board.piece_type_at(move.from_square) != chess.KNIGHT or _rank(to, us) not in OUTPOST_RANKS:
        return False
    after = _pushed(board, move)
    guards = after.attackers(us, to) & after.pieces(chess.PAWN, us)
    return bool(guards) and not _pawn_can_reach(after, to, us)


def gains_space(board: chess.Board, move: chess.Move) -> bool:
    """A quiet pawn step to its fourth rank or beyond that covers more of the enemy half."""
    us = board.turn
    if board.piece_type_at(move.from_square) != chess.PAWN or board.is_capture(move):
        return False
    if move.promotion or _rank(move.to_square, us) < SPACE_RANK:
        return False

    def covered(position: chess.Board) -> int:
        seen = {s for p in position.pieces(chess.PAWN, us) for s in position.attacks(p)}
        return sum(_rank(s, us) > SPACE_RANK for s in seen)

    return covered(_pushed(board, move)) > covered(board)


def centre_pawn(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Central squares an early quiet pawn move takes or newly covers, the taken square first.

    Authors who spoke of the centre did so 5 times as often when this fired. The same rule for
    knights and bishops failed its test.
    """
    if board.piece_type_at(move.from_square) != chess.PAWN or board.is_capture(move):
        return []
    if len(board.piece_map()) < EARLY_MEN:
        return []
    to = move.to_square
    covered = chess.BB_PAWN_ATTACKS[board.turn][to]
    return [to] * (to in CENTRE) + list(CENTRE & covered)


def regroups(board: chess.Board, move: chess.Move) -> bool:
    """A knight or bishop that nobody attacks takes a new route behind its own lines (c22).

    The move is quiet, starts from a developed square or the wrong home square, and both squares
    are on the first three ranks. On held-out authors it fired 3.5 times as often when the author
    wrote about improving or rerouting a piece (99% range 2.2 to 5.4, 52 hits from 15 authors).
    """
    us, start, to = board.turn, move.from_square, move.to_square
    if board.piece_type_at(start) not in (chess.KNIGHT, chess.BISHOP) or board.is_capture(move):
        return False
    ranks = [chess.square_rank(s) if us else 7 - chess.square_rank(s) for s in (start, to)]
    early = ranks[0] == 0 and len(board.piece_map()) >= 24
    return max(ranks) <= 2 and not early and not board.is_attacked_by(not us, start)


def rook_on_seventh(board: chess.Board, move: chess.Move) -> bool:
    """A rook reaches the seventh rank with the enemy king behind it or a pawn on that rank."""
    us = board.turn
    if board.piece_type_at(move.from_square) != chess.ROOK:
        return False
    if _rank(move.to_square, us) != 6 or _rank(move.from_square, us) == 6:
        return False
    after = _pushed(board, move)
    king = after.king(not us)
    cut = king is not None and _rank(king, us) == 7
    return cut or any(_rank(p, us) == 6 for p in after.pieces(chess.PAWN, not us))


def rook_to_half_open(board: chess.Board, move: chess.Move) -> bool:
    """A rook changes to a file with an enemy pawn and no own pawn."""
    file = chess.square_file(move.to_square)
    if board.piece_type_at(move.from_square) != chess.ROOK:
        return False
    if chess.square_file(move.from_square) == file or board.is_castling(move):
        return False
    after = _pushed(board, move)

    def pawns(color: chess.Color) -> bool:
        return any(chess.square_file(p) == file for p in after.pieces(chess.PAWN, color))

    return pawns(not board.turn) and not pawns(board.turn)
