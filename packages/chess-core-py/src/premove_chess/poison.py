"""Men the opponent seems able to take but cannot (c16h).

`poisoned` finds a capture that looks right by counting and that the engine refutes. `pinned_taker`
finds a cheaper man that attacks the moved man but is pinned to its king. On 1,500 study moves the
first fired on 4% of them, and a search ten times deeper agreed with 64 of 65.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import chess

from premove_chess.relations import win
from premove_chess.trades import TRADE_VALUES

MIN_LOSS = 10.0
"""Win chance points the capture must cost the opponent at every depth."""
WON = 90.0
"""Above this win chance the mover is winning, so a refuted capture need not cost more."""
SAVED = 5.0
"""Points the opponent gained by the capture before the move, for a man that did not move."""
ANSWER_PLIES = 8

Search = Callable[[chess.Board], tuple[float, Sequence[str]]]
"""Win chance, 0 to 100, of the player whose move we explain, and the best line in UCI."""


@dataclass(frozen=True)
class Poisoned:
    """The opponent's capture and the answer that refutes it."""

    square: chess.Square
    capture: chess.Move
    answer: chess.Move
    gain: float


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _value(board: chess.Board, square: chess.Square) -> int:
    return TRADE_VALUES[board.piece_type_at(square) or chess.PAWN]


def _balance(board: chess.Board, color: chess.Color) -> int:
    return sum(
        (1 if piece.color == color else -1) * TRADE_VALUES[piece.piece_type]
        for piece in board.piece_map().values()
        if piece.piece_type != chess.KING
    )


def _captures(board: chess.Board, square: chess.Square) -> list[chess.Move]:
    return [m for m in board.generate_legal_captures() if m.to_square == square]


def _tempting(board: chess.Board, move: chess.Move) -> list[tuple[chess.Square, list[chess.Move]]]:
    """Own men the opponent can take at a profit by counting, or evenly if the man just moved.

    Another man counts only when the opponent could already take it at a profit before the move.
    """
    after = _pushed(board, move)
    passed = None if board.is_check() else _pushed(board, chess.Move.null())
    out = []
    for square in chess.SquareSet(after.occupied_co[board.turn]):
        moved = square == move.to_square
        profit = win(after, square)
        if after.piece_type_at(square) == chess.KING or profit < 0:
            continue
        if not moved and (profit == 0 or passed is None or win(passed, square) <= 0):
            continue
        captures = _captures(after, square)
        if profit == 0:
            even = board.is_capture(move) and _value(board, square) >= _value(after, square)
            if even or after.piece_type_at(square) == chess.PAWN:
                continue
            worth = _value(after, square)
            captures = [c for c in captures if _value(after, c.from_square) <= worth]
        if captures:
            out.append((square, captures))
    return out


def _punishes(after: chess.Board, capture: chess.Move, line: Sequence[str]) -> bool:
    """The line mates, or wins material against the count before the capture. A trade does not."""
    us = not after.turn
    board = _pushed(after, capture)
    answer = chess.Move.from_uci(line[0])
    even = _value(after, capture.from_square) == _value(after, capture.to_square)
    if even and answer.to_square == capture.to_square:
        return False
    for uci in line[:ANSWER_PLIES]:
        board.push_uci(uci)
        if board.is_checkmate():
            return board.turn != us
    return _balance(board, us) > _balance(after, us)


def _was_lost(board: chess.Board, square: chess.Square, search: Search) -> bool:
    """Before the move, the opponent gained by taking the man with a free move."""
    passed = _pushed(board, chess.Move.null())
    chances = [search(_pushed(passed, c))[0] for c in _captures(passed, square)]
    return bool(chances) and search(board)[0] - min(chances) >= SAVED


def poisoned(board: chess.Board, move: chess.Move, searches: Sequence[Search]) -> list[Poisoned]:
    """Each man the opponent cannot take after the move, though counting says it can.

    Every tempting capture of the man must fail at every depth, with the same first answer.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        searches: One search per engine depth, at least one.
    """
    after = _pushed(board, move)
    if not searches or after.is_game_over():
        return []
    tempting = _tempting(board, move)
    base = [search(after)[0] for search in searches] if tempting else []
    out = []
    for square, captures in tempting:
        if square != move.to_square and not _was_lost(board, square, searches[0]):
            continue
        refuted = []
        for capture in sorted(captures, key=lambda c: _value(after, c.from_square)):
            taken = _pushed(after, capture)
            if taken.is_game_over():
                break
            found = [search(taken) for search in searches]
            gains = [now - was for (now, _), was in zip(found, base, strict=True)]
            fails = all(
                g >= MIN_LOSS or (now >= WON and g >= -1)
                for g, (now, _) in zip(gains, found, strict=True)
            )
            lines = [line for _, line in found]
            if not fails or any(not line or line[0] != lines[0][0] for line in lines):
                break
            refuted.append((capture, lines[-1], min(gains)))
        if len(refuted) != len(captures):
            continue
        capture, line, gain = refuted[0]
        if _punishes(after, capture, line):
            out.append(Poisoned(square, capture, chess.Move.from_uci(line[0]), gain))
    return out


def pinned_taker(board: chess.Board, move: chess.Move) -> list[chess.Square]:
    """Cheaper men that attack the moved man but are pinned to their king, when nothing can take."""
    after = _pushed(board, move)
    target, them = move.to_square, not board.turn
    if any(m.to_square == target for m in after.legal_moves):
        return []
    return [
        s
        for s in after.attackers(them, target)
        if _value(after, s) < _value(after, target) and after.is_pinned(them, s)
    ]
