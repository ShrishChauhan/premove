"""Positional reasons in the coach facts (c16g)."""

import chess
import pytest

from premove_chess import Cp
from premove_chess.coach_facts import Analysis, DictOracle, facts
from premove_chess.coach_plan import answer_plan
from premove_chess.coach_reasons import positional_reasons


class Level:
    """A level eval everywhere. Positions in `known` have their own answer."""

    def __init__(self, known: dict[str, Analysis] | None = None) -> None:
        self.known = known or {}

    def analyse(self, fen: str) -> Analysis:
        """The stored answer, or a level eval with the first legal move."""
        first = next(iter(chess.Board(fen).legal_moves), None)
        return self.known.get(fen, (Cp(0), [first.uci()] if first else []))


def texts(fen: str, san: str, oracle: Level | None = None, alone: bool = False) -> list[str]:
    board = chess.Board(fen)
    move = board.parse_san(san)
    return [t[1] for t in positional_reasons(board, move, san, [oracle or Level()], alone)]


@pytest.mark.parametrize(
    ("fen", "san", "expected"),
    [
        (
            "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4",
            "Bxc6",
            [
                "Bxc6 trades White's bishop for Black's knight.",
                "Bxc6 gives up one of White's two bishops for a knight.",
            ],
        ),
        (
            "2r3k1/5ppp/8/8/8/8/5PPP/R4RK1 w - - 0 1",
            "Rac1",
            [
                "Rac1 offers to trade White's rook for Black's rook.",
                "Rac1 puts White's rook on the open c-file.",
            ],
        ),
        (
            "6k1/5p2/4n3/8/7P/5N2/5PP1/6K1 w - - 0 1",
            "Ng5",
            ["Ng5 offers to trade White's knight for Black's knight."],
        ),
        ("6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1", "h3", []),
    ],
)
def test_board_reasons(fen: str, san: str, expected: list[str]) -> None:
    assert texts(fen, san) == expected


GUARD = "3rk3/8/8/8/3N4/8/2P5/6K1 w - - 0 1"


def test_a_guard_needs_the_engine_to_confirm_it() -> None:
    board = chess.Board(GUARD)
    board.push(chess.Move.null())
    board.push_san("Rxd4")
    confirmed = Level({board.fen(): (Cp(-500), [])})
    assert texts(GUARD, "c3", confirmed) == ["c3 defends White's knight on d4."]
    assert texts(GUARD, "c3") == []


def test_the_follow_up_is_stated_only_alone() -> None:
    fen = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
    board = chess.Board(fen)
    board.push_san("h3")
    board.push(chess.Move.null())
    oracle = Level({board.fen(): (Cp(900), ["a1a8"])})
    assert texts(fen, "h3", oracle, alone=True) == ["After h3, White wants to play Ra8# next."]
    assert texts(fen, "h3", oracle) == []


def test_unknown_positions_give_no_engine_reason() -> None:
    board = chess.Board(GUARD)
    move = board.parse_san("c3")
    assert positional_reasons(board, move, "c3", [DictOracle({})], True) == []


def test_facts_hold_the_new_reasons_for_a_good_move() -> None:
    found = facts("2r3k1/5ppp/8/8/8/8/5PPP/R4RK1 w - - 0 1", "a1c1", Level())
    assert {"trade", "open_file"} <= {f.kind for f in found}


def test_the_plan_puts_a_trade_before_an_open_file() -> None:
    board = chess.Board("2r5/3k1ppp/8/8/8/8/5PPP/R4RK1 w - - 0 1")
    found = facts(board.fen(), "a1c1", Level())
    board.push_uci("a1c1")
    kinds = [f.kind for f in answer_plan(found, board).facts]
    assert kinds.index("trade") < (kinds.index("open_file") if "open_file" in kinds else 99)
