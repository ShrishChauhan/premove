"""Download the Lichess puzzle database, check it and write Parquet with a frozen split.

Run from the repo root:

    uv run --package premove-ml python -m premove_ml.puzzles

The script prints counts and the schema only. It never prints puzzle rows.
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import duckdb
import mlflow

from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.split import SPLIT_RULE_VERSION, SPLIT_SQL
from premove_ml.tracking import start_run

PUZZLE_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"

# Lichess answers some default client user agents with 404. Send a browser one.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/141.0 Safari/537.36"
)

CHUNK_BYTES = 1 << 20

# Source columns in file order, with their DuckDB types.
COLUMNS: dict[str, str] = {
    "PuzzleId": "VARCHAR",
    "FEN": "VARCHAR",
    "Moves": "VARCHAR",
    "Rating": "INTEGER",
    "RatingDeviation": "INTEGER",
    "Popularity": "INTEGER",
    "NbPlays": "INTEGER",
    "Themes": "VARCHAR",
    "GameUrl": "VARCHAR",
    "OpeningTags": "VARCHAR",
    # Day the puzzle was the Lichess daily puzzle, in Unix milliseconds. Empty for most rows.
    # Not in the field list on database.lichess.org. Found by the header check on Oct 22.
    "DailyDate": "BIGINT",
}


class PuzzleDataError(Exception):
    """The download failed or the data failed a check. The message never holds a row."""


@dataclass(frozen=True)
class Download:
    """The downloaded source file. Lichess publishes no checksum, so these fields identify it."""

    url: str
    path: Path
    sha256: str
    size_bytes: int
    last_modified: str | None
    downloaded_at: str | None


@dataclass(frozen=True)
class BuildResult:
    """Row counts from one build."""

    csv_rows: int
    parquet_rows: int
    split_counts: dict[str, int]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _sidecar(dest: Path) -> Path:
    return dest.with_name(dest.name + ".json")


def download(url: str, dest: Path, *, refresh: bool = False, timeout: float = 60) -> Download:
    """Stream a file to `dest`, or reuse `dest` when it exists.

    The bytes go to `<dest>.part` first and are renamed on success. An interrupted
    download never looks complete, and a failure leaves an existing `dest` untouched.

    Args:
        url: Source URL. `file://` URLs work too (tests).
        dest: Target file.
        refresh: Download again even if `dest` exists.
        timeout: Seconds to wait for the server on connect and on each read.

    Returns:
        The file's URL, path, sha256, size, Last-Modified header and download time.

    Raises:
        PuzzleDataError: The download failed or stopped early.
    """
    if dest.exists() and not refresh:
        meta = json.loads(_sidecar(dest).read_text("utf-8")) if _sidecar(dest).exists() else {}
        return Download(
            url=meta.get("url", url),
            path=dest,
            sha256=_sha256(dest),
            size_bytes=dest.stat().st_size,
            last_modified=meta.get("last_modified"),
            downloaded_at=meta.get("downloaded_at"),
        )

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, part.open("wb") as f:
            expected = response.headers.get("Content-Length")
            last_modified = response.headers.get("Last-Modified")
            while chunk := response.read(CHUNK_BYTES):
                f.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        if expected is not None and size != int(expected):
            raise PuzzleDataError(f"Download stopped early: {size} of {expected} bytes.")
    except OSError as exc:
        # URLError and timeouts are OSErrors.
        part.unlink(missing_ok=True)
        raise PuzzleDataError(f"Download failed: {exc}") from exc
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(dest)

    info = Download(
        url=url,
        path=dest,
        sha256=digest.hexdigest(),
        size_bytes=size,
        last_modified=last_modified,
        downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    meta = {k: v for k, v in asdict(info).items() if k != "path"}
    _sidecar(dest).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return info


def _sql_path(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = con.execute(sql).fetchone()
    assert row is not None
    return int(row[0])


def _error_summary(exc: duckdb.Error) -> str:
    # DuckDB CSV errors quote the bad line. Keep the first line only, so no row is printed.
    return str(exc).splitlines()[0]


def _read_header(con: duckdb.DuckDBPyConnection, src: Path) -> list[str]:
    # Read the first line as one text column. \x01 and \x02 never occur in the file.
    row = con.execute(
        f"SELECT line FROM read_csv({_sql_path(src)}, header=false, delim='\x01',"
        " quote='\x02', escape='\x02', columns={'line': 'VARCHAR'}, auto_detect=false)"
        " LIMIT 1"
    ).fetchone()
    return [] if row is None else str(row[0]).split(",")


def build(src: Path, out: Path, *, memory_limit: str = "2GB", threads: int = 2) -> BuildResult:
    """Read the zstd CSV with DuckDB and write Parquet with a `split` column.

    DuckDB decompresses the stream itself, so no CSV file is written. Columns are fixed
    by name and type and strict mode is on, so any malformed row stops the build.

    Args:
        src: The `.csv.zst` source file.
        out: Target Parquet file. Written to `<out>.part`, then renamed.
        memory_limit: DuckDB memory cap. The default fits an 8 GB laptop.
        threads: DuckDB threads. The default matches a 2 core laptop.

    Returns:
        CSV rows, Parquet rows and rows per split.

    Raises:
        PuzzleDataError: The header differs from `COLUMNS` or a row is malformed.
    """
    con = duckdb.connect(config={"memory_limit": memory_limit, "threads": threads})
    # The bar floods logs on long reads. Counts are printed at the end.
    con.execute("SET enable_progress_bar = false")
    try:
        header = _read_header(con, src)
    except duckdb.Error as exc:
        raise PuzzleDataError(f"Cannot read {src.name}: {_error_summary(exc)}") from exc
    if header != list(COLUMNS):
        raise PuzzleDataError(f"Unexpected header in {src.name}: {header}")

    columns = "{" + ", ".join(f"'{name}': '{kind}'" for name, kind in COLUMNS.items()) + "}"
    source = (
        f"read_csv({_sql_path(src)}, header=true, auto_detect=false,"
        f" columns={columns}, strict_mode=true, comment='')"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    try:
        csv_rows = _scalar(con, f"SELECT count(*) FROM {source}")
        con.execute(
            f"COPY (SELECT *, {SPLIT_SQL} AS split FROM {source})"
            f" TO {_sql_path(part)} (FORMAT parquet, COMPRESSION zstd)"
        )
    except duckdb.Error as exc:
        part.unlink(missing_ok=True)
        raise PuzzleDataError(f"Bad data in {src.name}: {_error_summary(exc)}") from exc
    part.replace(out)

    rows = con.execute(f"SELECT split, count(*) FROM {_sql_path(out)} GROUP BY split").fetchall()
    split_counts = {name: 0 for name in ("train", "validation", "test")}
    split_counts.update({str(name): int(n) for name, n in rows})
    return BuildResult(
        csv_rows=csv_rows, parquet_rows=sum(split_counts.values()), split_counts=split_counts
    )


def check(parquet: Path, csv_rows: int, expected_rows: int | None = None) -> None:
    """Check the built Parquet file.

    Args:
        parquet: The built file.
        csv_rows: Rows DuckDB read from the source CSV.
        expected_rows: The count on database.lichess.org, when given.

    Raises:
        PuzzleDataError: A row was lost, an id repeats or is missing, FEN or Moves is
            empty, or the count differs from `expected_rows`.
    """
    con = duckdb.connect()
    table = _sql_path(parquet)
    rows = _scalar(con, f"SELECT count(*) FROM {table}")
    if rows != csv_rows:
        raise PuzzleDataError(f"Parquet has {rows} rows, the CSV has {csv_rows} rows.")
    missing = _scalar(con, f"SELECT count(*) FROM {table} WHERE PuzzleId IS NULL")
    if missing:
        raise PuzzleDataError(f"{missing} rows have no PuzzleId.")
    duplicates = rows - _scalar(con, f"SELECT count(DISTINCT PuzzleId) FROM {table}")
    if duplicates:
        raise PuzzleDataError(f"{duplicates} duplicate PuzzleId values.")
    empty = _scalar(
        con,
        f"SELECT count(*) FROM {table} WHERE coalesce(FEN, '') = '' OR coalesce(Moves, '') = ''",
    )
    if empty:
        raise PuzzleDataError(f"{empty} rows have an empty FEN or Moves.")
    if expected_rows is not None and rows != expected_rows:
        raise PuzzleDataError(f"Parquet has {rows} rows, expected {expected_rows}.")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=PUZZLE_URL, help="source file URL")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="data folder")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR, help="MLflow store")
    parser.add_argument("--refresh", action="store_true", help="download again")
    parser.add_argument(
        "--expected-rows", type=int, help="puzzle count shown on database.lichess.org"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Download, build, check, write the manifest and log one MLflow run.

    Returns:
        0 on success, 1 when the download or a check fails.
    """
    args = _parse_args(argv)
    raw = args.data_dir / "raw" / Path(urlparse(args.url).path).name
    out_dir = args.data_dir / "puzzles"
    parquet = out_dir / "puzzles.parquet"
    started = time.perf_counter()
    try:
        source = download(args.url, raw, refresh=args.refresh)
        print(f"Source: {source.size_bytes:,} bytes, sha256 {source.sha256[:12]}")
        result = build(source.path, parquet)
        check(parquet, result.csv_rows, args.expected_rows)
    except PuzzleDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    seconds = round(time.perf_counter() - started, 1)

    manifest = {
        "source_url": source.url,
        "sha256": source.sha256,
        "size_bytes": source.size_bytes,
        "last_modified": source.last_modified,
        "downloaded_at": source.downloaded_at,
        "rows": result.parquet_rows,
        "splits": result.split_counts,
        "split_rule": SPLIT_RULE_VERSION,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "seconds": seconds,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")

    with start_run("data-puzzles", args.mlruns_dir):
        mlflow.log_params(
            {
                "source_url": source.url,
                "source_sha256": source.sha256,
                "source_size_bytes": source.size_bytes,
                "source_last_modified": source.last_modified,
                "split_rule": SPLIT_RULE_VERSION,
            }
        )
        mlflow.log_metrics({"rows": result.parquet_rows, "seconds": seconds, **result.split_counts})

    print("Schema: " + ", ".join(f"{k} {v}" for k, v in COLUMNS.items()) + ", split VARCHAR")
    print(f"Rows: {result.parquet_rows:,} (CSV {result.csv_rows:,})")
    for name, n in result.split_counts.items():
        print(f"  {name}: {n:,} ({n / result.parquet_rows:.1%})")
    print(f"Done in {seconds} s. Wrote {parquet} and manifest.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
