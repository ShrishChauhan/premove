"""Engine-labelled rows for the concept EBM (research c11). The full run is a Kaggle job.

The laptop picks candidate moves from dump positions v2 with DuckDB (`--build`). The run
searches the best line before each move and the reply line after it, then keeps quiet and
other moves up to fixed quotas per split. Each row holds the three-board deltas of
`premove_chess.concept_delta` and the target: the mover's win-chance gap from the stored
Lichess evals. See `plans/c11a-concept-ebm.md`.

    uv run --package premove-ml python -m premove_ml.concept_rows --build --dump-dir <d>
    uv run --package premove-ml python -m premove_ml.concept_rows --limit 100 --engine <js>
    uv run --package premove-ml python -m premove_ml.kaggle_run data --job concept
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job concept
"""

import argparse
import contextlib
import json
import queue
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chess
import chess.engine
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess.concept_delta import INPUTS, delta_row, quiet
from premove_chess.types import Cp, Eval, Mate
from premove_chess.win_chance import mover_drop
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _write_json

VERSION = "v1"
POSITIONS_FILE = "c11-positions.parquet"
CANDIDATES = {"test": 100_000, "train": 1_000_000}
"""Test first, so an early stop still leaves held-out rows."""
QUOTAS = {"test": 20_000, "train": 200_000}
"""Rows kept per split for each of quiet and other."""
HASH_KEEP = 2**32 // 100
"""The hash filter keeps md5 values under this: about 1% of rows."""
NODES = 20_000
CHUNK = 2_000
STOP_AFTER_S = 39_600
"""11 hours. The run writes what it has before Kaggle's 12 hour limit."""
type EngineFactory = Callable[[], Any]


def _eval(cp: int | None, mate: int | None) -> Eval | None:
    if mate is not None:
        return Mate(mate)
    return None if cp is None else Cp(cp)


def gap(row: Mapping[str, Any]) -> float | None:
    """The mover's win-chance points lost by the played move, from the stored evals."""
    before = _eval(row["eval_before_cp"], row["eval_before_mate"])
    after = _eval(row["eval_after_cp"], row["eval_after_mate"])
    if before is None or after is None:
        return None
    return round(mover_drop(row["fen_before"], before, after), 3)


def _pv(engine: Any, board: chess.Board, nodes: int) -> list[str]:
    info = engine.analyse(board, chess.engine.Limit(nodes=nodes), game=object())
    return [m.uci() for m in info.get("pv", [])]


def label(row: Mapping[str, Any], engine: Any, nodes: int) -> dict[str, Any] | None:
    """Search both lines and build one output row. None when the best line is empty."""
    board = chess.Board(row["fen_before"])
    after = board.copy(stack=False)
    after.push_uci(row["uci"])
    best_line = _pv(engine, board, nodes)
    played_line = [row["uci"], *(_pv(engine, after, nodes) if not after.is_game_over() else [])]
    target = gap(row)
    if not best_line or target is None:
        return None
    fen = row["fen_before"]
    keep = {k: row[k] for k in ("game_id", "split", "ply", "fen_before", "mover_elo")}
    return keep | {
        "played": row["uci"],
        "best": best_line[0],
        "best_line": " ".join(best_line),
        "played_line": " ".join(played_line),
        "quiet": quiet(fen, best_line) and quiet(fen, played_line),
        "gap": target,
        **delta_row(fen, row["uci"], best_line[0]),
    }


def _candidates(path: Path, size: int) -> Iterator[list[dict[str, Any]]]:
    """Candidate rows in file order, `size` at a time."""
    for batch in pq.ParquetFile(path).iter_batches(batch_size=size):
        yield batch.to_pylist()


