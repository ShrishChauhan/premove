"""c8 slide audit: slow slides from dump games, re-scored at a fixed depth for the board read.

Rows feed Claude's board reading in `plans/research-c8-slow-slides.md`. Dump evals find the
slides (`premove_chess.slides`). The product engine build re-scores each slide's start and
end at depth 12 (the noise check) and gives the best line at each own move in the run.

Run: `uv run --package premove-ml python -m premove_ml.slide_audit --dump <positions-v2>
--engine <stockfish-19-lite-single.js> --out <ml/data/slide-audit-v1> --limit 30`.
"""

import argparse
import json
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine

from premove_chess import Cp, Eval, Mate
from premove_chess.slides import OwnMove, Slide, find_slides
from premove_chess.win_chance import side_to_move, win_chance
from premove_ml.blunder_labels import LabelsError, move_drop
from premove_ml.think_lines import ENGINE_JS, open_engine

DEPTH = 12
SEED = 12
WORKERS = 2
BUCKET = 12
"""Game hash bucket, 0 to 39. The G6 audits and the c8 frame test used buckets 6 to 11."""
GAMES = 400
"""Games read per band before the slide rule."""
BANDS = {"1200": (1200, 1300), "1600": (1600, 1700)}
"""Mover Elo bands, as in `human_optimal.BANDS`."""
KEEP_NET = 8.0
"""The noise check keeps a slide whose re-scored net loss is still this many points."""
LINE_PLIES = 4

type Row = tuple[str, int, str, str, str, int, int | None, int | None, int | None, int | None]
"""Game id, ply, FEN before, played UCI, mover, mover Elo, eval before and after (cp, mate)."""


def _eval(cp: int | None, mate: int | None) -> Eval | None:
    if mate is not None:
        return Mate(mate)
    return None if cp is None else Cp(cp)


def own_moves(rows: Sequence[Row]) -> list[OwnMove] | None:
    """One side's rows, in ply order, as own moves. None when a ply is missing or unscored.

    The dump scores from ply 3, so unscored opening moves are skipped. So is a last move
    with no eval after (a resignation or a timeout follows it).
    """
    out: list[OwnMove] = []
    for i, row in enumerate(rows):
        _, ply, fen, uci, _, _, bcp, bmate, acp, amate = row
        before = _eval(bcp, bmate)
        if before is None and not out:
            continue
        if before is None or (out and ply != out[-1].ply + 2):
            return None
        try:
            drop = move_drop(fen, uci, bcp, bmate, acp, amate)
        except LabelsError:
            if i == len(rows) - 1:
                break
            return None
        # The FEN gives the mover. The dump's `mover` column holds "w" or "b".
        mover = side_to_move(fen)
        white = win_chance(before, mover)
        out.append(OwnMove(ply, fen, white if mover == "white" else 100 - white, drop))
    return out


def sides(rows: Iterable[Row], low: int, high: int) -> dict[str, list[list[OwnMove]]]:
    """Per game, the own moves of each side whose Elo lies in the band from `low` to under `high`."""
    grouped: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in rows:
        if low <= row[5] < high:
            grouped[(row[0], row[4])].append(row)
    out: dict[str, list[list[OwnMove]]] = defaultdict(list)
    for (game, _), mine in sorted(grouped.items()):
        moves = own_moves(sorted(mine, key=lambda r: r[1]))
        if moves:
            out[game].append(moves)
    return out


def pick(
    games: Mapping[str, Sequence[Sequence[OwnMove]]], seed: int = SEED
) -> list[tuple[str, Slide]]:
    """One slide per game, at random among the game's slides. Games shuffled with `seed`."""
    rng = random.Random(seed)
    out = []
    for game in sorted(games):
        found = [s for moves in games[game] for s in find_slides(moves)]
        if found:
            out.append((game, rng.choice(found)))
    rng.shuffle(out)
    return out


