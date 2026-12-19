"""Tests for the shared detector bench."""

import json
from pathlib import Path
from typing import Any

import chess
import pytest

from premove_ml.detector_bench import DETECTORS, Evidence, Score, bench, half_of, main, table

START = chess.STARTING_FEN
DRAFT = next(a for a in map(str, range(99)) if half_of(a) == "draft")
JUDGE = next(a for a in map(str, range(99)) if half_of(a) == "judge")


def row(move: str, tags: list[str], account: str = DRAFT, fen: str = START) -> dict[str, Any]:
    return {"fen": fen, "move": move, "account": account, "tags": tags}


def knight(board: chess.Board, move: chess.Move, _: Evidence | None) -> bool:
    return board.piece_type_at(move.from_square) == chess.KNIGHT


RULES = {"knight": ("development", knight)}


def test_bench_counts_named_moves_and_the_others() -> None:
    rows = [
        row("g1f3", ["development"]),
        row("e2e4", ["development", "centre"]),
        row("b1c3", ["centre"]),
        row("d2d4", ["centre"]),
        row("c2c4", ["space"]),
        row("a2a4", ["space"]),
    ]
    [score] = bench(rows, "draft", RULES)
    assert (score.named, score.recall, score.others) == (2, 0.5, 0.25)
    assert score.lift == 2.0
    assert score.verdict == "unclear"


def test_bench_keeps_the_halves_apart_and_drops_bad_rows() -> None:
    rows = [
        row("g1f3", ["development"], JUDGE),
        row("g1f3", ["development"]),
        row("e2e5", ["development"]),
        row("g1f3", ["development"], fen="8/8/8/8/8/8/8/8 w - - 0 1"),
    ]
    assert bench(rows, "judge", RULES)[0].named == 1
    assert bench(rows, "draft", RULES)[0].named == 1


@pytest.mark.parametrize(
    ("named", "recall", "others", "verdict"),
    [
        (400, 0.3, 0.1, "follows"),
        (10, 0.3, 0.1, "unclear"),
        (400, 0.1, 0.1, "no link"),
        (400, 0.0, 0.1, "unclear"),
        (400, 0.1, 0.0, "unclear"),
    ],
)
def test_verdict_needs_enough_moves(named: int, recall: float, others: float, verdict: str) -> None:
    assert Score("x", "fork", named, recall, others, 4000).verdict == verdict


def test_shipped_detectors_run_on_a_real_move() -> None:
    scores = {s.name: s for s in bench([row("g1f3", ["development"])], "draft", DETECTORS)}
    assert scores["fact develops"].recall == 1.0
    assert scores["check outpost"].recall == 0.0


def test_table_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    line = table([Score("a", "fork", 100, 0.5, 0.1, 1100)])
    assert "| a | fork | 100 | 50% | 10% | 5.0 (3.8 to 6.6) | follows |" in line
    path = tmp_path / "rows.jsonl"
    path.write_text(json.dumps(row("g1f3", ["development"])) + "\n", encoding="utf-8")
    assert main(["--rows", str(path), "--half", "draft"]) == 0
    assert "fact develops" in capsys.readouterr().out
    assert main(["--rows", str(tmp_path / "none.jsonl")]) == 1


RULE_FILE = """
def checks(board, move, evidence):
    return evidence["n"] > 1

DETECTORS = {"mine": ("development", checks)}
"""


def test_a_rule_file_reads_the_bank_and_gets_one_judge_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [row("g1f3", ["development"], JUDGE), row("e2e4", ["centre"], JUDGE)]
    rows.append(row("a2a4", ["space"], JUDGE))
    path, rules = tmp_path / "rows.jsonl", tmp_path / "mine.py"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    rules.write_text(RULE_FILE, encoding="utf-8")
    (tmp_path / "evidence").mkdir()
    bank = [{"key": [START, "g1f3"], "n": 2}, {"key": [START, "e2e4"], "n": 1}]
    (tmp_path / "evidence" / "part-0.jsonl").write_text(
        "".join(json.dumps(b) + "\n" for b in bank), encoding="utf-8"
    )
    run = ["--rows", str(path), "--rules", str(rules), "--bank", "--half", "judge"]
    assert main(run) == 0
    # The a2a4 row has no evidence, so it drops out.
    assert "| mine | development | 1 | 100% | 0% |" in capsys.readouterr().out
    assert main(run) == 1
    assert "already judged: mine" in capsys.readouterr().err
    assert main([*run[:-1], "draft"]) == 0
