"""Compute the theme features for every puzzle as a sharded, resumable job.

Run from the repo root. Try a sample first:

    uv run --package premove-ml python -m premove_ml.theme_features --limit 500

Each split is cut into shards by a hash of PuzzleId. Each shard becomes one Parquet file.
A rerun skips shards that exist, so a crash loses one shard per worker, not the run.
`progress.json` holds counts and times only, never a puzzle row. `manifest.json` follows
when every shard exists.
"""

import argparse
import hashlib
import json
import multiprocessing
import os
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from premove_chess.themes import RULES_VERSION, THEMES, tag_puzzle
from premove_ml.features import FEATURE_COLUMNS, FEATURES_VERSION, puzzle_features
from premove_ml.paths import DATA_DIR, ML_ROOT, MLRUNS_DIR
from premove_ml.split import SPLIT_RULE_VERSION, Split

CHESS_CORE_SRC = ML_ROOT.parent / "packages" / "chess-core-py" / "src"
"""Source of premove-chess. The rules import it, so the job's code includes it."""

SHARDS: dict[Split, int] = {"validation": 6, "test": 6, "train": 48}
"""Shards per split, in run order. Each holds about 100,000 puzzles."""

SHARD_RULE = "v1: hex digits 9 to 16 of md5(PuzzleId) as an integer, mod the shard count"

# The same rule in DuckDB SQL. It skips the 8 digits the split rule uses, so shards are even
# inside a split. tests/test_theme_features.py checks both rules agree.
SHARD_SQL = "('0x' || substr(md5(PuzzleId), 9, 8))::UBIGINT % {n}"

ROW_GROUP = 20_000
"""Rows per Parquet row group. A worker holds at most one group in memory."""

SCHEMA = pa.schema(
    [("puzzle_id", pa.string()), ("split", pa.string()), ("rating", pa.int32())]
    + [(c, pa.int32()) for c in FEATURE_COLUMNS]
    + [(f"rule_{t}", pa.bool_()) for t in THEMES]
    + [(f"label_{t}", pa.bool_()) for t in THEMES]
)
"""Shard columns. Only `FEATURE_COLUMNS` and the `rule_` flags are model inputs."""


def shard_of(puzzle_id: str, n: int) -> int:
    """Return the shard of one puzzle id among `n` shards, under shard rule v1."""
    return int(hashlib.md5(puzzle_id.encode()).hexdigest()[8:16], 16) % n


@dataclass(frozen=True)
class _Shard:
    """One unit of work. Plain fields, so it pickles to a worker process."""

    split: str
    index: int
    count: int
    puzzles: str
    folder: str
    limit: int | None
    commit: str

    @property
    def key(self) -> str:
        return f"{self.split}/{self.index:04d}"

    @property
    def path(self) -> Path:
        return Path(self.folder) / self.split / f"shard-{self.index:04d}.parquet"


def _compute_shard(shard: _Shard) -> dict[str, Any]:
    """Write one shard to a `.part` file, then rename it. Returns counts, never rows."""
    started = time.perf_counter()
    shard.path.parent.mkdir(parents=True, exist_ok=True)
    part = shard.path.with_name(shard.path.name + ".part")
    query = (
        "SELECT PuzzleId, FEN, Moves, Themes, Rating FROM read_parquet(?)"
        f" WHERE split = ? AND {SHARD_SQL.format(n=shard.count)} = ? ORDER BY md5(PuzzleId)"
    )
    if shard.limit is not None:
        query += f" LIMIT {int(shard.limit)}"
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    con.execute("SET threads = 1")
    cursor = con.execute(query, [shard.puzzles, shard.split, shard.index])
    rows = skipped = 0
    with pq.ParquetWriter(part, SCHEMA) as writer:
        while batch := cursor.fetchmany(ROW_GROUP):
            columns: dict[str, list[Any]] = {name: [] for name in SCHEMA.names}
            for puzzle_id, fen, moves, themes, rating in batch:
                try:
                    features = puzzle_features(fen, moves)
                    rules = tag_puzzle(fen, moves)
                except ValueError:
                    skipped += 1
                    continue
                labels = set((themes or "").split())
                columns["puzzle_id"].append(puzzle_id)
                columns["split"].append(shard.split)
                columns["rating"].append(rating)
                for name, value in features.items():
                    columns[name].append(value)
                for theme in THEMES:
                    columns[f"rule_{theme}"].append(theme in rules)
                    columns[f"label_{theme}"].append(theme in labels)
            rows += len(columns["puzzle_id"])
            writer.write_table(pa.Table.from_pydict(columns, schema=SCHEMA))
    con.close()
    os.replace(part, shard.path)
    seconds = round(time.perf_counter() - started, 1)
    return {"key": shard.key, "rows": rows, "skipped": skipped, "seconds": seconds}


