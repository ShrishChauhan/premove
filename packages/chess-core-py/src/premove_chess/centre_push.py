"""A move that makes our own centre pawn push safe (c21).

The board part was tested together with its mirror, a move that stops the opponent's push. On
study moves of new authors kept back for the test, authors who named the centre did so 5 times as
often when either fired, and all 8 squares they named were the square of the push. With the
engine's proof our own push was right on 108 of 110 unread moves. The mirror was wrong on 3 of 94
and is left out. A knight that only covers a centre square had no link with what authors say.
"""

from collections.abc import Sequence

import chess

from premove_chess.good_squares import CENTRE, EARLY_MEN
from premove_chess.move_tags import INACCURACY_DROP
from premove_chess.relations import win
from premove_chess.stops import MIN_LOSS, Search, _pushed, _wins_there


def _pushes(board: chess.Board, square: chess.Square) -> list[chess.Move]:
    pawns = board.pieces_mask(chess.PAWN, board.turn)
    return list(board.generate_legal_moves(pawns, chess.BB_SQUARES[square]))


def _keeps(board: chess.Board, push: chess.Move) -> bool:
    """The pawn is not lost on its new square."""
    return win(_pushed(board, push), push.to_square) <= 0


def _proves(search: Search, loses: chess.Board, works: chess.Board, push: chess.Move) -> bool:
    """One depth: the push costs `MIN_LOSS` and its pawn in one position, and little in the other."""
    chance, answer = search(_pushed(loses, push))
    lost, spent = search(loses)[0] - chance, search(works)[0] - search(_pushed(works, push))[0]
    return lost >= MIN_LOSS and spent < INACCURACY_DROP and _wins_there(loses, push, answer)


def centre_push(board: chess.Board, move: chess.Move, searches: Sequence[Search]) -> str | None:
    """Our centre pawn push in SAN that lost its pawn before `move` and is sound after it.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        searches: One search per engine depth, at least one, for the player who moves.
    """
    if not searches or board.is_check() or len(board.piece_map()) < EARLY_MEN:
        return None
    after = _pushed(board, move)
    if after.is_check() or after.is_game_over() or win(after, move.to_square) > 0:
        return None
    ready = _pushed(after, chess.Move.null())
    for square in CENTRE:
        for push in _pushes(board, square):
            if board.is_capture(push) or push not in ready.legal_moves:
                continue
            if _keeps(board, push) or not _keeps(ready, push):
                continue
            if all(_proves(search, board, ready, push) for search in searches):
                return board.san(push)
    return None
