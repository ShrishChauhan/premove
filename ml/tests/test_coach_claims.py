"""Tests for the claim parser and checker. A fake oracle stands in for Stockfish."""

from typing import Any

import chess
import pytest

from premove_chess import Cp, Mate
from premove_chess.coach_facts import DictOracle
from premove_ml.coach_claims import Claim, parse_claims, verify

FORK = "2r1k3/8/8/8/4N3/8/8/4K3 w - - 0 1"
HANG = "4k3/8/7p/8/8/8/8/2B1K3 w - - 0 1"
MATE = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def after(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for uci in ucis:
        board.push_uci(uci)
    return board.fen()


ORACLE = DictOracle(
    {
        HANG: (Cp(300), ["e1e2"]),
        after(HANG, "c1g5"): (Cp(0), ["h6g5"]),
        after(HANG, "c1g5", "h6g5"): (Cp(-300), ["e1e2"]),
        after(HANG, "c1g5", "e8f7"): (Cp(300), ["g5e3"]),
        after(HANG, "e1e2"): (Cp(300), ["e8e7"]),
        FORK: (Cp(500), ["e4d6", "e8e7", "d6c8"]),
        after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6c8"]),
        MATE: (Mate(1), ["a1a8"]),
    }
)

MOVES = {HANG: "c1g5", FORK: "e4d6", MATE: "a1a8"}


def check(fen: str, kind: str, **fields: Any) -> str:
    return verify(Claim(0, kind, fields), fen, MOVES[fen], ORACLE)


CASES = [
    (
        HANG,
        "piece_on",
        {"color": "white", "piece": "bishop", "square": "c1", "when": "before"},
        "correct",
    ),
    (HANG, "piece_on", {"color": "white", "piece": "bishop", "square": "d4"}, "incorrect"),
    (HANG, "attacks", {"square": "h6", "target": "g5", "when": "after"}, "correct"),
    (HANG, "attacks", {"square": "e1", "target": "e3"}, "incorrect"),
    (HANG, "hanging", {"square": "g5", "when": "after"}, "correct"),
    (HANG, "hanging", {"square": "h6"}, "incorrect"),
    (FORK, "check", {}, "correct"),
    (HANG, "check", {"move": "Bg5"}, "incorrect"),
    (HANG, "capture", {"move": "hxg5", "piece": "bishop"}, "correct"),
    (HANG, "capture", {}, "incorrect"),
    (MATE, "mate_in", {"color": "white", "n": 1}, "correct"),
    (HANG, "mate_in", {"color": "white", "n": 2}, "incorrect"),
    (HANG, "best_move", {"move": "Ke2", "is_best": True}, "correct"),
    (HANG, "best_move", {"is_best": True}, "incorrect"),
    (HANG, "move_quality", {"quality": "blunder"}, "correct"),
    (HANG, "move_quality", {"move": "Bg5", "quality": "good"}, "incorrect"),
    (HANG, "move_quality", {"cost": 24}, "correct"),
    (HANG, "move_quality", {"quality": "blunder", "cost": 3}, "incorrect"),
    (HANG, "move_quality", {"move": "Bg5"}, "unverifiable"),
    (HANG, "eval", {"color": "white", "state": "equal"}, "correct"),
    (HANG, "eval", {"color": "white", "state": "better"}, "incorrect"),
    (HANG, "eval", {"color": "white", "win_chance": 48}, "correct"),
    (HANG, "eval", {"color": "black", "win_chance": 80}, "incorrect"),
    (HANG, "line", {"moves": ["Bg5", "hxg5"]}, "correct"),
    (HANG, "line", {"moves": ["Bg5", "Kf7"]}, "incorrect"),
    (HANG, "line", {"moves": ["Bg5", "Qd8"]}, "incorrect"),
    (HANG, "material", {"color": "black", "change": "wins", "amount": 3}, "correct"),
    (HANG, "material", {"color": "white", "change": "wins"}, "incorrect"),
    (HANG, "capture", {"move": "**1...hxg5!**", "piece": "bishop"}, "correct"),
    (HANG, "line", {"moves": ["...hxg5"]}, "correct"),
    (HANG, "line", {"moves": ["1. Bg5", "hxg5"]}, "correct"),
    (FORK, "theme", {"name": "fork"}, "correct"),
    (FORK, "theme", {"name": "pin"}, "incorrect"),
    (FORK, "theme", {"name": "zugzwang"}, "unverifiable"),
    (FORK, "other", {"text": "White plays with energy."}, "unverifiable"),
    (FORK, "nonsense", {}, "unverifiable"),
    (HANG, "hanging", {}, "unverifiable"),
]


@pytest.mark.parametrize(("fen", "kind", "fields", "verdict"), CASES)
def test_verify(fen: str, kind: str, fields: dict[str, Any], verdict: str) -> None:
    assert check(fen, kind, **fields) == verdict


def test_every_claim_type_has_a_true_and_a_false_case() -> None:
    from premove_ml.coach_claims import CLAIM_TYPES

    for kind in CLAIM_TYPES:
        if kind == "other":
            continue
        verdicts = {v for _, k, _, v in CASES if k == kind}
        assert {"correct", "incorrect"} <= verdicts, kind


def test_parse_claims_reads_a_fenced_answer() -> None:
    text = '```json\n{"claims": [{"sentence": 1, "type": "check", "move": "Nd6+"}]}\n```'
    claims, ok = parse_claims(text)
    assert ok
    assert claims == [Claim(1, "check", {"move": "Nd6+"})]


@pytest.mark.parametrize("text", ["not json", '{"claims": 3}', "[1, 2]", ""])
def test_parse_claims_counts_bad_json(text: str) -> None:
    assert parse_claims(text) == ([], False)


def test_parse_claims_skips_items_without_a_type() -> None:
    claims, ok = parse_claims('{"claims": [{"sentence": 0}, {"sentence": 0, "type": "other"}]}')
    assert ok
    assert [c.type for c in claims] == ["other"]