def _results(todo: list[_Shard], workers: int) -> Iterator[dict[str, Any]]:
    if workers == 1:
        yield from map(_compute_shard, todo)
        return
    # No maxtasksperchild: a recycled worker would import whatever code is on disk at that
    # moment. Workers load the code once, at start.
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        yield from pool.imap_unordered(_compute_shard, todo)


def _code_state() -> tuple[str, bool]:
    """Return the git commit and whether the code the job runs has uncommitted changes.

    The code is `ml/src` and `packages/chess-core-py/src`, which the rules import.
    """
    # tracking imports mlflow, which the Kaggle kernel does not install. The kernel passes
    # --commit, so it never gets here.
    from premove_ml.tracking import git_commit

    try:
        out = subprocess.run(
            ["git", "status", "--porcelain", "--", str(ML_ROOT / "src"), str(CHESS_CORE_SRC)],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return git_commit(), False
    return git_commit(), bool(out.stdout.strip())


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        # os.kill(pid, 0) would end the process on Windows. Ask for its exit code instead.
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _take_lock(lock: Path) -> bool:
    """Write our PID to `lock`. Refuse when another live process holds it."""
    if lock.exists():
        try:
            pid = int(lock.read_text("utf-8").strip())
        except ValueError:
            pid = 0
        if pid and _pid_alive(pid):
            print(f"error: process {pid} holds {lock}. Wait for it or stop it.", file=sys.stderr)
            return False
    lock.write_text(str(os.getpid()), "utf-8")
    return True


def _read_json(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text("utf-8"))) if path.exists() else {}


