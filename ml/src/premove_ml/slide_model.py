"""What positional changes cost over several quiet moves (research c11 round 2).

One move rarely changes a positional feature, so c11's single-move rows could not price one.
Here a row is a quiet window: 3 to 8 own moves with no mistake by either side and equal material
at both ends. The inputs are what changed between the two boards. The target is the mover's
win-chance loss over the window. Windows are picked without looking at the target.

Gate 1: LightGBM with the concept inputs explains 0.05 more variance on held-out games than
LightGBM without them. See `plans/c11b-slide-combiner.md`.

Usage:
    uv run --package premove-ml python -m premove_ml.slide_model --dump <positions-v2/2026-11>
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from itertools import groupby
from pathlib import Path
from typing import Any

import chess
import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess import plan_terms
from premove_chess.concept_delta import CONCEPT_INPUTS, _side_values
from premove_chess.move_tags import MISTAKE_DROP
from premove_chess.slides import (
    MAX_MOVES,
    MIN_MOVES,
    START_HIGH,
    START_LOW,
    OwnMove,
    find_slides,
    material,
)
from premove_ml.concept_ebm import SEED, fit_lightgbm, r_squared
from premove_ml.paths import DATA_DIR
from premove_ml.slide_audit import Row, own_moves

SIZES = {"train": 200_000, "test": 40_000}
CLIP, GATE = 50.0, 0.05
CHANGES = (
    "see",
    "threats",
    "king_attackers_own",
    "king_attackers_opp",
    "mobility_own",
    "mobility_opp",
)
LEVELS = ("start_win", "length", "pieces", "phase")
OTHER = (*CHANGES, *LEVELS)
INPUTS = (*CONCEPT_INPUTS, *OTHER)
TERM_INPUTS = tuple(f"{t}_{side}" for t in plan_terms.TERMS for side in ("own", "opp"))
"""Changes in the plan terms (c11c): development, centre, space and king shelter."""
ALL_INPUTS = (*INPUTS, *TERM_INPUTS)
TERM_GATE, TERM_LOW = 0.03, 0.02
"""c11c gate 1: the least margin of the plan terms, and the least lower end of its interval."""
DRAWS = 500


def windows(mine: Sequence[OwnMove], theirs: Sequence[OwnMove]) -> list[tuple[int, int]]:
    """Every quiet (start, end) index pair in `mine`. The end is the own move after the run."""
    bad = [m.ply for m in (*mine, *theirs) if m.drop >= MISTAKE_DROP]
    scored = {m.ply for m in theirs}
    out = []
    for i, first in enumerate(mine):
        if not START_LOW <= first.win <= START_HIGH or first.ply + 1 not in scored:
            continue
        for end in range(i + MIN_MOVES, min(i + MAX_MOVES, len(mine) - 1) + 1):
            last = mine[end].ply
            if any(first.ply <= p < last for p in bad) or last - 1 not in scored:
                break
            if material(first.fen) == material(mine[end].fen):
                out.append((i, end))
    return out


def choose(key: str, options: Sequence[tuple[int, int]]) -> tuple[int, int] | None:
    """One option by the sha256 of `key`, so the pick never sees the result."""
    if not options:
        return None
    return options[int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(options)]


def values(fen: str) -> dict[str, float]:
    """The side to move's finding counts and activity. The opponent's mobility is its own moves."""
    board = chess.Board(fen)
    mover = board.turn
    board.turn = not mover
    board.ep_square = None
    return _side_values(board, mover)


def term_values(fen: str) -> dict[str, float]:
    """The plan terms of the side to move and its opponent."""
    board = chess.Board(fen)
    sides = {"own": board.turn, "opp": not board.turn}
    return {
        f"{t}_{side}": float(v)
        for side, color in sides.items()
        for t, v in plan_terms.terms(board, color).items()
    }


def window_row(moves: Sequence[OwnMove], start: int, end: int) -> dict[str, float]:
    """The inputs and the target of one window."""
    first, last = moves[start], moves[end]
    a, b = values(first.fen), values(last.fen)
    row = {k: b[k] - a[k] for k in (*CONCEPT_INPUTS, *CHANGES)}
    pieces = chess.Board(first.fen).piece_map().values()
    row |= {"start_win": first.win, "length": float(end - start), "pieces": float(len(pieces))}
    row["phase"] = float(sum(p.piece_type not in (chess.PAWN, chess.KING) for p in pieces))
    a, b = term_values(first.fen), term_values(last.fen)
    row |= {k: b[k] - a[k] for k in TERM_INPUTS}
    row["loss"] = max(-CLIP, min(CLIP, first.win - last.win))
    return row


def game_rows(game: str, rows: Sequence[Row]) -> Iterator[dict[str, Any]]:
    """One window per side of one game, when the side has any."""
    by = {color: own_moves([r for r in rows if r[4] == color]) or [] for color in ("w", "b")}
    for color, other in (("w", "b"), ("b", "w")):
        picked = choose(f"c11b/{game}/{color}", windows(by[color], by[other]))
        if picked is None:
            continue
        start, end = picked
        mine = by[color]
        slide = any(
            s.first_ply < mine[end].ply and s.last_ply >= mine[start].ply for s in find_slides(mine)
        )
        fens = {"start_fen": mine[start].fen, "end_fen": mine[end].fen}
        yield {"game_id": game, "slide": slide} | fens | window_row(mine, start, end)


def dump_games(dump: Path, split: str) -> Iterator[tuple[str, list[Row]]]:
    """Whole rapid games of one split, shard by shard, in game order within a shard."""
    for shard in sorted(dump.glob("shard-*.parquet")):
        con = duckdb.connect(config={"threads": 2, "memory_limit": "1GB"})
        try:
            rows = con.execute(
                """SELECT game_id, ply, fen_before, uci, mover, mover_elo, eval_before_cp,
                       eval_before_mate, eval_after_cp, eval_after_mate
                   FROM read_parquet(?) WHERE split = ? AND speed = 'rapid'
                     AND md5_number_lower(game_id) % 8 = 0
                   ORDER BY game_id, ply""",
                [shard.as_posix(), split],
            ).fetchall()
        finally:
            con.close()
        for game, part in groupby(rows, key=lambda r: r[0]):
            yield str(game), list(part)


def build(games: Iterable[tuple[str, list[Row]]], size: int) -> pa.Table:
    """Rows from games in order until `size` is reached."""
    out: list[dict[str, Any]] = []
    for game, rows in games:
        out.extend(game_rows(game, rows))
        if len(out) >= size:
            break
    return pa.Table.from_pylist(out[:size])


def _xy(table: pa.Table, names: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
    x = np.column_stack([table[n].to_numpy().astype(float) for n in names])
    return x, table["loss"].to_numpy().astype(float)


def gate_one(train: pa.Table, test: pa.Table) -> dict[str, Any]:
    """R squared with and without the concept inputs, the margin, and what it rests on."""
    predicted = {}
    for name, inputs in (("all", INPUTS), ("no_concepts", OTHER)):
        booster = fit_lightgbm(*_xy(train, inputs), 2)
        predicted[name] = np.asarray(booster.predict(_xy(test, inputs)[0]))
    x, y = _xy(test, CONCEPT_INPUTS)
    full = {k: round(r_squared(y, p), 4) for k, p in predicted.items()}
    margin = r_squared(y, predicted["all"]) - r_squared(y, predicted["no_concepts"])
    length = test["length"].to_numpy()
    groups = {"slide": test["slide"].to_numpy(zero_copy_only=False).astype(bool)}
    groups |= {"length_3_4": length <= 4, "length_5_8": length >= 5}
    return {
        "rows": {"train": len(train), "test": len(test)},
        "r2": full,
        "margin": round(margin, 4),
        "pass": bool(margin >= GATE),
        "no_finding_changes": round(float((x == 0).all(axis=1).mean()), 4),
        "loss_sd": round(float(y.std()), 2),
        "groups": {
            g: {"rows": int(m.sum())}
            | {k: round(r_squared(y[m], p[m]), 4) for k, p in predicted.items()}
            for g, m in groups.items()
            if m.sum() > 1
        },
    }


def margin_interval(
    games: Sequence[str], y: np.ndarray, full: np.ndarray, base: np.ndarray
) -> tuple[float, float]:
    """95% bootstrap interval of the R squared margin, resampling whole games."""
    _, at = np.unique(np.array(games), return_inverse=True)
    rng, n, out = np.random.default_rng(SEED), int(at.max()) + 1, []
    for _ in range(DRAWS):
        w = np.bincount(rng.integers(0, n, n), minlength=n)[at]
        spread = np.sum(w * (y - np.average(y, weights=w)) ** 2)
        out.append(np.sum(w * ((y - base) ** 2 - (y - full) ** 2)) / spread)
    low, high = np.percentile(out, [2.5, 97.5])
    return round(float(low), 4), round(float(high), 4)


def term_gate(train: pa.Table, test: pa.Table) -> dict[str, Any]:
    """c11c gate 1: what the plan terms add to the c11b inputs, and what each term adds."""
    y = _xy(test, INPUTS)[1]

    def predict(names: Sequence[str]) -> np.ndarray:
        booster = fit_lightgbm(*_xy(train, names), 2)
        return np.asarray(booster.predict(_xy(test, names)[0]))

    full, base = predict(ALL_INPUTS), predict(INPUTS)
    best = r_squared(y, full)
    margin = best - r_squared(y, base)
    low, high = margin_interval(test["game_id"].to_pylist(), y, full, base)
    return {
        "r2": {"all": round(best, 4), "c11b": round(r_squared(y, base), 4)},
        "margin": round(margin, 4),
        "interval": [low, high],
        "pass": bool(margin >= TERM_GATE and low > TERM_LOW),
        "lost_without": {
            t: round(
                best
                - r_squared(
                    y, predict([n for n in ALL_INPUTS if n not in (f"{t}_own", f"{t}_opp")])
                ),
                4,
            )
            for t in plan_terms.TERMS
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Build the windows once, then score gate 1."""
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--dump", type=Path, required=True, help="dump positions v2, one month")
    p.add_argument("--out", type=Path, default=DATA_DIR / "concept" / "slide-windows-v2")
    p.add_argument("--limit", type=int, help="windows per split")
    p.add_argument("--terms", action="store_true", help="score the plan terms (c11c)")
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    tables: dict[str, pa.Table] = {}
    for split, size in SIZES.items():
        n = size if args.limit is None else min(size, args.limit)
        path = args.out / f"{split}-{n}.parquet"
        if not path.exists():
            pq.write_table(build(dump_games(args.dump, split), n), path)
        tables[split] = pq.read_table(path)
        print(f"{split}: {len(tables[split])} windows", flush=True)
    score = term_gate if args.terms else gate_one
    report: Mapping[str, Any] = score(tables["train"], tables["test"])
    name = "gate-terms.json" if args.terms else "gate-1.json"
    (args.out / name).write_text(json.dumps(report, indent=1), "utf-8", newline="\n")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
