"""Two futures (research c9 PR C): the best line and the played line, side by side.

A positional mistake has no refutation to show. Right after the move both boards look alike.
The reveal plays both futures forward until the difference shows on the board.
See `plans/c9c-two-futures.md`.

Each future holds UCI moves from the start position and, per ply, the mover's win chance from
a shallow search (depth 1). A shallow search sees the board and the captures, not deep plans,
so a shallow gap is a gap that has become visible. The engine runs outside this module.

The reveal stops at the first ply where:
1. Gap: the best future's win chance beats the played future's by `GAP` points or more.
2. Finding: a detector finding (`slides.findings`) sits on one board and not the other.
   Open diagonals are left out, since every bishop move changes them.
Otherwise it stops after `PLIES` plies, or at the shorter future's end.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import chess

from premove_chess.relations import Hanging, threatened
from premove_chess.slides import Finding, findings, material

PLIES = 6
GAP = 5.0
SKIP_KINDS = frozenset({"diagonal"})


@dataclass(frozen=True)
class Future:
    """UCI moves from the start, and the mover's shallow win chance (0 to 100) after each."""

    moves: Sequence[str]
    wins: Sequence[float]


@dataclass(frozen=True)
class Reveal:
    """Both futures at the stop ply. `reason` is "gap", "finding" or "end".

    `gap` is the best future's win chance minus the played one's. `material` is the mover's
    material in the best future minus the played one, in pawns. The `*_only` lists hold
    findings and threats on one board and not the other.
    """

    plies: int
    reason: str
    gap: float
    best_fen: str
    played_fen: str
    best_only: list[Finding]
    played_only: list[Finding]
    material: int
    best_threats: list[Hanging]
    played_threats: list[Hanging]


def _boards(fen: str, moves: Sequence[str]) -> list[chess.Board]:
    board = chess.Board(fen)
    out = []
    for uci in moves:
        board.push_uci(uci)
        out.append(board.copy(stack=False))
    return out


def _findings(board: chess.Board) -> frozenset[Finding]:
    return frozenset(f for f in findings(board) if f.kind not in SKIP_KINDS)


def _threats(board: chess.Board) -> dict[tuple[chess.Color, chess.Square], Hanging]:
    """Pieces either side would win if it moved next, keyed by colour and square."""
    return {(h.color, h.square): h for c in chess.COLORS for h in threatened(board, c)}


def reveal(fen: str, best: Future, played: Future) -> Reveal:
    """Play both futures from `fen` until a visible gap or a finding sets them apart."""
    for future in (best, played):
        if len(future.moves) != len(future.wins):
            raise ValueError("each move needs one win chance")
    plies = min(len(best.moves), len(played.moves), PLIES)
    if plies == 0:
        raise ValueError("a future needs at least one move")
    ours = _boards(fen, best.moves[:plies])
    theirs = _boards(fen, played.moves[:plies])
    reason, stop = "end", plies
    for i in range(plies):
        if best.wins[i] - played.wins[i] >= GAP:
            reason, stop = "gap", i + 1
            break
        if _findings(ours[i]) != _findings(theirs[i]):
            reason, stop = "finding", i + 1
            break
    a, b = ours[stop - 1], theirs[stop - 1]
    fa, fb = _findings(a), _findings(b)
    ta, tb = _threats(a), _threats(b)
    sign = 1 if chess.Board(fen).turn == chess.WHITE else -1
    return Reveal(
        plies=stop,
        reason=reason,
        gap=round(best.wins[stop - 1] - played.wins[stop - 1], 1),
        best_fen=a.fen(),
        played_fen=b.fen(),
        best_only=sorted(fa - fb),
        played_only=sorted(fb - fa),
        material=sign * (material(a.fen()) - material(b.fen())),
        best_threats=[ta[k] for k in sorted(ta.keys() - tb.keys())],
        played_threats=[tb[k] for k in sorted(tb.keys() - ta.keys())],
    )
