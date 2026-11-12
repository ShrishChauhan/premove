"""Tests for the blunder label: the product rule on Lichess evals, and the join job."""

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_ml import blunder_labels
from premove_ml.blunder_labels import LabelsError, is_blunder, label, main, move_drop

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
MATE_IN_1 = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
"""Ra8 is mate."""
STALEMATE_IN_1 = "7k/8/6K1/8/8/8/8/5Q2 w - - 0 1"
"""Qf7 is stalemate."""


# the label rule


def test_white_blunder_and_the_black_mirror() -> None:
    assert is_blunder(move_drop(START, "e2e4", 50, None, -400, None))
    assert is_blunder(move_drop(AFTER_E4, "e7e5", -50, None, 400, None))


def test_good_moves_are_not_blunders() -> None:
    assert not is_blunder(move_drop(START, "e2e4", 30, None, 25, None))
    assert not is_blunder(move_drop(AFTER_E4, "e7e5", 30, None, 25, None))


def test_the_threshold_is_inclusive() -> None:
    assert is_blunder(15.0)
    assert not is_blunder(14.99)


def test_losing_a_mate_is_a_blunder() -> None:
    assert move_drop(START, "e2e4", None, 3, 0, None) == pytest.approx(50)


def test_a_lost_mover_cannot_drop_much() -> None:
    assert not is_blunder(move_drop(START, "e2e4", -900, None, -1000, None))


def test_final_checkmate_without_eval_after_is_not_a_blunder() -> None:
    drop = move_drop(MATE_IN_1, "a1a8", None, 1, None, None)
    assert drop <= 0
    assert not is_blunder(drop)


def test_stalemate_while_winning_is_a_blunder() -> None:
    assert is_blunder(move_drop(STALEMATE_IN_1, "f1f7", 800, None, None, None))
    assert not is_blunder(move_drop(STALEMATE_IN_1, "f1f7", -800, None, None, None))


def test_missing_eval_before_raises() -> None:
    with pytest.raises(LabelsError):
        move_drop(START, "e2e4", None, None, 20, None)


def test_missing_eval_after_on_a_normal_move_raises() -> None:
    with pytest.raises(LabelsError):
        move_drop(START, "e2e4", 20, None, None, None)


# the join job

DUMP_ROWS = [
    # game_id, split, ply, fen, uci, before_cp, before_mate, after_cp, after_mate
    ("a", "train", 3, START, "e2e4", 50, None, -400, None),  # blunder
    ("a", "train", 4, AFTER_E4, "e7e5", -400, None, -380, None),
    ("b", "train", 3, START, "e2e4", 20, None, 25, None),
    ("b", "validation", 9, STALEMATE_IN_1, "f1f7", 800, None, None, None),  # blunder
    ("c", "test", 5, MATE_IN_1, "a1a8", None, 1, None, None),
    ("c", "test", 6, START, "e2e4", 0, None, 10, None),
]


def write_dump(folder: Path) -> Path:
    folder.mkdir(parents=True)
    cols = list(zip(*DUMP_ROWS, strict=True))
    names = ["game_id", "split", "ply", "fen_before", "uci",
             "eval_before_cp", "eval_before_mate", "eval_after_cp", "eval_after_mate"]  # fmt: skip
    types = [pa.string(), pa.string(), pa.int32(), pa.string(), pa.string(),
             pa.int32(), pa.int32(), pa.int32(), pa.int32()]  # fmt: skip
    table = pa.table({n: pa.array(c, t) for n, c, t in zip(names, cols, types, strict=True)})
    pq.write_table(table.slice(0, 3), folder / "shard-0000.parquet")
    pq.write_table(table.slice(3), folder / "shard-0001.parquet")
    (folder / "manifest.json").write_text("{}\n", "utf-8")
    return folder


def write_lines(folder: Path, keys: dict[str, list[tuple[str, int]]]) -> Path:
    fen = {(r[0], r[2]): r[3] for r in DUMP_ROWS}
    for split, rows in keys.items():
        (folder / split).mkdir(parents=True)
        half = (len(rows) + 1) // 2
        for i, part in enumerate((rows[:half], rows[half:])):
            table = pa.table(
                {
                    "game_id": [g for g, _ in part],
                    "ply": pa.array([p for _, p in part], pa.int32()),
                    "fen_before": [fen.get((g, p), START) for g, p in part],
                }
            )
            pq.write_table(table, folder / split / f"shard-{i:04d}.parquet")
    (folder / "manifest.json").write_text("{}\n", "utf-8")
    return folder


KEYS = {
    "train": [("b", 3), ("a", 4), ("a", 3)],
    "validation": [("b", 9)],
    "test": [("c", 6), ("c", 5)],
}


def test_label_keeps_lines_order_and_counts(tmp_path: Path) -> None:
    dump, lines = write_dump(tmp_path / "dump"), write_lines(tmp_path / "lines", KEYS)
    out = tmp_path / "data" / "blunder"
    manifest = label(dump, lines, out, spill_root=tmp_path / "data")
    train = pq.read_table(out / "train.parquet").to_pylist()
    assert [(r["game_id"], r["ply"]) for r in train] == KEYS["train"]
    assert [r["blunder"] for r in train] == [False, False, True]
    assert manifest["rows"] == {"train": 3, "validation": 1, "test": 2}
    assert manifest["positives"] == {"train": 1, "validation": 1, "test": 0}
    assert manifest["missing_joins"] == 0
    saved = json.loads((out / "manifest.json").read_text("utf-8"))
    assert saved["rows"] == manifest["rows"]
    assert saved["blunder_drop"] == 15


def test_label_raises_on_a_missing_join(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "dump")
    lines = write_lines(tmp_path / "lines", {**KEYS, "test": [("c", 6), ("zz", 5)]})
    with pytest.raises(LabelsError, match="1 sample rows"):
        label(dump, lines, tmp_path / "data" / "out", spill_root=tmp_path / "data")


def test_spill_must_sit_under_the_data_folder(tmp_path: Path) -> None:
    with pytest.raises(LabelsError, match="spill"):
        blunder_labels.connect(tmp_path / "elsewhere", data_dir=tmp_path / "data")
    con = blunder_labels.connect(tmp_path / "data" / "spill", data_dir=tmp_path / "data")
    con.close()


def test_main_exits_1_on_missing_folders(tmp_path: Path) -> None:
    args = ["--dump-dir", str(tmp_path / "no-dump"), "--lines-dir", str(tmp_path / "no-lines"),
            "--out-dir", str(tmp_path / "out")]  # fmt: skip
    assert main(args) == 1


def test_main_writes_labels(tmp_path: Path) -> None:
    dump, lines = write_dump(tmp_path / "dump"), write_lines(tmp_path / "lines", KEYS)
    out = tmp_path / "out"
    args = ["--dump-dir", str(dump), "--lines-dir", str(lines), "--out-dir", str(out),
            "--spill-root", str(tmp_path)]  # fmt: skip
    assert main(args) == 0
    assert (out / "validation.parquet").exists()