def run(
    positions: Path,
    out_dir: Path,
    workers: int,
    limit: int | None,
    commit: str,
    factory: EngineFactory,
    nodes: int = NODES,
    stop_after_s: float = STOP_AFTER_S,
) -> dict[str, Any]:
    """Label candidates in order until every quota fills. Writes rows and the manifest.

    `limit` lowers every quota to N. Tests pass a fake engine `factory`.
    """
    started = time.monotonic()
    folder = out_dir / (f"concept-rows-{VERSION}" + ("" if limit is None else "-sample"))
    folder.mkdir(parents=True, exist_ok=True)
    quota = {s: n if limit is None else min(n, limit) for s, n in QUOTAS.items()}
    kept: dict[tuple[str, bool], list[dict[str, Any]]] = {
        (s, q): [] for s in quota for q in (True, False)
    }
    engines: queue.Queue[Any] = queue.Queue()
    opened = [factory() for _ in range(workers)]
    for engine in opened:
        engines.put(engine)

    def one(row: dict[str, Any]) -> dict[str, Any] | None:
        engine = engines.get()
        try:
            return label(row, engine, nodes)
        finally:
            engines.put(engine)

    seen = skipped = quiet_seen = 0
    stopped = False
    try:
        with ThreadPoolExecutor(workers) as pool:
            for chunk in _candidates(positions, CHUNK if limit is None else max(limit, 10)):
                todo = [
                    r
                    for r in chunk
                    if any(len(kept[r["split"], q]) < quota[r["split"]] for q in (True, False))
                ]
                for out in pool.map(one, todo):
                    seen += 1
                    if out is None:
                        skipped += 1
                        continue
                    quiet_seen += out["quiet"]
                    if len(cell := kept[out["split"], out["quiet"]]) < quota[out["split"]]:
                        cell.append(out)
                if all(len(v) >= quota[s] for (s, _), v in kept.items()):
                    break
                took = time.monotonic() - started
                print(
                    f"searched {seen}, kept {sum(map(len, kept.values()))}, {took:.0f} s",
                    flush=True,
                )
                if took > stop_after_s:
                    stopped = True
                    break
    finally:
        for engine in opened:
            with contextlib.suppress(Exception):
                engine.quit()
    rows = [r for v in kept.values() for r in v]
    if rows:
        pq.write_table(pa.Table.from_pylist(rows), folder / "rows.parquet")
    counts = {f"{s}_{'quiet' if q else 'other'}": len(v) for (s, q), v in kept.items()}
    manifest = {
        "version": VERSION,
        "commit": commit,
        "limit": limit,
        "workers": workers,
        "nodes": nodes,
        "inputs": list(INPUTS),
        "counts": counts | {"searched": seen, "skipped": skipped},
        "quiet_rate": round(quiet_seen / (seen - skipped), 4) if seen > skipped else None,
        "stopped_early": stopped,
        "wall_s": round(time.monotonic() - started, 1),
    }
    _write_json(folder / "manifest.json", manifest)
    return manifest


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `concept-rows` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("concept-rows", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        mlflow.log_metrics({f"n_{k}": v for k, v in manifest["counts"].items()})


def build_positions(dump_dir: Path, out: Path) -> dict[str, int]:
    """Write `POSITIONS_FILE`: candidates per split in md5(game_id:ply) order. Counts only.

    A 1% hash filter runs first, so DuckDB sorts about 2 million rows, not 189 million.
    """
    out.mkdir(parents=True, exist_ok=True)
    source = "'" + (dump_dir / "shard-*.parquet").as_posix().replace("'", "''") + "'"
    tables, counts = [], {}
    with tempfile.TemporaryDirectory() as spill:
        con = duckdb.connect()
        for setting in ("memory_limit = '512MB'", "threads = 2", "enable_progress_bar = false"):
            con.execute(f"SET {setting}")
        con.execute(f"SET temp_directory = '{Path(spill).as_posix()}'")
        try:
            for split, n in CANDIDATES.items():
                table = con.sql(
                    f"""
                    SELECT * EXCLUDE (h) FROM (
                        SELECT game_id, split, ply, fen_before, uci, mover_elo,
                               eval_before_cp, eval_before_mate, eval_after_cp, eval_after_mate,
                               ('0x' || substr(md5(game_id || ':' || ply), 1, 8))::UBIGINT AS h
                        FROM read_parquet({source})
                        WHERE split = ? AND ply >= 3
                          AND (eval_before_cp IS NOT NULL OR eval_before_mate IS NOT NULL)
                          AND (eval_after_cp IS NOT NULL OR eval_after_mate IS NOT NULL)
                    ) WHERE h < {HASH_KEEP} ORDER BY h LIMIT {int(n)}
                    """,
                    params=[split],
                ).to_arrow_table()
                tables.append(table)
                counts[split] = table.num_rows
        finally:
            con.close()
    pq.write_table(pa.concat_tables(tables), out / POSITIONS_FILE)
    return counts


def open_engine(path: Path) -> chess.engine.SimpleEngine:
    """Start Stockfish: a native binary, or the product's `.js` build in Node. 1 thread."""
    command = ["node", str(path)] if path.suffix == ".js" else [str(path)]
    engine = chess.engine.SimpleEngine.popen_uci(command)
    wanted = {"Threads": 1, "Hash": 16}
    engine.configure({k: v for k, v in wanted.items() if k in engine.options})
    return engine


def main(argv: Sequence[str] | None = None) -> int:
    """Build the candidates on the laptop (`--build`), or label them (Kaggle or `--limit`)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="write the candidates and stop")
    parser.add_argument("--dump-dir", type=Path, help="dump positions v2 month (build)")
    parser.add_argument("--positions", type=Path, default=DATA_DIR / "concept" / "inputs-v1")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "concept")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--limit", type=int, help="lower every quota to N")
    parser.add_argument("--commit", help="code commit (the Kaggle kernel passes it)")
    parser.add_argument("--engine", type=Path, help="Stockfish binary or .js build")
    parser.add_argument("--nodes", type=int, default=NODES)
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    args = parser.parse_args(argv)
    if args.build:
        if not args.dump_dir:
            print("error: --build needs --dump-dir.", file=sys.stderr)
            return 1
        print(f"Wrote {build_positions(args.dump_dir, args.positions)} to {args.positions}.")
        return 0
    if args.engine is None or not args.engine.exists():
        print(f"error: no engine at {args.engine}.", file=sys.stderr)
        return 1
    positions = args.positions
    if positions.is_dir():
        positions = positions / POSITIONS_FILE
    commit = args.commit
    if commit is None:
        from premove_ml.theme_features import _code_state

        commit = _code_state()[0]
    manifest = run(
        positions, args.out_dir, args.workers, args.limit, commit,
        lambda: open_engine(args.engine), args.nodes,
    )  # fmt: skip
    if not args.no_mlflow:
        log_manifest(manifest, MLRUNS_DIR)
    print(json.dumps(manifest["counts"] | {"quiet_rate": manifest["quiet_rate"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