def _write_json(path: Path, data: Mapping[str, Any]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", "utf-8")
    os.replace(tmp, path)


def _expected(puzzles: Path, shards: Mapping[Split, int], limit: int | None) -> dict[str, int]:
    """Rows each shard will read, keyed like `_Shard.key`."""
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    out = {}
    for split, n in shards.items():
        found = dict(
            con.execute(
                f"SELECT {SHARD_SQL.format(n=n)} AS s, count(*) FROM read_parquet(?)"
                " WHERE split = ? GROUP BY s",
                [puzzles.as_posix(), split],
            ).fetchall()
        )
        for i in range(n):
            count = int(found.get(i, 0))
            out[f"{split}/{i:04d}"] = count if limit is None else min(count, limit)
    con.close()
    return out


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `theme-features` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("theme-features", mlruns_dir):
        mlflow.log_params(
            {
                "features_version": manifest["features_version"],
                "rules_version": manifest["rules_version"],
                "split_rule": manifest["split_rule"],
                "limit": manifest["limit"],
                "data_sha256": manifest["input"].get("sha256"),
                "git_commits": " ".join(manifest["git_commits"]),
            }
        )
        metrics = {
            "rows": sum(manifest["rows"].values()),
            "skipped": sum(manifest["skipped"].values()),
            "wall_s": manifest["wall_s"],
            "shard_s": manifest["shard_s"],
        }
        metrics |= {f"rows_{split}": n for split, n in manifest["rows"].items()}
        mlflow.log_metrics(metrics)


def run(
    puzzles: Path,
    out_dir: Path,
    *,
    shards: Mapping[Split, int] = SHARDS,
    workers: int = 2,
    limit: int | None = None,
    commit: str | None = None,
    expect_sha256: str | None = None,
    allow_commit_change: bool = False,
    mlruns_dir: Path | None = MLRUNS_DIR,
) -> int:
    """Compute the features of every shard that does not exist yet.

    Args:
        puzzles: The puzzle Parquet from `premove_ml.puzzles`, with `manifest.json` beside it.
        out_dir: Parent folder. Shards go to `theme-<version>/`, or `theme-<version>-sample/`
            with a limit.
        shards: Shards per split, in run order.
        workers: Worker processes. 1 runs in this process.
        limit: Keep the first N puzzles of each shard by md5 of PuzzleId.
        commit: The code commit. None reads git and checks `ml/src` for uncommitted changes.
        expect_sha256: Stop unless the puzzle manifest has this source sha256.
        allow_commit_change: Resume shards made by another commit or uncommitted code.
        mlruns_dir: MLflow store for the final run. None skips MLflow.

    Returns:
        0 on success. 1 when a check fails. The message goes to stderr.
    """
    source = _read_json(puzzles.with_name("manifest.json"))
    if expect_sha256 is not None and source.get("sha256") != expect_sha256:
        print("error: the puzzle manifest sha256 differs from --expect-sha256.", file=sys.stderr)
        return 1
    dirty = False
    if commit is None:
        commit, dirty = _code_state()
    folder = out_dir / (f"theme-{FEATURES_VERSION}" + ("" if limit is None else "-sample"))
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "job.lock"
    if not _take_lock(lock):
        return 1
    try:
        code = _run_locked(
            puzzles, folder, source, shards, workers, limit, commit, dirty, allow_commit_change
        )
        return code if code else _finish(folder, mlruns_dir)
    finally:
        lock.unlink(missing_ok=True)


def _run_locked(
    puzzles: Path,
    folder: Path,
    source: Mapping[str, Any],
    shards: Mapping[Split, int],
    workers: int,
    limit: int | None,
    commit: str,
    dirty: bool,
    allow_commit_change: bool,
) -> int:
    progress_path = folder / "progress.json"
    old = _read_json(progress_path)
    if old and (old.get("features_version") != FEATURES_VERSION or old.get("limit") != limit):
        print(
            f"error: {progress_path} comes from another features version or limit."
            " Use a new output folder.",
            file=sys.stderr,
        )
        return 1
    for part in folder.glob("*/*.part"):
        part.unlink()
    tasks = [
        _Shard(split, i, n, puzzles.as_posix(), str(folder), limit, commit)
        for split, n in shards.items()
        for i in range(n)
    ]
    done: dict[str, dict[str, Any]] = {}
    for task in tasks:
        entry = old.get("shards", {}).get(task.key)
        if task.path.exists() and entry is None:
            task.path.unlink()  # A file without counts cannot enter the manifest. Redo it.
        elif task.path.exists():
            done[task.key] = entry
    seen = {entry["commit"] for entry in done.values()}
    if done and (seen != {commit} or dirty) and not allow_commit_change:
        print(
            f"error: finished shards come from commit {', '.join(sorted(seen))}. This code is"
            f" {commit}{' with uncommitted ml/src changes' if dirty else ''}. Resume from the"
            " same commit, or pass --allow-commit-change.",
            file=sys.stderr,
        )
        return 1

    expected = _expected(puzzles, shards, limit)
    rows_total = sum(expected.values())
    todo = [t for t in tasks if t.key not in done]
    started = time.perf_counter()
    wall_before = float(old.get("wall_s", 0)) if done else 0.0
    first = datetime.now(UTC).isoformat(timespec="seconds")
    new_rows = 0

    def write_progress() -> dict[str, Any]:
        elapsed = time.perf_counter() - started
        rows_done = sum(e["rows"] + e["skipped"] for e in done.values())
        rate = new_rows / elapsed if new_rows and elapsed else 0.0
        progress = {
            "features_version": FEATURES_VERSION,
            "limit": limit,
            "workers": workers,
            "git_commit": commit,
            "dirty": dirty,
            "started": old.get("started", first) if done else first,
            "updated": datetime.now(UTC).isoformat(timespec="seconds"),
            "shards_total": len(tasks),
            "shards_done": len(done),
            "rows_total": rows_total,
            "rows_done": rows_done,
            "skipped": sum(e["skipped"] for e in done.values()),
            "elapsed_s": round(elapsed, 1),
            "wall_s": round(wall_before + elapsed, 1),
            "rows_per_s": round(rate, 1),
            "seconds_left": round((rows_total - rows_done) / rate) if rate else None,
            "expected": expected,
            "shards": done,
        }
        _write_json(progress_path, progress)
        return progress

    print(f"{len(done)} of {len(tasks)} shards already done. {len(todo)} to go.")
    write_progress()
    for result in _results(todo, workers):
        key = result.pop("key")
        done[key] = result | {"commit": commit}
        new_rows += result["rows"] + result["skipped"]
        progress = write_progress()
        print(
            f"{key} done: {len(done)} of {len(tasks)} shards,"
            f" {progress['rows_done']:,} of {rows_total:,} rows,"
            f" {progress['elapsed_s']:.0f} s, about {progress['seconds_left'] or 0} s left"
        )

    for split in shards:
        keys = [k for k in expected if k.startswith(f"{split}/")]
        got = sum(done[k]["rows"] + done[k]["skipped"] for k in keys)
        if got != sum(expected[k] for k in keys):
            print(f"error: {split} has {got} rows, the input has more or fewer.", file=sys.stderr)
            return 1
    progress = write_progress()
    _write_json(
        folder / "manifest.json",
        {
            "features_version": FEATURES_VERSION,
            "rules_version": RULES_VERSION,
            "split_rule": SPLIT_RULE_VERSION,
            "shard_rule": SHARD_RULE,
            "shards": dict(shards),
            "limit": limit,
            "input": {"sha256": source.get("sha256"), "rows": source.get("rows")},
            "git_commits": sorted({e["commit"] for e in done.values()}),
            "rows": {
                s: sum(e["rows"] for k, e in done.items() if k.startswith(f"{s}/")) for s in shards
            },
            "skipped": {
                s: sum(e["skipped"] for k, e in done.items() if k.startswith(f"{s}/"))
                for s in shards
            },
            "shard_s": round(sum(e["seconds"] for e in done.values()), 1),
            "wall_s": progress["wall_s"],
            "feature_columns": list(FEATURE_COLUMNS),
            "columns": SCHEMA.names,
        },
    )
    return 0


def _finish(folder: Path, mlruns_dir: Path | None) -> int:
    manifest = _read_json(folder / "manifest.json")
    if mlruns_dir is not None:
        log_manifest(manifest, mlruns_dir)
    rows = sum(manifest["rows"].values())
    skipped = sum(manifest["skipped"].values())
    print(f"Done: {rows:,} rows, {skipped} skipped, {manifest['wall_s']} s. Wrote {folder}.")
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, help="keep the first N puzzles of each shard")
    parser.add_argument("--workers", type=int, default=2, help="worker processes (default 2)")
    parser.add_argument(
        "--puzzles",
        type=Path,
        default=DATA_DIR / "puzzles" / "puzzles.parquet",
        help="puzzle Parquet with manifest.json beside it",
    )
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "features", help="output")
    parser.add_argument("--commit", help="code commit. Skips the git checks (Kaggle)")
    parser.add_argument("--expect-sha256", help="required source sha256 in the puzzle manifest")
    parser.add_argument(
        "--allow-commit-change", action="store_true", help="resume shards of another commit"
    )
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR, help="MLflow store")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the feature job from the command line.

    Returns:
        0 on success, 1 when a check fails.
    """
    args = _parse_args(argv)
    if args.workers < 1:
        print("error: --workers must be 1 or more.", file=sys.stderr)
        return 1
    if not args.puzzles.exists():
        print(f"error: {args.puzzles} not found. Run premove_ml.puzzles first.", file=sys.stderr)
        return 1
    return run(
        args.puzzles,
        args.out_dir,
        workers=args.workers,
        limit=args.limit,
        commit=args.commit,
        expect_sha256=args.expect_sha256,
        allow_commit_change=args.allow_commit_change,
        mlruns_dir=None if args.no_mlflow else args.mlruns_dir,
    )


if __name__ == "__main__":
    raise SystemExit(main())
