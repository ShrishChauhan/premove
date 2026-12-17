"""c9 PR A gate: how often a quiet own-game item has a second move near the best.

A quiet item is the G6 audits' quiet, on the product's own-game pool. The played move is an
inaccuracy or worse, the board shows no bigger story (`no_board_story`, G6c), and the
engine's best line has no capture, check or promotion in its first 4 plies (G6). The gate
counts items where MultiPV line 2 sits within 2 win-chance points of line 1.
Plan: `plans/c9a-graded-scoring.md`.

Run: `uv run --package premove-ml python -m premove_ml.flex_audit --dump <positions-v2>
--engine <stockfish-19-lite-single.js> --out <ml/data/flex-audit-v1> --limit 200`.
"""

import argparse
import json
import random
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_chess.concept_contrast import _quiet
from premove_chess.move_tags import INACCURACY_DROP
from premove_chess.pawn_contrast import no_board_story
from premove_chess.types import Line
from premove_chess.win_chance import side_to_move, win_chance
from premove_ml.blunder_labels import LabelsError, move_drop
from premove_ml.outpost_audit import CHUNK, DEPTH, WORKERS, Row, _load
from premove_ml.think_lines import ENGINE_JS, engine_lines, open_engine

SEED = 20
BUCKET = 20
"""Game hash bucket. The G6 audits used buckets 6 to 10."""
MULTIPV = 3
FULL_BAND = 2.0
"""Gate band: a second move within 2 win-chance points of the best."""
JUDGE_BAND = 5.0
"""Today's own-game judge already accepts a move that loses under 5 points."""


def candidates(rows: Iterable[Row], seed: int = SEED) -> list[Row]:
    """Inaccuracies or worse with no bigger board story. One per game, shuffled with `seed`."""
    out: list[Row] = []
    games: set[str] = set()
    for row in rows:
        game, _, fen, uci, bcp, bmate, acp, amate, _ = row
        if game in games:
            continue
        try:
            drop = move_drop(fen, uci, bcp, bmate, acp, amate)
        except LabelsError:
            continue
        if drop >= INACCURACY_DROP and no_board_story(chess.Board(fen), chess.Move.from_uci(uci)):
            games.add(game)
            out.append(row)
    random.Random(seed).shuffle(out)
    return out


def gaps(fen: str, lines: Sequence[Line]) -> list[float]:
    """The mover's win-chance gap from the best line to each later line, in MultiPV order."""
    mover = side_to_move(fen)
    sign = 1 if mover == "white" else -1
    best = sign * win_chance(lines[0].eval, mover) if lines else 0.0
    return [best - sign * win_chance(line.eval, mover) for line in lines[1:]]


def near_share(items: Sequence[Sequence[float]], band: float) -> float:
    """The share of items whose second line is within `band` points of the best."""
    if not items:
        return 0.0
    return sum(1 for g in items if g and g[0] <= band) / len(items)


def _read(engine: chess.engine.SimpleEngine, row: Row) -> dict[str, Any] | None:
    """The audit row of one candidate, or None when the best line is not quiet."""
    game, ply, fen, uci, bcp, bmate, acp, amate, elo = row
    board = chess.Board(fen)
    infos = engine.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=MULTIPV, game=object())
    pv = infos[0].get("pv", []) if infos else []
    if not pv or not _quiet(board, [m.uci() for m in pv]):
        return None
    lines = engine_lines(infos)
    return {
        "game_id": game,
        "ply": ply,
        "fen": fen,
        "elo": elo,
        "drop": round(move_drop(fen, uci, bcp, bmate, acp, amate), 1),
        "moves": [line.uci for line in lines],
        "gaps": [round(g, 2) for g in gaps(fen, lines)],
    }


def run(rows: Sequence[Row], js: Path, limit: int) -> list[dict[str, Any]]:
    """Read candidates in chunks with `WORKERS` engines until `limit` rows are quiet."""
    engines = [open_engine(js=js) for _ in range(WORKERS)]
    out: list[dict[str, Any]] = []
    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            for start in range(0, len(rows), CHUNK):
                chunk = rows[start : start + CHUNK]
                halves = [chunk[i::WORKERS] for i in range(WORKERS)]
                done = pool.map(
                    lambda pair: [_read(pair[0], r) for r in pair[1]], zip(engines, halves)
                )
                out += [r for part in done for r in part if r is not None]
                if len(out) >= limit:
                    break
    finally:
        for engine in engines:
            engine.quit()
    return out[:limit]


def main(argv: Sequence[str] | None = None) -> int:
    """Sample quiet dump items, read them with MultiPV 3 and print the gate shares."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--month", default="2026-11")
    parser.add_argument("--engine", type=Path, default=ENGINE_JS)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--bucket", type=int, default=BUCKET, help="Game hash bucket, 0 to 39")
    args = parser.parse_args(argv)
    pool = candidates(_load(args.dump, args.month, args.bucket), args.seed)
    print(f"candidates {len(pool)}", flush=True)
    rows = run(pool, args.engine, args.limit)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "rows.json").write_text(json.dumps(rows, indent=1), newline="\n")
    items = [r["gaps"] for r in rows]
    full, judge = near_share(items, FULL_BAND), near_share(items, JUDGE_BAND)
    print(f"rows {len(rows)}, within 2: {full:.1%}, within 5: {judge:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
