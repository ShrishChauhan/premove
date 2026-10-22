from typing import Any

import pytest
from fixture_data import fixture_game, names, read_cases, read_text

from premove_chess import (
    Game,
    GameClock,
    clock_bucket,
    move_budget_cs,
    parse_games,
    time_left_cs,
    time_spent_cs,
)

REAL = parse_games(read_text("lichess-50.ndjson")).games
CLOCK_REAL = read_cases("move-tags.json", "clockReal")
CLOCK_SYNTHETIC = read_cases("move-tags.json", "clockSynthetic")
MOVE_BUDGET = read_cases("move-tags.json", "moveBudget")


def real_game(game_id: str) -> Game:
    return next(g for g in REAL if g.id == game_id)


def check(game: Game, case: dict[str, Any]) -> None:
    assert time_spent_cs(game, case["ply"]) == case.get("spentCs")
    assert time_left_cs(game, case["ply"]) == case.get("leftCs")
    assert clock_bucket(game, case["ply"]) == case.get("bucket")


@pytest.mark.parametrize("case", CLOCK_REAL, ids=names(CLOCK_REAL))
def test_clock_tags_on_real_games(case: dict[str, Any]) -> None:
    check(real_game(case["gameId"]), case)


@pytest.mark.parametrize("case", CLOCK_SYNTHETIC, ids=names(CLOCK_SYNTHETIC))
def test_clock_tags_on_written_games(case: dict[str, Any]) -> None:
    check(fixture_game(case), case)


def test_gives_none_when_a_move_has_no_clock() -> None:
    game = fixture_game({"clock": {"initialCs": 6000, "incrementCs": 0}, "clocksAfterCs": []})
    assert time_spent_cs(game, 2) is None
    assert clock_bucket(game, 2) is None


@pytest.mark.parametrize("case", MOVE_BUDGET, ids=names(MOVE_BUDGET))
def test_move_budget_cs(case: dict[str, Any]) -> None:
    assert move_budget_cs(fixture_game(case)) == case["budgetCs"]


def test_move_budget_is_none_without_a_clock() -> None:
    assert move_budget_cs(fixture_game({})) is None


def test_clock_dataclass_matches_the_fixture_units() -> None:
    assert fixture_game({"clock": {"initialCs": 18000, "incrementCs": 200}}).clock == GameClock(
        18000, 200
    )
