"""Implicit tactic attempts from real games (H0): each tactic chance becomes found or missed.

A player never sees a puzzle in a game. But after the opponent's mistake there is often one
winning move. When that move is a fork, a pin or a free piece, the game holds an attempt at that
theme, and the player either found it or missed it. These attempts are learner data for H1 and
H2, taken from games instead of from training sessions.

Rules, all thresholds from `premove_chess.move_tags`:
1. Opportunity: the opponent's last move lost 10 or more win-chance points (`MISTAKE_DROP`).
2. Critical: the second-best move loses 10 or more points (`criticality` is "critical").
3. Themes: the rule tagger on the best line, kept to `THEMES`. One attempt per theme.
4. Found: the played move lost under 5 points (`INACCURACY_DROP`). Else missed.

Rules 1 and 4 use the Lichess evals in the dump. Rules 2 and 3 use the product line search,
because the dump has no second line and no best line.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import chess
import chess.engine

from premove_chess import Cp, Eval, Line, Mate
from premove_chess.move_tags import INACCURACY_DROP, MISTAKE_DROP, criticality
from premove_chess.themes import tag_line
from premove_chess.win_chance import mover_drop
from premove_ml.think_lines import MULTIPV, NODES

ATTEMPTS_VERSION = "v1"
"""Bump on any rule change, so attempts from different rules never mix."""
THEMES = ("fork", "pin", "hangingPiece")
"""The H0 themes. Rules v2 of the tagger tag them from one line."""
PV_PLIES = 8
"""Best-line moves passed to the tagger. Forks and pins resolve within a few moves."""


@dataclass(frozen=True, slots=True)
class PvLine:
    """One engine line: its moves in UCI, and the eval from White's view."""

    pv: tuple[str, ...]
    eval: Eval


def search_pv(engine: Any, fen: str) -> list[PvLine]:
    """The product line search (10,000 nodes, MultiPV 2, cleared hash), with each line's moves.

    `think_lines.search` keeps only each line's first move. The tagger needs the whole line.
    """
    infos = engine.analyse(
        chess.Board(fen), chess.engine.Limit(nodes=NODES), multipv=MULTIPV, game=object()
    )
    out = []
    for item in sorted(infos, key=lambda i: int(i.get("multipv", 1))):
        pv, score = item.get("pv"), item.get("score")
        if not pv or score is None or int(item.get("multipv", 1)) > MULTIPV:
            continue
        white = score.white()
        mate = white.mate()
        value: Eval = Mate(mate) if mate is not None else Cp(int(white.score()))
        out.append(PvLine(tuple(m.uci() for m in pv[:PV_PLIES]), value))
    return out


def _eval(row: Mapping[str, Any], when: str) -> Eval | None:
    cp, mate = row.get(f"eval_{when}_cp"), row.get(f"eval_{when}_mate")
    if mate is not None:
        return Mate(int(mate))
    return None if cp is None else Cp(int(cp))


def _drop(row: Mapping[str, Any]) -> float | None:
    """The mover's win-chance loss from the dump's Lichess evals, or None without both evals."""
    before, after = _eval(row, "before"), _eval(row, "after")
    if before is None or after is None:
        return None
    return mover_drop(row["fen_before"], before, after)


def is_opportunity(prev: Mapping[str, Any]) -> bool:
    """True when the opponent's move (a dump row) lost `MISTAKE_DROP` points or more."""
    drop = _drop(prev)
    return drop is not None and drop >= MISTAKE_DROP


def attempts(
    row: Mapping[str, Any], prev: Mapping[str, Any], lines: Sequence[PvLine]
) -> list[dict[str, Any]]:
    """The attempts in one dump position, one per theme. Empty when the rules do not apply.

    Args:
        row: The dump row of the mover's move: `fen_before`, `uci` and the Lichess evals.
        prev: The dump row of the opponent's move just before it.
        lines: `search_pv` on `row["fen_before"]`, best first.

    Returns:
        Dicts with `theme`, `found` and `gap` (win-chance points between the two lines).
    """
    drop = _drop(row)
    if drop is None or not is_opportunity(prev) or not lines:
        return []
    fen = row["fen_before"]
    plain = [Line(line.pv[0], line.eval) for line in lines]
    if criticality(fen, plain) != "critical":
        return []
    gap = mover_drop(fen, lines[0].eval, lines[1].eval)
    tags = tag_line(chess.Board(fen), lines[0].pv)
    found = drop < INACCURACY_DROP
    return [{"theme": t, "found": found, "gap": gap} for t in THEMES if t in tags]
