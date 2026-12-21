"""Pawns that gain a guard or an attacker, and diagonals that open (c18).

A move guards or attacks something almost every time, so the plain fact says little. These rules
keep the cases that study authors name. On held-out authors each fired 4.6 times as often, or
7.9 for the diagonal, when the author named the idea. The square was the author's own square 35
times out of 37 for a guard and 38 out of 42 for an attacker.
"""

import chess

_VALUE = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 99,
}
NEW_SQUARES = 3
"""A diagonal counts as open when the piece on it gains this many squares."""


def _after(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _new_pawns(board: chess.Board, after: chess.Board, move: chess.Move, color: chess.Color) -> int:
    """Pawns of `color` the moved man bears on now and did not before, as a bitboard."""
    gained = after.attacks(move.to_square) & ~board.attacks(move.from_square)
    return int(gained & after.pieces(chess.PAWN, color))


def supported_pawns(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Own pawns that a quiet move newly guards, when they needed it.

    A pawn needs a guard when at least as many enemy men attacked it as own men guarded it. A
    guard that is pinned to its king does not count. Castling does not count either.
    """
    us = board.turn
    if board.is_capture(move) or board.is_castling(move):
        return []
    after = _after(board, move)
    if after.is_pinned(us, move.to_square):
        return []
    return [
        square
        for square in chess.SquareSet(_new_pawns(board, after, move, us))
        if square != move.to_square
        and len(board.attackers(not us, square)) >= max(1, len(board.attackers(us, square)))
    ]


def supported_pieces(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Own pieces that a quiet move newly guards, when they needed it (c22).

    A piece needs a guard when at least as many enemy men attacked it as own men guarded it. An
    attacker worth less than the piece takes it anyway, so a guard does not help there. On 408
    study authors the rule fired 7.2 times as often when the author named a defended piece (99%
    range 3.8 to 10.0). The new authors alone gave 8 hits, too few to settle it.
    """
    us = board.turn
    if board.is_capture(move) or board.is_castling(move):
        return []
    after = _after(board, move)
    if after.is_pinned(us, move.to_square):
        return []
    out = []
    for square in after.attacks(move.to_square) & ~board.attacks(move.from_square):
        kind = after.piece_type_at(square)
        if after.color_at(square) != us or kind in (None, chess.PAWN, chess.KING):
            continue
        enemies = board.attackers(not us, square)
        cheapest = min((_VALUE[board.piece_type_at(s) or chess.KING] for s in enemies), default=0)
        needed = len(enemies) >= max(1, len(board.attackers(us, square)))
        if needed and cheapest >= _VALUE[kind]:
            out.append(square)
    return out


def pressed_pawns(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Enemy pawns that a quiet piece move newly attacks with some force.

    The pawn has no guard, or two or more men attack it and no more than that guard it.
    """
    us = board.turn
    if board.is_capture(move) or board.piece_type_at(move.from_square) == chess.PAWN:
        return []
    after = _after(board, move)
    out = []
    for square in chess.SquareSet(_new_pawns(board, after, move, not us)):
        attackers = len(after.attackers(us, square))
        guards = len(after.attackers(not us, square))
        if guards == 0 or attackers >= max(2, guards):
            out.append(square)
    return out


def opened_diagonals(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Own bishops and queens, not the moved man, whose diagonals gain 3 squares or more."""
    us = board.turn
    if board.is_capture(move):
        return []
    after, own = _after(board, move), board.occupied_co[board.turn]
    out = []
    for kind in (chess.BISHOP, chess.QUEEN):
        for square in after.pieces(kind, us):
            if square == move.to_square:
                continue
            seen = after.attacks(square) & ~board.attacks(square) & ~own
            file, rank = chess.square_file(square), chess.square_rank(square)
            diagonal = [
                s for s in seen if chess.square_file(s) != file and chess.square_rank(s) != rank
            ]
            if len(diagonal) >= NEW_SQUARES:
                out.append(square)
    return out
