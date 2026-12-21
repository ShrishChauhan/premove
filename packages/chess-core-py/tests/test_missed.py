"""Tests for the better chance a bad move missed."""

import chess

from premove_chess.coach_facts import Analysis, DictOracle, facts
from premove_chess.coach_plan import answer_plan
from premove_chess.types import Cp

FORK = "q3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"


class Scripted:
    """Likes one move. Every other position is level with no line."""

    def __init__(self, fen: str, best: str, reply: str) -> None:
        board = chess.Board(fen)
        after = board.copy()
        after.push_san(best)
        uci = board.parse_san(best).uci()
        self.rows: dict[str, Analysis] = {
            fen: (Cp(600), [uci, reply]),
            after.fen(): (Cp(600), [reply]),
        }

    def analyse(self, fen: str) -> Analysis:
        return self.rows.get(fen, (Cp(0), []))


def test_a_blunder_names_the_fork_it_missed() -> None:
    found = facts(FORK, "d5b4", Scripted(FORK, "Nc7+", "e8d7"))
    missed = [f for f in found if f.kind == "missed"]
    assert len(missed) == 1
    assert missed[0].text.startswith("The better move was Nc7+. ")
    assert missed[0].claim is not None and missed[0].claim["move"] == "d5c7"
    assert missed[0].against
    after = chess.Board(FORK)
    after.push_uci("d5b4")
    assert missed[0] in answer_plan(found, after).facts


def test_a_good_move_misses_nothing() -> None:
    found = facts(FORK, "d5c7", Scripted(FORK, "Nc7+", "e8d7"))
    assert "missed" not in {f.kind for f in found}


def test_an_oracle_without_the_position_gives_no_chance() -> None:
    board = chess.Board(FORK)
    board.push_uci("d5b4")
    oracle = DictOracle({FORK: (Cp(600), ["d5c7"]), board.fen(): (Cp(0), [])})
    assert "missed" not in {f.kind for f in facts(FORK, "d5b4", oracle)}


def test_a_small_reason_does_not_explain_a_big_mistake() -> None:
    fen = "4k3/8/8/8/8/8/6PP/R5K1 w - - 0 1"
    found = facts(fen, "g1f1", Scripted(fen, "Re1+", "e8d7"))
    assert "missed" not in {f.kind for f in found}


class Gloomy:
    """Calls the start good for White and every later position lost."""

    def analyse(self, fen: str) -> Analysis:
        return (Cp(600), ["d5c7"]) if fen == FORK else (Cp(-400), [])


def test_an_engine_that_calls_every_move_bad_does_not_recurse() -> None:
    found = facts(FORK, "d5b4", Gloomy())
    assert not [f for f in found if f.kind == "missed"]
