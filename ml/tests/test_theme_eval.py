import json
from pathlib import Path

import duckdb
import mlflow
import pytest

from premove_chess.themes import RULES_VERSION
from premove_ml.theme_eval import Counts, evaluate, macro_f1, main, micro_f1, score
from premove_ml.tracking import tracking_uri

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# Rd5 leaves the rook to the c3 knight. The rules tag hangingPiece and nothing else.
HANGING = "4k3/8/8/7R/8/2n5/8/4K3 w - - 0 1"

# (PuzzleId, FEN, Moves, Themes, split). Synthetic rows only.
ROWS = [
    ("a1", HANGING, "h5d5 c3d5", "hangingPiece short", "validation"),  # true positive
    ("a2", START, "e2e4 e7e5", "fork middlegame", "validation"),  # fork missed
    ("a3", HANGING, "h5d5 c3d5", "pin", "validation"),  # hangingPiece extra, pin missed
    ("a4", START, "e2e4 e7e5", "opening", "validation"),  # nothing, true negative
    ("a5", START, "e2e4 e7e5", "fork", "validation"),  # fork missed
    ("a6", START, "e2e4 e2e4", "fork", "validation"),  # illegal, skipped
    ("b1", HANGING, "h5d5 c3d5", "fork", "train"),  # other split, never read
]


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    out = tmp_path / "data" / "puzzles" / "puzzles.parquet"
    out.parent.mkdir(parents=True)
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE p (PuzzleId VARCHAR, FEN VARCHAR, Moves VARCHAR, Themes VARCHAR, split VARCHAR)"
    )
    con.executemany("INSERT INTO p VALUES (?, ?, ?, ?, ?)", ROWS)
    con.execute(f"COPY p TO '{out.as_posix()}' (FORMAT parquet)")
    manifest = {"sha256": "abc123", "rows": len(ROWS)}
    (out.parent / "manifest.json").write_text(json.dumps(manifest), "utf-8")
    return tmp_path / "data"


def test_counts_math() -> None:
    c = Counts(tp=3, fp=1, fn=2)
    assert c.precision == 0.75
    assert c.recall == 0.6
    assert c.f1 == pytest.approx(2 * 0.75 * 0.6 / 1.35)
    assert c.support == 5


def test_counts_without_cases_are_zero() -> None:
    assert Counts().precision == Counts().recall == Counts().f1 == 0


def test_score_keeps_only_the_ten_themes() -> None:
    counts = score(
        [
            ({"fork", "middlegame"}, frozenset({"fork"})),
            ({"crushing"}, frozenset()),
            (set(), frozenset({"pin"})),
        ]
    )
    assert counts["fork"] == Counts(tp=1)
    assert counts["pin"] == Counts(fp=1)
    assert set(counts) == set(score([]))
    assert len(counts) == 10


def test_macro_and_micro_f1() -> None:
    counts = score([({"fork"}, frozenset({"fork"})), ({"pin"}, frozenset())])
    assert micro_f1(counts) == pytest.approx(2 / 3)
    assert macro_f1(counts) == pytest.approx(1 / 10)


def test_evaluate_counts_match_by_hand(data_dir: Path) -> None:
    result = evaluate(data_dir / "puzzles" / "puzzles.parquet", "validation")
    assert result.rows == 5
    assert result.skipped == 1
    assert result.counts["hangingPiece"] == Counts(tp=1, fp=1)
    assert result.counts["fork"] == Counts(fn=2)
    assert result.counts["pin"] == Counts(fn=1)
    assert result.overlap["hangingPiece"] == {"hangingPiece": 1, "pin": 1}


def test_limit_gives_the_same_sample_twice(data_dir: Path) -> None:
    parquet = data_dir / "puzzles" / "puzzles.parquet"
    first = evaluate(parquet, "validation", limit=3, misses=10)
    second = evaluate(parquet, "validation", limit=3, misses=10)
    assert first.rows + first.skipped == 3
    assert first.misses == second.misses


def test_misses_hold_ids_only_and_respect_the_cap(data_dir: Path) -> None:
    result = evaluate(data_dir / "puzzles" / "puzzles.parquet", "validation", misses=1)
    assert result.misses["fork"]["false_negative"] in (["a2"], ["a5"])
    assert result.misses["hangingPiece"] == {"false_positive": ["a3"], "false_negative": []}


def test_progress_lines_at_the_interval(data_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    evaluate(data_dir / "puzzles" / "puzzles.parquet", "validation", progress_every=2)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3  # after 2, 4 and 6 puzzles read
    assert lines[0].startswith("2 of 6 puzzles")
    assert "left" in lines[0]


def test_main_writes_report_misses_and_one_run(data_dir: Path, tmp_path: Path) -> None:
    mlruns = tmp_path / "mlruns"
    args = ["--data-dir", str(data_dir), "--mlruns-dir", str(mlruns), "--misses", "5"]
    assert main(args) == 0

    report = json.loads((data_dir / "eval" / "theme-rules-validation.json").read_text("utf-8"))
    assert report["rules_version"] == RULES_VERSION
    assert report["git_commit"]
    assert report["data_sha256"] == "abc123"
    assert report["rows"] == 5
    assert report["themes"]["hangingPiece"]["tp"] == 1
    assert report["overlap"]["hangingPiece"]["pin"] == 1
    misses = json.loads((data_dir / "eval" / "theme-rules-misses.json").read_text("utf-8"))
    assert misses["pin"]["false_negative"] == ["a3"]

    mlflow.set_tracking_uri(tracking_uri(mlruns))
    runs = mlflow.search_runs(experiment_names=["theme-rules"], output_format="list")
    assert len(runs) == 1
    assert runs[0].data.params["rules_version"] == RULES_VERSION
    assert runs[0].data.metrics["hangingPiece_f1"] == pytest.approx(2 / 3)


def test_main_without_misses_writes_no_misses_file(data_dir: Path, tmp_path: Path) -> None:
    assert main(["--data-dir", str(data_dir), "--mlruns-dir", str(tmp_path / "m")]) == 0
    assert not (data_dir / "eval" / "theme-rules-misses.json").exists()
