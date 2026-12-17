"""Cross-port drift check. A new TypeScript fixture case fails here until the Python port runs it."""

import importlib
from typing import Any

import pytest
from fixture_data import TOUCHED, read_fixture

# The test modules that parametrize over fixture cases. Importing them fills TOUCHED.
CASE_MODULES = [
    "test_board_tags",
    "test_clock",
    "test_concepts",
    "test_move_tags",
    "test_report_facts",
    "test_slides",
    "test_structures",
]


def case_names(value: Any) -> set[str]:
    """Every `name` of a case object, at any depth of the fixture file."""
    if isinstance(value, list):
        return set().union(*(case_names(item) for item in value))
    if isinstance(value, dict):
        own = {value["name"]} if isinstance(value.get("name"), str) else set()
        return own.union(*(case_names(item) for item in value.values()))
    return set()


@pytest.mark.parametrize(
    "file",
    [
        "move-tags.json",
        "board-tags.json",
        "report-facts.json",
        "concepts.json",
        "structures.json",
        "slides.json",
    ],
)
def test_python_tests_run_every_case(file: str) -> None:
    for module in CASE_MODULES:
        importlib.import_module(module)
    all_names = case_names(read_fixture(file))
    assert all_names
    assert sorted(all_names - TOUCHED) == []


def test_python_tests_run_every_chesscom_case() -> None:
    # Only top-level names: each expected game also has players with a `name`.
    importlib.import_module("test_chesscom")
    all_names = {case["name"] for case in read_fixture("chesscom/expected.json")["cases"]}
    assert all_names
    assert sorted(all_names - TOUCHED) == []


def test_python_parser_covers_every_summary_game() -> None:
    # test_parse.py compares the whole summary. This guards the file against going empty.
    from test_parse import GAMES

    summary_ids = {game["id"] for game in read_fixture("lichess-50.summary.json")}
    assert summary_ids
    assert summary_ids == {game.id for game in GAMES}
