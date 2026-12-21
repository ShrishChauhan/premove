"""A move that makes our own centre pawn push safe (c21).

The board part was tested together with its mirror, a move that stops the opponent's push. On
study moves of new authors kept back for the test, authors who named the centre did so 5 times as
often when either fired, and all 8 squares they named were the square of the push. With the
engine's proof our own push was right on 108 of 110 unread moves. The mirror
was right on 91 of 94 with a loose bound on what the push cost before. With `MAX_SPENT` it is held
to a stricter bound, and was right on 298 of 300 claims from real games. A knight that only covers a centre square had no link with what authors say.
"""

from collections.abc import Sequence

import chess

from premove_chess.good_squares import CENTRE, EARLY_MEN
from premove_chess.move_tags import INACCURACY_DROP
from premove_chess.relations import win
from premove_chess.stops import MAX_SPENT, MIN_LOSS, Search, _pushed, _wins_there


def _pushes(board: chess.Board, square: chess.Square) -> list[chess.Move]:
    pawns = board.pieces_mask(chess.PAWN, board.turn)
    return list(board.generate_legal_moves(pawns, chess.BB_SQUARES[square]))


def _keeps(board: chess.Board, push: chess.Move) -> bool:
    """The pawn is not lost on its new square."""
    return win(_pushed(board, push), push.to_square) <= 0


def _turned(
    loses: chess.Board,
    works: chess.Board,
    squares: chess.SquareSet,
    searches: Sequence[Search],
    max_spent: float,
) -> str | None:
    """A push in SAN to one of the squares that loses its pawn in one position but not the other.

    At every depth it must cost `MIN_LOSS` and its pawn in the first, and under `max_spent` in the
    second. The searches score for the side that pushes.
    """

    def proves(search: Search, push: chess.Move) -> bool:
        chance, answer = search(_pushed(loses, push))
        lost, spent = search(loses)[0] - chance, search(works)[0] - search(_pushed(works, push))[0]
        return lost >= MIN_LOSS and spent < max_spent and _wins_there(loses, push, answer)

    for square in squares:
        for push in _pushes(loses, square):
            if loses.is_capture(push) or push not in works.legal_moves:
                continue
            if _keeps(loses, push) or not _keeps(works, push):
                continue
            if all(proves(search, push) for search in searches):
                return loses.san(push)
    return None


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
    return _turned(board, ready, CENTRE, searches, INACCURACY_DROP)


def stopped_push(board: chess.Board, move: chess.Move, searches: Sequence[Search]) -> str | None:
    """The opponent's centre pawn push in SAN that was sound and now loses its pawn.

    Only pushes to the two centre squares on the opponent's side of the board count.

    Args:
        board: The position before the move.
        move: A legal move of the side to move.
        searches: One search per engine depth, at least one, for the player who moves.
    """
    if not searches or board.is_check() or len(board.piece_map()) < EARLY_MEN:
        return None
    after, passed = _pushed(board, move), _pushed(board, chess.Move.null())
    if after.is_check() or after.is_game_over() or passed.is_game_over():
        return None
    if win(after, move.to_square) > 0:
        return None

    def theirs(search: Search) -> Search:
        def run(position: chess.Board) -> tuple[float, Sequence[str]]:
            chance, line = search(position)
            return 100.0 - chance, line

        return run

    half = chess.BB_RANK_5 if board.turn == chess.WHITE else chess.BB_RANK_4
    return _turned(after, passed, CENTRE & half, [theirs(s) for s in searches], MAX_SPENT)
