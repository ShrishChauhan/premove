from typing import Any

import pytest
from fixture_data import eval_from_json, fixture_game, names, read_cases

from premove_chess import Line, criticality, error_class, phase, time_use

ERROR_CLASS = read_cases("move-tags.json", "errorClass")
PHASE = read_cases("move-tags.json", "phase")
CRITICALITY = read_cases("move-tags.json", "criticality")
TIME_USE = read_cases("move-tags.json", "timeUse")


@pytest.mark.parametrize("case", ERROR_CLASS, ids=names(ERROR_CLASS))
def test_error_class(case: dict[str, Any]) -> None:
    before, after = eval_from_json(case["evalBefore"]), eval_from_json(case["evalAfter"])
    assert error_class(case["fenBefore"], before, after) == case["expected"]


@pytest.mark.parametrize("case", PHASE, ids=names(PHASE))
def test_phase(case: dict[str, Any]) -> None:
    game = fixture_game({"division": case["division"]})
    assert phase(game, case["ply"]) == case["expected"]


@pytest.mark.parametrize("case", CRITICALITY, ids=names(CRITICALITY))
def test_criticality(case: dict[str, Any]) -> None:
    lines = [Line(line["uci"], eval_from_json(line["eval"])) for line in case["lines"]]
    assert criticality(case["fenBefore"], lines) == case.get("expected")


def test_criticality_is_none_when_the_move_has_no_lines() -> None:
    assert criticality("8/8/8/8/8/8/8/8 w - - 0 1", None) is None


# Every case tests ply 2, White's second move.
@pytest.mark.parametrize("case", TIME_USE, ids=names(TIME_USE))
def test_time_use(case: dict[str, Any]) -> None:
    assert time_use(fixture_game(case), 2, case.get("criticality")) == case.get("expected")
