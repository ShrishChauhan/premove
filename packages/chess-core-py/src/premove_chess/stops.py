"""A quiet move that stops the opponent's quiet plan by guarding its square (c16j).

On held-out study moves the rule named the author's exact prevented move on 22% of the moves
that had one, and fired on 6% of the others. When it fired there, 21 of 28 were the same move.
Blocking a line, pinning a man and meeting a capture had no link with what authors say.
"""

from collections.abc import Callable, Sequence

import chess

from premove_chess.relations import win
from premove_chess.trades import TRADE_VALUES

LINE_PLIES = 6
MIN_LOSS = 10.0
"""Win chance points the stopped move must cost the opponent after our move, at every depth.
At 5 points a deeper search disagreed on 2 of 57 unread moves, at 10 on none of 83."""

MAX_SPENT = 2.5
"""Win chance points a denied move may cost the opponent before our move. With 5, the bound of an
inaccuracy, a deeper search disagreed on 9 of 110 unread moves."""

Search = Callable[[chess.Board], tuple[float, Sequence[str]]]
"""Win chance, 0 to 100, of the player whose move we explain, and the best line in UCI."""


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _guards_against(board: chess.Board, move: chess.Move, wanted: chess.Move) -> bool:
    """The move newly guards the wanted square, so the wanted move now loses material there."""
    passed, after = _pushed(board, chess.Move.null()), _pushed(board, move)
    if passed.is_capture(wanted) or wanted.promotion or wanted not in after.legal_moves:
        return False
    if move.to_square not in after.attackers(board.turn, wanted.to_square):
        return False
    square = wanted.to_square
    return win(_pushed(after, wanted), square) > 0 >= win(_pushed(passed, wanted), square)


def _balance(board: chess.Board, color: chess.Color) -> int:
    return sum(
        (1 if piece.color == color else -1) * TRADE_VALUES[piece.piece_type]
        for piece in board.piece_map().values()
        if piece.piece_type != chess.KING
    )


def _wins_there(after: chess.Board, wanted: chess.Move, answer: Sequence[str]) -> bool:
    """The answer takes the wanted man at once, and the line ends with more material for us."""
    us, board = not after.turn, _pushed(after, wanted)
    if not answer or chess.Move.from_uci(answer[0]).to_square != wanted.to_square:
        return False
    for uci in answer[:LINE_PLIES]:
        board.push_uci(uci)
    return _balance(board, us) > _balance(after, us)


def stopped(board: chess.Board, move: chess.Move, searches: Sequence[Search]) -> str | None:
    """The quiet move in SAN that the opponent would like to play and that `move` stops.

    The opponent's wish is the best move at some depth if the player passes. After `move` the
    same wish must cost `MIN_LOSS` or more at every depth, and the answer must win the man.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        searches: One search per engine depth, at least one.
    """
    if not searches or board.is_check() or board.is_capture(move):
        return None
    after, passed = _pushed(board, move), _pushed(board, chess.Move.null())
    if after.is_check() or after.is_game_over() or passed.is_game_over():
        return None
    for line in [search(passed)[1] for search in searches]:
        wanted = chess.Move.from_uci(line[0]) if line else None
        if wanted is None or not _guards_against(board, move, wanted):
            continue
        tried = _pushed(after, wanted)
        if tried.is_game_over():
            continue
        found = [(search(after)[0], *search(tried)) for search in searches]
        if all(
            now - was >= MIN_LOSS and _wins_there(after, wanted, answer)
            for was, now, answer in found
        ):
            return passed.san(wanted)
    return None


def _denied(board: chess.Board, move: chess.Move) -> list[chess.Move]:
    """Quiet knight and bishop moves that were safe and now lose the man to a pushed edge pawn."""
    single = abs(move.to_square - move.from_square) == 8
    edge = chess.BB_SQUARES[move.from_square] & (chess.BB_FILE_A | chess.BB_FILE_H)
    if board.piece_type_at(move.from_square) != chess.PAWN or not edge or not single:
        return []
    after, passed = _pushed(board, move), _pushed(board, chess.Move.null())
    if win(after, move.to_square) > 0:
        return []
    minors = passed.knights | passed.bishops
    targets = int(after.attacks(move.to_square))
    return [
        wanted
        for wanted in passed.generate_legal_moves(minors, targets)
        if _guards_against(board, move, wanted)
    ]


def denied(board: chess.Board, move: chess.Move, searches: Sequence[Search]) -> str | None:
    """The knight or bishop move in SAN that a one-step a- or h-pawn move takes away.

    Unlike `stopped`, the move need not be the opponent's first wish. It must be sound at every
    depth if the player passes, and cost `MIN_LOSS` and the man after `move`. Of several, the one
    that was best for the opponent is named. New authors kept back for the test named the exact
    move on 11 of the 14 moves with a prevented move where the board part fired.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        searches: One search per engine depth, at least one.
    """
    if not searches or board.is_check() or move.promotion:
        return None
    after, passed = _pushed(board, move), _pushed(board, chess.Move.null())
    if after.is_check() or after.is_game_over() or passed.is_game_over():
        return None

    def proves(search: Search, wanted: chess.Move) -> bool:
        spent = search(_pushed(passed, wanted))[0] - search(passed)[0]
        chance, answer = search(_pushed(after, wanted))
        lost = chance - search(after)[0]
        return spent < MAX_SPENT and lost >= MIN_LOSS and _wins_there(after, wanted, answer)

    found = [w for w in _denied(board, move) if all(proves(s, w) for s in searches)]
    if not found:
        return None
    return passed.san(min(found, key=lambda w: searches[-1](_pushed(passed, w))[0]))