def _load(dump: Path, month: str, bucket: int, low: int, high: int, seed: int) -> list[Row]:
    import duckdb

    source = (dump / month / "*.parquet").as_posix()
    con = duckdb.connect(config={"threads": 2, "memory_limit": "1GB"})
    try:
        rows: list[Row] = con.sql(
            f"""WITH src AS (SELECT * FROM read_parquet('{source}') WHERE speed = 'rapid'
                    AND hash(game_id) % 40 = {int(bucket)}),
                g AS (SELECT DISTINCT game_id FROM src
                    WHERE mover_elo >= {int(low)} AND mover_elo < {int(high)}
                    ORDER BY md5(game_id || ':{int(seed)}') LIMIT {GAMES})
                SELECT game_id, ply, fen_before, uci, mover, mover_elo, eval_before_cp,
                    eval_before_mate, eval_after_cp, eval_after_mate
                FROM src JOIN g USING (game_id) ORDER BY game_id, ply"""
        ).fetchall()
    finally:
        con.close()
    return rows


def _mover_win(info: Mapping[str, Any], board: chess.Board) -> float:
    score = info["score"].white()
    value: Eval = Mate(score.mate()) if score.is_mate() else Cp(score.score())
    white = win_chance(value, "white" if board.turn == chess.WHITE else "black")
    return white if board.turn == chess.WHITE else 100 - white


def _read(
    engine: chess.engine.SimpleEngine, game: str, band: str, slide: Slide, rows: Sequence[Row]
) -> dict[str, Any]:
    """The audit row of one slide: re-scored ends, own moves with best lines, the diff."""
    limit = chess.engine.Limit(depth=DEPTH)
    plies = {r[1]: r for r in rows if r[0] == game}
    end_ply = slide.last_ply + 2
    moves: list[dict[str, Any]] = []
    played: list[str] = []
    board = chess.Board(slide.start_fen)
    start_win = 0.0
    for ply in range(slide.first_ply, end_ply):
        row = plies[ply]
        board = chess.Board(row[2])
        move = chess.Move.from_uci(row[3])
        san = board.san(move)
        played.append(san)
        if ply % 2 == slide.first_ply % 2:
            info = engine.analyse(board, limit, game=object())
            if ply == slide.first_ply:
                start_win = _mover_win(info, board)
            moves.append(
                {
                    "ply": ply,
                    "played": san,
                    "drop": round(move_drop(row[2], row[3], *row[6:10]), 1),
                    "best_line": board.variation_san(info.get("pv", [])[:LINE_PLIES]),
                }
            )
    end = chess.Board(slide.end_fen)
    end_win = _mover_win(engine.analyse(end, limit, game=object()), end)
    rescored = start_win - end_win
    return {
        "game_id": game,
        "band": band,
        "mover": "white" if chess.Board(slide.start_fen).turn == chess.WHITE else "black",
        "first_ply": slide.first_ply,
        "last_ply": slide.last_ply,
        "start_fen": slide.start_fen,
        "end_fen": slide.end_fen,
        "line": " ".join(played),
        "dump_start": round(slide.start_win, 1),
        "dump_end": round(slide.end_win, 1),
        "dump_net": round(slide.net, 1),
        "rescored_start": round(start_win, 1),
        "rescored_end": round(end_win, 1),
        "rescored_net": round(rescored, 1),
        "kept": rescored >= KEEP_NET,
        "worst": {"ply": slide.worst_ply, "drop": round(slide.worst_drop, 1)},
        "moves": moves,
        "appeared": [f.text() for f in slide.appeared],
        "gone": [f.text() for f in slide.gone],
    }


def run(
    picked: Sequence[tuple[str, str, Slide]], rows: Sequence[Row], js: Path
) -> list[dict[str, Any]]:
    """Read every picked slide with `WORKERS` engines."""
    engines = [open_engine(js=js) for _ in range(WORKERS)]
    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            halves = [picked[i::WORKERS] for i in range(WORKERS)]
            done = pool.map(
                lambda pair: [_read(pair[0], g, b, s, rows) for g, b, s in pair[1]],
                zip(engines, halves),
            )
            out = [r for part in done for r in part]
    finally:
        for engine in engines:
            engine.quit()
    order = {(g, s.first_ply): i for i, (g, _, s) in enumerate(picked)}
    return sorted(out, key=lambda r: order[(r["game_id"], r["first_ply"])])


def main(argv: Sequence[str] | None = None) -> int:
    """Find slides per band, re-score and read them with the engine, write `rows.json`."""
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
    kept = sum(r["kept"] for r in out)
    print(f"rows {len(out)}, kept by the noise check {kept}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
