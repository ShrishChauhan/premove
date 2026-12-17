"""Slow slides (research c8): a quiet run of own moves that loses win chance with no mistake.

Positional loss often arrives as several small drops, while tactics lose at once. The
per-move mistake line (`MISTAKE_DROP`) never sees such a run. See
`plans/research-c8-slow-slides.md`.

A slide is a run of 3 to 8 own moves where:
1. No move drops `MISTAKE_DROP` points or more.
2. The mover's win chance before the first move lies between 20 and 80.
3. The net loss is 10 points or more: win chance before the first move minus win chance
   before the own move after the run (the end point).
4. Material balance is the same at the start and at the end point.
5. The loss holds: two own moves after the end point, the mover is still 8 or more points
   below the start. A game side without those moves has no slide there.
Overlapping runs merge. Each group keeps its biggest-net window, the shorter one on a tie.

The detector diff names what changed: `premove_chess.concepts` findings for both sides at
the end point that were not there at the start (appeared), and the reverse (gone).
"""

from collections.abc import Sequence
from dataclasses import dataclass

import chess

from premove_chess import concepts
from premove_chess.move_tags import MISTAKE_DROP

MIN_MOVES = 3
MAX_MOVES = 8
START_LOW = 20.0
START_HIGH = 80.0
NET_LOSS = 10.0
HOLD_LOSS = 8.0
HOLD_MOVES = 2
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


@dataclass(frozen=True)
class OwnMove:
    """One own move of a game side: FEN before it, mover win chance before (0 to 100), drop."""

    ply: int
    fen: str
    win: float
    drop: float


@dataclass(frozen=True, order=True)
class Finding:
    """One detector finding. `at` is a square, or a file for the file kinds."""

    kind: str
    color: chess.Color
    at: int

    def text(self) -> str:
        """A short phrase such as "White isolated pawn d4"."""
        side = "White" if self.color == chess.WHITE else "Black"
        if self.kind in _FILE_KINDS:
            where = f"{chess.FILE_NAMES[self.at]}-file"
        elif self.kind == "bishop_pair":
            where = ""
        else:
            where = chess.square_name(self.at)
        return " ".join(p for p in (side, _NAMES[self.kind], where) if p)


_FILE_KINDS = {"open_file", "half_open_file"}
_NAMES = {
    "isolated": "isolated pawn",
    "doubled": "doubled pawn",
    "backward": "backward pawn",
    "passed": "passed pawn",
    "open_file": "open",
    "half_open_file": "half-open",
    "hole": "hole",
    "outpost": "outpost",
    "outpost_held": "piece on outpost",
    "diagonal": "open diagonal from",
    "bishop_pair": "bishop pair",
    "rook_seventh": "rook on seventh",
    "rook_open_file": "rook on open file",
}


def findings(board: chess.Board) -> frozenset[Finding]:
    """Every detector finding on the board, both sides. Files count only when usable."""
    out = {Finding("isolated", p.color, p.square) for p in concepts.isolated_pawns(board)}
    out |= {Finding("doubled", p.color, p.square) for p in concepts.doubled_pawns(board)}
    out |= {Finding("backward", p.color, p.square) for p in concepts.backward_pawns(board)}
    out |= {Finding("passed", p.color, p.square) for p in concepts.passed_pawns(board)}
    out |= {Finding("open_file", f.color, f.file) for f in concepts.usable_open_files(board)}
    out |= {
        Finding("half_open_file", f.color, f.file) for f in concepts.usable_half_open_files(board)
    }
    out |= {Finding("hole", h.color, h.square) for h in concepts.holes(board)}
    for o in concepts.outposts(board):
        if not o.rim:
            out.add(Finding("outpost_held" if o.piece else "outpost", o.color, o.square))
    out |= {Finding("diagonal", d.color, d.square) for d in concepts.open_diagonals(board)}
    out |= {Finding("bishop_pair", c, 0) for c in concepts.bishop_pair(board)}
    out |= {Finding("rook_seventh", r.color, r.square) for r in concepts.rooks_on_seventh(board)}
    out |= {
        Finding("rook_open_file", r.color, r.square) for r in concepts.rooks_on_open_files(board)
    }
    return frozenset(out)


def detector_diff(start_fen: str, end_fen: str) -> tuple[list[Finding], list[Finding]]:
    """Findings that appeared between the two boards, and findings that went. Sorted."""
    start = findings(chess.Board(start_fen))
    end = findings(chess.Board(end_fen))
    return sorted(end - start), sorted(start - end)


def material(fen: str) -> int:
    """White's material minus Black's, in pawns (P 1, N 3, B 3, R 5, Q 9)."""
    board = chess.Board(fen)
    return sum(
        value * (len(board.pieces(piece, chess.WHITE)) - len(board.pieces(piece, chess.BLACK)))
        for piece, value in VALUES.items()
    )


@dataclass(frozen=True)
class Slide:
    """A slow slide. Plies are the first and last own move in the run."""

    first_ply: int
    last_ply: int
    start_win: float
    end_win: float
    net: float
    worst_ply: int
    worst_drop: float
    start_fen: str
    end_fen: str
    appeared: list[Finding]
    gone: list[Finding]


def _windows(moves: Sequence[OwnMove]) -> list[tuple[int, int]]:
    """Every (first, end point) index pair that meets rules 1 to 5."""
    out = []
    for i, first in enumerate(moves):
        if not START_LOW <= first.win <= START_HIGH:
            continue
        for end in range(i + MIN_MOVES, min(i + MAX_MOVES, len(moves) - 1 - HOLD_MOVES) + 1):
            if any(m.drop >= MISTAKE_DROP for m in moves[i:end]):
                break
            if first.win - moves[end].win < NET_LOSS:
                continue
            if first.win - moves[end + HOLD_MOVES].win < HOLD_LOSS:
                continue
            if material(first.fen) != material(moves[end].fen):
                continue
            out.append((i, end))
    return out


def find_slides(moves: Sequence[OwnMove]) -> list[Slide]:
    """Slow slides in one game side's own moves, in order. Overlapping runs merge."""
    groups: list[list[tuple[int, int]]] = []
    for window in _windows(moves):
        # Windows come sorted by first index, so an overlap can only touch the last group.
        if groups and window[0] < max(end for _, end in groups[-1]):
            groups[-1].append(window)
        else:
            groups.append([window])
    out = []
    for group in groups:
        i, end = max(group, key=lambda w: (moves[w[0]].win - moves[w[1]].win, w[0] - w[1]))
        run = moves[i:end]
        worst = max(run, key=lambda m: m.drop)
        appeared, gone = detector_diff(moves[i].fen, moves[end].fen)
        out.append(
            Slide(
                first_ply=moves[i].ply,
                last_ply=moves[end - 1].ply,
                start_win=moves[i].win,
                end_win=moves[end].win,
                net=moves[i].win - moves[end].win,
                worst_ply=worst.ply,
                worst_drop=worst.drop,
                start_fen=moves[i].fen,
                end_fen=moves[end].fen,
                appeared=appeared,
                gone=gone,
            )
        )
    return out
