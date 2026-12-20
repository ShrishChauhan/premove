"""Threat and prevention facts and certified reasons (G2e1).

The oracle is a one-ply material count: the side to move takes the capture that gains the
most, counting a recapture by the mover's piece value. Enough to drive the probe rules.
"""

import json

import chess
import pytest

from premove_chess import Cp
from premove_chess.coach_facts import Analysis, DictOracle, Fact, facts
from premove_chess.coach_plan import Plan, plan_check, plan_listing
from premove_chess.themes import PIECE_VALUES

THREAT = "4k3/8/8/7n/8/8/8/R5K1 w - - 0 1"
"""Ra5 attacks the loose knight on h5: White threatens Rxh5."""
PREVENT = "3rk3/8/8/8/3N4/8/2P5/6K1 w - - 0 1"
"""Black threatens Rxd4. c3 defends the knight and stops it."""


@pytest.fixture(autouse=True)
def _state_every_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    from premove_chess import coach_facts

    monkeypatch.setattr(coach_facts, "HELD_KINDS", ())


class MaterialOracle:
    """One-ply captures on material. Eval from White's view, in centipawns.

    It also answers forbid probes: the same search without one move.
    """

    def __init__(self, skip: frozenset[str] = frozenset()) -> None:
        """`skip` lists FENs the oracle does not know, like the API's dict oracle."""
        self.skip = skip

    def analyse(self, fen: str) -> Analysis:
        """The best capture, or the first legal move when none gains."""
        return self.analyse_without(fen, "")

    def analyse_without(self, fen: str, uci: str) -> Analysis:
        """The search with the move `uci` left out. An empty `uci` leaves out nothing."""
        if fen in self.skip:
            raise KeyError(fen)
        board = chess.Board(fen)
        balance = sum(
            (1 if p.color else -1) * int(PIECE_VALUES[p.piece_type])
            for p in board.piece_map().values()
            if p.piece_type != chess.KING
        )
        best, gain = None, 0
        for move in board.generate_legal_captures():
            if move.uci() == uci:
                continue
            taken = board.piece_at(move.to_square)
            value = int(PIECE_VALUES[taken.piece_type]) if taken else 1
            board.push(move)
            if board.is_attacked_by(board.turn, move.to_square):
                mover = board.piece_at(move.to_square)
                value -= int(PIECE_VALUES[mover.piece_type]) if mover else 0
            board.pop()
            if value > gain:
                best, gain = move, value
        sign = 1 if board.turn == chess.WHITE else -1
        rest = [m.uci() for m in board.legal_moves if m.uci() != uci]
        line = [best.uci()] if best else [min(rest)]
        return Cp(100 * (balance + sign * gain)), line


def kinds(found: list[Fact]) -> list[str]:
    return [f.kind for f in found]


def test_threat_after_the_move() -> None:
    found = facts(THREAT, "a1a5", MaterialOracle())
    threat = next(f for f in found if f.kind == "threat")
    assert threat.text == "After Ra5, White threatens Rxh5."
    assert threat.claim == {"type": "threat", "color": "white", "move": "Rxh5"}
    assert threat.because
    assert "next" not in kinds(found), "the threat is the follow-up, so it is said once"
    assert threat.impact >= 10


def test_threat_certifies_the_attack_on_its_target() -> None:
    found = facts(THREAT, "a1a5", MaterialOracle())
    attack = next(f for f in found if f.kind == "attacks")
    assert attack.claim is not None and attack.claim["target"] == "h5"
    assert attack.because


def test_no_threat_after_a_check() -> None:
    fen = "4k3/8/8/7n/8/8/8/3R2K1 w - - 0 1"
    assert "threat" not in kinds(facts(fen, "d1e1", MaterialOracle()))


def test_missing_probe_positions_give_no_probe_facts() -> None:
    oracle = MaterialOracle()
    board = chess.Board(THREAT)
    after = board.copy()
    after.push_uci("a1a5")
    rows = {f: oracle.analyse(f) for f in (board.fen(), after.fen())}
    found = facts(THREAT, "a1a5", DictOracle(rows))
    assert "threat" not in kinds(found)
    assert not any(f.because for f in found if f.kind == "attacks")


def test_depths_must_name_the_same_threat() -> None:
    board = chess.Board(THREAT)
    board.push_uci("a1a5")
    board.push(chess.Move.null())

    class Other(MaterialOracle):
        def analyse(self, fen: str) -> Analysis:
            value, line = super().analyse(fen)
            return (value, ["a5a8"]) if fen == board.fen() else (value, line)

    found = facts(THREAT, "a1a5", MaterialOracle(), deep=Other())
    assert "threat" not in kinds(found)


