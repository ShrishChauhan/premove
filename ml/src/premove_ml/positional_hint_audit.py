"""c9 PR B audit: the positional hint ladder on quiet own-game mistakes.

Rows feed Claude's board reading in `plans/c9b-positional-hints.md`. Quiet is the G6c
filter: a mistake or worse, `no_board_story`, and no capture, check or promotion in the
best line's first plies. It reuses the outpost audit's loader, depth and worker count.

Run: `uv run --package premove-ml python -m premove_ml.positional_hint_audit --dump
<positions-v2> --engine <stockfish-19-lite-single.js> --out <ml/data/positional-hints-v1>`.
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
from premove_chess.pawn_contrast import QUIET_PLIES, no_board_story
from premove_chess.positional_hints import opponent_idea, safe_squares, weak_pawns, worst_piece
from premove_chess.types import Cp, Eval, Mate
from premove_ml.blunder_labels import LabelsError, move_drop
from premove_ml.outpost_audit import CHUNK, DEPTH, WORKERS, Row, _load
from premove_ml.think_lines import ENGINE_JS, open_engine

SEED = 12
BUCKET = 12
"""Game hash bucket. Earlier rounds used buckets 6 to 10."""
POOL = 40_000
"""Dump rows read. Quiet mistakes are common, so the laptop reads fewer than 300,000."""


def quiet_line(board: chess.Board, line: Sequence[chess.Move]) -> bool:
    """No capture, check or promotion in the line's first `QUIET_PLIES` plies."""
    board = board.copy(stack=False)
    for move in line[:QUIET_PLIES]:
        if board.is_capture(move) or board.gives_check(move) or move.promotion:
            return False
        board.push(move)
    return True


def candidates(rows: Iterable[Row], seed: int = SEED) -> list[Row]:
    """Mistakes or worse with no board story. One per game, shuffled with `seed`."""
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
        if drop >= MISTAKE_DROP and no_board_story(chess.Board(fen), chess.Move.from_uci(uci)):
            games.add(game)
            out.append(row)
    random.Random(seed).shuffle(out)
    return out


def _eval(info: chess.engine.InfoDict) -> Eval:
    white = info["score"].white()
    mate = white.mate()
    return Mate(mate) if mate is not None else Cp(int(white.score() or 0))


def ladder(board: chess.Board, real: Eval, null_uci: str | None, null_eval: Eval) -> list[str]:
    """The three rungs in words. A rung with no fact reads "skipped"."""
    name = "White" if board.turn == chess.BLACK else "Black"
    pawns = weak_pawns(board)
    if pawns and pawns[0].color == board.turn:
        name = "Your"
    elif pawns:
        name += "'s"
    rung1 = ", ".join(f"{chess.square_name(w.square)} ({w.kind})" for w in pawns)
    worst = worst_piece(board)
    rung2 = ""
    if worst:
        squares = [chess.square_name(s) for s in safe_squares(board, worst.square)]
        piece = chess.piece_name(worst.piece)
        rung2 = f"{piece} on {chess.square_name(worst.square)}, safe squares: {squares}"
    idea = opponent_idea(board.fen(), real, null_uci, null_eval) if null_uci else None
    rung3 = f"{idea.san}, loss {idea.loss:.1f} points" if idea else ""
    return [
        f"Weak pawns: {name} {rung1}" if rung1 else "skipped",
        f"Worst piece: {rung2}" if rung2 else "skipped",
        f"Opponent's idea: {rung3}" if rung3 else "skipped",
    ]


def _read(engine: chess.engine.SimpleEngine, row: Row) -> dict[str, Any] | None:
    """The audit row of one candidate, or None when the best line is not quiet."""
    game, ply, fen, uci, bcp, bmate, acp, amate, elo = row
    board = chess.Board(fen)
    limit = chess.engine.Limit(depth=DEPTH)
    info = engine.analyse(board, limit, game=object())
    pv = info.get("pv", [])
    if not pv or pv[0].uci() == uci or not quiet_line(board, pv):
        return None
    null_uci, null_eval = None, _eval(info)
    if not board.is_check():
        passed = board.copy(stack=False)
        passed.push(chess.Move.null())
        null_info = engine.analyse(passed, limit, game=object())
        null_pv = null_info.get("pv", [])
        null_uci = null_pv[0].uci() if null_pv else None
        null_eval = _eval(null_info)
    return {
        "game_id": game,
        "ply": ply,
        "fen": fen,
        "elo": elo,
        "drop": round(move_drop(fen, uci, bcp, bmate, acp, amate), 1),
        "played": board.san(chess.Move.from_uci(uci)),
        "best_line": board.variation_san(pv[:6]),
        "rungs": ladder(board, _eval(info), null_uci, null_eval),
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
    """Sample quiet dump mistakes, read them with the engine and write `rows.json`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--month", default="2026-11")
    parser.add_argument("--engine", type=Path, default=ENGINE_JS)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--bucket", type=int, default=BUCKET, help="Game hash bucket, 0 to 39")
    args = parser.parse_args(argv)
    pool = candidates(_load(args.dump, args.month, args.bucket, POOL), args.seed)
    print(f"candidates {len(pool)}", flush=True)
    rows = run(pool, args.engine, args.limit)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "rows.json").write_text(json.dumps(rows, indent=1), newline="\n")
    print(f"candidates {len(pool)}, rows {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
