"""Moves that defend an own piece or pawn, and the engine proof of that claim (c16d).

`guarded` is a board rule. On tagged study moves it fires 2.7 times more often when the author
says "defends" (95%: 2.1 to 3.5). It alone is not proof: the engine confirmed 49% of 250 claims.
State a claim only when `proven` is True.
"""

from collections.abc import Callable

import chess

from premove_chess.relations import see

THREAT_GAIN = 5.0
"""Win chance points the capture must gain with a free move, to count as a real threat."""
KEPT_GAIN = 2.5
"""After the move, the same capture must gain less than this."""

WinChance = Callable[[chess.Board], float]
"""Win chance, 0 to 100, of the side that captures (the opponent of the mover)."""


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _outnumbered(board: chess.Board, square: chess.Square, attackers: int) -> bool:
    """Whether the attackers outnumber the guards, or match them with no pawn or king guard."""
    color = board.color_at(square)
    assert color is not None
    guards = board.attackers(color, square)
    if attackers != len(guards):
        return attackers > len(guards)
    return not any(board.piece_type_at(s) in (chess.PAWN, chess.KING) for s in guards)


def guarded(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """The own pieces and pawns that a quiet move newly defends when they need it.

    The moved piece must add a direct guard. The man must be attacked, and either outnumbered or
    lost in an exchange without the new guard. King moves, captures, checks and castling do not
    count, and a move that cuts an attack blocks rather than defends.
    """
    color = board.turn
    if (
        board.is_check()
        or board.is_capture(move)
        or board.gives_check(move)
        or board.is_castling(move)
        or board.piece_type_at(move.from_square) == chess.KING
    ):
        return []
    after = _pushed(board, move)
    passed = _pushed(board, chess.Move.null())
    out = []
    for square in after.attacks(move.to_square) & after.occupied_co[color]:
        if square == after.king(color) or move.from_square in board.attackers(color, square):
            continue
        attackers = len(board.attackers(not color, square))
        if not attackers or len(after.attackers(not color, square)) < attackers:
            continue
        saved = see(passed, square) > 0 and see(after, square) == 0
        if saved or _outnumbered(board, square, attackers):
            out.append(square)
    return out


def _best_capture(board: chess.Board, square: chess.Square, chance: WinChance) -> float:
    """The win chance of the side to move after its best capture on the square, 0 with none."""
    takes = [m for m in board.legal_moves if m.to_square == square and board.is_capture(m)]
    return max((chance(_pushed(board, m)) for m in takes), default=0.0)


def proven(board: chess.Board, move: chess.Move, square: chess.Square, chance: WinChance) -> bool:
    """Whether the engine confirms that the move defends the man on the square.

    With a free move the opponent must gain by taking it. After the move that gain must be gone.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        square: A square from `guarded`.
        chance: The opponent's win chance in a position, from the engine.
    """
    passed = _pushed(board, chess.Move.null())
    if not passed.is_valid():
        return False
    base = chance(board)
    if _best_capture(passed, square, chance) - base < THREAT_GAIN:
        return False
    return _best_capture(_pushed(board, move), square, chance) - base < KEPT_GAIN
