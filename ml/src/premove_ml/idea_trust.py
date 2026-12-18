"""Trust checks for single coach ideas on slow slides (research c12a and c12b).

- pair: "you gave up the bishop pair". The move that gave it up cost points, the engine's best
  line kept the pair, and the opponent ends with more bishops.
- development: "you fell behind in development". Two or more costly moves did not develop when
  the engine's line did, and the mover ends behind with two or more pieces at home.

The output mixes shown slides with decoys for a blind read.

Usage:
    uv run --package premove-ml python -m premove_ml.idea_trust --idea development --dump <positions-v2>
"""

import argparse
import json
import random
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from premove_chess.plan_terms import undeveloped
from premove_chess.slides import Slide
from premove_ml.slide_audit import BANDS, _load, pick, run, sides
from premove_ml.think_lines import ENGINE_JS

COST = 3.0
"""Win-chance points a move must cost to count against the mover."""
CHEAP = 1.0
"""Under this cost the give-up move makes a decoy."""
SHOWN, DECOYS = 30, 15
WASTED = 2
"""Costly moves that did not develop, at least, to show the development idea."""
HOME = 2
"""Knights and bishops still at home at the end, at least, to show the development idea."""


def has_pair(board: chess.Board, color: chess.Color) -> bool:
    """Bishops on both square colors."""
    bishops = board.pieces(chess.BISHOP, color)
    return bool(bishops & chess.BB_LIGHT_SQUARES) and bool(bishops & chess.BB_DARK_SQUARES)


def give_up(row: Mapping[str, Any]) -> tuple[int, chess.Board] | None:
    """The index of the own move that gave up the pair for good, and the board before it."""
    board = chess.Board(row["start_fen"])
    mover = board.turn
    boards = [board.copy(stack=False)]
    for i, san in enumerate(row["line"].split(), 1):
        board.push_san(san)
        if i % 2 == 0:
            boards.append(board.copy(stack=False))
    if has_pair(boards[-1], mover):
        return None
    held = [i for i, b in enumerate(boards) if has_pair(b, mover)]
    return (held[-1], boards[held[-1]]) if held else None


def _sans(line: str) -> list[str]:
    """The moves of a numbered SAN line. A Black first move is one token: "1...e5"."""
    return [san for token in line.split() if (san := token.rpartition(".")[2])]


def keeps_pair(board: chess.Board, line: str) -> bool:
    """The mover still has the pair at the end of a numbered SAN line."""
    mover, end = board.turn, board.copy(stack=False)
    for san in _sans(line):
        end.push_san(san)
    return has_pair(end, mover)


def fewer_bishops(row: Mapping[str, Any]) -> bool:
    """The opponent ends the slide with more bishops, so the trade was not bishop for bishop."""
    mover, end = chess.Board(row["start_fen"]).turn, chess.Board(row["end_fen"])
    own, other = (len(end.pieces(chess.BISHOP, c)) for c in (mover, not mover))
    return own < other


def pair_verdict(row: Mapping[str, Any]) -> str | None:
    """`shown` when the rule holds, `decoy` when the give-up was cheap, else None."""
    found = give_up(row)
    if found is None:
        return None
    move = row["moves"][found[0]]
    costly = move["drop"] >= COST and keeps_pair(found[1], move["best_line"])
    if costly and fewer_bishops(row):
        return "shown"
    return "decoy" if move["drop"] < CHEAP else None


def develops(board: chess.Board, move: chess.Move) -> bool:
    """A knight or bishop leaves home, or the king castles."""
    if board.is_castling(move):
        return True
    after = board.copy(stack=False)
    after.push(move)
    return undeveloped(after, board.turn) < undeveloped(board, board.turn)


def line_develops(board: chess.Board, line: str) -> bool:
    """The side to move develops somewhere in a numbered SAN line."""
    mover, at = board.turn, board.copy(stack=False)
    for san in _sans(line):
        move = at.parse_san(san)
        if at.turn == mover and develops(at, move):
            return True
        at.push(move)
    return False


