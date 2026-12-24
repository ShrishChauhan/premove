"""Tests for the claim parser and checker. A fake oracle stands in for Stockfish."""

from typing import Any

import chess
import pytest

from premove_chess import Cp, Eval, Mate
from premove_chess.coach_facts import DictOracle
from premove_chess.tablebase import DictTablebase
from premove_ml.coach_claims import Claim, guard_claims, parse_claims, verify

FORK = "2r1k3/8/8/8/4N3/8/8/4K3 w - - 0 1"
HANG = "4k3/8/7p/8/8/8/8/2B1K3 w - - 0 1"
MATE = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def after(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for uci in ucis:
        board.push_uci(uci)
    return board.fen()


SAVE = "4k3/8/8/3p4/4N3/8/8/4K3 w - - 0 1"
THREAT = "4k3/8/8/8/7r/8/8/4K1N1 w - - 0 1"
DEFEND = "4k3/8/8/8/8/8/3N4/R3K3 w - - 0 1"
START = chess.STARTING_FEN
CASTLE = "4k3/8/8/8/8/8/8/4KB1R w K - 0 1"
CONNECT = "4k3/8/8/8/8/8/6K1/R2Q3R w - - 0 1"
CLAIM5 = "7k/p1q2r1p/1p4R1/4p1Q1/1P1nP3/7R/P5PP/6K1 b - - 0 1"
GUARDED = "4k3/2p5/3n4/8/8/8/3R4/4K3 w - - 0 1"
PIN = "4k3/3q4/2n5/8/8/8/8/4KB2 w - - 0 1"
DISC = "4k3/8/8/8/8/8/4N3/4R1K1 w - - 0 1"
M_FORK = "4k3/8/8/1r3q2/8/8/4N3/4K3 w - - 0 1"
M_SKEWER = "4k3/8/8/5r2/8/3q4/B7/4K3 w - - 0 1"
M_BATTERY = "4k3/8/8/8/8/2B5/8/Q3K3 w - - 0 1"
M_OVER = "4k3/3q4/8/1n3b2/8/8/8/1R2K2R w - - 0 1"
M_BLOCK = "4r1k1/8/8/8/8/8/8/2B1K3 w - - 0 1"


class Rows(DictOracle):
    """A dict oracle that sees a level position with no line where it has no row."""

    def analyse(self, fen: str) -> tuple[Eval, list[str]]:
        return self.rows.get(fen, (Cp(0), []))


ORACLE = Rows(
    {
        HANG: (Cp(300), ["e1e2"]),
        after(HANG, "c1g5"): (Cp(0), ["h6g5"]),
        after(HANG, "c1g5", "h6g5"): (Cp(-300), ["e1e2"]),
        after(HANG, "c1g5", "e8f7"): (Cp(300), ["g5e3"]),
        after(HANG, "e1e2"): (Cp(300), ["e8e7"]),
        FORK: (Cp(500), ["e4d6", "e8e7", "d6c8"]),
        after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6c8"]),
        MATE: (Mate(1), ["a1a8"]),
        after(GUARDED, "d2d6"): (Cp(-300), ["c7d6"]),
    }
)

MOVES = {
    HANG: "c1g5",
    FORK: "e4d6",
    MATE: "a1a8",
    SAVE: "e4c3",
    THREAT: "g1f3",
    DEFEND: "e1e2",
    START: "g1f3",
    CLAIM5: "d4e2",
    GUARDED: "e1e2",
    PIN: "f1b5",
    DISC: "e2c3",
    M_FORK: "e2d4",
    M_SKEWER: "a2b1",
    M_BATTERY: "c3b2",
    M_OVER: "h1f1",
    M_BLOCK: "c1e3",
}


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
    # Bounds (c27). Bg5 costs 25 points.
    (HANG, "move_quality", {"quality": "mistake", "quality_bound": "at least"}, "correct"),
    (HANG, "move_quality", {"quality": "mistake"}, "incorrect"),
    (HANG, "move_quality", {"quality": "mistake", "quality_bound": "at worst"}, "incorrect"),
    (HANG, "move_quality", {"quality": "blunder", "quality_bound": "about"}, "unverifiable"),
    (HANG, "move_quality", {"cost": 10, "cost_bound": "at least"}, "correct"),
    (HANG, "move_quality", {"cost": 26, "cost_bound": "at least"}, "incorrect"),
    (HANG, "move_quality", {"cost": 24, "cost_bound": "about"}, "unverifiable"),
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
    (DEFEND, "defends", {"square": "e2", "target": "d2", "when": "after"}, "correct"),
    (DEFEND, "defends", {"square": "a1", "target": "d2"}, "incorrect"),
    (DEFEND, "defends", {"square": "a1", "target": "e1", "when": "after"}, "incorrect"),
    (THREAT, "threat", {"color": "white", "move": "Nxh4"}, "correct"),
    (THREAT, "threat", {"color": "white", "move": "Ng5"}, "incorrect"),
    (THREAT, "threat", {"color": "white", "move": "Nd5"}, "incorrect"),
    (FORK, "threat", {"color": "white", "move": "Nxc8"}, "unverifiable"),
    (SAVE, "prevents", {"threat": "dxe4"}, "correct"),
    (SAVE, "prevents", {"threat": "Kd7"}, "incorrect"),
    (START, "purpose", {"purpose": "develops", "reason": True}, "correct"),
    (START, "purpose", {"purpose": "connects_rooks"}, "incorrect"),
    (START, "purpose", {"purpose": "controls", "square": "e5"}, "correct"),
    (START, "purpose", {"purpose": "controls", "square": "e4"}, "incorrect"),
    (START, "purpose", {"purpose": "controls"}, "unverifiable"),
    (START, "purpose", {"purpose": "attacks the centre"}, "unverifiable"),
    # G1a: the hanging check plays the capture line and never reads the facts code.
    (CLAIM5, "hanging", {"square": "g6", "when": "after"}, "incorrect"),
    (CLAIM5, "hanging", {"square": "g6", "when": "before"}, "incorrect"),
    (GUARDED, "hanging", {"square": "d6", "when": "before"}, "incorrect"),
    (PIN, "pin", {"pinner": "b5", "pinned": "c6", "behind": "d7", "when": "after"}, "correct"),
    (PIN, "pin", {"pinner": "b5", "pinned": "c6", "when": "after"}, "correct"),
    (PIN, "pin", {"pinner": "b5", "pinned": "c6", "when": "before"}, "incorrect"),
    (PIN, "pin", {"pinner": "f1", "pinned": "c6"}, "incorrect"),
    (PIN, "pin", {"pinned": "c6"}, "unverifiable"),
    (CLAIM5, "pin", {"pinner": "h3", "pinned": "h7", "when": "before"}, "correct"),
    (DISC, "discovered", {"slider": "e1", "target": "e8"}, "correct"),
    (DISC, "discovered", {"slider": "e1", "target": "e7"}, "incorrect"),
    (DISC, "discovered", {"move": "Kg2", "slider": "e1", "target": "e8"}, "incorrect"),
    (DISC, "discovered", {"target": "e8"}, "unverifiable"),
    # G2a1: relation-map claims, checked with python-chess attacks only.
    (M_FORK, "fork", {"square": "d4", "targets": ["b5", "f5"], "when": "after"}, "correct"),
    (M_FORK, "fork", {"square": "d4", "targets": ["b5", "f5"], "when": "before"}, "incorrect"),
    (M_FORK, "fork", {"square": "d4", "targets": ["b5"], "when": "after"}, "incorrect"),
    (M_FORK, "fork", {"square": "d4"}, "unverifiable"),
    (M_SKEWER, "skewer", {"slider": "b1", "front": "d3", "behind": "f5"}, "correct"),
    (M_SKEWER, "skewer", {"slider": "b1", "front": "f5", "behind": "d3"}, "incorrect"),
    (M_SKEWER, "skewer", {"slider": "b1"}, "unverifiable"),
    (M_BATTERY, "battery", {"pieces": ["a1", "b2"], "when": "after"}, "correct"),
    (M_BATTERY, "battery", {"pieces": ["a1", "e1"]}, "incorrect"),
    (M_BATTERY, "battery", {"pieces": ["a1"]}, "unverifiable"),
    (M_OVER, "overloaded", {"square": "d7", "targets": ["b5", "f5"], "when": "after"}, "correct"),
    (
        M_OVER,
        "overloaded",
        {"square": "d7", "targets": ["b5", "f5"], "when": "before"},
        "incorrect",
    ),
    (M_OVER, "sole_defender", {"defender": "d7", "target": "b5"}, "correct"),
    (M_OVER, "sole_defender", {"defender": "e8", "target": "d7"}, "incorrect"),
    (M_OVER, "sole_defender", {"target": "b5"}, "unverifiable"),
    (M_OVER, "overloaded", {"square": "d7"}, "unverifiable"),
    (M_BLOCK, "blocks", {"slider": "e8", "target": "e1"}, "correct"),
    (M_BLOCK, "blocks", {"move": "Kd2", "slider": "e8", "target": "e1"}, "incorrect"),
    (M_BLOCK, "blocks", {"slider": "e8"}, "unverifiable"),
]


