r"""Line search on a fixed sample of dump positions, for the think-time model (E5).

The dump has the Lichess eval of the played move only, never a second-best line. Criticality
needs the gap between the two best lines. So this job runs the product's own line search
(ADR 0012, C7a): 10,000 nodes, MultiPV 2, before the move, with the product's engine build
(`stockfish-19-lite-single.js` from the pinned npm package) in Node.

Run from the repo root. Try a sample first:

    uv run --package premove-ml python -m premove_ml.think_lines --month 2026-10 --limit 1000

The sample per split is the first N rows by md5(game_id:ply), from ply 3 on. Plies 1 and 2 are
each side's first move: no increment, so no real think time. The sample is written once, then
cut into numbered shards. A rerun skips shards that exist. `progress.json` and `manifest.json`
hold counts and times only, never a position.
"""

import argparse
import contextlib
import hashlib
import json
import math
import os
import queue
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import chess
import chess.engine
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess import Cp, Eval, Line, Mate, criticality, split_obvious
from premove_chess.win_chance import mover_drop, side_to_move, win_chance
from premove_ml.features import POSITION_COLUMNS, position_features
from premove_ml.paths import DATA_DIR, ML_ROOT, MLRUNS_DIR
from premove_ml.theme_features import _code_state, _read_json, _take_lock, _write_json

LINES_VERSION = "v1"
NODES = 10_000
"""Nodes per search: the product's shallow pass and line search (`TWO_PASS.shallow`)."""
MULTIPV = 2
HASH_MB = 16
FIRST_PLY = 3
"""Plies start at 1 in the dump. Plies 1 and 2 are each side's first move."""
SIZES = {"train": 200_000, "validation": 25_000, "test": 50_000}
"""Rows per split for the full run (decision 2 of the E5 plan)."""
SPLITS = ("train", "validation", "test")
SHARD_ROWS = 5_000
DUCKDB_MEMORY = "512MB"

REPO_ROOT = ML_ROOT.parent
ENGINE_JS = REPO_ROOT / "node_modules" / "stockfish" / "bin" / "stockfish-19-lite-single.js"
PACKAGE_LOCK = REPO_ROOT / "package-lock.json"

SAMPLE_COLUMNS = (
    "game_id",
    "split",
    "ply",
    "speed",
    "base_s",
    "inc_s",
    "fen_before",
    "mover",
    "mover_elo",
    "opp_elo",
    "clock_before_s",
    "opp_clock_s",
    "think_s",
    "pieces",
    "phase",
)
"""Dump columns the sample keeps, plus `prev_fen` and `prev_uci` from the previous ply."""
DROPPED_COLUMNS = (
    "uci",
    "clock_after_s",
    "eval_before_cp",
    "eval_before_mate",
    "eval_after_cp",
    "eval_after_mate",
    "result",
    "termination",
)
"""Dump columns the sample leaves out: the played move, its outcome and the Lichess evals."""

LINE_SCHEMA = pa.schema(
    [
        ("best_uci", pa.string()),
        ("best_cp", pa.int32()),
        ("best_mate", pa.int32()),
        ("second_uci", pa.string()),
        ("second_cp", pa.int32()),
        ("second_mate", pa.int32()),
        ("legal_moves", pa.int16()),
        ("criticality", pa.string()),
        ("gap", pa.float32()),
        ("best_win", pa.float32()),
        ("prev_capture", pa.int8()),
    ]
)
LINE_COLUMNS = tuple(LINE_SCHEMA.names)
"""Columns from the line search. Evals are from White's view. `best_win` is the mover's."""

type EngineFactory = Callable[[], Any]
"""Opens one UCI engine with `analyse` and `quit`, like `chess.engine.SimpleEngine`."""


class LinesError(Exception):
    """A check failed. The message says what to do."""


@dataclass(frozen=True)
class _Prev:
    uci: str
    san: str


