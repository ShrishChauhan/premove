"""Tests for the coach facts. A fake oracle stands in for Stockfish."""

import re

import chess
import pytest

from premove_chess import Cp, Eval, Mate
from premove_chess.coach_facts import (
    DictOracle,
    Fact,
    facts,
    fits_eval,
    lasting_gain,
    material_gain,
    settled_line,
    template_text,
)
from premove_chess.tablebase import DictTablebase

FORK = "2r1k3/8/8/8/4N3/8/8/4K3 w - - 0 1"
HANG = "4k3/8/7p/8/8/8/8/2B1K3 w - - 0 1"
MATE = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
QUIET = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


@pytest.fixture(autouse=True)
def _state_every_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule tests see every kind. `test_default_held_kinds` checks the shipped list."""
    from premove_chess import coach_facts

    monkeypatch.setattr(coach_facts, "HELD_KINDS", ())


def test_default_held_kinds(monkeypatch: pytest.MonkeyPatch) -> None:
    from premove_chess import coach_facts

    monkeypatch.undo()
    assert coach_facts.HELD_KINDS == ("hanging",)
    assert "hanging" not in [f.kind for f in facts(HANG, "c1g5", oracle(HANG_ROWS))]


def after(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for uci in ucis:
        board.push_uci(uci)
    return board.fen()


def oracle(rows: dict[str, tuple[Eval, list[str]]], second: Eval | None = None) -> DictOracle:
    """`second` is the eval of the second best move in the first position."""
    without: dict[tuple[str, str], tuple[Eval, list[str]]] = {}
    if second:
        fen, (_, line) = next(iter(rows.items()))
        without[(fen, line[0])] = (second, [])
    return DictOracle(rows, without)


def kinds(found: list[Fact]) -> list[str]:
    return [f.kind for f in found]


def text(found: list[Fact]) -> str:
    return " ".join(f.text for f in found)


def test_fork_gives_check_theme_and_material() -> None:
    o = oracle(
        {
            FORK: (Cp(500), ["e4d6", "e8e7", "d6c8"]),
            after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6c8"]),
        },
        Cp(0),
    )
    found = facts(FORK, "e4d6", o)
    assert [f.id for f in found] == [f"F{i}" for i in range(1, len(found) + 1)]
    assert "check" in kinds(found)
    assert "Nd6+ is the engine's best move." in text(found)
    assert "fork" in text(found)
    assert "White wins 5 pawns of material" in text(found)
    assert "quiet" not in kinds(found)


HANG_ROWS: dict[str, tuple[Eval, list[str]]] = {
    HANG: (Cp(300), ["e1e2"]),
    "4k3/8/7p/6B1/8/8/8/4K3 b - - 1 1": (Cp(0), ["h6g5"]),
}


def test_hanging_piece_and_blunder() -> None:
    o = oracle(
        {
            HANG: (Cp(300), ["e1e2"]),
            after(HANG, "c1g5"): (Cp(0), ["h6g5"]),
            after(HANG, "e1e2"): (Cp(300), ["e8e7"]),
        },
        Cp(200),
    )
    found = facts(HANG, "c1g5", o)
    assert "After Bg5, White's bishop on g5 is hanging." in text(found)
    assert "Bg5 is a blunder. It costs White at least 20 points of win chance." in text(found)
    assert "After Bg5, White's win chance is 50%." in text(found)
    assert "The engine's best move is Ke2." in text(found)
    # An equal eval does not show a lost bishop, so no material fact (c15a).
    assert {f.kind for f in found if f.against} == {"hanging", "quality"}


TRADE = "4k3/8/2p5/3p4/4P3/8/8/3RK3 w - - 0 1"
"""exd5 cxd5 Rxd5 wins two pawns for one."""


def test_a_settled_line_runs_until_the_captures_stop() -> None:
    line = ["e4d5", "c6d5", "d1d5", "e8e7"]
    assert settled_line(TRADE, line, plies=1) == line[:3]
    assert settled_line(TRADE, line, plies=4) == line


def test_a_line_that_stops_inside_a_trade_is_not_settled() -> None:
    assert settled_line(TRADE, ["e4d5"], plies=1) is None
    # Nothing takes back on d5, so the trade is over.
    assert settled_line(TRADE, ["e4d5", "c6d5", "d1d5"], plies=1) == ["e4d5", "c6d5", "d1d5"]


def test_a_gain_that_is_given_back_does_not_last() -> None:
    grab = "4k3/p7/8/8/8/1r6/8/Q3K3 w - - 0 1"
    kept = ["a1a7", "e8f8", "a7a4", "b3b1", "e1e2", "b1b2", "e2e3"]
    assert lasting_gain(grab, kept) == 1
    # The queen that took the pawn is lost on ply 8.
    lost = ["a1a7", "e8f8", "a7a4", "b3b1", "e1e2", "b1b4", "e2e3", "b4a4"]
    assert lasting_gain(grab, lost) is None


def test_no_material_fact_inside_a_trade() -> None:
    rows: dict[str, tuple[Eval, list[str]]] = {TRADE: (Cp(300), ["e4d5"])}
    open_trade = facts(TRADE, "e4d5", oracle({**rows, after(TRADE, "e4d5"): (Cp(300), [])}))
    assert "material" not in kinds(open_trade)
    assert "quiet" not in kinds(open_trade)
    done = {after(TRADE, "e4d5"): (Cp(900), ["c6d5", "d1d5", "e8e7"])}
    # c15a: one pawn is not stated, but the position is not quiet either.
    closed = facts(TRADE, "e4d5", oracle({**rows, **done}))
    assert "material" not in kinds(closed)
    assert "quiet" not in kinds(closed)


TAKE = "4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1"
"""Rxd5 wins a knight. White is 2 pawns ahead before it."""


@pytest.mark.parametrize(("cp", "stated"), [(500, True), (425, True), (400, False), (0, False)])
def test_a_material_gain_needs_an_eval_that_fits_it(cp: int, stated: bool) -> None:
    rows: dict[str, tuple[Eval, list[str]]] = {
        TAKE: (Cp(cp), ["d1d5"]),
        after(TAKE, "d1d5"): (Cp(cp), ["e8e7"]),
    }
    found = facts(TAKE, "d1d5", oracle(rows))
    assert ("White wins 3 pawns of material" in text(found)) is stated


def test_fits_eval_reads_the_side_and_the_sign() -> None:
    white, black = chess.Board(TAKE), chess.Board(TAKE)
    black.turn = chess.BLACK
    assert fits_eval(white, 3, Mate(4)) and not fits_eval(white, 3, Mate(-4))
    # Black is 2 pawns behind. A loss of 3 more fits +5 for White.
    assert fits_eval(black, -3, Cp(500)) and not fits_eval(black, -3, Cp(200))
    assert not fits_eval(white, 1, Cp(900))


def test_mate_in_one() -> None:
    o = oracle({MATE: (Mate(1), ["a1a8"])})
    found = facts(MATE, "a1a8", o)
    assert "Ra8# is checkmate." in text(found)
    assert "quiet" not in kinds(found)


def test_quiet_position_says_not_sure() -> None:
    o = oracle(
        {
            QUIET: (Cp(25), ["e2e4"]),
            after(QUIET, "e2e3"): (Cp(20), ["e8e7"]),
        }
    )
    found = facts(QUIET, "e2e3", o)
    assert kinds(found)[-1] == "quiet"
    assert "e3 is a good move" in text(found)


def test_template_text_joins_every_fact() -> None:
    found = [Fact("F1", "move", "White plays e4."), Fact("F2", "quiet", "Nothing stands out.")]
    assert template_text(found) == "White plays e4. Nothing stands out."


def test_material_gain_counts_for_the_mover() -> None:
    assert material_gain(FORK, ["e4d6", "e8e7", "d6c8"]) == 5
    assert material_gain(HANG, ["c1g5", "h6g5"]) == -3


def test_illegal_move_raises_without_position() -> None:
    with pytest.raises(ValueError, match="illegal move") as err:
        facts(QUIET, "e2e5", oracle({}))
    assert QUIET not in str(err.value)


# Reasoning facts: computed from the board, with no engine call.

START = chess.STARTING_FEN
SAVE = "4k3/8/8/3p4/4N3/8/8/4K3 w - - 0 1"
CHALLENGE = "4k3/8/8/6n1/8/8/7P/4K3 w - - 0 1"
CASTLE = "4k3/8/8/8/8/8/8/4KB1R w K - 0 1"
CONNECT = "4k3/8/8/8/8/8/6K1/R2Q3R w - - 0 1"


class Flat:
    """An engine that sees nothing: every position is level with no line."""

    def analyse(self, fen: str) -> tuple[Eval, list[str]]:
        return Cp(20), []


def facts_of(fen: str, move: str, kind: str) -> list[str]:
    return [f.text for f in facts(fen, move, Flat()) if f.kind == kind]


@pytest.mark.parametrize(
    ("fen", "move", "kind", "want"),
    [
        (SAVE, "e4c3", "saves", ["Nc3 saves White's knight on e4, which was hanging."]),
        (SAVE, "e1e2", "saves", []),
        (CHALLENGE, "h2h4", "attacks", ["After h4, the pawn on h4 attacks Black's knight on g5."]),
        (CHALLENGE, "e1e2", "attacks", []),
        (START, "g1f3", "develops", ["Nf3 develops the knight from g1."]),
        (START, "e2e4", "develops", []),
        (CASTLE, "f1e2", "castling", ["After Be2, White can castle kingside next move."]),
        (CASTLE, "e1d1", "castling", []),
        (CONNECT, "d1d3", "connects", ["After Qd3, White's rooks on a1 and h1 are connected."]),
        (CONNECT, "d1c1", "connects", []),
    ],
)
def test_reasoning_fact(fen: str, move: str, kind: str, want: list[str]) -> None:
    assert facts_of(fen, move, kind) == want


def test_attacks_names_a_hanging_target_of_lower_value() -> None:
    fen = "4k3/8/8/8/3p4/8/8/3RK3 w - - 0 1"
    assert facts_of(fen, "d1d2", "attacks") == []
    hang = "4k3/8/8/8/8/2n5/8/3RK3 w - - 0 1"
    assert facts_of(hang, "d1c1", "attacks") == [
        "After Rc1, the rook on c1 attacks Black's knight on c3."
    ]


def test_tactical_reasoning_facts_end_the_quiet_fact() -> None:
    assert kinds(facts(SAVE, "e4c3", Flat()))[-1] != "quiet"
    found = facts(START, "g1f3", Flat())
    assert kinds(found)[-1] == "quiet"
    assert "develops" in kinds(found)


# G1a: relations from legal moves.

CLAIM5 = "7k/p1q2r1p/1p4R1/4p1Q1/1P1nP3/7R/P5PP/6K1 b - - 0 1"
PIN = "4k3/3q4/2n5/8/8/8/8/4KB2 w - - 0 1"
DISC = "4k3/8/8/8/8/8/4N3/4R1K1 w - - 0 1"


def test_claim5_pinned_pawn_leaves_no_hanging_rook() -> None:
    found = facts(CLAIM5, "d4e2", Flat())
    assert [f.text for f in found if f.kind == "hanging"] == []
    assert "g6" not in text(found)


def test_pin_fact_names_pinner_pinned_and_piece_behind() -> None:
    assert facts_of(PIN, "f1b5", "pin") == [
        "After Bb5, the bishop on b5 pins Black's knight on c6 to the queen on d7."
    ]
    assert facts_of(PIN, "f1e2", "pin") == []


def test_discovered_fact() -> None:
    assert facts_of(DISC, "e2c3", "discovered") == [
        "Nc3+ opens the rook on e1 onto Black's king on e8."
    ]
    assert facts_of(DISC, "g1g2", "discovered") == []


def test_saved_ignores_attacks_by_pinned_pieces() -> None:
    # The e5 pawn is pinned to the king by the e1 rook, so the d4 knight never hung.
    fen = "4k3/8/8/4p3/3N4/8/8/4RK2 w - - 0 1"
    assert facts_of(fen, "d4f3", "saves") == []


# G2a1: relation-map reason facts, only for relations the move creates.

MAP_CASES = [
    (
        "4k3/8/8/1r3q2/8/8/4N3/4K3 w - - 0 1",
        "e2d4",
        "fork",
        ["After Nd4, the knight on d4 forks Black's rook on b5 and queen on f5."],
    ),
    (
        "4k3/8/8/5r2/8/3q4/B7/R3K3 w - - 0 1",
        "a2b1",
        "skewer",
        ["After Bb1, the bishop on b1 skewers Black's queen on d3 to the rook on f5."],
    ),
    (
        "4k3/8/8/8/8/2B5/8/Q3K3 w - - 0 1",
        "c3b2",
        "battery",
        ["After Bb2, White's queen on a1 and bishop on b2 form a battery."],
    ),
    (
        "4k3/3q4/8/1n3b2/8/8/8/1R2K2R w - - 0 1",
        "h1f1",
        "overloaded",
        [
            (
                "After Rf1, Black's queen on d7 is the only defender of the knight on b5 and "
                "the bishop on f5."
            )
        ],
    ),
    (
        "4k3/8/4p3/3n4/8/8/8/R3K3 w - - 0 1",
        "a1d1",
        "sole_defender",
        ["After Rd1, Black's pawn on e6 is the only defender of the knight on d5."],
    ),
    (
        "4r1k1/8/8/8/8/8/8/2B1K3 w - - 0 1",
        "c1e3",
        "blocks",
        ["Be3 blocks the rook on e8 from White's king on e1."],
    ),
]
MAP_MOVES = [(fen, move) for fen, move, _, _ in MAP_CASES]


@pytest.mark.parametrize(("fen", "move", "kind", "want"), MAP_CASES)
def test_relation_map_facts(fen: str, move: str, kind: str, want: list[str]) -> None:
    assert facts_of(fen, move, kind) == want


def test_overloaded_replaces_its_sole_defender_facts() -> None:
    fen, move = MAP_CASES[3][0], MAP_CASES[3][1]
    assert facts_of(fen, move, "sole_defender") == []


# Mirror suite: the facts of a flipped board are the flipped facts.


class Level:
    """An engine that calls every position level, so evals mirror exactly."""

    def analyse(self, fen: str) -> tuple[Eval, list[str]]:
        return Cp(0), []


def _flip_text(value: str) -> str:
    value = re.sub(r"([a-h])([1-8])", lambda m: m[1] + str(9 - int(m[2])), value)
    return value.replace("White", "\0").replace("Black", "White").replace("\0", "Black")


def _flip_move(uci: str) -> str:
    return re.sub(r"[1-8]", lambda m: str(9 - int(m[0])), uci)


@pytest.mark.parametrize(
    ("fen", "move"),
    [
        (SAVE, "e4c3"),
        (CHALLENGE, "h2h4"),
        (CASTLE, "f1e2"),
        (CONNECT, "d1d3"),
        (START, "g1f3"),
        (HANG, "c1g5"),
        (CLAIM5, "d4e2"),
        (PIN, "f1b5"),
        (DISC, "e2c3"),
        *MAP_MOVES,
    ],
)
def test_mirror_suite(fen: str, move: str) -> None:
    flipped = chess.Board(fen).mirror().fen()
    want = [(f.kind, _flip_text(f.text)) for f in facts(fen, move, Level())]
    assert [(f.kind, f.text) for f in facts(flipped, _flip_move(move), Level())] == want


# G1b: an engine fact is stated only when two depths agree.

SHALLOW: dict[str, tuple[Eval, list[str]]] = {
    FORK: (Cp(500), ["e4d6", "e8e7", "d6c8"]),
    after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6c8"]),
}


def two(deep_rows: dict[str, tuple[Eval, list[str]]]) -> list[Fact]:
    deep = oracle({**SHALLOW, **deep_rows}, Cp(0))
    return facts(FORK, "e4d6", oracle(SHALLOW, Cp(0)), deep=deep)


def of(found: list[Fact], kind: str) -> list[str]:
    return [f.text for f in found if f.kind == kind]


def test_same_answers_give_the_one_depth_facts() -> None:
    assert two({}) == facts(FORK, "e4d6", oracle(SHALLOW, Cp(0)))


def test_best_and_quality_need_agreement() -> None:
    found = two({FORK: (Cp(900), ["e4c5", "e8d8"])})
    assert of(found, "best") == []
    assert of(found, "quality") == []
    assert of(found, "eval") == of(two({}), "eval")


@pytest.mark.parametrize("second", [None, Cp(490)])
def test_no_best_move_without_a_clear_gap(second: Eval | None) -> None:
    """The second best move is unknown, or within 2 points (c27)."""
    assert of(facts(FORK, "e4d6", oracle(SHALLOW, second)), "best") == []


def test_best_move_gap_reads_from_the_black_side() -> None:
    flip = chess.Board(FORK).mirror().fen()
    rows: dict[str, tuple[Eval, list[str]]] = {
        flip: (Cp(-500), ["e5d3"]),
        after(flip, "e5d3"): (Cp(-500), ["e1e2"]),
        after(flip, "e5f3"): (Cp(0), ["e1e2"]),
    }
    want = ["The engine's best move is Nd3+."]
    assert of(facts(flip, "e5f3", oracle(rows, Cp(0))), "best") == want
    assert of(facts(flip, "e5f3", oracle(rows, Cp(-490))), "best") == []


def test_eval_needs_win_chances_within_five_points() -> None:
    far = two({after(FORK, "e4d6"): (Cp(100), ["e8e7", "d6c8"])})
    assert of(far, "eval") == []
    near_rows: dict[str, tuple[Eval, list[str]]] = {
        after(FORK, "e4d6"): (Cp(540), ["e8e7", "d6c8"])
    }
    deep_only = facts(FORK, "e4d6", oracle({**SHALLOW, **near_rows}))
    assert of(two(near_rows), "eval") == of(deep_only, "eval")


def test_line_keeps_the_shared_plies_only() -> None:
    found = two({after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6b7"])})
    assert of(found, "line") == ["The engine line after Nd6+ is Ke7."]
    assert of(found, "material") == []
    assert of(found, "theme") == []


def test_no_shared_first_ply_drops_the_line() -> None:
    found = two({after(FORK, "e4d6"): (Cp(500), ["e8d8", "d6c8"])})
    assert of(found, "line") == []


def test_mate_needs_both_depths() -> None:
    rows: dict[str, tuple[Eval, list[str]]] = {after(FORK, "e4d6"): (Mate(3), ["e8e7", "d6c8"])}
    one = facts(FORK, "e4d6", oracle({**SHALLOW, **rows}), deep=oracle(SHALLOW))
    assert [f for f in one if f.kind == "mate"] == []
    both = facts(FORK, "e4d6", oracle({**SHALLOW, **rows}), deep=oracle({**SHALLOW, **rows}))
    assert of(both, "mate") == ["After Nd6+, White mates in 3."]
    assert not any(f.against for f in both)


def test_a_mate_for_the_other_side_speaks_against_the_move() -> None:
    found = facts(HANG, "c1g5", oracle({**HANG_ROWS, after(HANG, "c1g5"): (Mate(-3), ["h6g5"])}))
    (mate,) = [f for f in found if f.kind == "mate"]
    assert mate.text == "After Bg5, Black mates in 3."
    assert mate.against


# G2a2: typed claims on relation facts, and the hanging rule.


def test_relation_facts_carry_their_claim() -> None:
    fen, move = MAP_CASES[0][0], MAP_CASES[0][1]
    (fork,) = [f for f in facts(fen, move, Flat()) if f.kind == "fork"]
    assert fork.claim == {"type": "fork", "square": "d4", "targets": ["b5", "f5"], "when": "after"}
    found = facts(SAVE, "e4c3", Flat())
    (saves,) = [f for f in found if f.kind == "saves"]
    assert saves.claim == {"type": "hanging", "square": "e4", "when": "before"}
    assert [f.claim for f in found if f.kind in ("move", "best", "quality", "eval")] == [
        None
    ] * len([f for f in found if f.kind in ("move", "best", "quality", "eval")])


def test_hanging_needs_the_reply_to_take_the_piece() -> None:
    took: dict[str, tuple[Eval, list[str]]] = {
        HANG: (Cp(300), ["e1e2"]),
        after(HANG, "c1g5"): (Cp(0), ["h6g5"]),
    }
    other: dict[str, tuple[Eval, list[str]]] = {**took, after(HANG, "c1g5"): (Cp(0), ["e8f7"])}
    kept = facts(HANG, "c1g5", oracle(took))
    assert [f.claim for f in kept if f.kind == "hanging"] == [
        {"type": "hanging", "square": "g5", "when": "after"}
    ]
    assert [f for f in facts(HANG, "c1g5", oracle(other)) if f.kind == "hanging"] == []


def test_held_kinds_are_never_stated(monkeypatch: pytest.MonkeyPatch) -> None:
    from premove_chess import coach_facts

    monkeypatch.setattr(coach_facts, "HELD_KINDS", ("fork",))
    fen, move = MAP_CASES[0][0], MAP_CASES[0][1]
    assert facts_of(fen, move, "fork") == []


# G2b: tablebase facts. Outcomes recorded from tablebase.lichess.org on 2026-12-09.

PAWNS = "8/2k5/8/8/1ppP2P1/4K3/8/8 w - - 0 38"
"""Golden claim 22. White wins only with g5. Kd2 loses."""
DRAWN = "8/p6p/8/4k1PP/4p3/8/4K3/8 w - - 3 41"
"""Golden claim 30. Ke3 keeps the draw."""


def _flat(*fens: str) -> DictOracle:
    return oracle({f: (Cp(0), []) for f in fens})


def test_tablebase_states_the_exact_result_and_the_change() -> None:
    table = DictTablebase({PAWNS: "win", after(PAWNS, "e3d2"): "win"})
    found = facts(PAWNS, "e3d2", _flat(PAWNS, after(PAWNS, "e3d2")), tablebase=table)
    (ev,) = [f for f in found if f.kind == "eval"]
    assert ev.text == "After Kd2, White loses with best play."
    assert ev.claim == {"type": "eval", "color": "white", "state": "losing"}
    (res,) = [f for f in found if f.kind == "result"]
    assert res.text == "Kd2 turns White's win into a loss."
    assert res.claim == {"type": "result", "color": "white", "from": "win", "to": "loss"}
    assert res.against
    assert "win chance is" not in text(found)


def test_tablebase_draw_wording_and_no_change() -> None:
    table = DictTablebase({DRAWN: "draw", after(DRAWN, "e2e3"): "draw"})
    found = facts(DRAWN, "e2e3", _flat(DRAWN, after(DRAWN, "e2e3")), tablebase=table)
    assert [f.text for f in found if f.kind == "eval"] == [
        "After Ke3, the position is a draw with best play."
    ]
    assert [f for f in found if f.kind == "result"] == []


def test_no_tablebase_answer_keeps_the_win_chance() -> None:
    rows = _flat(DRAWN, after(DRAWN, "e2e3"))
    plain = facts(DRAWN, "e2e3", rows)
    assert facts(DRAWN, "e2e3", rows, tablebase=DictTablebase({})) == plain
    assert [f.text for f in plain if f.kind == "eval"] == ["After Ke3, White's win chance is 50%."]


def test_tablebase_mirror_suite() -> None:
    table = DictTablebase({PAWNS: "win", after(PAWNS, "e3d2"): "win"})
    mirror = chess.Board(PAWNS).mirror().fen()
    move = "e6d7"
    flipped = DictTablebase({mirror: "win", after(mirror, move): "win"})
    one = facts(PAWNS, "e3d2", _flat(PAWNS, after(PAWNS, "e3d2")), tablebase=table)
    two = facts(mirror, move, _flat(mirror, after(mirror, move)), tablebase=flipped)
    swap = {"White": "Black", "Black": "White", "white": "black"}
    assert [f.text for f in two if f.kind in ("eval", "result")] == [
        re.sub(r"White|Black", lambda m: swap[m.group()], f.text).replace("Kd2", "Kd7")
        for f in one
        if f.kind in ("eval", "result")
    ]
