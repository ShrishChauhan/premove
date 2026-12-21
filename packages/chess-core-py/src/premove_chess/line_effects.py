"""What an engine line shows a few moves after a move (c22).

Study authors say that a move opens a file before the file is open, so a rule that looks at one
move misses it. A first form named any file that opened within six plies. Half of its first 8
claims on real games were wrong, because the move often had no part in it. This form asks that
the move causes the opening. On the same study moves it kept 20 of 24 hits and fired on 1.5% of
the other moves, down from 4%.

A line is a list of UCI moves that starts with the reply.
"""

from collections.abc import Sequence

import chess

FILE_PLIES = 6
"""The rook must stand on the open file this many plies after the move or sooner."""


def _has_pawn(board: chess.Board, color: chess.Color, file: int) -> bool:
    return bool(board.pieces(chess.PAWN, color) & chess.BB_FILES[file])


def file_opened_for_rook(
    board: chess.Board, move: chess.Move, line: Sequence[str]
) -> tuple[int, bool] | None:
    """The file that a move opens for an own rook.

    The last own pawn leaves the file with the move itself, the reply or the next own move. It is
    the pawn that just moved, or a pawn that takes back where the reply took the moved man. The
    file may still hold an enemy pawn.

    Returns:
        The file from 0 to 7, and whether it is open at once. None when no rook of the side
        stands on the file while it is open in the line, or when a pawn returns to it.
    """
    us, to = board.turn, move.to_square
    boards = [board, board.copy(stack=False)]
    boards[1].push(move)
    for reply in line[:FILE_PLIES]:
        boards.append(boards[-1].copy(stack=False))
        boards[-1].push_uci(reply)
    files = set()
    if board.piece_type_at(move.from_square) == chess.PAWN:
        files.add(chess.square_file(move.from_square))
    if len(line) > 1:
        back = chess.Move.from_uci(line[1])
        if back.to_square == to and boards[2].piece_type_at(back.from_square) == chess.PAWN:
            files.add(chess.square_file(back.from_square))
    for file in sorted(files):
        closed = max(i for i, b in enumerate(boards) if i == 0 or _has_pawn(b, us, file))
        rest = boards[closed + 1 :]
        if closed <= 2 and any(b.pieces(chess.ROOK, us) & chess.BB_FILES[file] for b in rest):
            return file, closed == 0
    return None
