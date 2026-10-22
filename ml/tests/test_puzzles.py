import json
from collections.abc import Callable
from pathlib import Path

import duckdb
import mlflow
import pytest

from premove_ml.puzzles import COLUMNS, PuzzleDataError, build, check, download, main
from premove_ml.tracking import tracking_uri


def parquet_columns(path: Path) -> list[str]:
    return [
        r[0]
        for r in duckdb.connect().execute(f"DESCRIBE SELECT * FROM '{path.as_posix()}'").fetchall()
    ]


def test_build_writes_all_columns_plus_split(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    out = tmp_path / "out" / "puzzles.parquet"
    result = build(puzzle_zst(n=30), out)
    assert result.csv_rows == 30
    assert result.parquet_rows == 30
    assert parquet_columns(out) == [*COLUMNS, "split"]
    assert sum(result.split_counts.values()) == 30


def test_build_keeps_column_types(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    out = tmp_path / "puzzles.parquet"
    build(puzzle_zst(n=5), out)
    types = dict(
        duckdb.connect()
        .execute(f"SELECT column_name, column_type FROM (DESCRIBE '{out.as_posix()}')")
        .fetchall()
    )
    assert types["Rating"] == "INTEGER"
    assert types["Themes"] == "VARCHAR"
    assert types["DailyDate"] == "BIGINT"


def test_game_url_keeps_its_hash(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    out = tmp_path / "puzzles.parquet"
    build(puzzle_zst(n=3), out)
    sql = f"SELECT count(*) FROM '{out.as_posix()}' WHERE GameUrl LIKE '%#20'"
    assert duckdb.connect().execute(sql).fetchone() == (3,)


def test_wrong_header_fails(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    # The real file has 11 columns. The old 10 column header must fail.
    bad = "PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags"
    with pytest.raises(PuzzleDataError, match="header"):
        build(puzzle_zst(header=bad), tmp_path / "p.parquet")


def test_malformed_row_stops_the_build(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    with pytest.raises(PuzzleDataError):
        build(puzzle_zst(extra=("t99999,only,three",)), tmp_path / "p.parquet")


def test_duplicate_puzzle_id_fails_check(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    from conftest import puzzle_row

    out = tmp_path / "p.parquet"
    result = build(puzzle_zst(n=10, extra=(puzzle_row(3),)), out)
    with pytest.raises(PuzzleDataError, match="duplicate"):
        check(out, result.csv_rows)


def test_expected_rows_mismatch_fails(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    out = tmp_path / "p.parquet"
    result = build(puzzle_zst(n=10), out)
    check(out, result.csv_rows, expected_rows=10)
    with pytest.raises(PuzzleDataError, match="expected 11"):
        check(out, result.csv_rows, expected_rows=11)


def test_row_count_mismatch_fails(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    out = tmp_path / "p.parquet"
    build(puzzle_zst(n=10), out)
    with pytest.raises(PuzzleDataError, match="rows"):
        check(out, csv_rows=12)


def test_download_streams_to_file_and_records_metadata(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    src = puzzle_zst(n=5)
    dest = tmp_path / "raw" / "lichess_db_puzzle.csv.zst"
    info = download(src.as_uri(), dest)
    assert dest.read_bytes() == src.read_bytes()
    assert info.size_bytes == src.stat().st_size
    assert len(info.sha256) == 64
    assert not dest.with_name(dest.name + ".part").exists()


def test_download_skips_an_existing_file_unless_refresh(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    src = puzzle_zst(n=5)
    dest = tmp_path / "lichess_db_puzzle.csv.zst"
    first = download(src.as_uri(), dest)
    puzzle_zst(n=8)  # The source changes.
    assert download(src.as_uri(), dest).sha256 == first.sha256
    assert download(src.as_uri(), dest, refresh=True).sha256 != first.sha256


def test_failed_download_keeps_the_existing_file(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    src = puzzle_zst(n=5)
    dest = tmp_path / "lichess_db_puzzle.csv.zst"
    download(src.as_uri(), dest)
    before = dest.read_bytes()
    missing = (tmp_path / "missing.csv.zst").as_uri()
    with pytest.raises(PuzzleDataError):
        download(missing, dest, refresh=True)
    assert dest.read_bytes() == before
    assert not dest.with_name(dest.name + ".part").exists()


def test_main_writes_manifest_and_logs_one_run(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    src = puzzle_zst(n=30)
    data_dir = tmp_path / "data"
    mlruns = tmp_path / "mlruns"
    code = main(
        [
            "--url",
            src.as_uri(),
            "--data-dir",
            str(data_dir),
            "--mlruns-dir",
            str(mlruns),
            "--expected-rows",
            "30",
        ]
    )
    assert code == 0
    manifest = json.loads((data_dir / "puzzles" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["rows"] == 30
    assert manifest["split_rule"] == "v1"
    assert sum(manifest["splits"].values()) == 30
    assert manifest["size_bytes"] == src.stat().st_size
    assert "last_modified" in manifest

    mlflow.set_tracking_uri(tracking_uri(mlruns))
    runs = mlflow.search_runs(experiment_names=["data-puzzles"], output_format="list")
    assert len(runs) == 1
    metrics = runs[0].data.metrics
    assert metrics["rows"] == 30
    assert metrics["train"] + metrics["validation"] + metrics["test"] == 30
    assert "git_commit" in runs[0].data.tags


def test_main_returns_nonzero_on_bad_data(puzzle_zst: Callable[..., Path], tmp_path: Path) -> None:
    src = puzzle_zst(n=10)
    args = ["--url", src.as_uri(), "--data-dir", str(tmp_path / "d")]
    assert main([*args, "--mlruns-dir", str(tmp_path / "m"), "--expected-rows", "9"]) == 1
