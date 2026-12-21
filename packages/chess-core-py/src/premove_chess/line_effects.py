"""What an engine line shows a few moves after a move (c22).

Study authors say that a move opens a file before the file is open, so a rule that looks at one
move misses it. On held-out authors this rule fired 6.3 times as often when the author named the
opening of a file (99% range 2.7 to 11.8, 13 hits from 7 authors).

A line is a list of UCI moves that starts with the reply.
"""

from collections.abc import Sequence

import chess

FILE_PLIES = 6
"""A file must open this many plies after the move or sooner."""


def _pawn_files(board: chess.Board, color: chess.Color) -> set[int]:
    return {chess.square_file(s) for s in board.pieces(chess.PAWN, color)}


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def file_opened_for_rook(
    board: chess.Board, move: chess.Move, line: Sequence[str]
) -> chess.Square | None:
    """The square of an own rook on a file that loses its last own pawn.

    The file may still hold an enemy pawn. The board is read once, at the end of the plies.
    """
    us = board.turn
    end = _pushed(board, move)
    for reply in line[:FILE_PLIES]:
        end.push_uci(reply)
    opened = _pawn_files(board, us) - _pawn_files(end, us)
    rooks = end.pieces(chess.ROOK, us)
    return next((s for s in rooks if chess.square_file(s) in opened), None)