@pytest.mark.parametrize(("fen", "kind", "fields", "verdict"), CASES)
def test_verify(fen: str, kind: str, fields: dict[str, Any], verdict: str) -> None:
    assert check(fen, kind, **fields) == verdict


def test_every_claim_type_has_a_true_and_a_false_case() -> None:
    from premove_ml.coach_claims import CLAIM_TYPES

    for kind in CLAIM_TYPES:
        # result needs a tablebase (test_result_claims). refutes needs a forbid probe
        # (test_refutation_holds_when_the_reply_matters). missed needs a bad move
        # (test_a_missed_chance_is_checked_on_the_better_move).
        if kind in ("other", "result", "refutes", "missed"):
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


@pytest.mark.parametrize(
    ("fen", "move", "kind", "fields", "verdict"),
    [
        (START, "e2e4", "purpose", {"purpose": "develops"}, "incorrect"),
        (CASTLE, "f1e2", "purpose", {"purpose": "prepares_castling"}, "correct"),
        (CASTLE, "e1d1", "purpose", {"purpose": "prepares_castling"}, "incorrect"),
        (CONNECT, "d1d3", "purpose", {"purpose": "connects_rooks"}, "correct"),
        (SAVE, "e1e2", "prevents", {"threat": "dxe4"}, "incorrect"),
        (FORK, "e4d6", "defends", {"square": "d6", "target": "c8"}, "incorrect"),
    ],
)
def test_verify_reasoning_with_other_moves(
    fen: str, move: str, kind: str, fields: dict[str, Any], verdict: str
) -> None:
    assert verify(Claim(0, kind, fields), fen, move, ORACLE) == verdict


