"""Pawn contrast (G6 option C): a pawn weakness the played move creates and the best move does not.

Three outpost rounds failed their gate (`plans/g6-concept-relevance.md`). This rule asks the
reverse question. The played move leaves the mover an isolated, doubled or backward pawn. The
engine's best line leaves none. The caller adds the eval loss: the audit reads mistakes and
blunders. The rule keeps the outpost rounds' filters against tactics. See
`plans/g6c-pawn-weakness.md` and the "Pawn weakness contrast (G6c)" section of
`ml/model-cards/concepts.md`. Round 1 read 8 of 30, under the 24 the gate needs.
So no product code calls it. Offline audits only.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import chess

from premove_chess.concepts import (
    SEE_VALUES,
    Pawn,
    backward_pawns,
    doubled_pawns,
    few_pieces,
    isolated_pawns,
    passed_pawns,
    see,
)

QUIET_PLIES = 4
"""Plies of the best line and of the reply line that must hold no capture, check or promotion."""

KINDS: dict[str, Callable[[chess.Board], list[Pawn]]] = {
    "isolated": isolated_pawns,
    "doubled": doubled_pawns,
    "backward": backward_pawns,
}


@dataclass(frozen=True)
class PawnWeakness:
    """A pawn of `color` on `square` that is `kind`: isolated, doubled or backward."""

    kind: str
    square: chess.Square
    color: chess.Color


def pawn_weaknesses(board: chess.Board, color: chess.Color) -> set[PawnWeakness]:
    """Every weakness of the pawns of `color`. Passed pawns are left out: they are a strength."""
    passed = {p.square for p in passed_pawns(board) if p.color == color}
    return {
        PawnWeakness(kind, p.square, color)
        for kind, find in KINDS.items()
        for p in find(board)
        if p.color == color and p.square not in passed
    }


def _order(found: set[PawnWeakness]) -> list[PawnWeakness]:
    kinds = list(KINDS)
    return sorted(found, key=lambda w: (kinds.index(w.kind), w.square))


def new_weaknesses(board: chess.Board, move: chess.Move) -> list[PawnWeakness]:
    """The mover's pawn weaknesses after `move` that were not there before, by kind and square."""
    after = board.copy(stack=False)
    after.push(move)
    return _order(pawn_weaknesses(after, board.turn) - pawn_weaknesses(board, board.turn))


def _replay(board: chess.Board, line: Sequence[str]) -> list[chess.Move]:
    """The first `QUIET_PLIES` moves of the line, pushed on `board`.

    Raises:
        ValueError: A move of the line is not legal.
    """
    moves = []
    for uci in line[:QUIET_PLIES]:
        move = chess.Move.from_uci(uci)
        if not board.is_legal(move):
            raise ValueError("A move of the line is not legal")
        moves.append(move)
        board.push(move)
    return moves


def _quiet(board: chess.Board, line: Sequence[chess.Move], recapture: chess.Square | None) -> bool:
    """No capture, check or promotion in the line, played from `board`.

    The first move may capture on `recapture`: it ends the trade the played move began.
    """
    board = board.copy(stack=False)
    for ply, move in enumerate(line):
        takes_back = ply == 0 and move.to_square == recapture
        if board.is_capture(move) and not takes_back:
            return False
        if board.gives_check(move) or move.promotion:
            return False
        board.push(move)
    return True


def _loose(board: chess.Board, color: chess.Color) -> int:
    """The most material the other side wins with one capture sequence (SEE) on `color`."""
    return max(
        (see(board, s, not color) for s in chess.scan_forward(board.occupied_co[color])),
        default=0,
    )


def _taken(board: chess.Board, move: chess.Move) -> int:
    """The SEE value of what `move` captures, 0 for a quiet move."""
    if board.is_en_passant(move):
        return SEE_VALUES[chess.PAWN]
    piece = board.piece_at(move.to_square)
    return SEE_VALUES[piece.piece_type] if piece and board.is_capture(move) else 0


def no_board_story(board: chess.Board, played: chess.Move) -> bool:
    """No bigger story on the board alone: no ending, nothing loose, the played move drops nothing.

    An ending is `few_pieces` for either side. Loose means a piece or pawn of the mover that
    the other side can take for a gain (SEE) before the move. After the played move, the other
    side's best SEE gain must not top what the played move took: a pawn trade passes.
    """
    if few_pieces(board, either=True) or _loose(board, board.turn) > 0:
        return False
    after = board.copy(stack=False)
    after.push(played)
    return _loose(after, board.turn) <= _taken(board, played)


def created_weakness(
    fen: str, best_line: Sequence[str], played_uci: str, reply_line: Sequence[str] = ()
) -> PawnWeakness | None:
    """The first pawn weakness the played move creates and the best line does not.

    Args:
        fen: The position before the move.
        best_line: The engine's best line in UCI, best move first.
        played_uci: The move the player made.
        reply_line: The engine's best line after the played move, in UCI.

    Returns:
        The weakness, or None when the moves agree, the played move creates none, or the
        best line creates one in its first `QUIET_PLIES` plies. Also None when a bigger
        story stands out: a capture, check or promotion in those plies of the best line or
        of the reply line (the reply may first take back on the played move's square), the
        weakness gone after those reply plies, or a story `no_board_story` finds.

    Raises:
        ValueError: A move is not legal. The message holds no position.
    """
    board = chess.Board(fen)
    played = chess.Move.from_uci(played_uci)
    if not board.is_legal(played):
        raise ValueError("The played move is not legal")
    best_end = board.copy(stack=False)
    best = _replay(best_end, best_line)
    reply_end = board.copy(stack=False)
    reply_end.push(played)
    after = reply_end.copy(stack=False)
    reply = _replay(reply_end, reply_line)
    if not best or best[0] == played:
        return None
    recapture = played.to_square if board.is_capture(played) else None
    if not _quiet(board, best, None) or not _quiet(after, reply, recapture):
        return None
    if pawn_weaknesses(best_end, board.turn) - pawn_weaknesses(board, board.turn):
        return None
    lasting = pawn_weaknesses(reply_end, board.turn)
    found = [w for w in new_weaknesses(board, played) if w in lasting]
    if not found or not no_board_story(board, played):
        return None
    return found[0]
