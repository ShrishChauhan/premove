"""c9 PR C two-futures audit: reveals from slow slides, for Claude's board read.

Slides come from dump games as in `slide_audit`, on a fresh bucket and seed. From each
slide's worst own move the engine plays the best line and the played line, 6 plies each, at
depth 12. Every board along both lines gets a depth 12 eval, reported and never used to stop.
The reveal itself is `premove_chess.two_futures.reveal`. See `plans/c9c-two-futures.md`.

Run: `uv run --package premove-ml python -m premove_ml.two_futures_audit --dump <positions-v2>
--engine <stockfish-19-lite-single.js> --out <ml/data/two-futures-v2> --limit 30`.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_chess import Cp
from premove_chess.relations import Hanging
from premove_chess.slides import Slide
from premove_chess.two_futures import PLIES, Future, reveal
from premove_chess.win_chance import win_chance
from premove_ml.slide_audit import BANDS, Row, _load, pick, sides
from premove_ml.think_lines import ENGINE_JS, open_engine

DEPTH = 12
SEED = 15
BUCKET = 15
"""Game hash bucket. Buckets 6 to 14 and 20 went to the G6, c8 and c9 rounds."""
WORKERS = 2


def _win(board: chess.Board, engine: chess.engine.SimpleEngine, color: chess.Color) -> float:
    """`color`'s win chance at depth 12. A finished game scores 0, 50 or 100."""
    if board.is_checkmate():
        return 0.0 if board.turn == color else 100.0
    if board.is_game_over():
        return 50.0
    info = engine.analyse(board, chess.engine.Limit(depth=DEPTH), game=object())
    score = info["score"].pov(color)
    if score.is_mate():
        return 100.0 if (score.mate() or 0) > 0 else 0.0
    return win_chance(Cp(score.score() or 0), "white")


def line(
    engine: chess.engine.SimpleEngine, board: chess.Board, first: chess.Move
) -> list[chess.Move]:
    """`first`, then the engine's best line for both sides, up to `PLIES` plies in all."""
    board = board.copy(stack=False)
    board.push(first)
    out = [first]
    while len(out) < PLIES and any(board.legal_moves):
        pv = engine.analyse(board, chess.engine.Limit(depth=DEPTH), game=object()).get("pv", [])
        if not pv:
            break
        for move in pv[: PLIES - len(out)]:
            board.push(move)
            out.append(move)
    return out


def _future(
    engine: chess.engine.SimpleEngine, board: chess.Board, moves: Sequence[chess.Move]
) -> Future:
    after = board.copy(stack=False)
    wins = []
    for move in moves:
        after.push(move)
        wins.append(round(_win(after, engine, board.turn), 1))
    return Future([m.uci() for m in moves], wins)


def _threat(h: Hanging) -> str:
    side = "White" if h.color == chess.WHITE else "Black"
    return f"{side} {chess.piece_name(h.piece)} {chess.square_name(h.square)} (+{h.gain})"


def read(
    engine: chess.engine.SimpleEngine, game: str, band: str, slide: Slide, rows: Sequence[Row]
) -> dict[str, Any] | None:
    """The audit row of one slide's worst move. None when no second move exists."""
    row = next(r for r in rows if r[0] == game and r[1] == slide.worst_ply)
    board = chess.Board(row[2])
    played = chess.Move.from_uci(row[3])
    infos = engine.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=2, game=object())
    first = next((i["pv"][0] for i in infos if i.get("pv") and i["pv"][0] != played), None)
    if first is None:
        return None
    best, mine = line(engine, board, first), line(engine, board, played)
    fb, fp = _future(engine, board, best), _future(engine, board, mine)
    out = reveal(row[2], fb, fp)
    return {
        "game_id": game,
        "band": band,
        "mover": "white" if board.turn == chess.WHITE else "black",
        "worst_ply": slide.worst_ply,
        "worst_drop": round(slide.worst_drop, 1),
        "fen": row[2],
        "played": board.san(played),
        "best": board.san(first),
        "best_line": board.variation_san(best),
        "played_line": board.variation_san(mine),
        "best_wins": list(fb.wins[: out.plies]),
        "played_wins": list(fp.wins[: out.plies]),
        "plies": out.plies,
        "reason": out.reason,
        "gap": out.gap,
        "best_win": out.best_win,
        "played_win": out.played_win,
        "material": out.material,
        "best_only": [f.text() for f in out.best_only],
        "played_only": [f.text() for f in out.played_only],
        "best_threats": [_threat(h) for h in out.best_threats],
        "played_threats": [_threat(h) for h in out.played_threats],
        "best_fen": out.best_fen,
        "played_fen": out.played_fen,
    }


def run(
    picked: Sequence[tuple[str, str, Slide]], rows: Sequence[Row], js: Path
) -> list[dict[str, Any]]:
    """Read every picked slide with `WORKERS` engines, in pick order."""
    engines = [open_engine(js=js) for _ in range(WORKERS)]
    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            halves = [list(enumerate(picked))[i::WORKERS] for i in range(WORKERS)]
            done = pool.map(
                lambda pair: [(n, read(pair[0], g, b, s, rows)) for n, (g, b, s) in pair[1]],
                zip(engines, halves),
            )
            found: Mapping[int, dict[str, Any] | None] = dict(p for part in done for p in part)
    finally:
        for engine in engines:
            engine.quit()
    return [r for _, r in sorted(found.items()) if r is not None]


def main(argv: Sequence[str] | None = None) -> int:
    """Pick slides per band, play both futures from each worst move, write `rows.json`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--month", default="2026-11")
    parser.add_argument("--engine", type=Path, default=ENGINE_JS)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=30, help="Slides in all, split over bands")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--bucket", type=int, default=BUCKET, help="Game hash bucket, 0 to 39")
    args = parser.parse_args(argv)
    per_band = args.limit // len(BANDS)
    picked: list[tuple[str, str, Slide]] = []
    rows: list[Row] = []
    for band, (low, high) in BANDS.items():
        mine = _load(args.dump, args.month, args.bucket, low, high, args.seed)
        found = pick(sides(mine, low, high), args.seed)
        print(f"band {band}: games {len({r[0] for r in mine})}, with a slide {len(found)}")
        chosen = found[:per_band]
        keep = {g for g, _ in chosen}
        rows += [r for r in mine if r[0] in keep]
        picked += [(g, band, s) for g, s in chosen]
    out = run(picked, rows, args.engine)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "rows.json").write_text(json.dumps(out, indent=1), newline="\n")
    reasons = {k: sum(r["reason"] == k for r in out) for k in ("finding", "end")}
    print(f"rows {len(out)}, stops {reasons}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