def wasted(row: Mapping[str, Any]) -> int:
    """Own moves that cost `COST` or more and did not develop when the engine's line did."""
    board, count = chess.Board(row["start_fen"]), 0
    for i, san in enumerate(row["line"].split()):
        move = board.parse_san(san)
        if i % 2 == 0:
            own = row["moves"][i // 2]
            count += (
                own["drop"] >= COST
                and not develops(board, move)
                and line_develops(board, own["best_line"])
            )
        board.push(move)
    return count


def development_verdict(row: Mapping[str, Any]) -> str | None:
    """`shown` when the rule holds, `decoy` when the mover wasted nothing and is not behind."""
    start, end = chess.Board(row["start_fen"]), chess.Board(row["end_fen"])
    mover = start.turn
    home = undeveloped(end, mover)
    before, after = (undeveloped(b, mover) - undeveloped(b, not mover) for b in (start, end))
    count = wasted(row)
    if count >= WASTED and home >= HOME and after >= 1 and after >= before:
        return "shown"
    return "decoy" if count == 0 and home >= 1 and after <= 0 else None


def _pair_gone(slide: Slide) -> bool:
    return any("bishop pair" in f.text() for f in slide.gone)


def _some_at_home(slide: Slide) -> bool:
    return undeveloped(chess.Board(slide.end_fen), chess.Board(slide.start_fen).turn) >= 1


@dataclass(frozen=True)
class Idea:
    """One idea: which slides to read, its rule, and where its fresh slides come from."""

    fits: Callable[[Slide], bool]
    verdict: Callable[[Mapping[str, Any]], str | None]
    buckets: range
    seed: int


IDEAS = {
    # Round 1 used buckets 23 to 25 with seed 23. Its rule had no `fewer_bishops` and failed.
    "pair": Idea(_pair_gone, pair_verdict, range(26, 30), 26),
    "development": Idea(_some_at_home, development_verdict, range(30, 40), 30),
}


def blind(
    rows: Sequence[Mapping[str, Any]], verdict: Callable[[Mapping[str, Any]], str | None], seed: int
) -> list[dict[str, Any]]:
    """Up to `SHOWN` shown slides and `DECOYS` decoys in random order, with their label."""
    by: dict[str, list[dict[str, Any]]] = {"shown": [], "decoy": []}
    for row in rows:
        if row["kept"] and (label := verdict(row)):
            by[label].append(dict(row) | {"label": label})
    out = by["shown"][:SHOWN] + by["decoy"][:DECOYS]
    random.Random(seed).shuffle(out)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Collect slides, apply the rule, and write the read file and its key."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--idea", choices=sorted(IDEAS), required=True)
    p.add_argument("--dump", type=Path, required=True)
    p.add_argument("--month", default="2026-11")
    p.add_argument("--engine", type=Path, default=ENGINE_JS)
    p.add_argument("--out", type=Path, required=True, help="a new folder for each round")
    args = p.parse_args(argv)
    idea = IDEAS[args.idea]
    slides, read = 0, []
    for bucket in idea.buckets:
        for band, (low, high) in BANDS.items():
            rows = _load(args.dump, args.month, bucket, low, high, idea.seed)
            found = [(g, band, s) for g, s in pick(sides(rows, low, high), idea.seed)]
            slides += len(found)
            read += run([x for x in found if idea.fits(x[2])], rows, args.engine)
        labels = [idea.verdict(r) for r in read if r["kept"]]
        counts = {k: labels.count(k) for k in ("shown", "decoy")}
        print(f"bucket {bucket}: slides {slides}, read and kept {len(labels)}, {counts}")
        if counts["shown"] >= SHOWN and counts["decoy"] >= DECOYS:
            break
    args.out.mkdir(parents=True, exist_ok=True)
    chosen = blind(read, idea.verdict, idea.seed)
    key = {i: r["label"] for i, r in enumerate(chosen, 1)}
    (args.out / "key.json").write_text(json.dumps(key), "utf-8")
    lines = [
        {k: r[k] for k in ("mover", "start_fen", "end_fen", "line", "rescored_net")}
        | {"best_lines": [m["best_line"] for m in r["moves"]]}
        for r in chosen
    ]
    (args.out / "read.json").write_text(json.dumps(lines, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
