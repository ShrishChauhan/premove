"""Tests for the legal-move relations: SEE, hanging, pins and discovered attacks."""

from dataclasses import replace

import chess
import pytest

from premove_chess.relations import (
    Discovered,
    Hanging,
    Pin,
    discovered,
    hanging,
    pins,
    see,
    threatened,
    win,
)

# G0 audit claim 5: the h7 pawn is pinned by the rook on h3, so g6 is safe.
CLAIM5 = "7k/p1q2r1p/1p4R1/4p1Q1/1P1nP3/7R/P5PP/6K1 b - - 0 1"
HANG = "4k3/8/7p/8/8/8/8/2B1K3 w - - 0 1"
XRAY = "3rk3/8/8/3n4/8/8/3R4/3R1K2 w - - 0 1"
NO_XRAY = "3rk3/8/8/3n4/8/8/3R4/5K2 w - - 0 1"
ABS_PIN = "4k3/4r3/8/8/8/8/8/4R1K1 w - - 0 1"
REL_PIN = "4k3/3q4/2n5/1B6/8/8/8/4K3 w - - 0 1"
DISC_CHECK = "4k3/8/8/8/8/8/4N3/4R1K1 w - - 0 1"
DISC_QUEEN = "4k3/4q3/8/8/8/8/4N3/4R1K1 w - - 0 1"
DISC_LOOSE = "4k3/8/4n3/8/8/8/4N3/4R1K1 w - - 0 1"
DISC_GUARDED = "4k3/3p4/4n3/8/8/8/4N3/4R1K1 w - - 0 1"
FIXTURES = [CLAIM5, HANG, XRAY, NO_XRAY, ABS_PIN, REL_PIN, DISC_CHECK, DISC_QUEEN, DISC_LOOSE]


def sq(name: str) -> chess.Square:
    return chess.parse_square(name)


def played(fen: str, uci: str) -> chess.Board:
    board = chess.Board(fen)
    board.push_uci(uci)
    return board


@pytest.mark.parametrize(
    ("fen", "square", "gain"),
    [
        ("4k3/8/8/3n4/4P3/8/8/4K3 w - - 0 1", "d5", 3),
        ("4k3/2p5/3p4/8/8/8/3Q4/4K3 w - - 0 1", "d6", 0),
        (XRAY, "d5", 3),
        (NO_XRAY, "d5", 0),
        ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "d6", 1),
        ("1n2k3/P7/8/8/8/8/8/4K3 w - - 0 1", "b8", 11),
    ],
)
def test_win_plays_out_the_exchange(fen: str, square: str, gain: int) -> None:
    assert win(chess.Board(fen), sq(square)) == gain


def test_see_never_goes_below_zero() -> None:
    assert see(chess.Board("4k3/2p5/3p4/8/8/8/3Q4/4K3 w - - 0 1"), sq("d6")) == 0


def test_pinned_attacker_cannot_take() -> None:
    board = chess.Board(CLAIM5)
    assert win(board, sq("g6")) == 0
    assert all(h.square != sq("g6") for h in hanging(board))


def test_claim5_after_check_has_no_hanging_rook() -> None:
    after = played(CLAIM5, "d4e2")
    assert after.is_check()
    assert hanging(after) == []
    assert threatened(after, chess.WHITE) == []


def test_hanging_lists_only_the_side_not_to_move() -> None:
    after = played(HANG, "c1g5")
    assert hanging(after) == [Hanging(sq("g5"), chess.BISHOP, chess.WHITE, 3)]
    assert threatened(after, chess.WHITE) == hanging(after)
    assert threatened(after, chess.BLACK) == []


def test_threatened_passes_the_move_for_the_side_to_move() -> None:
    board = chess.Board("4k3/8/7p/6B1/8/8/8/4K3 w - - 0 1")
    assert hanging(board) == []
    assert threatened(board, chess.WHITE) == [Hanging(sq("g5"), chess.BISHOP, chess.WHITE, 3)]


@pytest.mark.parametrize(
    ("fen", "pin"),
    [
        (ABS_PIN, Pin(sq("e1"), sq("e7"), sq("e8"), chess.BLACK)),
        (REL_PIN, Pin(sq("b5"), sq("c6"), sq("d7"), chess.BLACK)),
        (CLAIM5, Pin(sq("h3"), sq("h7"), sq("h8"), chess.BLACK)),
    ],
)
def test_pins_found(fen: str, pin: Pin) -> None:
    assert pin in pins(chess.Board(fen))


@pytest.mark.parametrize(
    "fen",
    [
        "4k3/3n4/2q5/1B6/8/8/8/4K3 w - - 0 1",
        "4k3/8/8/8/4n3/4n3/8/4R1K1 w - - 0 1",
        "4k3/4r3/8/8/8/8/8/4B1K1 w - - 0 1",
    ],
    ids=["cheaper-behind", "two-blockers", "bishop-on-file"],
)
def test_no_pin(fen: str) -> None:
    assert pins(chess.Board(fen)) == []


@pytest.mark.parametrize("fen", FIXTURES)
def test_absolute_pins_restrict_legal_moves(fen: str) -> None:
    board = chess.Board(fen)
    for pin in pins(board):
        if board.piece_type_at(pin.behind) == chess.KING:
            assert board.is_pinned(pin.color, pin.pinned)


@pytest.mark.parametrize(
    ("fen", "uci", "found"),
    [
        (DISC_CHECK, "e2c3", [Discovered(sq("e1"), sq("e8"), chess.WHITE)]),
        (DISC_QUEEN, "e2c3", [Discovered(sq("e1"), sq("e7"), chess.WHITE)]),
        (DISC_LOOSE, "e2c3", [Discovered(sq("e1"), sq("e6"), chess.WHITE)]),
        (DISC_GUARDED, "e2c3", []),
        (HANG, "c1g5", []),
    ],
)
def test_discovered(fen: str, uci: str, found: list[Discovered]) -> None:
    assert discovered(chess.Board(fen), chess.Move.from_uci(uci)) == found


# Mirror suite: flipping the board and swapping colors must mirror every relation.


def _m(square: chess.Square) -> chess.Square:
    return chess.square_mirror(square)


@pytest.mark.parametrize("fen", FIXTURES)
def test_mirror_hanging_and_pins(fen: str) -> None:
    board = chess.Board(fen)
    mirror = board.mirror()
    want_hang = {replace(h, square=_m(h.square), color=not h.color) for h in hanging(board)}
    assert set(hanging(mirror)) == want_hang
    want_pins = {Pin(_m(p.pinner), _m(p.pinned), _m(p.behind), not p.color) for p in pins(board)}
    assert set(pins(mirror)) == want_pins


@pytest.mark.parametrize("fen", [DISC_CHECK, DISC_QUEEN, DISC_LOOSE, DISC_GUARDED])
def test_mirror_discovered(fen: str) -> None:
    board, move = chess.Board(fen), chess.Move.from_uci("e2c3")
    flipped = chess.Move(_m(move.from_square), _m(move.to_square))
    want = {Discovered(_m(d.slider), _m(d.target), not d.color) for d in discovered(board, move)}
    assert set(discovered(board.mirror(), flipped)) == want