def open_engine(node: str = "node", js: Path = ENGINE_JS) -> chess.engine.SimpleEngine:
    """Start the product's engine build in Node as a UCI engine: 1 thread, 16 MB hash."""
    engine = chess.engine.SimpleEngine.popen_uci([node, str(js)])
    wanted = {"Threads": 1, "Hash": HASH_MB}
    engine.configure({k: v for k, v in wanted.items() if k in engine.options})
    return engine


def engine_lines(infos: Sequence[Mapping[str, Any]]) -> list[Line]:
    """Turn python-chess MultiPV infos into lines, best first, with evals from White's view.

    Args:
        infos: One info dict per line, as `SimpleEngine.analyse(..., multipv=2)` returns them.

    Returns:
        The lines in MultiPV order. Infos without a move or a score are left out.
    """
    out = []
    for item in sorted(infos, key=lambda i: int(i.get("multipv", 1))):
        pv, score = item.get("pv"), item.get("score")
        if not pv or score is None:
            continue
        white = score.white()
        mate = white.mate()
        value: Eval = Mate(mate) if mate is not None else Cp(int(white.score()))
        out.append(Line(pv[0].uci(), value))
    return out


def search(engine: Any, fen: str) -> list[Line]:
    """One line search: `NODES` nodes, MultiPV 2, cleared hash, so each position is independent."""
    infos = engine.analyse(
        chess.Board(fen), chess.engine.Limit(nodes=NODES), multipv=MULTIPV, game=object()
    )
    return engine_lines(infos)


def _split_eval(value: Eval | None) -> tuple[int | None, int | None]:
    if value is None:
        return None, None
    return (value.cp, None) if isinstance(value, Cp) else (None, value.mate)


def row_features(row: Mapping[str, Any], lines: Sequence[Line]) -> dict[str, Any]:
    """Line and board features of one sampled position.

    Args:
        row: A sample row with `fen_before`, and `prev_fen` and `prev_uci` (None at ply 1).
        lines: The line search result, best first.

    Returns:
        The `LINE_COLUMNS` and the `POSITION_COLUMNS`. Criticality goes through `split_obvious`
        with the opponent's last move. The gap is in win-chance points for the mover.
    """
    fen = row["fen_before"]
    board = chess.Board(fen)
    prev, prev_capture = None, 0
    if row.get("prev_fen") and row.get("prev_uci"):
        prev_board = chess.Board(row["prev_fen"])
        move = chess.Move.from_uci(row["prev_uci"])
        prev = _Prev(move.uci(), prev_board.san(move))
        prev_capture = int(prev_board.is_capture(move))
    kind = criticality(fen, list(lines))
    if lines:
        kind = split_obvious(kind, fen, lines[0].uci, prev)
    mover = side_to_move(fen)
    best, second = (lines[0] if lines else None), (lines[1] if len(lines) > 1 else None)
    best_win = None
    if best is not None:
        white_win = win_chance(best.eval, mover)
        best_win = white_win if mover == "white" else 100 - white_win
    best_cp, best_mate = _split_eval(best.eval if best else None)
    second_cp, second_mate = _split_eval(second.eval if second else None)
    out: dict[str, Any] = {
        "best_uci": best.uci if best else None,
        "best_cp": best_cp,
        "best_mate": best_mate,
        "second_uci": second.uci if second else None,
        "second_cp": second_cp,
        "second_mate": second_mate,
        "legal_moves": board.legal_moves.count(),
        "criticality": kind,
        "gap": mover_drop(fen, best.eval, second.eval) if best and second else None,
        "best_win": best_win,
        "prev_capture": prev_capture,
    }
    return out | position_features(fen)


