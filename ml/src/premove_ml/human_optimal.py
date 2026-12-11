"""Human-optimal moves and the Maia-2 difficulty prior (H4). Runs on Kaggle.

Two questions before G12 builds a human-optimal hint:
1. After a real mistake, how often does Maia-2 at the mover's rating propose a move (top k)
   that the engine rates within 50 cp of the best, other than the move played?
2. Does Maia-2's probability of the solution move rank puzzles by difficulty (Spearman against
   the puzzle rating), and does it predict whether players find the move in real games (H0)?

The laptop builds three small input files (`--build`). The Kaggle kernel runs the rest:

    uv run --package premove-ml python -m premove_ml.human_optimal --build --dump-dir <d> ...
    uv run --package premove-ml python -m premove_ml.kaggle_run data --job human
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job human
"""

import argparse
import contextlib
import json
import math
import queue
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine
import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess.move_tags import MISTAKE_DROP
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _write_json

VERSION = "v1"
MARGIN_CP = 50
KS = (1, 3, 5)
BANDS = {"1200": (1200, 1300), "1600": (1600, 1700)}
"""Mover rating bands, each one Maia-2 rating bin (100 points wide)."""
PUZZLE_ELOS = (1200, 1600)
PUZZLE_RATING_BANDS = ((0, 1200), (1200, 1600), (1600, 2000), (2000, 4000))
MATE_CP = 100_000
"""A mate scores this, minus the moves to mate."""
NODES = 1_000_000
PER_BAND = 2_000
PUZZLES = 20_000
MISTAKES_FILE = "h4-mistakes.parquet"
PUZZLES_FILE = "h4-puzzles.parquet"
ATTEMPTS_FILE = "h4-attempts.parquet"

type MaiaFn = Callable[[str, int, int], dict[str, float]]
"""(fen, elo_self, elo_oppo) to move probabilities, like `maia2.inference.inference_each`."""
type EngineFactory = Callable[[], Any]


def band_of(elo: int) -> str | None:
    """The band a rating falls in, or None outside both bands."""
    return next((name for name, (lo, hi) in BANDS.items() if lo <= elo < hi), None)


def top_moves(probs: Mapping[str, float], k: int) -> list[str]:
    """Maia's k most likely moves, ties broken by the move text."""
    return sorted(probs, key=lambda m: (-probs[m], m))[:k]


def _cp(info: Mapping[str, Any], turn: chess.Color) -> int:
    return int(info["score"].pov(turn).score(mate_score=MATE_CP))


def score_moves(
    engine: Any, fen: str, moves: Sequence[str], nodes: int
) -> tuple[str, int, dict[str, int]]:
    """Search the best move, then score the candidate moves. Centipawns from the mover's view.

    Returns:
        The best move, its score, and each candidate's score. The best score is never below a
        candidate's, since a restricted search can see further than the full one.
    """
    board = chess.Board(fen)
    limit = chess.engine.Limit(nodes=nodes)
    top = engine.analyse(board, limit, multipv=1, game=object())[0]
    best, best_cp = top["pv"][0].uci(), _cp(top, board.turn)
    scores: dict[str, int] = {}
    if moves:
        roots = [chess.Move.from_uci(m) for m in moves]
        infos = engine.analyse(board, limit, multipv=len(roots), root_moves=roots, game=object())
        scores = {i["pv"][0].uci(): _cp(i, board.turn) for i in infos if i.get("pv")}
    for move, cp in scores.items():
        if cp > best_cp:
            best, best_cp = move, cp
    return best, best_cp, scores


def has_human_optimal(
    top: Sequence[str],
    scores: Mapping[str, int],
    best_cp: int,
    played: str,
    margin: int = MARGIN_CP,
    exclude: Iterable[str] = (),
) -> bool:
    """True when a top move other than `played` and `exclude` is within `margin` of the best."""
    skip = {played, *exclude}
    return any(m not in skip and m in scores and best_cp - scores[m] <= margin for m in top)


