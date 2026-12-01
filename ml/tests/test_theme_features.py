import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import mlflow
import pyarrow.parquet as pq
import pytest

from premove_chess.themes import THEMES
from premove_ml import theme_features
from premove_ml.features import FEATURE_COLUMNS, FEATURES_VERSION
from premove_ml.split import Split
from premove_ml.theme_features import SHARD_SQL, main, run, shard_of
from premove_ml.tracking import tracking_uri

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# Rd5 leaves the rook to the c3 knight. The rules tag hangingPiece.
HANGING = "4k3/8/8/7R/8/2n5/8/4K3 w - - 0 1"
SHARDS: dict[Split, int] = {"validation": 2, "test": 2, "train": 3}
COMMIT = "c0ffee"


def _rows() -> list[tuple[str, str, str, str, int, str]]:
    rows = []
    for i, split in enumerate(["train"] * 8 + ["validation"] * 6 + ["test"] * 4):
        if i % 2:
            rows.append((f"h{i:03d}", HANGING, "h5d5 c3d5", "hangingPiece short", 1500 + i, split))
        else:
            rows.append((f"s{i:03d}", START, "e2e4 e7e5", "fork opening", 1500 + i, split))
    rows.append(("bad01", START, "e2e4 e2e4", "fork", 1400, "validation"))  # illegal, skipped
    return rows


@pytest.fixture
def puzzles(tmp_path: Path) -> Path:
    out = tmp_path / "puzzles" / "puzzles.parquet"
    out.parent.mkdir(parents=True)
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE p (PuzzleId VARCHAR, FEN VARCHAR, Moves VARCHAR, Themes VARCHAR,"
        " Rating INTEGER, split VARCHAR)"
    )
    con.executemany("INSERT INTO p VALUES (?, ?, ?, ?, ?, ?)", _rows())
    con.execute(f"COPY p TO '{out.as_posix()}' (FORMAT parquet)")
    manifest = {"sha256": "abc123", "rows": len(_rows())}
    (out.parent / "manifest.json").write_text(json.dumps(manifest), "utf-8")
    return out


def _run(puzzles: Path, out: Path, **kw: object) -> int:
    args: dict[str, object] = {
        "shards": SHARDS,
        "workers": 1,
        "commit": COMMIT,
        "mlruns_dir": None,
    }
    return run(puzzles, out, **(args | kw))  # type: ignore[arg-type]


def _shards(folder: Path) -> list[Path]:
    return sorted(folder.glob("*/shard-*.parquet"))


def test_shard_rule_agrees_in_python_and_sql() -> None:
    ids = [f"id{i}" for i in range(1000)]
    con = duckdb.connect()
    con.execute("CREATE TABLE t (PuzzleId VARCHAR)")
    con.executemany("INSERT INTO t VALUES (?)", [(i,) for i in ids])
    got = dict(con.execute(f"SELECT PuzzleId, {SHARD_SQL.format(n=7)} FROM t").fetchall())
    assert all(got[i] == shard_of(i, 7) for i in ids)
    assert len(set(got.values())) == 7


def test_run_writes_every_split_with_metadata_features_rules_and_labels(
    puzzles: Path, tmp_path: Path
) -> None:
    out = tmp_path / "features"
    assert _run(puzzles, out) == 0
    folder = out / f"theme-{FEATURES_VERSION}"
    assert len(_shards(folder)) == 7
    table = pq.ParquetDataset([str(p) for p in _shards(folder)]).read().to_pylist()
    assert len(table) == 18
    expected = (
        ["puzzle_id", "split", "rating", *FEATURE_COLUMNS]
        + [f"rule_{t}" for t in THEMES]
        + [f"label_{t}" for t in THEMES]
    )
    assert list(table[0]) == expected
    by_id = {r["puzzle_id"]: r for r in table}
    assert by_id["h001"]["rule_hangingPiece"] and by_id["h001"]["label_hangingPiece"]
    assert not by_id["h001"]["label_fork"]
    assert by_id["s000"]["label_fork"] and not by_id["s000"]["rule_fork"]
    assert by_id["h001"]["split"] == "train"
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert manifest["rows"] == {"validation": 6, "test": 4, "train": 8}
    assert manifest["skipped"] == {"validation": 1, "test": 0, "train": 0}
    assert manifest["input"] == {"sha256": "abc123", "rows": 19}
    assert manifest["git_commits"] == [COMMIT]
    assert manifest["feature_columns"] == list(FEATURE_COLUMNS)