# The three false reasons from the E7 hand audit (model card, Limit 2).
ROOK = "8/8/8/6K1/8/8/2k5/4R3 b - - 0 1"
CHALLENGE = "4k3/8/8/7p/8/6N1/8/4K3 b - - 0 1"
CASTLED = "4k3/8/8/8/8/3B4/8/R4RK1 w - - 0 1"
AUDIT = Rows({CHALLENGE: (Cp(-300), ["e8e7"]), after(CHALLENGE, "h5h4"): (Cp(100), ["g3e4"])})


@pytest.mark.parametrize(
    ("fen", "move", "kind", "fields"),
    [
        # "White cannot save the rook." Black cannot take it.
        (ROOK, "c2d3", "threat", {"color": "black", "move": "Kxe1", "reason": True}),
        # "h4 is a strong pawn break." The engine rates it a mistake.
        (CHALLENGE, "h5h4", "move_quality", {"quality": "good", "reason": True}),
        # "Be2 connects the rooks and prepares to castle." Both were done already.
        (CASTLED, "d3e2", "purpose", {"purpose": "connects_rooks", "reason": True}),
        (CASTLED, "d3e2", "purpose", {"purpose": "prepares_castling", "reason": True}),
    ],
)
def test_audit_false_reasons_score_incorrect(
    fen: str, move: str, kind: str, fields: dict[str, Any]
) -> None:
    assert verify(Claim(1, kind, fields), fen, move, AUDIT) == "incorrect"


# G2b: the tablebase decides eval and result claims with 7 pieces or fewer.