def _connect(spill: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for setting in (
        "SET enable_progress_bar = false",
        f"SET memory_limit = '{DUCKDB_MEMORY}'",
        "SET threads = 2",
        f"SET temp_directory = '{Path(spill).as_posix()}'",
    ):
        con.execute(setting)
    return con


def sample(dump_dir: Path, split: str, n: int) -> pa.Table:
    """Pick the first `n` rows of one split by md5(game_id:ply), from ply 3, with the prior ply.

    Args:
        dump_dir: The dump folder with `shard-*.parquet`.
        split: train, validation or test.
        n: Rows to keep. The same `n` always gives the same rows, and a smaller `n` a prefix.

    Returns:
        `SAMPLE_COLUMNS` plus `prev_fen` and `prev_uci`, in md5 order. DuckDB stays under 512 MB.
    """
    source = "'" + (dump_dir / "shard-*.parquet").as_posix().replace("'", "''") + "'"
    inner = ", ".join(f'"{c}"' for c in SAMPLE_COLUMNS)
    outer = ", ".join(f's."{c}"' for c in SAMPLE_COLUMNS)
    query = f"""
        WITH s AS (
            SELECT {inner}, md5(game_id || ':' || CAST(ply AS VARCHAR)) AS h
            FROM read_parquet({source})
            WHERE split = ? AND ply >= {FIRST_PLY}
            ORDER BY h LIMIT {int(n)}
        )
        SELECT {outer}, p.fen_before AS prev_fen, p.uci AS prev_uci
        FROM s LEFT JOIN read_parquet({source}) p
            ON p.game_id = s.game_id AND p.ply = s.ply - 1
        ORDER BY s.h
    """
    with tempfile.TemporaryDirectory() as spill:
        con = _connect(spill)
        try:
            return con.sql(query, params=[split]).to_arrow_table()
        finally:
            con.close()  # before the spill folder goes


def _out_schema(sample_schema: pa.Schema) -> pa.Schema:
    fields = list(sample_schema) + list(LINE_SCHEMA)
    fields += [pa.field(c, pa.int16()) for c in POSITION_COLUMNS]
    return pa.schema(fields)


def _shard(
    engines: "queue.Queue[Any]", table: pa.Table, path: Path, schema: pa.Schema
) -> dict[str, Any]:
    engine = engines.get()
    try:
        rows, search_s = [], 0.0
        for row in table.to_pylist():
            start = time.perf_counter()
            lines = search(engine, row["fen_before"])
            search_s += time.perf_counter() - start
            rows.append(row | row_features(row, lines))
    finally:
        engines.put(engine)
    part = path.with_suffix(".part")
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), part)
    os.replace(part, path)
    return {"rows": len(rows), "search_s": round(search_s, 3)}


