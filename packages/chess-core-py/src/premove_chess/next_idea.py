"""What a move wants to do next: the mover's best move if the opponent passes (c16d).

On study moves of authors kept back for the test, this move is the exact threat the author names
74% of the time and the exact planned move 40% of the time. A random legal move matches on 3%.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import chess

MIN_GAIN = 5.0
"""Win chance points a free move must gain to count as a threat, or as newly possible."""

Search = Callable[[chess.Board], tuple[float, chess.Move | None]]
"""Win chance, 0 to 100, of the player whose move we explain, and the best move of the side to
move. One search stands for one engine depth."""


@dataclass(frozen=True)
class NextIdea:
    """The follow-up of a move."""

    move: chess.Move
    san: str
    kind: Literal["threatens", "prepares"]
    gain: float
    """The lowest gain of the free move over all depths, in win chance points."""


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def next_idea(board: chess.Board, move: chess.Move, searches: Sequence[Search]) -> NextIdea | None:
    """The follow-up that `move` threatens or prepares. None when there is no clear one.

    A threat gains `MIN_GAIN` or more at every depth. A prepared move gains less, but the move
    made it possible, or better by `MIN_GAIN` or more at every depth. The depths must agree.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        searches: One search per engine depth, at least one.
    """
    after = _pushed(board, move)
    if not searches or after.is_check() or after.is_game_over():
        return None
    passed = _pushed(after, chess.Move.null())
    if not passed.is_valid() or passed.is_game_over():
        return None
    found = [search(passed) for search in searches]
    best = found[0][1]
    if best is None or any(m != best for _, m in found):
        return None
    gain = min(free - search(after)[0] for search, (free, _) in zip(searches, found, strict=True))
    kind: Literal["threatens", "prepares"] = "threatens"
    if gain < MIN_GAIN:
        if best in board.legal_moves:
            now = _pushed(board, best)
            better = (
                free - search(now)[0] for search, (free, _) in zip(searches, found, strict=True)
            )
            if min(better) < MIN_GAIN:
                return None
        kind = "prepares"
    return NextIdea(best, passed.san(best), kind, gain)