PAWNS = "8/2k5/8/8/1ppP2P1/4K3/8/8 w - - 0 38"
TABLE = DictTablebase({PAWNS: "win", after(PAWNS, "e3d2"): "win", after(PAWNS, "g4g5"): "loss"})
LEVEL = DictOracle({f: (Cp(0), []) for f in (PAWNS, after(PAWNS, "e3d2"), after(PAWNS, "g4g5"))})


@pytest.mark.parametrize(
    ("move", "fields", "want"),
    [
        ("e3d2", {"color": "white", "state": "losing"}, "correct"),
        ("e3d2", {"color": "black", "state": "winning"}, "correct"),
        ("e3d2", {"color": "white", "state": "drawn"}, "incorrect"),
        ("e3d2", {"color": "white", "win_chance": 35}, "incorrect"),
        ("e3d2", {"color": "white", "win_chance": 30}, "correct"),
        ("e3d2", {"color": "black", "win_chance": 70}, "correct"),
        ("g4g5", {"color": "white", "state": "better"}, "correct"),
    ],
)
def test_tablebase_decides_eval(move: str, fields: dict[str, Any], want: str) -> None:
    assert verify(Claim(1, "eval", fields), PAWNS, move, LEVEL, TABLE) == want


def test_draw_band_and_drawn_state_without_tablebase() -> None:
    draw = DictTablebase({after(PAWNS, "e3d2"): "draw"})
    assert (
        verify(Claim(1, "eval", {"color": "white", "win_chance": 65}), PAWNS, "e3d2", LEVEL, draw)
        == "correct"
    )
    assert (
        verify(Claim(1, "eval", {"color": "white", "win_chance": 66}), PAWNS, "e3d2", LEVEL, draw)
        == "incorrect"
    )
    assert (
        verify(Claim(1, "eval", {"color": "white", "state": "drawn"}), PAWNS, "e3d2", LEVEL)
        == "correct"
    )


@pytest.mark.parametrize(
    ("move", "fields", "want"),
    [
        ("e3d2", {"color": "white", "from": "win", "to": "loss"}, "correct"),
        ("e3d2", {"color": "black", "from": "loss", "to": "win"}, "correct"),
        ("e3d2", {"color": "white", "from": "win", "to": "draw"}, "incorrect"),
        ("g4g5", {"color": "white", "from": "win", "to": "loss"}, "incorrect"),
        ("e3d2", {"color": "white", "from": "win", "to": "victory"}, "unverifiable"),
    ],
)
def test_result_claims(move: str, fields: dict[str, Any], want: str) -> None:
    assert verify(Claim(1, "result", fields), PAWNS, move, LEVEL, TABLE) == want


def test_result_needs_the_tablebase() -> None:
    claim = Claim(1, "result", {"color": "white", "from": "win", "to": "loss"})
    assert verify(claim, PAWNS, "e3d2", LEVEL) == "unverifiable"
    assert verify(claim, START, "g1f3", DictOracle({}), TABLE) == "unverifiable"


# G2e2: refutation claims, checked with a forbid probe.


class Forbid(DictOracle):
    """Rows, plus forbid rows keyed by (FEN, move)."""

    def __init__(
        self,
        rows: dict[str, tuple[Eval, list[str]]],
        without: dict[tuple[str, str], tuple[Eval, list[str]]],
    ) -> None:
        super().__init__(rows)
        self.without = without

    def analyse_without(self, fen: str, uci: str) -> tuple[Eval, list[str]]:
        return self.without[(fen, uci)]


REFUTE = "4k3/8/2n5/8/8/8/8/R5K1 w - - 0 1"


def refute_oracle(forbidden: Eval) -> Forbid:
    a = after(REFUTE, "a1a5")
    return Forbid({a: (Cp(-300), ["c6a5"])}, {(a, "c6a5"): (forbidden, ["e8d8"])})


def test_refutation_holds_when_the_reply_matters() -> None:
    claim = Claim(1, "refutes", {"color": "black", "move": "Nxa5"})
    assert verify(claim, REFUTE, "a1a5", refute_oracle(Cp(200))) == "correct"
    assert verify(claim, REFUTE, "a1a5", refute_oracle(Cp(-280))) == "incorrect"


