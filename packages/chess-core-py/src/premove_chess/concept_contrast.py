"""Concept contrast (G6): what the best move gains that the played move does not.

Board-only relevance measures failed their gates (G5g, G5j, G5h, G5m). G6 lets the engine
pick the move and the detector name what it gains. Part 1 covers one concept: the best move
puts a knight or bishop on an own outpost, the played move puts none there, and no bigger
story stands out. The caller adds the eval loss: the audits read mistakes and blunders.

Round 1 (rule v1) read 13 of 30 as outpost stories. Rule v2 drops a piece that had to move
anyway, a played move that hangs material, and endings. Round 2 read 18 of 30, under the
24 the gate needs. Rule v3 adds two engine-line checks: the outpost piece stays on its
square through the best line, and the reply to the played move wins nothing at once.
Round 3 read 17 of 30. So no product code calls this. Offline audits only.
See `plans/g6-concept-relevance.md` and the "Concept contrast (G6)" section of
`ml/model-cards/concepts.md`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import chess

from premove_chess.concepts import few_pieces, outposts, see

QUIET_PLIES = 4
"""Plies of the best line that must hold no capture, check or promotion.

The same plies of the reply line must hold no capture.
"""


@dataclass(frozen=True)
class MissedOutpost:
    """The outpost `square` that the best move takes with a `piece` of `color`."""

    square: chess.Square
    piece: chess.PieceType
    color: chess.Color


def _landed(board: chess.Board, move: chess.Move) -> MissedOutpost | None:
    """The outpost the moving knight or bishop lands on, if any. Rim squares do not count."""
    after = board.copy(stack=False)
    after.push(move)
    for o in outposts(after):
        if o.square == move.to_square and o.color == board.turn and o.piece and not o.rim:
            return MissedOutpost(o.square, o.piece, o.color)
    return None


def _quiet(board: chess.Board, line: Sequence[str], *, captures_only: bool = False) -> bool:
    """No capture, check or promotion in the first `QUIET_PLIES` plies of the line.

    With `captures_only`, checks and promotions pass.

    Raises:
        ValueError: A move of the line is not legal.
    """
    board = board.copy(stack=False)
    for uci in line[:QUIET_PLIES]:
        move = chess.Move.from_uci(uci)
        if not board.is_legal(move):
            raise ValueError("The line holds an illegal move")
        if board.is_capture(move):
            return False
        if not captures_only and (board.gives_check(move) or move.promotion):
            return False
        board.push(move)
    return True


def _stays(board: chess.Board, line: Sequence[str], found: MissedOutpost) -> bool:
    """The outpost piece still stands on its square after the first `QUIET_PLIES` plies.

    The caller checks the line's legality first.
    """
    board = board.copy(stack=False)
    for uci in line[:QUIET_PLIES]:
        board.push(chess.Move.from_uci(uci))
    return board.piece_at(found.square) == chess.Piece(found.piece, found.color)


def _loose(board: chess.Board, color: chess.Color) -> bool:
    """A piece or pawn of `color` that the other side can take for a material gain."""
    return any(
        see(board, square, not color) > 0
        for square in chess.scan_forward(board.occupied_co[color] & ~board.kings)
    )


def missed_outpost(
    fen: str, best_line: Sequence[str], played_uci: str, reply_line: Sequence[str] = ()
) -> MissedOutpost | None:
    """The outpost the best move takes and the played move does not.

    Args:
        fen: The position before the move.
        best_line: The engine's best line in UCI, best move first.
        played_uci: The move the player made.
        reply_line: The engine's best line after the played move, in UCI. Empty skips the
            reply check, as in the audit's candidate filter.

    Returns:
        The outpost, or None when the moves agree, the best move takes no outpost, the
        played move takes one too, or a bigger story stands out: a capture, check or
        promotion in the best line, the outpost piece gone from its square after the best
        line's first plies, a capture in the reply line's first plies, a piece of the mover
        that can be taken for a gain before the move or after the played move, or an ending
        with few pieces (`few_pieces` for either side).

    Raises:
        ValueError: A move is not legal. The message holds no position.
    """
    board = chess.Board(fen)
    played = chess.Move.from_uci(played_uci)
    if not board.is_legal(played):
        raise ValueError("The played move is not legal")
    quiet = _quiet(board, best_line)
    after = board.copy(stack=False)
    after.push(played)
    calm_reply = _quiet(after, reply_line, captures_only=True)
    if not best_line or best_line[0] == played_uci or not quiet or not calm_reply:
        return None
    found = _landed(board, chess.Move.from_uci(best_line[0]))
    if found is None or not _stays(board, best_line, found) or _landed(board, played):
        return None
    if few_pieces(board, either=True) or _loose(board, board.turn) or _loose(after, board.turn):
        return None
    return found
