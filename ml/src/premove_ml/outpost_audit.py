"""G6 outpost audit: dump mistakes where the best move takes an outpost the played move does not.

Rows feed Claude's board reading in `plans/g6-concept-relevance.md`. Dump evals give the
drop. The product engine build gives the best line and the reply to the played move.

Run: `uv run --package premove-ml python -m premove_ml.outpost_audit --dump <positions-v2>
--engine <stockfish-19-lite-single.js> --out <ml/data/outpost-audit-v1> --limit 30`.
Rule v3 reads the reply line too, so each candidate costs two searches.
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

from premove_chess.concept_contrast import missed_outpost
from premove_chess.move_tags import MISTAKE_DROP
from premove_ml.blunder_labels import LabelsError, move_drop
from premove_ml.think_lines import ENGINE_JS, open_engine

DEPTH = 12
SEED = 6
POOL = 300_000
"""Dump rows read before the drop and outpost filters."""
WORKERS = 2
CHUNK = 8

type Row = tuple[str, int, str, str, int | None, int | None, int | None, int | None, int]
"""Game id, ply, FEN before, played UCI, eval before (cp, mate), eval after (cp, mate), Elo."""


def in_band(drop: float, min_drop: float, max_drop: float | None) -> bool:
    """The drop is at least `min_drop` and under `max_drop` when one is given (c8 frame test)."""
    return drop >= min_drop and (max_drop is None or drop < max_drop)


def can_take_outpost(fen: str, played: str) -> bool:
    """Some legal move besides the played one puts a knight or bishop on an own outpost."""
    board = chess.Board(fen)
    minors = board.pieces_mask(chess.KNIGHT, board.turn) | board.pieces_mask(
        chess.BISHOP, board.turn
    )
    return any(
        m.uci() != played and missed_outpost(fen, [m.uci()], played)
        for m in board.legal_moves
        if chess.BB_SQUARES[m.from_square] & minors
    )


def candidates(
    rows: Iterable[Row],
    seed: int = SEED,
    min_drop: float = MISTAKE_DROP,
    max_drop: float | None = None,
) -> list[Row]:
    """Drops in the band where an outpost was on offer. One per game, shuffled with `seed`.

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
        if in_band(drop, min_drop, max_drop) and can_take_outpost(fen, uci):
            games.add(game)
            out.append(row)
    random.Random(seed).shuffle(out)
    return out


def _load(dump: Path, month: str, bucket: int, pool: int = POOL) -> list[Row]:
    import duckdb

    source = (dump / month / "*.parquet").as_posix()
    con = duckdb.connect(config={"threads": 2, "memory_limit": "1GB"})
    try:
        rows: list[Row] = con.sql(
            f"""SELECT game_id, ply, fen_before, uci, eval_before_cp, eval_before_mate,
                eval_after_cp, eval_after_mate, mover_elo FROM read_parquet('{source}')
                WHERE speed = 'rapid' AND ply >= 16 AND hash(game_id) % 40 = {int(bucket)}
                ORDER BY md5(game_id || ':' || ply) LIMIT {int(pool)}"""
        ).fetchall()
    finally:
        con.close()
    return rows


def _san(board: chess.Board, line: Sequence[chess.Move]) -> str:
    return board.variation_san(list(line))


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
    found = missed_outpost(fen, [m.uci() for m in pv], uci, [m.uci() for m in reply])
    if found is None:
        return None
    return {
        "game_id": game,
        "ply": ply,
        "fen": fen,
        "elo": elo,
        "drop": round(move_drop(fen, uci, bcp, bmate, acp, amate), 1),
        "played": board.san(played),
        "best_line": _san(board, pv[:6]),
        "reply_line": _san(after, reply[:6]),
        "outpost": chess.square_name(found.square),
        "piece": chess.piece_name(found.piece),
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
    parser.add_argument("--bucket", type=int, default=6, help="Game hash bucket, 0 to 39")
    parser.add_argument("--min-drop", type=float, default=MISTAKE_DROP, help="Lowest drop kept")
    parser.add_argument("--max-drop", type=float, default=None, help="Drops kept stay under it")
    args = parser.parse_args(argv)
    pool = candidates(
        _load(args.dump, args.month, args.bucket), args.seed, args.min_drop, args.max_drop
    )
    rows = run(pool, args.engine, args.limit)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "rows.json").write_text(json.dumps(rows, indent=1), newline="\n")
    print(f"candidates {len(pool)}, rows {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
