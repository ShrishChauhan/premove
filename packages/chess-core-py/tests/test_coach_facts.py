"""Tests for the coach facts. A fake oracle stands in for Stockfish."""

import chess
import pytest

from premove_chess import Cp, Eval, Mate
from premove_chess.coach_facts import DictOracle, Fact, facts, material_gain, template_text

FORK = "2r1k3/8/8/8/4N3/8/8/4K3 w - - 0 1"
HANG = "4k3/8/7p/8/8/8/8/2B1K3 w - - 0 1"
MATE = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
QUIET = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


def after(fen: str, *ucis: str) -> str:
    board = chess.Board(fen)
    for uci in ucis:
        board.push_uci(uci)
    return board.fen()


def oracle(rows: dict[str, tuple[Eval, list[str]]]) -> DictOracle:
    return DictOracle(rows)


def kinds(found: list[Fact]) -> list[str]:
    return [f.kind for f in found]


def text(found: list[Fact]) -> str:
    return " ".join(f.text for f in found)


def test_fork_gives_check_theme_and_material() -> None:
    o = oracle(
        {
            FORK: (Cp(500), ["e4d6", "e8e7", "d6c8"]),
            after(FORK, "e4d6"): (Cp(500), ["e8e7", "d6c8"]),
        }
    )
    found = facts(FORK, "e4d6", o)
    assert [f.id for f in found] == [f"F{i}" for i in range(1, len(found) + 1)]
    assert "check" in kinds(found)
    assert "Nd6+ is the engine's best move." in text(found)
    assert "fork" in text(found)
    assert "White wins 5 pawns of material" in text(found)
    assert "quiet" not in kinds(found)


def test_hanging_piece_and_blunder() -> None:
    o = oracle(
        {
            HANG: (Cp(300), ["e1e2"]),
            after(HANG, "c1g5"): (Cp(0), ["h6g5"]),
        }
    )
    found = facts(HANG, "c1g5", o)
    assert "After Bg5, White's bishop on g5 is hanging." in text(found)
    assert "Bg5 is a blunder. It costs White 25 points of win chance." in text(found)
    assert "After Bg5, White's win chance is 50%." in text(found)
    assert "The engine's best move is Ke2." in text(found)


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