def test_rerun_leaves_finished_shards_alone(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    _run(puzzles, out)
    folder = out / f"theme-{FEATURES_VERSION}"
    before = {p: p.stat().st_mtime_ns for p in _shards(folder)}
    assert _run(puzzles, out) == 0
    assert {p: p.stat().st_mtime_ns for p in _shards(folder)} == before


def test_stale_part_is_deleted_and_a_missing_shard_is_redone(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    _run(puzzles, out)
    folder = out / f"theme-{FEATURES_VERSION}"
    gone, *kept = _shards(folder)
    before = {p: p.stat().st_mtime_ns for p in kept}
    gone.unlink()
    stale = folder / "train" / "shard-0002.parquet.part"
    stale.write_bytes(b"half")
    assert _run(puzzles, out) == 0
    assert gone.exists()
    assert not stale.exists()
    assert {p: p.stat().st_mtime_ns for p in kept} == before


def test_other_features_version_stops_the_run(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    _run(puzzles, out)
    progress = out / f"theme-{FEATURES_VERSION}" / "progress.json"
    data = json.loads(progress.read_text("utf-8"))
    progress.write_text(json.dumps(data | {"features_version": "v0"}), "utf-8")
    assert _run(puzzles, out) == 1


def test_resume_on_another_commit_needs_the_override(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    _run(puzzles, out)
    next(iter(_shards(out / f"theme-{FEATURES_VERSION}"))).unlink()
    assert _run(puzzles, out, commit="beef") == 1
    assert _run(puzzles, out, commit="beef", allow_commit_change=True) == 0
    manifest = json.loads((out / f"theme-{FEATURES_VERSION}" / "manifest.json").read_text("utf-8"))
    assert manifest["git_commits"] == ["beef", COMMIT]


def test_resume_with_uncommitted_code_stops(
    puzzles: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "features"
    monkeypatch.setattr(theme_features, "_code_state", lambda: (COMMIT, False))
    assert _run(puzzles, out, commit=None) == 0
    next(iter(_shards(out / f"theme-{FEATURES_VERSION}"))).unlink()
    monkeypatch.setattr(theme_features, "_code_state", lambda: (COMMIT, True))
    assert _run(puzzles, out, commit=None) == 1


def test_live_lock_stops_the_run_and_a_stale_lock_is_replaced(
    puzzles: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "features" / f"theme-{FEATURES_VERSION}"
    folder.mkdir(parents=True)
    lock = folder / "job.lock"
    lock.write_text(str(os.getpid()), "utf-8")
    assert _run(puzzles, tmp_path / "features") == 1
    assert not _shards(folder)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    lock.write_text(str(dead.pid), "utf-8")
    assert _run(puzzles, tmp_path / "features") == 0
    assert not lock.exists()


def test_progress_and_manifest_hold_no_puzzle_data(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    _run(puzzles, out)
    folder = out / f"theme-{FEATURES_VERSION}"
    text = (folder / "progress.json").read_text("utf-8") + (folder / "manifest.json").read_text(
        "utf-8"
    )
    for pid, fen, moves, *_ in _rows():
        assert pid not in text
        assert fen not in text
        assert moves not in text


def test_limit_caps_each_shard_and_uses_the_sample_folder(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    assert _run(puzzles, out, limit=1) == 0
    folder = out / f"theme-{FEATURES_VERSION}-sample"
    assert all(pq.read_metadata(p).num_rows <= 1 for p in _shards(folder))
    assert not (out / f"theme-{FEATURES_VERSION}").exists()


def test_wrong_input_sha256_stops_before_any_work(puzzles: Path, tmp_path: Path) -> None:
    out = tmp_path / "features"
    assert _run(puzzles, out, expect_sha256="other") == 1
    assert not out.exists()


def test_main_logs_one_mlflow_run(puzzles: Path, tmp_path: Path) -> None:
    mlruns = tmp_path / "mlruns"
    argv = ["--puzzles", str(puzzles), "--out-dir", str(tmp_path / "features")]
    argv += ["--workers", "1", "--commit", COMMIT, "--mlruns-dir", str(mlruns)]
    assert main(argv) == 0
    mlflow.set_tracking_uri(tracking_uri(mlruns))
    runs = mlflow.search_runs(experiment_names=["theme-features"], output_format="list")
    assert len(runs) == 1
    assert runs[0].data.metrics["rows"] == 18
