"""One shared test for every board detector, on study moves whose comment names an idea (c16a).

A detector should fire on moves whose author names its idea, and seldom on the other commented
moves. Accounts are split in two halves: draft a rule on one, judge it once on the other.

Read the lift, not the fire rate. A comment can name an idea about another move, so even "develops a
piece" fires on only a third of the moves that name development.

Usage:
    uv run --package premove-ml python -m premove_ml.detector_bench --half judge
"""

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

import chess

from premove_chess.coach_facts import _reasons
from premove_ml.public_annotations import TAGS, confirms

ROWS = Path("ml/data/study-reasons-v2/rows.jsonl")
MIN_LIFT = 1.5
"""A detector follows its idea when the 95% interval of its lift lies above this."""

Detector = Callable[[chess.Board, chess.Move], bool]

FACT_IDEAS = {
    "saves": "defends",
    "attacks": "attack_piece",
    "pin": "pin",
    "skewer": "pin",
    "discovered": "discovered",
    "fork": "fork",
    "blocks": "threat_stopped",
    "develops": "development",
    "castling": "castling",
}
"""Coach fact kind to the idea an author would name for it."""


@lru_cache(maxsize=8)
def _kinds(fen: str, uci: str) -> frozenset[str]:
    board, move = chess.Board(fen), chess.Move.from_uci(uci)
    return frozenset(r[0] for r in _reasons(board, move, board.san(move)))


def fact_kinds(board: chess.Board, move: chess.Move) -> frozenset[str]:
    """The reason fact kinds the coach has for a move, with no engine."""
    return _kinds(board.fen(), move.uci())


def _has_fact(kind: str, board: chess.Board, move: chess.Move) -> bool:
    return kind in fact_kinds(board, move)


def _confirms(tag: str, board: chess.Board, move: chess.Move) -> bool:
    return confirms(board, move, tag)


DETECTORS: dict[str, tuple[str, Detector]] = {
    **{f"fact {k}": (idea, partial(_has_fact, k)) for k, idea in FACT_IDEAS.items()},
    **{f"check {t}": (t, partial(_confirms, t)) for t in TAGS},
}
"""Name to the idea it claims and the detector. Add a new rule here to score it."""


@dataclass(frozen=True)
class Score:
    """How one detector does on one half."""

    name: str
    idea: str
    named: int
    recall: float
    """Share of the moves that name the idea where it fires."""
    others: float
    """Share of the other commented moves where it fires."""

    total: int
    """All the moves of the half."""

    @property
    def lift(self) -> float:
        """How much more often it fires on named moves than on the others."""
        return self.recall / self.others if self.others else 0.0

    @property
    def interval(self) -> tuple[float, float] | None:
        """The 95% interval of the lift (log ratio). None with no fires on one side.

        It treats moves as independent. Moves of one author are not, so it is a little narrow.
        """
        a, b = self.recall * self.named, self.others * (self.total - self.named)
        if a < 0.5 or b < 0.5:
            return None
        spread = 1.96 * math.sqrt((1 - self.recall) / a + (1 - self.others) / b)
        return self.lift * math.exp(-spread), self.lift * math.exp(spread)

    @property
    def verdict(self) -> str:
        """Follows its idea, no link to it, or unclear."""
        if self.interval is None:
            return "unclear"
        low, high = self.interval
        return "follows" if low >= MIN_LIFT else "no link" if high < MIN_LIFT else "unclear"


def half_of(account: str) -> str:
    """The half an account belongs to. One account never sits in both."""
    return "judge" if int(hashlib.md5(account.encode()).hexdigest(), 16) % 2 else "draft"


def bench(
    rows: Iterable[Mapping[str, Any]],
    half: str,
    detectors: Mapping[str, tuple[str, Detector]] = DETECTORS,
) -> list[Score]:
    """Score every detector on the rows of one half. Rows with an invalid board drop out."""
    moves: Counter[str] = Counter()
    fires: Counter[tuple[str, bool]] = Counter()
    total = 0
    for row in rows:
        if half_of(row["account"]) != half:
            continue
        board = chess.Board(row["fen"])
        move = chess.Move.from_uci(row["move"])
        if not board.is_valid() or move not in board.legal_moves:
            continue
        total += 1
        named = set(row["tags"])
        moves.update(named)
        for name, (idea, detect) in detectors.items():
            if detect(board, move):
                fires[name, idea in named] += 1
    out = []
    for name, (idea, _) in detectors.items():
        yes, no = moves[idea], total - moves[idea]
        recall = fires[name, True] / yes if yes else 0.0
        others = fires[name, False] / no if no else 0.0
        out.append(Score(name, idea, yes, recall, others, total))
    return out


def table(scores: Sequence[Score]) -> str:
    """A Markdown table, best lift first."""
    lines = ["| Detector | Idea | Named | Fires | Others | Lift | Verdict |", "|" + "---|" * 7]
    for s in sorted(scores, key=lambda s: -s.lift):
        span = f" ({s.interval[0]:.1f} to {s.interval[1]:.1f})" if s.interval else ""
        lines.append(
            f"| {s.name} | {s.idea} | {s.named} | {s.recall:.0%} | {s.others:.0%} "
            f"| {s.lift:.1f}{span} | {s.verdict} |"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Print the score table of one half."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--rows", type=Path, default=ROWS)
    parser.add_argument("--half", choices=("draft", "judge"), default="draft")
    args = parser.parse_args(argv)
    if not args.rows.exists():
        print(f"error: {args.rows} not found. It is local data, not in the repo.", file=sys.stderr)
        return 1
    with args.rows.open(encoding="utf-8") as f:
        print(table(bench(map(json.loads, f), args.half)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
