"""Two futures (research c9 PR C): the best line and the played line, side by side.

A positional mistake has no refutation to show. Right after the move both boards look alike.
The reveal plays both futures forward until the difference shows on the board.
See `plans/c9c-two-futures.md`, round 2.

Each future holds UCI moves from the start position and, per ply, the mover's win chance from
the engine. The win chances are reported, never used to stop. The engine runs outside.

The reveal stops at the first ply from `FIRST` on where both hold:
1. Quiet: in both futures the last move is not a capture and no capture on the next ply pays.
2. Finding: a detector finding (`slides.findings`) holds 2 plies in a row in one future and
   the other future lacks it. Open diagonals are left out. A hole counts only when its square
   is empty on both boards.
Otherwise it stops after `PLIES` plies, or at the shorter future's end.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import chess

from premove_chess.relations import Hanging, threatened, win
from premove_chess.slides import Finding, findings, material

PLIES = 6
FIRST = 4
SKIP_KINDS = frozenset({"diagonal"})


@dataclass(frozen=True)
class Future:
    """UCI moves from the start, and the mover's win chance (0 to 100) after each."""

    moves: Sequence[str]
    wins: Sequence[float]


@dataclass(frozen=True)
class Reveal:
    """Both futures at the stop ply. `reason` is "finding" or "end".

    `gap` is the best future's win chance minus the played one's at the stop ply. `material`
    is the mover's material in the best future minus the played one, in pawns. The `*_only`
    lists hold lasting findings and threats on one board and not the other.
    """

    plies: int
    reason: str
    gap: float
    best_win: float
    played_win: float
    best_fen: str
    played_fen: str
    best_only: list[Finding]
    played_only: list[Finding]
    material: int
    best_threats: list[Hanging]
    played_threats: list[Hanging]


@dataclass(frozen=True)
class _Ply:
    board: chess.Board
    capture: bool


def _plies(fen: str, moves: Sequence[str]) -> list[_Ply]:
    board = chess.Board(fen)
    out = []
    for uci in moves:
        move = chess.Move.from_uci(uci)
        capture = board.is_capture(move)
        board.push(move)
        out.append(_Ply(board.copy(stack=False), capture))
    return out


def _quiet(ply: _Ply) -> bool:
    """The last move took nothing, and the side to move wins nothing by a capture."""
    board = ply.board
    if ply.capture:
        return False
    return not any(win(board, m.to_square) > 0 for m in board.legal_moves if board.is_capture(m))


def _findings(board: chess.Board) -> frozenset[Finding]:
    return frozenset(f for f in findings(board) if f.kind not in SKIP_KINDS)


def _lasting(mine: Sequence[_Ply], other: Sequence[_Ply], i: int) -> list[Finding]:
    """Findings on `mine` at plies i - 1 and i that `other` lacks at ply i."""
    here, there = mine[i].board, other[i].board
    held = _findings(here)
    if i > 0:
        held &= _findings(mine[i - 1].board)
    out = held - _findings(there)
    empty = {s for s in chess.SQUARES if here.piece_at(s) is None and there.piece_at(s) is None}
    return sorted(f for f in out if f.kind != "hole" or f.at in empty)


def _threats(board: chess.Board) -> dict[tuple[chess.Color, chess.Square], Hanging]:
    """Pieces either side would win if it moved next, keyed by colour and square."""
    return {(h.color, h.square): h for c in chess.COLORS for h in threatened(board, c)}


def reveal(fen: str, best: Future, played: Future) -> Reveal:
    """Play both futures from `fen` until a lasting finding sets them apart on a quiet ply."""
    for future in (best, played):
        if len(future.moves) != len(future.wins):
            raise ValueError("each move needs one win chance")
    plies = min(len(best.moves), len(played.moves), PLIES)
    if plies == 0:
        raise ValueError("a future needs at least one move")
    ours = _plies(fen, best.moves[:plies])
    theirs = _plies(fen, played.moves[:plies])
    reason, stop = "end", plies
    for i in range(FIRST - 1, plies):
        if not (_quiet(ours[i]) and _quiet(theirs[i])):
            continue
        if _lasting(ours, theirs, i) or _lasting(theirs, ours, i):
            reason, stop = "finding", i + 1
            break
    i = stop - 1
    a, b = ours[i].board, theirs[i].board
    ta, tb = _threats(a), _threats(b)
    sign = 1 if chess.Board(fen).turn == chess.WHITE else -1
    return Reveal(
        plies=stop,
        reason=reason,
        gap=round(best.wins[i] - played.wins[i], 1),
        best_win=best.wins[i],
        played_win=played.wins[i],
        best_fen=a.fen(),
        played_fen=b.fen(),
        best_only=_lasting(ours, theirs, i),
        played_only=_lasting(theirs, ours, i),
        material=sign * (material(a.fen()) - material(b.fen())),
        best_threats=[ta[k] for k in sorted(ta.keys() - tb.keys())],
        played_threats=[tb[k] for k in sorted(tb.keys() - ta.keys())],
    )
