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


# G2c2: probe results ride along with the request. G2d reads them.


def test_probes_are_optional_and_kept() -> None:
    assert request().probes == []
    probes = [
        {"kind": "key", "squares": ["d1"], "cp": -400, "effect": 31.5},
        {"kind": "pair", "squares": ["d1", "a1"], "mate": -3, "effect": 50.0},
        {"kind": "null", "squares": [], "cp": 20, "effect": 2.0},
        {"kind": "key", "squares": ["b1"]},
    ]
    found = request(probes=probes).probes
    assert [p.kind for p in found] == ["key", "pair", "null", "key"]
    assert found[0].value == Cp(-400)
    assert found[3].value is None


@pytest.mark.parametrize(
    "probe",
    [
        {"kind": "key", "squares": []},
        {"kind": "key", "squares": ["d1", "a1"]},
        {"kind": "pair", "squares": ["d1", "d1"]},
        {"kind": "null", "squares": ["d1"]},
        {"kind": "key", "squares": ["z9"]},
        {"kind": "key", "squares": ["d1"], "cp": 10, "mate": 2},
        {"kind": "key", "squares": ["d1"], "mate": 0},
        {"kind": "key", "squares": ["d1"], "effect": 101},
        {"kind": "swap", "squares": ["d1"]},
    ],
)
def test_bad_probe_is_rejected(probe: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        request(probes=[probe])


def test_probe_count_is_capped() -> None:
    from premove.coach.schemas import MAX_PROBES

    with pytest.raises(ValidationError):
        request(probes=[{"kind": "null", "squares": []}] * (MAX_PROBES + 1))


def test_largest_valid_request_fits_the_body_cap() -> None:
    import json

    from premove.coach.router import MAX_BODY_BYTES
    from premove.coach.schemas import MAX_FORBIDS, MAX_POSITIONS, MAX_PROBES

    line = {"cp": -32_000, "pv": ["a7a8q"] * MAX_PV_PLIES}
    probe = {"kind": "pair", "squares": ["a1", "h8"], "cp": -32_000, "effect": -99.12345678901234}
    body: dict[str, Any] = {"fen": "r" * 100, "move_uci": "a7a8q", "before": line, "after": line}
    body["probes"] = [probe] * MAX_PROBES
    position = {"fen": "r" * 100, **line}
    body["positions"] = [position] * MAX_POSITIONS
    body["forbids"] = [{**position, "move": "a7a8q"}] * MAX_FORBIDS
    assert len(json.dumps(body)) < MAX_BODY_BYTES


# G2e3a: probe positions and forbid probes.

THREAT = "4k3/8/8/7n/8/8/8/R5K1 w - - 0 1"
REFUTE = "4k3/8/2n5/8/8/8/8/R5K1 w - - 0 1"


def played(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for uci in ucis:
        board.push(chess.Move.null() if uci == "0000" else chess.Move.from_uci(uci))
    return board.fen()


def threat_request(**overrides: Any) -> ExplainRequest:
    free = played(THREAT, "a1a5", "0000")
    body: dict[str, Any] = {
        "fen": THREAT,
        "move_uci": "a1a5",
        "before": {"cp": 200, "pv": ["a1a5"]},
        "after": {"cp": 200, "pv": ["h5f4"]},
        # The browser's null-move FEN may count moves differently. Only the position matters.
        "positions": [
            {"fen": " ".join([*free.split()[:4], "0", "7"]), "cp": 500, "pv": ["a5h5"]},
            {"fen": played(free, "a5h5"), "cp": 500, "pv": ["e8d7"]},
        ],
    }
    body.update(overrides)
    return ExplainRequest.model_validate(body)


def test_probe_positions_give_the_threat_fact() -> None:
    found = build_facts(threat_request())
    assert [f.text for f in found if f.kind == "threat"] == ["After Ra5, White threatens Rxh5."]
    assert "threat" not in [f.kind for f in build_facts(threat_request(positions=[]))]


def test_a_forbid_probe_gives_the_refutation_fact() -> None:
    after = played(REFUTE, "a1a5")
    body: dict[str, Any] = {
        "fen": REFUTE,
        "move_uci": "a1a5",
        "before": {"cp": 200, "pv": ["a1a2"]},
        "after": {"cp": -300, "pv": ["c6a5"]},
        "forbids": [{"fen": after, "move": "c6a5", "cp": 200, "pv": ["e8d8"]}],
    }
    found = build_facts(ExplainRequest.model_validate(body))
    assert [f.text for f in found if f.kind == "refutes"] == ["Nxa5 refutes Ra5."]


@pytest.mark.parametrize(
    "positions",
    [
        [{"fen": "8/8/8/8/8/8/8/8 w - - 0 1", "cp": 0, "pv": []}],
        [{"fen": THREAT, "cp": 0, "pv": ["a1a8", "e8e7", "a8a1", "e7e6", "a1h8"]}],
    ],
)
def test_bad_probe_positions_are_refused(positions: list[dict[str, Any]]) -> None:
    with pytest.raises(InvalidRequest):
        build_facts(threat_request(positions=positions))


def test_a_forbidden_move_must_be_legal() -> None:
    forbid = {"fen": THREAT, "move": "a1h8", "cp": 0, "pv": ["a1a2"]}
    with pytest.raises(InvalidRequest):
        build_facts(threat_request(forbids=[forbid]))
    line = {"fen": THREAT, "move": "a1a2", "cp": 0, "pv": ["a1a2"]}
    with pytest.raises(InvalidRequest):  # its line plays the forbidden move
        build_facts(threat_request(forbids=[line]))


def test_probe_lists_are_capped() -> None:
    from premove.coach.schemas import MAX_FORBIDS, MAX_POSITIONS

    position = {"fen": THREAT, "cp": 0, "pv": []}
    with pytest.raises(ValidationError):
        threat_request(positions=[position] * (MAX_POSITIONS + 1))
    forbid = {"fen": THREAT, "move": "a1a2", "cp": 0, "pv": []}
    with pytest.raises(ValidationError):
        threat_request(forbids=[forbid] * (MAX_FORBIDS + 1))
