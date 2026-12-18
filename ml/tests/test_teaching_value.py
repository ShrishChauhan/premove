"""Teaching value: the boost, the choice rows and the gate on small made-up data."""

import json
from pathlib import Path

import numpy as np
import pytest

from premove_ml import teaching_value as tv

# White to move. Rd1 and Rd2 land on the open d-file.
OPEN_FILE = "4k3/ppp2ppp/8/8/8/8/PPP2PPP/R3K3 w - - 0 1"


def test_the_boost_favours_a_reason_few_moves_carry_out() -> None:
    policy = {"a": 0.2, "b": 0.5, "c": 0.3}
    assert tv.rise(policy, ["a"], "a") == pytest.approx(0.4 / 1.2 - 0.2)
    assert tv.rise(policy, ["a"], "a") > tv.rise(policy, ["a", "b"], "a")
    # Every move carries it out, so it tells nothing. A reason for other moves hurts.
    assert tv.rise(policy, ["a", "b", "c"], "a") == pytest.approx(0)
    assert tv.rise(policy, ["b"], "a") < 0


def test_candidates_are_the_reasons_of_the_move() -> None:
    found = tv.candidates(OPEN_FILE, "a1d1")
    assert "a1d1" in found["open_file"]
    assert all("a1d1" in moves for moves in found.values())


def choice(study: int, label: int, share: tuple[float, float]) -> tv.Choice:
    return tv.Choice(f"s{study}", ("lever", "hole"), share, label)


def test_share_helps_when_it_decides_the_label() -> None:
    rows = [choice(i, i % 2, (0.1, 0.9) if i % 2 == 0 else (0.9, 0.1)) for i in range(40)]
    kind, both = tv.hits(rows, False), tv.hits(rows, True)
    assert both.mean() == 1
    result = tv.gain(rows, kind, both)
    assert result["gain"] > 0.3
    assert result["low"] > 0


def test_equal_hits_give_no_gain() -> None:
    rows = [choice(i, 0, (0.5, 0.5)) for i in range(10)]
    same = np.ones(10)
    assert tv.gain(rows, same, same) == {"gain": 0.0, "low": 0.0, "high": 0.0}


def test_build_run_and_files(tmp_path: Path) -> None:
    row = {"study": "x", "fen": OPEN_FILE, "move": "a1d1", "tag": "open_file", "first": True}
    rows = tmp_path / "rows.jsonl"
    rows.write_text("\n".join(json.dumps(r) for r in (row, row, row | {"first": False})))
    assert tv.build(rows, tmp_path / "in") == 1
    built = tmp_path / "in" / tv.POSITIONS_FILE
    assert json.loads(built.read_text("utf-8")) == {"fen": OPEN_FILE}

    manifest = tv.run(built, tmp_path, None, "c0ffee", lambda fen, own, other: {"a1d1": own / 2000})

    assert manifest["positions"] == 1
    line = json.loads((tmp_path / "teaching-v1" / "policies.jsonl").read_text("utf-8"))
    assert line["1500"] == {"a1d1": 0.75}