def wilson(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% Wilson interval of a rate."""
    if n == 0:
        return 0.0, 0.0
    p = hits / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def rates(rows: Iterable[Mapping[str, Any]], ks: Sequence[int] = KS) -> dict[str, Any]:
    """Human-optimal counts per band and k. `alt_hits` also excludes the engine best."""
    out: dict[str, Any] = {}
    for row in rows:
        for k in ks:
            cell = out.setdefault(row["band"], {}).setdefault(
                str(k), {"n": 0, "hits": 0, "alt_hits": 0}
            )
            top = list(row["top"])[:k]
            args = (top, row["scores"], row["best_cp"], row["played"])
            cell["n"] += 1
            cell["hits"] += has_human_optimal(*args)
            cell["alt_hits"] += has_human_optimal(*args, exclude={row["best_uci"]})
    for cells in out.values():
        for cell in cells.values():
            cell["rate"] = round(cell["hits"] / cell["n"], 4)
            cell["alt_rate"] = round(cell["alt_hits"] / cell["n"], 4)
            cell["ci95"] = list(wilson(cell["hits"], cell["n"]))
    return out


def _ranks(values: Sequence[float]) -> np.ndarray:
    """Ranks from 1, with ties sharing their average rank."""
    x = np.asarray(values, dtype=float)
    order = np.argsort(x, kind="stable")
    ranks = np.empty(len(x))
    ranks[order] = np.arange(1, len(x) + 1)
    for value in np.unique(x):
        tied = x == value
        ranks[tied] = ranks[tied].mean()
    return ranks


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman rho, or None for under 2 values or a constant input."""
    if len(x) < 2 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return round(float(np.corrcoef(_ranks(x), _ranks(y))[0, 1]), 4)


def quintile_rates(probs: Sequence[float], found: Sequence[bool]) -> list[dict[str, Any]]:
    """Found rate in each fifth of the rows by Maia probability, lowest first."""
    order = np.argsort(np.asarray(probs), kind="stable")
    out = []
    for part in np.array_split(order, 5):
        hits = [bool(found[i]) for i in part]
        top = float(probs[part[-1]]) if len(part) else None
        rate = round(sum(hits) / len(hits), 4) if hits else None
        out.append({"n": len(hits), "max_prob": top, "found_rate": rate})
    return out


# The run


def _read(path: Path, limit: int | None, per_band: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = pq.read_table(path).to_pylist()
    if limit is None:
        return rows
    if not per_band:
        return rows[:limit]
    seen: dict[str, int] = {}
    kept = []
    for row in rows:
        seen[row["band"]] = seen.get(row["band"], 0) + 1
        if seen[row["band"]] <= limit:
            kept.append(row)
    return kept


def _search_all(
    rows: list[dict[str, Any]], candidates: Callable[[dict[str, Any]], list[str]],
    workers: int, engine_factory: EngineFactory, nodes: int, label: str,
) -> None:  # fmt: skip
    """Add `best_uci`, `best_cp` and `scores` to each row, with one engine per worker."""
    engines: queue.Queue[Any] = queue.Queue()
    opened = [engine_factory() for _ in range(workers)]
    for engine in opened:
        engines.put(engine)
    started = time.monotonic()

    def one(row: dict[str, Any]) -> None:
        engine = engines.get()
        try:
            best, best_cp, scores = score_moves(engine, row["fen"], candidates(row), nodes)
        finally:
            engines.put(engine)
        row |= {"best_uci": best, "best_cp": best_cp, "scores": scores}

    try:
        with ThreadPoolExecutor(workers) as pool:
            for done, _ in enumerate(pool.map(one, rows), 1):
                if done % 250 == 0 or done == len(rows):
                    took = time.monotonic() - started
                    print(f"{label}: {done} of {len(rows)} searched, {took:.0f} s", flush=True)
    finally:
        for engine in opened:
            with contextlib.suppress(Exception):
                engine.quit()


def _puzzle_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for elo in PUZZLE_ELOS:
        p = [r[f"p_{elo}"] for r in rows]
        ratings = [r["rating"] for r in rows]
        cell: dict[str, Any] = {"all": {"n": len(rows), "rho": spearman(p, ratings)}}
        for lo, hi in PUZZLE_RATING_BANDS:
            part = [r for r in rows if lo <= r["rating"] < hi]
            x, y = [r[f"p_{elo}"] for r in part], [r["rating"] for r in part]
            cell[f"{lo}-{hi - 1}"] = {"n": len(part), "rho": spearman(x, y)}
        cell["mean_p"] = round(float(np.mean(p)), 4) if p else None
        out[str(elo)] = cell
    return out


def _attempt_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for band in BANDS:
        part = [r for r in rows if r["band"] == band]
        p, found = [r["p_best"] for r in part], [bool(r["found"]) for r in part]
        rate = round(sum(found) / len(found), 4) if found else None
        out[band] = {
            "n": len(part),
            "found_rate": rate,
            "rho_found": spearman(p, [float(f) for f in found]),
            "quintiles": quintile_rates(p, found) if part else [],
        }
    return out


def run(
    inputs: Path, out_dir: Path, workers: int, limit: int | None, commit: str, maia: MaiaFn,
    engine_factory: EngineFactory, nodes: int, engine_info: Mapping[str, Any],
) -> dict[str, Any]:  # fmt: skip
    """Score the three input files and write `report.json`, row files and `manifest.json`.

    Args:
        inputs: Folder with the three `h4-*.parquet` files from `--build`.
        out_dir: Output root. Files go to `human-optimal-v1/` inside it.
        workers: Engines searching in parallel.
        limit: Keep the first N rows per band (puzzles: the first N rows).
        commit: The code commit, for the manifest.
        maia: Move probabilities at a rating. Tests pass a fake.
        engine_factory: Opens one UCI engine. Tests pass a fake.
        nodes: Nodes per search.
        engine_info: Engine identity for the manifest.

    Returns:
        The report.
    """
    started = time.monotonic()
    folder = out_dir / folder_name(limit)
    folder.mkdir(parents=True, exist_ok=True)
    mistakes = _read(inputs / MISTAKES_FILE, limit, per_band=True)
    puzzles = _read(inputs / PUZZLES_FILE, limit, per_band=False)
    attempts = _read(inputs / ATTEMPTS_FILE, limit, per_band=True)
    for row in mistakes:
        probs = maia(row["fen"], row["mover_elo"], row["opp_elo"])
        row["top"] = top_moves(probs, max(KS))
        row["top_p"] = [probs[m] for m in row["top"]]
    for row in attempts:
        row["probs"] = maia(row["fen"], row["mover_elo"], row["opp_elo"])
    for i, row in enumerate(puzzles, 1):
        for elo in PUZZLE_ELOS:
            row[f"p_{elo}"] = maia(row["fen"], elo, elo).get(row["solution"], 0.0)
        if i % 2000 == 0:
            print(f"puzzles: {i} of {len(puzzles)} through Maia", flush=True)
    print(f"Maia done in {time.monotonic() - started:.0f} s", flush=True)
    _search_all(mistakes, lambda r: r["top"], workers, engine_factory, nodes, "mistakes")
    _search_all(attempts, lambda r: [], workers, engine_factory, nodes, "attempts")
    for row in attempts:
        row["p_best"] = row.pop("probs").get(row["best_uci"], 0.0)
    report: dict[str, Any] = {
        "version": VERSION,
        "margin_cp": MARGIN_CP,
        "nodes": nodes,
        "counts": {"mistakes": len(mistakes), "puzzles": len(puzzles), "attempts": len(attempts)},
        "human_optimal": rates(mistakes),
        "maia_top1_is_best": {
            band: round(float(np.mean([r["top"][0] == r["best_uci"] for r in part])), 4)
            for band in BANDS
            if (part := [r for r in mistakes if r["band"] == band and r["top"]])
        },
        "difficulty": {"puzzles": _puzzle_stats(puzzles), "attempts": _attempt_stats(attempts)},
    }
    _write_json(folder / "report.json", report)
    for row in mistakes:
        row["top_cp"] = [row["scores"].get(m) for m in row["top"]]
    drop = {"fen", "scores"}
    for name, rows in (("mistakes", mistakes), ("puzzles", puzzles), ("attempts", attempts)):
        table = pa.Table.from_pylist([{k: v for k, v in r.items() if k not in drop} for r in rows])
        pq.write_table(table, folder / f"{name}.parquet")
    manifest = {
        "version": VERSION,
        "commit": commit,
        "limit": limit,
        "workers": workers,
        "counts": report["counts"],
        "rates": {
            f"{band}_k{k}": cell["rate"]
            for band, cells in report["human_optimal"].items()
            for k, cell in cells.items()
        },
        "engine": dict(engine_info),
        "wall_s": round(time.monotonic() - started, 1),
    }
    _write_json(folder / "manifest.json", manifest)
    return report


def folder_name(limit: int | None) -> str:
    """The output folder: `human-optimal-v1`, or `human-optimal-v1-sample` for a limit run."""
    return f"human-optimal-{VERSION}" + ("" if limit is None else "-sample")


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `human-optimal` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("human-optimal", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        metrics = {f"n_{k}": v for k, v in manifest["counts"].items()}
        metrics |= {f"rate_{k}": v for k, v in manifest["rates"].items()}
        mlflow.log_metrics(metrics)


# Laptop inputs


def _sample_mistakes(con: duckdb.DuckDBPyConnection, dump_dir: Path) -> pa.Table:
    """2,000 rapid mistakes per band, one per game, in md5 order, from the Lichess evals."""
    from premove_ml.implicit_attempts import _drop

    source = (dump_dir / "*.parquet").as_posix()
    kept: list[dict[str, Any]] = []
    for band, (lo, hi) in BANDS.items():
        rows = con.sql(
            f"""
            SELECT game_id, ply, fen_before AS fen, uci AS played, mover_elo, opp_elo,
                   eval_before_cp, eval_before_mate, eval_after_cp, eval_after_mate
            FROM read_parquet('{source}')
            WHERE speed = 'rapid' AND mover_elo >= ? AND mover_elo < ? AND ply >= 10
              AND hash(game_id) % 50 = 0
              AND (eval_before_cp IS NOT NULL OR eval_before_mate IS NOT NULL)
              AND (eval_after_cp IS NOT NULL OR eval_after_mate IS NOT NULL)
            ORDER BY md5(game_id || ply)
            """,
            params=[lo, hi],
        ).to_arrow_table()
        games: set[str] = set()
        for row in rows.to_pylist():
            drop = _drop(row | {"fen_before": row["fen"]})
            if row["game_id"] in games or drop is None or drop < MISTAKE_DROP:
                continue
            games.add(row["game_id"])
            keep = ("game_id", "ply", "fen", "played", "mover_elo", "opp_elo")
            kept.append({k: row[k] for k in keep} | {"band": band})
            if len(games) == PER_BAND:
                break
    return pa.Table.from_pylist(kept)


def _sample_puzzles(con: duckdb.DuckDBPyConnection, puzzles: Path) -> pa.Table:
    rows = con.sql(
        f"""
        SELECT PuzzleId AS puzzle_id, FEN, Moves, Rating AS rating
        FROM read_parquet('{puzzles.as_posix()}') WHERE split = 'validation'
        ORDER BY md5(PuzzleId) LIMIT {PUZZLES}
        """
    ).to_arrow_table()
    out = []
    for row in rows.to_pylist():
        moves = row["Moves"].split()
        board = chess.Board(row["FEN"])
        board.push_uci(moves[0])
        fen = board.fen()
        out.append({"puzzle_id": row["puzzle_id"], "fen": fen, "solution": moves[1]})
        out[-1]["rating"] = row["rating"]
    return pa.Table.from_pylist(out)


def _sample_attempts(con: duckdb.DuckDBPyConnection, attempts_dir: Path) -> pa.Table:
    shards = (attempts_dir / "shard-*.parquet").as_posix()
    opportunities = (attempts_dir / "opportunities.parquet").as_posix()
    parts = []
    for band, (lo, hi) in BANDS.items():
        parts.append(
            con.sql(
                f"""
                SELECT a.game_id, a.ply, o.fen_before AS fen, a.mover_elo, a.opp_elo,
                       bool_or(a.found) AS found, ? AS band
                FROM read_parquet('{shards}') a
                JOIN read_parquet('{opportunities}') o USING (game_id, ply)
                WHERE a.mover_elo >= ? AND a.mover_elo < ?
                GROUP BY a.game_id, a.ply, o.fen_before, a.mover_elo, a.opp_elo
                ORDER BY md5(a.game_id || a.ply) LIMIT {PER_BAND}
                """,
                params=[band, lo, hi],
            ).to_arrow_table()
        )
    return pa.concat_tables(parts)


def build_inputs(dump_dir: Path, attempts_dir: Path, puzzles: Path, out: Path) -> dict[str, int]:
    """Write the three input files. Prints counts only, never a row."""
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for setting in ("memory_limit = '512MB'", "threads = 2", "enable_progress_bar = false"):
        con.execute(f"SET {setting}")
    con.execute(f"SET temp_directory = '{Path(tempfile.gettempdir()).as_posix()}/h4-duckdb'")
    counts = {}
    for name, table in (
        (MISTAKES_FILE, _sample_mistakes(con, dump_dir)),
        (PUZZLES_FILE, _sample_puzzles(con, puzzles)),
        (ATTEMPTS_FILE, _sample_attempts(con, attempts_dir)),
    ):
        pq.write_table(table, out / name)
        counts[name] = table.num_rows
    return counts


# Engines and Maia


def open_maia(kind: str = "rapid") -> MaiaFn:
    """Load Maia-2 on the CPU. Kaggle only: maia2 needs torch."""
    from maia2 import inference, model  # type: ignore[import-not-found]

    save_root = Path(tempfile.gettempdir()) / "maia2_models"
    net = model.from_pretrained(type=kind, device="cpu", save_root=str(save_root))
    prepared = inference.prepare()

    def predict(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
        probs, _ = inference.inference_each(net, prepared, fen, elo_self, elo_oppo)
        return dict(probs)

    return predict


def open_native(path: Path) -> chess.engine.SimpleEngine:
    """Start a native Stockfish: 1 thread, 64 MB hash."""
    engine = chess.engine.SimpleEngine.popen_uci(str(path))
    engine.configure({"Threads": 1, "Hash": 64})
    return engine


def _engine_setup(path: Path) -> tuple[EngineFactory, dict[str, Any]]:
    """The product's Node build for a `.js` path, else a native binary."""
    if path.suffix == ".js":
        from premove_ml.think_lines import engine_info, open_engine

        return lambda: open_engine("node", path), engine_info("node", path)
    engine = open_native(path)
    name = engine.id.get("name")
    engine.quit()
    return lambda: open_native(path), {"engine_file": str(path), "engine_name": name}


def _fake_maia(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
    """Uniform over legal moves. For laptop runs without maia2."""
    moves = [m.uci() for m in chess.Board(fen).legal_moves]
    return {m: 1 / len(moves) for m in moves}


def main(argv: Sequence[str] | None = None) -> int:
    """Build the inputs on the laptop (`--build`), or run the study."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="write the input files and stop")
    parser.add_argument("--dump-dir", type=Path, help="dump positions v2 month (build)")
    parser.add_argument("--attempts-dir", type=Path, help="attempts v1 month (build)")
    parser.add_argument("--puzzles", type=Path, default=DATA_DIR / "puzzles" / "puzzles.parquet")
    parser.add_argument("--inputs", type=Path, default=DATA_DIR / "human" / "inputs-v1")
    parser.add_argument("--mistakes", type=Path, help="Kaggle: the mistakes file, others beside")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "human")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--limit", type=int, help="first N rows per band")
    parser.add_argument("--commit", help="code commit (the Kaggle kernel passes it)")
    parser.add_argument("--engine", type=Path, help="Stockfish binary or the product .js build")
    parser.add_argument("--nodes", type=int, default=NODES)
    parser.add_argument("--fake-maia", action="store_true", help="uniform Maia, laptop only")
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    if args.build:
        if not (args.dump_dir and args.attempts_dir):
            print("error: --build needs --dump-dir and --attempts-dir.", file=sys.stderr)
            return 1
        counts = build_inputs(args.dump_dir, args.attempts_dir, args.puzzles, args.inputs)
        print(f"Wrote {counts} to {args.inputs}.")
        return 0
    inputs = args.inputs
    if args.mistakes:  # Kaggle passes each file. They share one folder.
        inputs = args.mistakes.parent
    if args.engine is None or not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    commit = args.commit
    if commit is None:
        from premove_ml.theme_features import _code_state

        commit = _code_state()[0]
    factory, info = _engine_setup(args.engine)
    maia = _fake_maia if args.fake_maia else open_maia()
    report = run(
        inputs, args.out_dir, args.workers, args.limit, commit, maia, factory, args.nodes, info
    )
    folder = args.out_dir / folder_name(args.limit)
    if not args.no_mlflow:
        log_manifest(json.loads((folder / "manifest.json").read_text("utf-8")), MLRUNS_DIR)
    print(f"Counts {report['counts']}. Report in {folder / 'report.json'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