def _file_sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def engine_info(node: str = "node", js: Path = ENGINE_JS) -> dict[str, Any]:
    """Which engine build made the lines: file sha256, npm version and Node version."""
    try:
        lock = json.loads(PACKAGE_LOCK.read_text("utf-8"))
        npm = lock["packages"]["node_modules/stockfish"]["version"]
    except (OSError, KeyError, ValueError):
        npm = None
    try:
        node_version = subprocess.run(
            [node, "--version"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        node_version = None
    return {
        "engine_file": js.name,
        "engine_sha256": _file_sha256(js),
        "stockfish_npm": npm,
        "node": node_version,
    }


def _ms_per_search(done: Mapping[str, Mapping[str, Any]]) -> float | None:
    rows = sum(d["rows"] for d in done.values())
    return round(1000 * sum(d["search_s"] for d in done.values()) / rows, 2) if rows else None


def run(
    dump_dir: Path,
    out_dir: Path,
    sizes: Mapping[str, int],
    *,
    shard_rows: int = SHARD_ROWS,
    workers: int = 2,
    engine_factory: EngineFactory = open_engine,
    mlruns_dir: Path | None = MLRUNS_DIR,
    commit: str | None = None,
    engine_info: Mapping[str, Any] | None = None,
) -> int:
    """Sample each split, then search every shard that does not exist yet.

    Args:
        dump_dir: The E4 dump folder, for example `dumps/positions-v1/2026-10`.
        out_dir: The output folder. Shards go to `<split>/shard-NNNN.parquet`.
        sizes: Rows per split. Fixed for the life of a folder.
        shard_rows: Rows per shard. Fixed for the life of a folder.
        workers: Engines searching in parallel, one thread each.
        engine_factory: Opens one engine. Tests pass a fake.
        mlruns_dir: MLflow store for the final run. None skips MLflow.
        commit: The code commit. None reads git.
        engine_info: Engine identity for the manifest (`engine_info()`).

    Returns:
        0 on success. 1 when a check fails. The message goes to stderr.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = out_dir / "job.lock"
    if not _take_lock(lock):
        return 1
    dirty = False
    if commit is None:
        commit, dirty = _code_state()
    try:
        _run_locked(
            dump_dir, out_dir, dict(sizes), shard_rows, workers, engine_factory, mlruns_dir,
            commit, dirty, dict(engine_info or {}),
        )  # fmt: skip
    except LinesError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    finally:
        lock.unlink(missing_ok=True)
    return 0


def _run_locked(
    dump_dir: Path,
    out_dir: Path,
    sizes: dict[str, int],
    shard_rows: int,
    workers: int,
    engine_factory: EngineFactory,
    mlruns_dir: Path | None,
    commit: str,
    dirty: bool,
    engine: dict[str, Any],
) -> None:
    progress_path = out_dir / "progress.json"
    old = _read_json(progress_path)
    same = {
        "lines_version": LINES_VERSION,
        "nodes": NODES,
        "multipv": MULTIPV,
        "first_ply": FIRST_PLY,
        "sizes": sizes,
        "shard_rows": shard_rows,
    }
    changed = [k for k, v in same.items() if old and old.get(k) != v]
    if changed:
        raise LinesError(f"{out_dir} was made with other {', '.join(changed)}. Use a new folder.")
    for part in out_dir.rglob("*.part"):
        part.unlink()

    tasks: list[tuple[pa.Table, Path, pa.Schema]] = []
    for split in SPLITS:
        (out_dir / split).mkdir(exist_ok=True)
        sample_path = out_dir / f"sample-{split}.parquet"
        if not sample_path.exists():
            part = sample_path.with_suffix(".part")
            pq.write_table(sample(dump_dir, split, sizes.get(split, 0)), part)
            os.replace(part, sample_path)
        table = pq.read_table(sample_path)
        schema = _out_schema(table.schema)
        for k in range(math.ceil(table.num_rows / shard_rows)):
            path = out_dir / split / f"shard-{k:04d}.parquet"
            if not path.exists():
                tasks.append((table.slice(k * shard_rows, shard_rows), path, schema))

    done: dict[str, Any] = dict(old.get("done", {}))
    total_rows = sum(pq.read_metadata(out_dir / f"sample-{s}.parquet").num_rows for s in SPLITS)
    elapsed_before = float(old.get("elapsed_s", 0.0))
    start, rows_now = time.monotonic(), 0

    def write_progress() -> None:
        elapsed = time.monotonic() - start
        rows_done = sum(d["rows"] for d in done.values())
        rate = elapsed / rows_now if rows_now else None
        _write_json(
            progress_path,
            same | {
                "commit": commit,
                "dirty": dirty,
                "workers": workers,
                "rows_total": total_rows,
                "rows_done": rows_done,
                "shards_left": len(tasks) - len([f for f in futures if f.done()]),
                "elapsed_s": round(elapsed_before + elapsed, 1),
                "left_s": round(rate * (total_rows - rows_done), 1) if rate else None,
                "ms_per_search": _ms_per_search(done),
                "updated": datetime.now(UTC).isoformat(timespec="seconds"),
                "done": done,
            },
        )  # fmt: skip

    engines: queue.Queue[Any] = queue.Queue()
    opened = []
    futures: list[Any] = []
    pool = ThreadPoolExecutor(max(1, min(workers, len(tasks))))
    try:
        for _ in range(min(workers, len(tasks))):
            opened.append(engine_factory())
            engines.put(opened[-1])
        keys = {}
        for table, path, schema in tasks:
            futures.append(pool.submit(_shard, engines, table, path, schema))
            keys[futures[-1]] = f"{path.parent.name}/{path.stem}"
        for future in as_completed(futures):
            result = future.result()
            done[keys[future]] = result
            rows_now += result["rows"]
            write_progress()
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        for item in opened:
            # The engine may already be gone after a crash.
            with contextlib.suppress(Exception):
                item.quit()
        pool.shutdown(wait=True)
    write_progress()
    _write_manifest(dump_dir, out_dir, same, done, commit, dirty, engine, mlruns_dir)


def _write_manifest(
    dump_dir: Path,
    out_dir: Path,
    same: Mapping[str, Any],
    done: Mapping[str, Mapping[str, Any]],
    commit: str,
    dirty: bool,
    engine: Mapping[str, Any],
    mlruns_dir: Path | None,
) -> None:
    rows, classes = {}, {}
    for split in SPLITS:
        files = sorted((out_dir / split).glob("shard-*.parquet"))
        kinds: Counter[str] = Counter()
        for f in files:
            kinds.update(str(k) for k in pq.read_table(f, columns=["criticality"])[0].to_pylist())
        rows[split] = sum(kinds.values())
        classes[split] = dict(sorted(kinds.items()))
    dump_manifest = _read_json(dump_dir / "manifest.json")
    progress = _read_json(out_dir / "progress.json")
    manifest = dict(same) | dict(engine) | {
        "dump_dir": dump_dir.name,
        "dump_manifest_sha256": _file_sha256(dump_dir / "manifest.json"),
        "dump_input_sha256": dump_manifest.get("input", {}).get("sha256"),
        "hash_mb": HASH_MB,
        "commit": commit,
        "dirty": dirty,
        "rows": rows,
        "criticality": classes,
        "ms_per_search": _ms_per_search(done),
        "elapsed_s": progress.get("elapsed_s"),
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
    }  # fmt: skip
    _write_json(out_dir / "manifest.json", manifest)
    if mlruns_dir is not None:
        _log_mlflow(manifest, mlruns_dir)


def _log_mlflow(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("think-lines", mlruns_dir):
        mlflow.log_params(
            {
                "lines_version": manifest["lines_version"],
                "nodes": manifest["nodes"],
                "multipv": manifest["multipv"],
                "sizes": json.dumps(manifest["sizes"]),
                "engine_sha256": manifest.get("engine_sha256"),
                "stockfish_npm": manifest.get("stockfish_npm"),
                "dump_input_sha256": manifest["dump_input_sha256"],
            }
        )
        metrics = {f"rows_{s}": n for s, n in manifest["rows"].items()}
        if manifest["ms_per_search"] is not None:
            metrics["ms_per_search"] = manifest["ms_per_search"]
        if manifest["elapsed_s"] is not None:
            metrics["elapsed_s"] = manifest["elapsed_s"]
        mlflow.log_metrics(metrics)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--month", default="2026-10")
    parser.add_argument("--dump-dir", type=Path, help="default: dumps/positions-v1/<month>")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "think")
    parser.add_argument("--limit", type=int, help="rows per split, for a sample run")
    for split, n in SIZES.items():
        parser.add_argument(f"--{split}", type=int, default=n)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--shard-rows", type=int, default=SHARD_ROWS)
    parser.add_argument("--node", default="node")
    parser.add_argument("--engine", type=Path, default=ENGINE_JS)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry. See the module docstring."""
    args = _parse_args(argv)
    dump_dir = args.dump_dir or DATA_DIR / "dumps" / "positions-v1" / args.month
    if not (dump_dir / "manifest.json").exists():
        print(f"error: no finished dump in {dump_dir}. Run E4 first.", file=sys.stderr)
        return 1
    if not args.engine.exists():
        print(f"error: no engine at {args.engine}. Run npm ci at the repo root.", file=sys.stderr)
        return 1
    if args.limit is not None:
        sizes = dict.fromkeys(SPLITS, args.limit)
    else:
        sizes = {s: getattr(args, s) for s in SPLITS}
    name = args.month + ("-sample" if args.limit is not None else "")
    out = args.out_dir / f"lines-{LINES_VERSION}" / name
    return run(
        dump_dir, out, sizes, shard_rows=args.shard_rows, workers=args.workers,
        engine_factory=lambda: open_engine(args.node, args.engine),
        engine_info=engine_info(args.node, args.engine),
    )  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
