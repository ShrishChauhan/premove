from typing import Any

import chess
import pytest
from pydantic import ValidationError

from premove.coach.facts import InvalidRequest, build_facts
from premove.coach.schemas import MAX_PV_PLIES, CoachEngineLine, ExplainRequest
from premove_chess import Cp, Mate
from premove_chess.coach_facts import DictOracle, facts

START = chess.STARTING_FEN
AFTER_NF3 = "rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 1 1"


def request(**overrides: Any) -> ExplainRequest:
    body: dict[str, Any] = {
        "fen": START,
        "move_uci": "g1f3",
        "before": {"cp": 30, "pv": ["g1f3", "d7d5"]},
        "after": {"cp": 25, "pv": ["d7d5", "d2d4"]},
    }
    body.update(overrides)
    return ExplainRequest.model_validate(body)


def test_valid_request_gives_the_shared_facts() -> None:
    oracle = DictOracle({START: (Cp(30), ["g1f3", "d7d5"]), AFTER_NF3: (Cp(25), ["d7d5", "d2d4"])})
    assert build_facts(request()) == facts(START, "g1f3", oracle)


def test_mate_eval_reaches_the_facts() -> None:
    found = build_facts(request(after={"mate": 3, "pv": ["d7d5"]}))
    assert any(f.kind == "mate" and "White mates in 3" in f.text for f in found)


def test_fen_is_normalised_before_lookup() -> None:
    # Extra spaces still parse. The oracle key must match the board python-chess builds.
    assert build_facts(request(fen=f"  {START}  ")) == build_facts(request())


@pytest.mark.parametrize(
    "fen",
    [
        "not a fen",
        "8/8/8/8/8/8/8/8 w - - 0 1",  # no kings
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 extra",
    ],
)
def test_illegal_fen_is_rejected(fen: str) -> None:
    with pytest.raises(InvalidRequest):
        build_facts(request(fen=fen))


@pytest.mark.parametrize("move", ["g1g3", "e7e5", "e1g1"])
def test_illegal_move_is_rejected(move: str) -> None:
    with pytest.raises(InvalidRequest):
        build_facts(request(move_uci=move))


def test_illegal_pv_before_the_move_is_rejected() -> None:
    with pytest.raises(InvalidRequest):
        build_facts(request(before={"cp": 30, "pv": ["d7d5"]}))


def test_illegal_pv_after_the_move_is_rejected() -> None:
    # The second ply is legal only for the side that just moved.
    with pytest.raises(InvalidRequest):
        build_facts(request(after={"cp": 25, "pv": ["d7d5", "d7d6"]}))


def test_error_message_holds_no_position() -> None:
    with pytest.raises(InvalidRequest) as err:
        build_facts(request(move_uci="g1g3"))
    assert "g1g3" not in str(err.value)
    assert "/" not in str(err.value)


@pytest.mark.parametrize(
    "line",
    [
        {"cp": 100_001, "pv": []},
        {"cp": -100_001, "pv": []},
        {"mate": 0, "pv": []},
        {"mate": 501, "pv": []},
        {"pv": []},
        {"cp": 10, "mate": 2, "pv": []},
        {"cp": 10, "pv": ["e2e4"] * (MAX_PV_PLIES + 1)},
        {"cp": 10, "pv": ["e2-e4"]},
    ],
)
def test_out_of_range_line_is_rejected(line: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CoachEngineLine.model_validate(line)


def test_line_converts_to_an_eval() -> None:
    assert CoachEngineLine(cp=-40, pv=[]).value == Cp(-40)
    assert CoachEngineLine(mate=-2, pv=[]).value == Mate(-2)
