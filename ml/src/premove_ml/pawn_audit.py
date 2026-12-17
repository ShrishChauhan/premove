"""G6c pawn audit: dump mistakes where the played move creates a pawn weakness and the best does not.

Rows feed Claude's board reading in `plans/g6c-pawn-weakness.md`. It reuses the outpost
audit's dump sample (`outpost_audit._load`), engine depth and worker count. Dump evals give
the drop. The product engine build gives the best line and the reply to the played move.

Run: `uv run --package premove-ml python -m premove_ml.pawn_audit --dump <positions-v2>
--engine <stockfish-19-lite-single.js> --out <ml/data/pawn-audit-v1> --bucket 10 --limit 30`.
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

from premove_chess.move_tags import MISTAKE_DROP
from premove_chess.pawn_contrast import created_weakness, new_weaknesses, no_board_story
from premove_ml.blunder_labels import LabelsError, move_drop
from premove_ml.outpost_audit import CHUNK, DEPTH, WORKERS, Row, _load, in_band
from premove_ml.think_lines import ENGINE_JS, open_engine

SEED = 10
BUCKET = 10
"""Game hash bucket. Outpost rounds 1 to 3 used buckets 6 to 9."""


def weakens(fen: str, played: str) -> bool:
    """The played move creates a pawn weakness, and the board shows no bigger story."""
    board = chess.Board(fen)
    move = chess.Move.from_uci(played)
    return bool(new_weaknesses(board, move)) and no_board_story(board, move)


def candidates(
    rows: Iterable[Row],
    seed: int = SEED,
    min_drop: float = MISTAKE_DROP,
    max_drop: float | None = None,
) -> list[Row]:
    """Drops in the band that create a pawn weakness. One per game, shuffled with `seed`.

    The band defaults to mistakes or worse. The c8 frame test reads inaccuracies (5 to 10).
    """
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
        if in_band(drop, min_drop, max_drop) and weakens(fen, uci):
            games.add(game)
            out.append(row)
    random.Random(seed).shuffle(out)
    return out


def _read(engine: chess.engine.SimpleEngine, row: Row) -> dict[str, Any] | None:
    """The audit row of one candidate, or None when the rule does not fire."""
    game, ply, fen, uci, bcp, bmate, acp, amate, elo = row
    board = chess.Board(fen)
    limit = chess.engine.Limit(depth=DEPTH)
    pv = engine.analyse(board, limit, game=object()).get("pv", [])
    after = board.copy(stack=False)
    played = chess.Move.from_uci(uci)
    after.push(played)
    reply = engine.analyse(after, limit, game=object()).get("pv", [])
    found = created_weakness(fen, [m.uci() for m in pv], uci, [m.uci() for m in reply])
    if found is None:
        return None
    return {
        "game_id": game,
        "ply": ply,
        "fen": fen,
        "elo": elo,
        "drop": round(move_drop(fen, uci, bcp, bmate, acp, amate), 1),
        "played": board.san(played),
        "best_line": board.variation_san(pv[:6]),
        "reply_line": after.variation_san(reply[:6]),
        "weakness": found.kind,
        "pawn": chess.square_name(found.square),
    }


def run(rows: Sequence[Row], js: Path, limit: int) -> list[dict[str, Any]]:
    """Read candidates in chunks with `WORKERS` engines until `limit` rows fire."""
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
    """Sample dump mistakes, read them with the engine and write `rows.json`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--month", default="2026-11")
    parser.add_argument("--engine", type=Path, default=ENGINE_JS)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--bucket", type=int, default=BUCKET, help="Game hash bucket, 0 to 39")
    parser.add_argument("--min-drop", type=float, default=MISTAKE_DROP, help="Lowest drop kept")
    parser.add_argument("--max-drop", type=float, default=None, help="Drops kept stay under it")
    args = parser.parse_args(argv)
    pool = candidates(
        _load(args.dump, args.month, args.bucket), args.seed, args.min_drop, args.max_drop
    )
    print(f"candidates {len(pool)}", flush=True)
    rows = run(pool, args.engine, args.limit)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "rows.json").write_text(json.dumps(rows, indent=1), newline="\n")
    print(f"candidates {len(pool)}, rows {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
