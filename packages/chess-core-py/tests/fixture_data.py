"""Helpers for the shared fixtures in packages/chess-core/fixtures/. Only tests import this module."""

import json
import math
from pathlib import Path
from typing import Any

from premove_chess import Cp, Division, Eval, Game, GameClock, Mate, Move, Player, Players

# The TypeScript package owns the fixtures. The Python port reads them in place.
FIXTURES = Path(__file__).resolve().parents[2] / "chess-core" / "fixtures"


def read_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def read_fixture(name: str) -> Any:
    return json.loads(read_text(name))


def eval_from_json(raw: dict[str, Any]) -> Eval:
    """Turns a fixture eval, `{ kind, cp }` or `{ kind, mate }`, into `Cp` or `Mate`."""
    if raw["kind"] == "mate":
        return Mate(raw["mate"])
    return Cp(raw["cp"])


def js_round(value: float) -> int:
    """JavaScript `Math.round`: halves round up. Python `round` sends halves to the even side."""
    return math.floor(value + 0.5)


def read_cases(name: str, key: str) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = read_fixture(name)[key]
    return cases


# Every case name that a parametrized test ran. test_fixture_coverage.py checks it.
TOUCHED: set[str] = set()


def names(cases: list[dict[str, Any]]) -> list[str]:
    """Test ids, the Python form of `it.each(...)("$name")`. Marks each case as touched."""
    ids = [case["name"] for case in cases]
    TOUCHED.update(ids)
    return ids


def fixture_game(case: dict[str, Any]) -> Game:
    """Builds a game with only the fields the clock and phase tags read.

    A port of `fixtureGame` in `test-fixtures.ts`. `case` holds `clock`, `clocksAfterCs` and
    `division`, each optional. The game has one move per clock entry, and at least 3 moves.
    """
    clocks: list[int] = case.get("clocksAfterCs", [])
    clock = case.get("clock")
    division = case.get("division") or {}
    return Game(
        id="fixture",
        rated=True,
        speed="blitz",
        perf="blitz",
        created_at=0,
        status="resign",
        players=Players(white=Player(), black=Player()),
        division=Division(middle=division.get("middle"), end=division.get("end")),
        clock=GameClock(clock["initialCs"], clock["incrementCs"]) if clock else None,
        moves=[
            Move(
                ply=ply,
                color="white" if ply % 2 == 0 else "black",
                san="",
                uci="",
                fen_before="",
                clock_after_cs=clocks[ply] if ply < len(clocks) else None,
            )
            for ply in range(max(3, len(clocks)))
        ],
    )