def test_refutation_needs_a_legal_reply_and_a_forbid_probe() -> None:
    bad = Claim(1, "refutes", {"color": "black", "move": "Qxa5"})
    assert verify(bad, REFUTE, "a1a5", refute_oracle(Cp(200))) == "incorrect"
    good = Claim(1, "refutes", {"color": "black", "move": "Nxa5"})
    plain = DictOracle({after(REFUTE, "a1a5"): (Cp(-300), ["c6a5"])})
    assert verify(good, REFUTE, "a1a5", plain) == "unverifiable"


# Parser guard (v10)


def test_guard_drops_an_origin_square_the_sentence_never_states() -> None:
    origin = Claim(1, "piece_on", {"piece": "queen", "square": "d2", "when": "before"})
    kept = Claim(1, "piece_on", {"piece": "queen", "square": "g4", "when": "after"})
    out = guard_claims([origin, kept], ["White plays Qg4+."])
    assert out[0].fields == {"piece": "queen", "when": "before"}
    assert out[1] == kept


def test_guard_drops_a_captured_piece_the_sentence_never_states() -> None:
    claim = Claim(1, "capture", {"move": "Qxb2#", "piece": "pawn"})
    assert guard_claims([claim], ["Black plays Qxb2#."])[0].fields == {"move": "Qxb2#"}
    named = Claim(1, "capture", {"move": "Qxb2#", "piece": "pawn"})
    assert guard_claims([named], ["Qxb2# takes the pawns."])[0] == named


def test_guard_keeps_san_pieces_and_trims_square_lists() -> None:
    sentences = ["exd5 opens the file.", "Nd6+ hits e8 and c8."]
    pawn = Claim(1, "piece_on", {"piece": "pawn", "square": "d5"})
    fork = Claim(2, "fork", {"square": "d6", "targets": ["e8", "c8", "b7"]})
    out = guard_claims([pawn, fork], sentences)
    assert out[0] == pawn
    assert out[1].fields == {"square": "d6", "targets": ["e8", "c8"]}
    stray = Claim(1, "fork", {"square": "d6", "targets": ["e8"]})
    assert guard_claims([stray], sentences)[0].fields == {}


def test_a_missed_chance_is_checked_on_the_better_move() -> None:
    fen = "q3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"
    board = chess.Board(fen)
    board.push_san("Nc7+")

    class Oracle:
        def analyse(self, position: str) -> Any:
            if position == fen:
                return Cp(600), ["d5c7"]
            return (Cp(600), ["e8d7"]) if position == board.fen() else (Cp(0), [])

    fork = {"type": "fork", "square": "c7", "targets": ["a8", "e8"], "when": "after"}
    claim = Claim(1, "missed", {"move": "d5c7", "claim": fork})
    assert verify(claim, fen, "d5b4", Oracle()) == "correct"
    assert verify(claim, fen, "d5c7", Oracle()) == "incorrect"
    wrong = Claim(1, "missed", {"move": "d5b4", "claim": fork})
    assert verify(wrong, fen, "d5b4", Oracle()) == "incorrect"


def test_a_prepared_push_must_have_cost_material_before() -> None:
    fen = "rnbqkb1r/pppppppp/5n2/8/8/5N2/PPPPPPPP/RNBQKB1R w KQkq - 0 1"
    lost = {after(fen, "e2e4"): (Cp(-300), ["f6e4"]), after(fen, "e2e4", "f6e4"): (Cp(-300), [])}
    claim = Claim(1, "purpose", {"purpose": "prepares_push", "push": "e4"})
    assert verify(claim, fen, "b1c3", Rows(lost)) == "correct"
    assert verify(claim, fen, "b1c3", Rows({})) == "incorrect"
    risky = {**lost, after(fen, "b1c3", "0000", "e2e4"): (Cp(-300), ["f6e4"])}
    assert verify(claim, fen, "b1c3", Rows(risky)) == "incorrect"
    unknown = Claim(1, "purpose", {"purpose": "prepares_push", "push": "e5"})
    assert verify(unknown, fen, "b1c3", Rows(lost)) == "incorrect"
