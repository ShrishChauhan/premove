"""The structure classes match the shared fixtures in packages/chess-core/fixtures/structures.json.

The mirror test runs every case with colours swapped.
"""

from typing import Any

import chess
import pytest
from fixture_data import names, read_cases

from premove_chess.structures import KINDS, Structure, structures

CASES = read_cases("structures.json", "cases")


def as_json(items: list[Structure]) -> list[dict[str, str]]:
    return [{"kind": s.kind, "color": "w" if s.color else "b"} for s in items]


def swap(item: dict[str, str]) -> dict[str, str]:
    return {"kind": item["kind"], "color": "b" if item["color"] == "w" else "w"}


def ordered(items: list[dict[str, str]]) -> list[tuple[str, str]]:
    return sorted((x["kind"], x["color"]) for x in items)


@pytest.mark.parametrize("case", CASES, ids=names(CASES))
def test_python_port_matches_the_fixture(case: dict[str, Any]) -> None:
    assert as_json(structures(chess.Board(case["fen"]))) == case["structures"]


@pytest.mark.parametrize("case", CASES, ids=[x["name"] for x in CASES])
def test_mirrored_board_gives_the_mirrored_classes(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"]).mirror()
    expected = [swap(x) for x in case["structures"]]
    assert ordered(as_json(structures(board))) == ordered(expected)


def test_every_class_has_a_fixture_case() -> None:
    found = {x["kind"] for case in CASES for x in case["structures"]}
    assert found == set(KINDS)
