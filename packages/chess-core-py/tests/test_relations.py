"""Tests for the legal-move relations: SEE, hanging, pins and discovered attacks."""

from dataclasses import replace

import chess
import pytest

from premove_chess.relations import (
    Battery,
    Block,
    Discovered,
    Fork,
    Hanging,
    Overloaded,
    Pin,
    Skewer,
    SoleDefender,
    batteries,
    blocks,
    discovered,
    forks,
    hanging,
    overloaded,
    pins,
    see,
    skewers,
    sole_defenders,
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


# G2a1: the rest of the relation map.


FORK_YES = "4k3/8/8/1r3q2/3N4/8/8/4K3 w - - 0 1"
FORK_PAWNS = "4k3/8/8/1p3p2/3N4/8/8/4K3 w - - 0 1"
SKEWER_KING = "q7/8/8/8/k7/8/8/R3K3 b - - 0 1"
SKEWER_QUEEN = "4k3/8/8/5r2/8/3q4/8/1B2K3 w - - 0 1"
PIN_NOT_SKEWER = "q3k3/8/8/8/n7/8/8/R3K3 w - - 0 1"
BATTERY_DIAG = "4k3/8/8/8/8/8/1B6/Q3K3 w - - 0 1"
BATTERY_FILE = "4k3/8/8/8/8/8/R7/R3K3 w - - 0 1"
NO_BATTERY = "4k3/8/8/8/8/8/1B6/R3K3 w - - 0 1"
SOLE = "4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1"
TWO_DEFENDERS = "4k3/8/2p1p3/3n4/8/8/8/3RK3 w - - 0 1"
OVERLOAD = "4k3/3q4/8/1n3b2/8/8/8/1R2KR2 w - - 0 1"
CHECK = "4r1k1/8/8/8/8/8/8/2B1K3 w - - 0 1"
MAP = [FORK_YES, SKEWER_KING, SKEWER_QUEEN, BATTERY_DIAG, BATTERY_FILE, SOLE, OVERLOAD]


def test_fork_needs_two_valuable_or_loose_targets() -> None:
    assert forks(chess.Board(FORK_YES)) == [Fork(sq("d4"), (sq("b5"), sq("f5")), chess.WHITE)]
    assert forks(chess.Board(FORK_PAWNS)) == []


def test_skewer_puts_the_bigger_piece_in_front() -> None:
    assert skewers(chess.Board(SKEWER_KING)) == [Skewer(sq("a1"), sq("a4"), sq("a8"), chess.BLACK)]
    assert skewers(chess.Board(SKEWER_QUEEN)) == [Skewer(sq("b1"), sq("d3"), sq("f5"), chess.BLACK)]
    assert skewers(chess.Board(PIN_NOT_SKEWER)) == []


def test_battery_needs_two_sliders_on_their_own_line() -> None:
    assert batteries(chess.Board(BATTERY_DIAG)) == [Battery(sq("a1"), sq("b2"), chess.WHITE)]
    assert batteries(chess.Board(BATTERY_FILE)) == [Battery(sq("a1"), sq("a2"), chess.WHITE)]
    assert batteries(chess.Board(NO_BATTERY)) == []


def test_sole_defender_and_overload() -> None:
    assert sole_defenders(chess.Board(SOLE)) == [SoleDefender(sq("e6"), sq("d5"), chess.BLACK)]
    assert sole_defenders(chess.Board(TWO_DEFENDERS)) == []
    assert overloaded(chess.Board(OVERLOAD)) == [
        Overloaded(sq("d7"), (sq("b5"), sq("f5")), chess.BLACK)
    ]
    assert overloaded(chess.Board(SOLE)) == []


def test_pinned_defender_does_not_defend() -> None:
    # The e6 pawn is pinned by the e1 rook against the e8 king, so d5 has no defender.
    board = chess.Board("4k3/8/4p3/3n4/8/8/8/3RR1K1 w - - 0 1")
    assert sole_defenders(board) == []


def test_blocks_names_the_line_the_move_closes() -> None:
    assert blocks(chess.Board(CHECK), chess.Move.from_uci("c1e3")) == [
        Block(sq("e3"), sq("e8"), sq("e1"), chess.WHITE)
    ]
    assert blocks(chess.Board(CHECK), chess.Move.from_uci("e1d2")) == []


@pytest.mark.parametrize("fen", MAP)
def test_mirror_relation_map(fen: str) -> None:
    board, mirror = chess.Board(fen), chess.Board(fen).mirror()
    assert set(forks(mirror)) == {
        Fork(_m(f.square), tuple(sorted(_m(t) for t in f.targets)), not f.color)
        for f in forks(board)
    }
    assert set(skewers(mirror)) == {
        Skewer(_m(s.slider), _m(s.front), _m(s.behind), not s.color) for s in skewers(board)
    }
    assert set(batteries(mirror)) == {
        Battery(min(_m(b.first), _m(b.second)), max(_m(b.first), _m(b.second)), not b.color)
        for b in batteries(board)
    }
    assert set(sole_defenders(mirror)) == {
        SoleDefender(_m(d.defender), _m(d.target), not d.color) for d in sole_defenders(board)
    }
    assert set(overloaded(mirror)) == {
        Overloaded(_m(o.square), tuple(sorted(_m(t) for t in o.targets)), not o.color)
        for o in overloaded(board)
    }


# G6c: fixes from the G6b puzzle theme reads.

CHECK_FORK = "8/6pk/8/5Q2/8/8/2r5/6K1 b - - 0 1"
CHECK_FORK_SAVED = "8/6pk/4r3/5Q2/8/8/8/6K1 b - - 0 1"
FORKER_TAKEN = "4k3/3q2p1/5N2/8/8/8/8/4K3 b - - 0 1"
SKEWER_PAWN = "4k3/8/8/8/8/r2K1P2/8/8 w - - 0 1"
SKEWER_GUARDED = "4k3/8/8/8/q3K2R/6P1/8/8 w - - 0 1"
SKEWER_TAKEN = "4k3/8/8/8/8/1r1K3R/3N4/8 w - - 0 1"
SKEWER_MATE = "R5kn/5ppp/8/8/8/8/8/6K1 b - - 0 1"
PAWN_PIN = "4k3/8/8/4r3/8/2p5/8/B3K3 w - - 0 1"
PIN_HOLDS_NOTHING = "4r3/5k2/3p4/4n3/8/8/8/4R2K w - - 0 1"
PIN_OUTNUMBERED = "4r3/5k2/8/4n3/8/5N2/8/4R2K w - - 0 1"
PIN_TO_QUEEN = "4k3/1p1q4/2n5/1B6/8/8/8/4K3 w - - 0 1"
# G6e: the e4 and e7 rooks pin each other to their kings. White to move.
PIN_TAKEN = "4k3/4r3/8/8/4R3/8/8/4K3 w - - 0 1"
# G6d read, puzzle Y18uy: after Qxe6 the f7 pawn pins nothing. fxe6 wins the queen.
PIN_TAKEN_READ = "r4rk1/3n1pp1/p3Qb2/1p6/4p3/2P1B2N/P6P/3R1R1K b - - 0 27"


def test_threatened_in_check_counts_pieces_lost_after_every_reply() -> None:
    board = chess.Board(CHECK_FORK)
    assert [h.square for h in threatened(board, chess.BLACK)] == [sq("c2")]
    assert forks(board) == [Fork(sq("f5"), (sq("c2"), sq("h7")), chess.WHITE)]


def test_threatened_in_check_drops_a_piece_one_reply_saves() -> None:
    board = chess.Board(CHECK_FORK_SAVED)
    assert threatened(board, chess.BLACK) == []
    assert forks(board) == []


def test_threatened_after_mate_is_empty() -> None:
    assert threatened(chess.Board(SKEWER_MATE), chess.BLACK) == []


def test_fork_by_a_piece_taken_for_free_is_dropped() -> None:
    assert forks(chess.Board(FORKER_TAKEN)) == []


@pytest.mark.parametrize("fen", [SKEWER_PAWN, SKEWER_GUARDED, SKEWER_TAKEN, SKEWER_MATE])
def test_skewer_that_wins_nothing_is_dropped(fen: str) -> None:
    assert skewers(chess.Board(fen)) == []


def test_skewer_of_a_loose_rook_stays() -> None:
    board = chess.Board("4k3/8/8/8/q3K2R/8/8/8 w - - 0 1")
    assert skewers(board) == [Skewer(sq("a4"), sq("e4"), sq("h4"), chess.WHITE)]


def test_pawn_pins_only_to_its_king() -> None:
    assert pins(chess.Board(PAWN_PIN)) == []
    assert Pin(sq("h3"), sq("h7"), sq("h8"), chess.BLACK) in pins(chess.Board(CLAIM5))


def test_pin_that_holds_nothing_is_dropped() -> None:
    # The knight steps away, Rxe8 Kxe8 trades rooks. Rook and pawn guard the knight.
    assert pins(chess.Board(PIN_HOLDS_NOTHING)) == []


def test_pin_of_an_outnumbered_piece_stays() -> None:
    board = chess.Board(PIN_OUTNUMBERED)
    assert pins(board) == [Pin(sq("e1"), sq("e5"), sq("e8"), chess.BLACK)]


def test_pin_whose_escape_loses_material_stays() -> None:
    # The knight has two guards, but stepping away loses the queen for the bishop.
    board = chess.Board(PIN_TO_QUEEN)
    assert pins(board) == [Pin(sq("b5"), sq("c6"), sq("d7"), chess.BLACK)]


def test_pin_the_pinned_piece_takes_is_dropped() -> None:
    # Rxe7 Kxe7 is an even trade, so White's rook is not held. Black's rook is.
    assert pins(chess.Board(PIN_TAKEN)) == [Pin(sq("e4"), sq("e7"), sq("e8"), chess.BLACK)]
    assert pins(chess.Board(PIN_TAKEN_READ)) == []


def test_pin_stays_when_the_pinner_side_is_to_move() -> None:
    board = chess.Board(PIN_TAKEN.replace(" w ", " b "))
    assert pins(board) == [Pin(sq("e7"), sq("e4"), sq("e1"), chess.WHITE)]
