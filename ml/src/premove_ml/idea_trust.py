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
from premove_chess.slide_ideas import (
    IdeaMove,
    fell_behind,
    gave_up_pair,
    give_up,
    home_lag,
    wasted,
)
from premove_chess.slides import Slide
from premove_ml.slide_audit import BANDS, _load, pick, run, sides
from premove_ml.think_lines import ENGINE_JS

CHEAP = 1.0
"""Under this cost the give-up move makes a decoy."""
SHOWN, DECOYS = 30, 15


def own_moves(row: Mapping[str, Any]) -> list[IdeaMove]:
    """The slide's own moves, with the engine's SAN lines as UCI."""
    board, out = chess.Board(row["start_fen"]), []
    for i, san in enumerate(row["line"].split()):
        move = board.parse_san(san)
        if i % 2 == 0:
            own = row["moves"][i // 2]
            line = _ucis(board, own["best_line"])
            out.append(IdeaMove(board.fen(), move.uci(), own["drop"], line))
        board.push(move)
    return out


def _ucis(board: chess.Board, line: str) -> tuple[str, ...]:
    """The moves of a numbered SAN line. A Black first move is one token: "1...e5"."""
    at = board.copy(stack=False)
    return tuple(
        at.push_san(san).uci() for token in line.split() if (san := token.rpartition(".")[2])
    )


def pair_verdict(row: Mapping[str, Any]) -> str | None:
    """`shown` when the rule holds, `decoy` when the give-up was cheap, else None."""
    moves = own_moves(row)
    index = give_up(moves, row["end_fen"])
    if index is None:
        return None
    if gave_up_pair(moves, row["end_fen"]):
        return "shown"
    return "decoy" if moves[index].drop < CHEAP else None


def development_verdict(row: Mapping[str, Any]) -> str | None:
    """`shown` when the rule holds, `decoy` when the mover wasted nothing and is not behind."""
    moves, end = own_moves(row), chess.Board(row["end_fen"])
    if fell_behind(moves, row["end_fen"]):
        return "shown"
    mover = chess.Board(row["start_fen"]).turn
    level = undeveloped(end, mover) >= 1 and home_lag(row["end_fen"], mover) <= 0
    return "decoy" if level and wasted(moves) == 0 else None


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