def test_prevention_before_the_move() -> None:
    found = facts(PREVENT, "c2c3", MaterialOracle())
    stop = next(f for f in found if f.kind == "prevents")
    assert stop.text == "c3 stops Black's threat Rxd4."
    assert stop.claim == {"type": "prevents", "color": "black", "threat": "Rxd4"}
    assert stop.because
    assert "quiet" not in kinds(found)


def test_a_move_that_ignores_the_threat_stops_nothing() -> None:
    found = facts(PREVENT, "g1h1", MaterialOracle())
    assert "prevents" not in kinds(found)


def test_engine_outcomes_are_certified_reasons() -> None:
    fen = "4k3/8/8/7n/8/8/8/6KR w - - 0 1"
    found = facts(fen, "h1h5", MaterialOracle())
    assert next(f for f in found if f.kind == "capture")
    assert all(f.because for f in found if f.kind in ("material", "mate", "result"))
    assert not any(f.because for f in found if f.kind in ("move", "eval", "line", "quiet"))


def test_reason_words_need_a_certified_fact() -> None:
    plain = Fact("F2", "attacks", "After Ra5, the rook on a5 attacks the knight on h5.")
    sure = Fact("F3", "threat", "After Ra5, White threatens Rxh5.", because=True)
    plan = Plan([Fact("F1", "move", "White plays Ra5."), plain, sure], unclear=False)

    def said(text: str, ids: list[str]) -> bool:
        reply = json.dumps({"sentences": [{"text": text, "facts": ids}]})
        return any(s.text == text for s in plan_check(reply, plan).sentences)

    assert not said("Ra5 helps because the rook on a5 attacks the knight on h5.", ["F2"])
    assert said(
        "Ra5 helps because White threatens Rxh5.", ["F1", "F3"]
    )  # v3: a cause joins two facts
    assert said("After Ra5, the rook on a5 attacks the knight on h5.", ["F2"])


def test_listing_marks_certified_facts() -> None:
    plan = Plan(
        [Fact("F1", "move", "White plays Ra5."), Fact("F2", "threat", "x", because=True)],
        unclear=False,
    )
    assert plan_listing(plan) == "F1: White plays Ra5.\nF2 (reason): x"


def test_quiet_threats_are_not_stated() -> None:
    free = chess.Board(THREAT)
    free.push_uci("a1a5")
    free.push(chess.Move.null())
    quiet = free.copy()
    quiet.push_uci("g1h1")

    class Quiet(MaterialOracle):
        """With a free move White plays Kh1, and the line after it wins the knight."""

        def analyse(self, fen: str) -> Analysis:
            value, line = super().analyse(fen)
            if fen == free.fen():
                return value, ["g1h1"]
            if fen == quiet.fen():
                return value, ["e8d8", "a5h5"]
            return value, line

    assert "threat" not in kinds(facts(THREAT, "a1a5", Quiet()))


def test_a_held_prevention_certifies_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    from premove_chess import coach_facts

    monkeypatch.setattr(coach_facts, "HELD_KINDS", ("prevents",))
    found = facts(PREVENT, "c2c3", MaterialOracle())
    assert "prevents" not in kinds(found)
    assert not any(f.because for f in found if f.kind in coach_facts.REASON_KINDS)


REFUTE = "4k3/8/2n5/8/8/8/8/R5K1 w - - 0 1"
"""Ra5 is a blunder: Nxa5 wins the rook."""


def test_refutation_of_a_blunder() -> None:
    found = facts(REFUTE, "a1a5", MaterialOracle())
    fact = next(f for f in found if f.kind == "refutes")
    assert fact.text == "Nxa5 refutes Ra5."
    assert fact.claim == {"type": "refutes", "color": "black", "move": "Nxa5"}
    assert fact.because
    assert fact.against
    assert fact.impact >= 10


def test_no_refutation_without_forbid_probes() -> None:
    class Plain:
        def analyse(self, fen: str) -> Analysis:
            return MaterialOracle().analyse(fen)

    assert "refutes" not in kinds(facts(REFUTE, "a1a5", Plain()))


def test_a_good_move_has_no_refutation() -> None:
    assert "refutes" not in kinds(facts(THREAT, "a1a5", MaterialOracle()))
