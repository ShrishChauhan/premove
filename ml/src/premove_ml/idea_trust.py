"""Trust check for one coach idea (research c12a): "you gave up the bishop pair".

The rule shows the idea on a slow slide only when the move that gave up the pair cost points and
the engine's best line kept the pair, and the opponent ends with more bishops. The output mixes shown slides with decoys for a blind read.

Usage:
    uv run --package premove-ml python -m premove_ml.pair_trust --dump <positions-v2>
"""

import argparse
import json
import random
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess

from premove_ml.paths import DATA_DIR
from premove_ml.slide_audit import BANDS, _load, pick, run, sides
from premove_ml.think_lines import ENGINE_JS

COST = 3.0
"""Win-chance points the give-up move must cost to show the idea."""
CHEAP = 1.0
"""Under this cost the give-up move makes a decoy."""
SHOWN, DECOYS = 30, 15
SEED = 26
BUCKETS = range(26, 40)
"""Round 1 used buckets 23 to 25 with seed 23. Its rule had no `fewer_bishops` and failed."""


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


def keeps_pair(board: chess.Board, line: str) -> bool:
    """The mover still has the pair at the end of a numbered SAN line."""
    mover, end = board.turn, board.copy(stack=False)
    for token in line.split():
        # A Black first move is one token with its number: "1...e5".
        if san := token.rpartition(".")[2]:
            end.push_san(san)
    return has_pair(end, mover)


def fewer_bishops(row: Mapping[str, Any]) -> bool:
    """The opponent ends the slide with more bishops, so the trade was not bishop for bishop."""
    mover, end = chess.Board(row["start_fen"]).turn, chess.Board(row["end_fen"])
    own, other = (len(end.pieces(chess.BISHOP, c)) for c in (mover, not mover))
    return own < other


def verdict(row: Mapping[str, Any]) -> str | None:
    """`shown` when the rule holds, `decoy` when the give-up was cheap, else None."""
    found = give_up(row)
    if found is None:
        return None
    move = row["moves"][found[0]]
    costly = move["drop"] >= COST and keeps_pair(found[1], move["best_line"])
    if costly and fewer_bishops(row):
        return "shown"
    return "decoy" if move["drop"] < CHEAP else None


def blind(rows: Sequence[Mapping[str, Any]], seed: int = SEED) -> list[dict[str, Any]]:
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
    p.add_argument("--dump", type=Path, required=True)
    p.add_argument("--month", default="2026-11")
    p.add_argument("--engine", type=Path, default=ENGINE_JS)
    p.add_argument("--out", type=Path, default=DATA_DIR / "concept" / "pair-trust-v2")
    args = p.parse_args(argv)
    slides, read = 0, []
    for bucket in BUCKETS:
        for band, (low, high) in BANDS.items():
            rows = _load(args.dump, args.month, bucket, low, high, SEED)
            found = [(g, band, s) for g, s in pick(sides(rows, low, high), SEED)]
            slides += len(found)
            gone = [x for x in found if any("bishop pair" in f.text() for f in x[2].gone)]
            read += run(gone, rows, args.engine)
        labels = [verdict(r) for r in read if r["kept"]]
        counts = {k: labels.count(k) for k in ("shown", "decoy")}
        print(f"bucket {bucket}: slides {slides}, kept with a lost pair {len(labels)}, {counts}")
        if counts["shown"] >= SHOWN and counts["decoy"] >= DECOYS:
            break
    args.out.mkdir(parents=True, exist_ok=True)
    chosen = blind(read)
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
