"""A move that makes our centre pawn push safe, or makes theirs lose material (c21).

On study moves of new authors kept back for the test, authors who named the centre did so 5 times
as often when the board part fired, and all 8 squares they named were the square of the push.
A knight that only covers a contested centre square had no link with what authors say.
"""

from collections.abc import Sequence
from typing import Literal, NamedTuple

import chess

from premove_chess.good_squares import CENTRE, EARLY_MEN
from premove_chess.move_tags import INACCURACY_DROP
from premove_chess.relations import win
from premove_chess.stops import MIN_LOSS, Search, _pushed, _wins_there


class CentrePush(NamedTuple):
    """Our push in SAN that the move `prepares`, or the opponent's push that it `stops`."""

    kind: Literal["prepares", "stops"]
    push: str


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


def _turned(
    loses: chess.Board, works: chess.Board, squares: chess.SquareSet, searches: Sequence[Search]
) -> str | None:
    """A push in SAN to one of the squares that loses its pawn in one position but not the other."""
    for square in squares:
        for push in _pushes(loses, square):
            if loses.is_capture(push) or push not in works.legal_moves:
                continue
            if _keeps(loses, push) or not _keeps(works, push):
                continue
            if all(_proves(search, loses, works, push) for search in searches):
                return loses.san(push)
    return None


def centre_push(
    board: chess.Board, move: chess.Move, searches: Sequence[Search]
) -> CentrePush | None:
    """The centre pawn push that `move` makes safe for us or costly for the opponent.

    Args:
        board: The position before the move.
        move: A legal move of the side to move. Our own push is told before theirs.
        searches: One search per engine depth, at least one, for the player who moves.
    """
    if not searches or board.is_check() or len(board.piece_map()) < EARLY_MEN:
        return None
    after, passed = _pushed(board, move), _pushed(board, chess.Move.null())
    if after.is_check() or after.is_game_over() or passed.is_game_over():
        return None
    if win(after, move.to_square) > 0:
        return None
    ours = _turned(board, _pushed(after, chess.Move.null()), CENTRE, searches)
    if ours:
        return CentrePush("prepares", ours)

    def theirs(search: Search) -> Search:
        def run(position: chess.Board) -> tuple[float, Sequence[str]]:
            chance, line = search(position)
            return 100.0 - chance, line

        return run

    half = chess.BB_RANK_5 if board.turn == chess.WHITE else chess.BB_RANK_4
    stops = _turned(after, passed, CENTRE & half, [theirs(s) for s in searches])
    return CentrePush("stops", stops) if stops else None
