import dataclasses
from typing import Any

import pytest
from fixture_data import eval_from_json, fixture_game, names, read_cases

from premove_chess import AnalysisJob, AnalyzedMove, Cp, Line, Mate, MoveFacts, move_facts

CASES = read_cases("report-facts.json", "cases")

# Fixture keys, camelCase as in TypeScript, and the MoveFacts fields they map to.
FACT_FIELDS = {
    "errorClass": "error_class",
    "missedMate": "missed_mate",
    "phase": "phase",
    "clockBucket": "clock_bucket",
    "criticality": "criticality",
    "timeUse": "time_use",
    "center": "center",
    "motifs": "motifs",
}


def analyzed(case: dict[str, Any], ply: int) -> AnalyzedMove:
    raw = case["analysis"]
    lines = raw.get("lines")
    return AnalyzedMove(
        game_id="fixture",
        ply=ply,
        source=raw["source"],
        eval_before=eval_from_json(raw["evalBefore"]),
        eval_after=eval_from_json(raw["evalAfter"]),
        lines=[Line(x["uci"], eval_from_json(x["eval"])) for x in lines] if lines else None,
    )


# Every case is ply 2. The game holds the previous move for the recapture rule.
@pytest.mark.parametrize("case", CASES, ids=names(CASES))
def test_move_facts(case: dict[str, Any]) -> None:
    game = fixture_game(case)
    if case.get("previous"):
        game.moves[1] = dataclasses.replace(game.moves[1], **case["previous"])
    game.moves[2] = dataclasses.replace(
        game.moves[2], fen_before=case["fenBefore"], uci=case["uci"]
    )
    job = AnalysisJob(game.id, 2, case["uci"], case["fenBefore"], case["fenAfter"])
    facts = move_facts(game, job, analyzed(case, 2))
    expected = case["expected"]
    assert facts.game_id == game.id
    assert facts.ply == 2
    # TypeScript checks toBeCloseTo(drop, 3): a difference under 0.0005.
    assert facts.drop == pytest.approx(expected["drop"], abs=0.0005)
    for key, field in FACT_FIELDS.items():
        assert getattr(facts, field) == expected.get(key), key


def test_ply_0_has_no_previous_move() -> None:
    # Python moves[-1] is the last move. At ply 0 the recapture rule must see no previous move.
    game = fixture_game({})
    fen = "4k3/8/8/8/8/8/3q4/3QK3 w - - 0 1"
    game.moves[-1] = dataclasses.replace(game.moves[-1], uci="e2d2", san="Qxd2")
    job = AnalysisJob(game.id, 0, "d1d2", fen, "4k3/8/8/8/8/8/3Q4/4K3 b - - 0 1")
    lines = [Line("e1d2", Cp(0)), Line("d1d2", Cp(-2000))]
    analysis = AnalyzedMove("fixture", 0, "engine", Cp(0), Cp(0), lines)
    facts = move_facts(game, job, analysis)
    assert isinstance(facts, MoveFacts)
    # With the trap, the best move lands on the "previous" capture square d2 and reads obvious.
    # Three check evasions and two legal captures (Qxd2, Kxd2) keep it critical.
    assert facts.criticality == "critical"


def test_a_lost_mate_grades_at_least_mistake() -> None:
    game = fixture_game({})
    fen = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
    job = AnalysisJob(game.id, 2, "a1a2", fen, "6k1/5ppp/8/8/8/8/R7/6K1 b - - 1 1")
    analysis = AnalyzedMove("fixture", 2, "lichess", Mate(1), Cp(900))
    facts = move_facts(game, job, analysis)
    assert facts.missed_mate
    assert facts.error_class == "mistake"
