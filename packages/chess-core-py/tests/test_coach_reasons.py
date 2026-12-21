"""Positional reasons for the coach (c16g)."""

import chess
import pytest

from premove_chess import Cp
from premove_chess.coach_facts import Analysis, DictOracle
from premove_chess.coach_reasons import positional_reasons


class Level:
    """A level eval everywhere. Positions in `known` have their own answer."""

    def __init__(self, known: dict[str, Analysis] | None = None) -> None:
        self.known = known or {}

    def analyse(self, fen: str) -> Analysis:
        """The stored answer, or a level eval with the first legal move."""
        first = next(iter(chess.Board(fen).legal_moves), None)
        return self.known.get(fen, (Cp(0), [first.uci()] if first else []))


def texts(fen: str, san: str, oracle: Level | None = None) -> list[str]:
    board = chess.Board(fen)
    move = board.parse_san(san)
    return [t[1] for t in positional_reasons(board, move, san, [oracle or Level()])]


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
        (
            "4k3/8/8/8/8/8/5PPP/4K2R w K - 0 1",
            "O-O",
            ["O-O castles: White's king goes to g1 and the rook to f1."],
        ),
        (
            "4k3/8/4r3/8/8/4N3/8/4K3 w - - 0 1",
            "Kf1",
            ["After Kf1, White's knight on e3 is no longer pinned."],
        ),
        # The queen on e2 guards d1 all along, so the bishop on d4 was never held.
        (
            "3rk2r/pp3ppp/4pn2/2bq4/3B4/2P5/PP2QPPP/RN1R2K1 w k - 1 13",
            "Na3",
            ["Na3 offers to trade White's knight for Black's bishop."],
        ),
        # The d5 pawn now shields the rook on f7 instead of the king.
        (
            "r2q1rk1/1bp1n1pp/1p6/1Q1p4/p2P4/P5P1/BPPN3P/2KRR3 b - - 0 19",
            "Rf7",
            ["Rf7 defends Black's knight on e7."],
        ),
    ],
)
def test_board_reasons(fen: str, san: str, expected: list[str]) -> None:
    assert texts(fen, san) == expected


GUARD = "3rk3/8/8/8/3N4/8/2P5/6K1 w - - 0 1"


def test_the_engine_decides_between_a_proven_guard_and_plain_support() -> None:
    board = chess.Board(GUARD)
    board.push(chess.Move.null())
    board.push_san("Rxd4")
    confirmed = Level({board.fen(): (Cp(-500), [])})
    told = "c3 defends White's knight on d4."
    board = chess.Board(GUARD)
    move = board.parse_san("c3")
    proven = positional_reasons(board, move, "c3", [confirmed])
    assert [item[:2] for item in proven] == [("guards", told)]
    plain = positional_reasons(board, move, "c3", [Level()])
    assert [item[:2] for item in plain] == [("support_piece", told)]


def test_unknown_positions_give_no_engine_reason() -> None:
    board = chess.Board(GUARD)
    move = board.parse_san("c3")
    assert positional_reasons(board, move, "c3", [DictOracle({})]) == []


TEMPO = "3qk3/8/8/8/8/8/8/2B1K2N w - - 0 1"


def test_a_hit_that_the_engine_answers_by_moving_the_piece_gains_time() -> None:
    board = chess.Board(TEMPO)
    board.push_san("Bg5")
    moves = Level({board.fen(): (Cp(0), ["d8d5"])})
    stays = Level({board.fen(): (Cp(0), ["e8f7"])})
    assert texts(TEMPO, "Bg5", moves) == ["Bg5 attacks Black's queen on d8, which has to move."]
    assert texts(TEMPO, "Bg5", stays) == []


def test_a_needed_guard_pressure_and_a_diagonal_are_stated() -> None:
    held = "rnbqkb1r/pppp1ppp/5n2/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1"
    assert "Nc3 defends White's pawn on e4." in texts(held, "Nc3", Level())
    assert "Nf3 puts pressure on Black's pawn on e5." in texts(held, "Nf3", Level())
    opened = texts("4k3/8/8/8/8/8/4P3/4KB2 w - - 0 1", "e4", Level())
    assert "e4 opens the diagonal of White's bishop on f1." in opened


E4_LOSES = "rnbqkb1r/pppppppp/5n2/8/8/5N2/PPPPPPPP/RNBQKB1R w KQkq - 0 1"


def after(fen: str, *moves: str) -> str:
    board = chess.Board(fen)
    for san in moves:
        board.push(chess.Move.null()) if san == "--" else board.push_san(san)
    return board.fen()


def test_a_move_prepares_a_centre_push() -> None:
    oracle = Level(
        {
            after(E4_LOSES, "e4"): (Cp(-300), ["f6e4"]),
            after(E4_LOSES, "Nc3", "--"): (Cp(0), ["e2e4"]),
        }
    )
    told = texts(E4_LOSES, "Nc3", oracle)
    assert "Nc3 prepares e4, which would have lost material before." in told
    assert not [t for t in texts(E4_LOSES, "Nc3") if "prepares" in t]


def test_a_move_stops_their_centre_push() -> None:
    start = chess.STARTING_FEN
    oracle = Level({after(start, "Nf3", "e5"): (Cp(300), ["f3e5"])})
    told = [t for t in texts(start, "Nf3", oracle) if "stops" in t]
    assert told == ["Nf3 stops Black's e5, which would now lose material."]


def test_a_needed_guard_of_a_piece_is_stated() -> None:
    fen = "4k3/8/8/6b1/1b6/2N5/8/R3K3 w - - 0 1"
    assert "Rc1 defends White's knight on c3." in texts(fen, "Rc1")
    board = chess.Board(fen)
    board.push_san("Rc1")
    taken = Level({board.fen(): (Cp(0), ["g5c1"])})
    assert "Rc1 defends White's knight on c3." not in texts(fen, "Rc1", taken)
