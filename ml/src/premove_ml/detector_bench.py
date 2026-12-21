"""One shared test for every board detector, on study moves whose comment names an idea (c16a).

A detector should fire on moves whose author names its idea, and seldom on the other commented
moves. Accounts are split in two halves: draft a rule on one, judge it once on the other.

Read the lift, not the fire rate. A comment can name an idea about another move, so even "develops a
piece" fires on only a third of the moves that name development.

A new rule lives in its own file until it passes. The file holds `DETECTORS`, name to (idea,
function). The function gets the board, the move and the evidence row of the move (`evidence_bank`),
or None without `--bank`. Each new rule gets one run on the judge half. `judged.jsonl` records it.

Usage:
    uv run --package premove-ml python -m premove_ml.detector_bench --half draft
    uv run --package premove-ml python -m premove_ml.detector_bench --rules my_rules.py --bank
"""

import argparse
import hashlib
import json
import math
import runpy
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

import chess

from premove_chess.coach_facts import _reasons
from premove_chess.guards import guarded
from premove_ml.evidence_bank import load_bank
from premove_ml.public_annotations import TAGS, confirms

ROWS = Path("ml/data/study-reasons-v2/rows.jsonl")
MIN_LIFT = 1.5
"""A detector follows its idea when the 95% interval of its lift lies above this."""

Evidence = Mapping[str, Any]
Detector = Callable[[chess.Board, chess.Move, Evidence | None], bool]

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


def _has_fact(kind: str, board: chess.Board, move: chess.Move, _: Evidence | None) -> bool:
    return kind in fact_kinds(board, move)


def _confirms(tag: str, board: chess.Board, move: chess.Move, _: Evidence | None) -> bool:
    return confirms(board, move, tag)


def _guards(board: chess.Board, move: chess.Move, _: Evidence | None) -> bool:
    return bool(guarded(board, move))


DETECTORS: dict[str, tuple[str, Detector]] = {
    **{f"fact {k}": (idea, partial(_has_fact, k)) for k, idea in FACT_IDEAS.items()},
    "rule guards": ("defends", _guards),
    **{f"check {t}": (t, partial(_confirms, t)) for t in TAGS},
}
"""Name to the idea it claims and the detector: the shipped rules."""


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
    bank: Mapping[tuple[str, str], Evidence] | None = None,
) -> list[Score]:
    """Score every detector on the rows of one half. Rows with an invalid board drop out.

    With a bank, rows without evidence drop out too.
    """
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
        evidence = None if bank is None else bank.get((row["fen"], row["move"]))
        if bank is not None and evidence is None:
            continue
        total += 1
        named = set(row["tags"])
        moves.update(named)
        for name, (idea, detect) in detectors.items():
            if detect(board, move, evidence):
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


def load_rules(path: Path) -> dict[str, tuple[str, Detector]]:
    """The `DETECTORS` of a rule file. Run only files written in this project."""
    rules: dict[str, tuple[str, Detector]] = runpy.run_path(str(path))["DETECTORS"]
    return rules


def judged_before(log: Path, names: Iterable[str]) -> list[str]:
    """The names that already had their run on the judge half."""
    if not log.exists():
        return []
    lines = log.read_text(encoding="utf-8").splitlines()
    return sorted({json.loads(line)["name"] for line in lines} & set(names))


def record(log: Path, scores: Iterable[Score]) -> None:
    """Note the judge run of each rule."""
    with log.open("a", encoding="utf-8", newline="\n") as f:
        for s in scores:
            f.write(json.dumps({"name": s.name, "idea": s.idea, "verdict": s.verdict}) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Print the score table of one half."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--rows", type=Path, default=ROWS)
    parser.add_argument("--half", choices=("draft", "judge"), default="draft")
    parser.add_argument("--rules", type=Path, help="score the rules of this file instead")
    parser.add_argument("--bank", action="store_true", help="pass the evidence rows to the rules")
    args = parser.parse_args(argv)
    if not args.rows.exists():
        print(f"error: {args.rows} not found. It is local data, not in the repo.", file=sys.stderr)
        return 1
    detectors = load_rules(args.rules) if args.rules else DETECTORS
    log = args.rows.with_name("judged.jsonl")
    new_judge = bool(args.rules) and args.half == "judge"
    if new_judge and (seen := judged_before(log, detectors)):
        print(f"error: already judged: {', '.join(seen)}. Draft a new rule.", file=sys.stderr)
        return 1
    bank = load_bank(args.rows.with_name("evidence")) if args.bank else None
    with args.rows.open(encoding="utf-8") as f:
        scores = bench(map(json.loads, f), args.half, detectors, bank)
    if new_judge:
        record(log, scores)
    print(table(scores))
    return 0


if __name__ == "__main__":
    sys.exit(main())
