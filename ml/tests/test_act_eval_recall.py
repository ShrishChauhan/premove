"""The ACT-Eval recall check, on invented rows. No download and no engine."""

import json
from pathlib import Path
from typing import Any

import pytest

from premove_chess.coach_facts import DictOracle
from premove_chess.types import Cp
from premove_ml.act_eval_recall import (
    CLASSES,
    Item,
    atom_ids,
    fact_row,
    load,
    score,
    sheet,
    spot_check,
)

TAKES = "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1"
AFTER = "4k3/8/8/3P4/8/8/8/4K3 b - - 0 1"


def write(folder: Path, name: str, uci: str = "e4d5") -> None:
    row = {"id": f"{name}-0", "fen": TAKES, "move_uci": uci}
    text = json.dumps({**row, "extracted": {"reasoning": ["Wins a pawn", "Makes a passer"]}})
    (folder / f"{name}.jsonl").write_text(text + "\n\n", "utf-8")


def row(name: str, atoms: int) -> dict[str, Any]:
    return {"id": f"{name}-0", "dataset": name, "atoms": ["x"] * atoms}


def marks(name: str, *values: tuple[str, str]) -> dict[str, dict[str, str]]:
    return {f"{name}-0#{i}": {"mark": m, "cls": c} for i, (m, c) in enumerate(values)}


def test_load_reads_atoms_and_names_the_set(tmp_path: Path) -> None:
    write(tmp_path, "textbook75")
    items = load(tmp_path, ["textbook75"])
    assert items == [
        Item("textbook75-0", "textbook75", TAKES, "e4d5", ("Wins a pawn", "Makes a passer"))
    ]


def test_load_rejects_an_illegal_move(tmp_path: Path) -> None:
    write(tmp_path, "textbook75", uci="e4e6")
    with pytest.raises(ValueError, match="textbook75-0: illegal move"):
        load(tmp_path, ["textbook75"])


def test_fact_row_keeps_concepts_apart_and_marks_new_ones() -> None:
    oracle = DictOracle(
        {
            TAKES: (Cp(300), ["e4d5", "e8d7"]),
            AFTER: (Cp(300), ["e8d7"]),
            # The threat probes pass the move to the other side.
            TAKES.replace(" w ", " b "): (Cp(0), ["d5e4"]),
            AFTER.replace(" b ", " w "): (Cp(300), ["d5d6"]),
        }
    )
    got = fact_row(Item("a-0", "a", TAKES, "e4d5", ("Wins a pawn",)), oracle)
    assert got["san"] == "exd5"
    assert got["certified"][0] == "White plays exd5."
    assert {"text": "White passed pawn d5", "new": True} in got["concepts"]
    assert "White passed pawn d5" not in got["certified"]
    # The coach states the passer itself, with its engine check (c16g).
    assert "After exd5, White has a new passed pawn on d5." in got["certified"]
    assert "- a-0#0: Wins a pawn" in sheet([got])


def test_score_passes_the_gate_and_names_the_target() -> None:
    rows = [row("a", 5), row("b", 5)]
    got = score(
        rows,
        marks("a", *[("certified", "")] * 4, ("uncertified", ""))
        | marks("b", *[("missing", "king safety")] * 3, *[("missing", "opening")] * 2),
    )
    assert got["certified_recall"] == 0.4
    assert got["gate_recall"] and got["gate_contradictions"]
    assert got["next_target"] == "king safety"
    assert got["positional_waits"]
    assert not got["certify_concepts_first"]
    assert got["sets"]["a"] == {"atoms": 5, "certified_recall": 0.8, "any_recall": 1.0}
    assert got["sets"]["b"]["certified_recall"] == 0


def test_score_fails_on_one_contradiction_and_small_classes_set_no_target() -> None:
    spread = [("missing", c) for c in CLASSES]
    got = score([row("a", 11)], marks("a", ("contradicted", ""), *spread))
    assert not got["gate_contradictions"]
    assert not got["gate_recall"]
    assert got["next_target"] is None
    # Pawn structure and piece activity: 2 of 11 atoms.
    assert not got["positional_waits"]


def test_score_needs_one_valid_mark_per_atom() -> None:
    with pytest.raises(ValueError, match="do not pair up"):
        score([row("a", 2)], marks("a", ("certified", "")))
    with pytest.raises(ValueError, match="bad mark"):
        score([row("a", 1)], marks("a", ("missing", "vibes")))


def test_spot_check_is_fixed_and_capped() -> None:
    ids = [i for n in range(30) for i in atom_ids(row(f"s{n}", 2))]
    assert spot_check(ids) == spot_check(reversed(ids))
    assert len(set(spot_check(ids))) == 20
    assert spot_check(["a", "b"]) == ["a", "b"]
