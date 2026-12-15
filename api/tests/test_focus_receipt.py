"""The game receipt (design row D2): the moment rules, the receipt, then `GET /focus/receipt`."""

from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_store import insert_game, insert_move
from test_session_week import add_session

from premove.focus.receipt import ReceiptMove, build_receipt, moment
from premove.focus.templates import receipt_text, sample_text
from premove_chess import ErrorClass

pytestmark = pytest.mark.anyio

# White to move. The black pawn on e4 attacks the knight on f3. d4 is safe.
THREAT = "4k3/8/8/8/4p3/5N2/8/4K3 w - -"
# White to move. Nothing is attacked. The pawn on h6 guards g5.
QUIET = "4k3/8/7p/8/8/5N2/8/4K3 w - -"
# Black to move. The white pawn on e5 attacks the knight on f6. d5 is safe.
BLACK_THREAT = "4k3/8/5n2/4P3/8/8/8/4K3 b - -"
# White to move. Qe5 lands on the f6 pawn's attack. The b4 pawn attacks the knight on a3.
TWO_LOOSE = "4k3/8/5p2/8/1p6/N7/8/Q3K3 w - -"

PLAYED = datetime(2026, 12, 10, 18, tzinfo=UTC)


def move(
    epd: str,
    uci: str,
    error: ErrorClass = "good",
    *,
    ply: int = 27,
    game_id: UUID | None = None,
    played_at: datetime = PLAYED,
) -> ReceiptMove:
    return ReceiptMove(
        game_id=game_id or uuid4(),
        played_at=played_at,
        speed="blitz",
        ply=ply,
        epd=epd,
        move_uci=uci,
        error=error,
    )


# Which move counts as the cue coming up, and whether it held


def test_a_threatened_piece_moved_to_safety_is_held() -> None:
    found = moment(move(THREAT, "f3d4"))

    assert found is not None
    assert (found.outcome, found.piece, found.square, found.san) == ("held", "knight", "f3", "Nd4")
    assert found.took is None
    assert (found.color, found.move_number) == ("white", 14)


def test_a_piece_moved_onto_an_attack_in_a_mistake_is_missed() -> None:
    found = moment(move(QUIET, "f3g5", "mistake"))

    assert found is not None
    assert (found.outcome, found.piece, found.square) == ("missed", "knight", "g5")


def test_a_loose_piece_left_loose_in_a_blunder_is_missed() -> None:
    found = moment(move(THREAT, "e1d1", "blunder"))

    assert found is not None
    assert (found.outcome, found.square) == ("missed", "f3")


def test_a_loose_piece_left_in_a_good_move_is_not_counted() -> None:
    # The engine approves, so it is likely a sacrifice or a trade.
    assert moment(move(THREAT, "e1d1", "good")) is None


def test_a_safe_position_is_not_counted() -> None:
    assert moment(move(QUIET, "e1d1", "good")) is None
    assert moment(move(QUIET, "e1d1", "inaccuracy")) is None


def test_a_piece_saved_by_an_inaccuracy_is_not_counted() -> None:
    assert moment(move(THREAT, "f3d4", "inaccuracy")) is None


def test_a_black_move_gets_the_black_side() -> None:
    found = moment(move(BLACK_THREAT, "f6d5", ply=28))

    assert found is not None
    assert (found.outcome, found.color, found.move_number, found.san) == (
        "held",
        "black",
        14,
        "Nd5",
    )


def test_the_most_valuable_loose_piece_is_named() -> None:
    found = moment(move(TWO_LOOSE, "a1e5", "blunder"))

    assert found is not None
    assert (found.piece, found.square) == ("queen", "e5")


def test_the_position_after_the_move_is_kept() -> None:
    found = moment(move(THREAT, "f3d4"))

    assert found is not None
    assert found.fen_after == "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1"


def test_a_trade_is_not_a_miss() -> None:
    # Nxe5 dxe5 trades knights. The move took as much as it lost.
    assert moment(move("4k3/8/3p4/4n3/8/5N2/8/4K3 w - -", "f3e5", "mistake")) is None


def test_a_winning_capture_is_not_a_miss() -> None:
    # Rxe5 dxe5 wins the queen for the rook.
    assert moment(move("4k3/8/3p4/4q3/8/8/8/4RK2 w - -", "e1e5", "blunder")) is None


def test_a_pinned_attacker_cannot_take() -> None:
    # The knight on e6 attacks d4 but is pinned to its king by the rook on e1.
    assert moment(move("4k3/8/4n3/8/8/8/1B6/K3R3 w - -", "b2d4", "mistake")) is None


def test_a_check_must_be_answered_first() -> None:
    # Bd5 opens a check from the rook. Nxd5 does not answer it, so it is not legal.
    assert moment(move("4k3/8/8/8/4B3/2n5/8/K3R3 w - -", "e4d5", "mistake")) is None


def test_in_check_a_piece_counts_only_when_every_reply_loses_it() -> None:
    # Bxd8 answers the check. The pinned knight on c6 is then only a trade for Bb5.
    epd = "r1bQk1nr/ppp1bppp/2n5/1B2p3/8/2N2N2/PP3PPP/R1B1K2R b KQkq -"
    assert moment(move(epd, "e7d8")) is None


@pytest.mark.parametrize(
    ("epd", "uci", "error"),
    [
        # D2c xZ9EPKTC-14: after c5, Bxa6 bxa6 Qxa6 wins only a pawn.
        ("r2qkbnr/pp1bpppp/n1p5/8/Q1BP4/P3PN2/1P3PPP/RNB1K2R b KQkq -", "c6c5", "blunder"),
        # D2c ByTpKur4-24: after Ne5, taking the knight wins only a pawn after the exchange.
        ("r4r1k/pppqn1pp/2n1bp2/1Nbp4/5B2/PB1P1N2/1PP2PPP/R2QR1K1 b - -", "c6e5", "mistake"),
    ],
)
def test_a_piece_that_loses_only_a_pawn_is_not_a_miss(epd: str, uci: str, error: str) -> None:
    assert moment(move(epd, uci, cast(ErrorClass, error))) is None


def test_a_held_move_that_takes_a_free_piece_names_it() -> None:
    # The e4 pawn attacks the knight on f3. Nxh4 saves it and takes the free knight.
    found = moment(move("4k3/8/8/8/4p2n/5N2/8/4K3 w - -", "f3h4"))

    assert found is not None
    assert (found.outcome, found.square, found.took) == ("held", "f3", "knight")
    assert receipt_text(found) == (
        "Move 14. Your knight on f3 was under attack."
        " You played Nxh4, took a free knight and left no piece loose."
    )


# The 50 D2a audit receipts (plans/d2a-receipt-audit.md): EPD, move, grade, then the
# expected outcome and square, or `none` and the reason.
D2A = [
    "rnbq1rk1/ppp1ppbp/5np1/3PP3/3P4/2N5/PP3PPP/R1BQKBNR b KQ - f6d5 good held f6",
    "rnbqk2r/ppp1Bpp1/3b3p/3p4/8/3P1N2/PPP1QPPP/RN2KB1R b KQkq - d6e7 good held d8",
    "rn1q1rk1/pp3pbp/2pppnp1/5bB1/2PPP3/2NB1N2/PP3PPP/R2Q1RK1 b - - f5g4 good held f5",
    "3r2k1/ppp1nppp/2p5/8/1PN1P3/2P2P2/P5PP/R3r1K1 w - - a1e1 good none check",
    "r2qkb1r/pppb1ppp/2Np1n2/1B6/4P3/2N5/PPP2PPP/R1BQK2R b KQkq - d7c6 good held d8",
    "r2qkbnr/ppp1pppp/8/3p1b2/1n1PP3/2N2NP1/PPP2P1P/R1BQKB1R b KQkq - d5e4 good held f5",
    "r1bqkb1r/pppp1ppp/2n2n2/3Q4/4P3/8/PPP2PPP/RNB1KBNR w KQkq - d5d3 good held d5",
    "2kr3r/pbqnb1pp/1pn1pp2/3pP3/2pP1P2/P1PBBNN1/1P2Q1PP/R4RK1 w - - d3c2 good held d3",
    "6nr/p2k1ppp/1p2p3/2rpP3/8/2P2N2/PP1n1PPP/R4RK1 w - - f3d2 good held f1",
    "1k1r3r/ppp2ppp/8/5B2/1b1p4/7P/PPP2PK1/4R2R w - - e1e2 good held e1",
    "r1bq1rk1/p2p1pp1/2p2n1p/4p1B1/2B1P3/2P5/P1P2PPP/R2Q1RK1 w - - g5h4 good held g5",
    "5rk1/2p3p1/p2pp2p/1p6/4P3/P2P1N1n/2P3PK/R7 b - - h3f4 good held h3",
    "1r1q1rk1/ppp2ppp/3B1n2/3p4/3Pb3/1Q2PN1P/PP1N1PP1/2R2RK1 b - - d8d6 good held f8",
    "r2qkb1r/pp1npppp/2p2n2/3p1b2/3P1B2/2NBPN2/PPP2PPP/R2QK2R b KQkq - f5g6 good held f5",
    "rn1q2k1/p3b1pn/1pp1p1b1/1Q1pPr1p/P2P1p2/2P2N2/1PBN1PPP/R1B1R1K1 w - - b5e2 good held b5",
    "rn1qkb1r/pp2pppp/2p2n2/3p4/2PP2b1/2N1P3/PP3PPP/R1BQKBNR w KQkq - f2f3 good held d1",
    "1r2k2r/pppb1pp1/2np1q1p/2bBp3/3PP3/4BN1P/PPP2PP1/R2Q1RK1 b k - e5d4 good held c5",
    "r1bq1rk1/1pp1bppp/p1np1n2/4P3/2P5/2N2NP1/PP2PPBP/R1BQ1RK1 b - - d6e5 good held f6",
    "r3kbnr/1ppq2p1/p2p1p2/3Np2p/4P2P/1P1P2P1/P1P1bP1N/R1BQ2K1 w kq - d1e2 good held d1",
    "rnbqkb1r/pp2pppp/3p1n2/2p4Q/4P3/2N5/PPPP1PPP/R1B1KBNR w KQkq - h5f3 good held h5",
    "r2qr3/ppp1k2N/4pp2/3p2BQ/1n1P4/4P3/P1P2P1P/2KR4 w - - g5f6 good held g5",
    "r3kb1r/pppqpppp/2n5/3pN3/3PnP2/4P3/PPP1b1PP/RNBQ1RK1 w kq - d1e2 good held d1",
    "r3kbnr/pp1bpppp/2np4/qB1P4/4P3/2N5/PP3PPP/R1BQK1NR b KQkq - c6b8 good held c6",
    "r2k1r2/3q1ppp/p2P4/3Qp1b1/1np5/8/PPP2PPP/R5K1 w - - d5a8 good held d5",
    "r1b2rk1/pp1n3p/1q2p3/3pP1p1/1b1P1N2/5N2/5KPP/R1BQ1B1R w - - f3g5 good held f4",
    "r3k2r/p1Q1bppp/2p1pn2/3p1b2/qP1P1B2/2P2P1P/P5P1/R3K1NR b KQkq - e7b4 blunder missed b4",
    "1r4k1/p1q2ppp/2b1p3/r1p5/3p4/1Q5P/PPP1NPP1/R3R1K1 w - - b3c3 inaccuracy missed c3",
    "2r1n2k/1p1bq1p1/p1n2r1p/3P4/2pp3R/2P3Q1/PPBN2PP/R1B3K1 b - - f6g6 blunder missed g6",
    "r1bqkb1r/ppp3pp/2n2n2/1B1pN3/3Pp3/8/PPP2PPP/RNBQK2R w KQkq - b5c6 blunder none trade",
    "r5r1/1p2nkp1/p1nq3p/3p1p1P/3P2B1/P1N3R1/1P1Q1P2/2K1R3 w - - g3f3 inaccuracy none pin",
    "1n3rk1/pr4bp/2p2pp1/2Ppp3/1P1P4/4PN2/R1bBBPPP/5RK1 b - - g6g5 blunder missed c2",
    "r1bqkbnr/pppp1ppp/2n5/8/3NP3/8/PPP2PPP/RNBQKB1R b KQkq - c6d4 inaccuracy none trade",
    "rn3rk1/pb3ppp/1p2pn2/1N1p2N1/3P4/4P3/PPB2PPb/R1B2R1K b - - h7h6 mistake missed h2",
    "3r4/4kp2/p1p4p/2p1bQ2/2P2p1q/1P3P2/P4PK1/2B3R1 b - - d8g8 inaccuracy none check",
    "r1bqk2r/ppp2ppp/1bn1pn2/1P1p4/3P1B2/2PBPN2/P4PPP/RN1QK2R b KQkq - e6e5 blunder missed c6",
    "2kr3r/1p1qpp2/3pbnpp/p1p1P1B1/2P2P2/1PN1Q2P/P1P3P1/2KR3R w - - h3h4 blunder missed g5",
    "r3r2k/p2nNppp/4pn2/2pp1P2/Q7/N1q5/P4PPP/R4RK1 w - - a1c1 blunder missed e7",
    "2r3k1/1br2pb1/pq4pp/npRpPp2/3P1P2/1P2BN2/P3N1PP/4QRK1 b - - c7c5 blunder none trade",
    "2k1r2r/1ppq1p2/p1n2b2/3B3p/3P2p1/PQN1P2P/1P3PP1/R3K2R b KQ - c6d4 blunder none pin",
    "rnbqk2r/pp1p1ppp/4pn2/8/1bPP4/2N5/PPQ2PPP/R1B1KBNR b KQkq - f6e4 blunder missed e4",
    "rnb4r/ppppk1pp/1q3p2/n2PN3/1PB1P3/2P5/P4PPP/RN1Q1RK1 b - - a5c4 mistake none trade",
    "r4k1r/ppB4p/2n1pn2/2b5/2b1p3/2P5/P2Q1PPP/RN3RK1 b - - c4f1 inaccuracy none trade",
    "r1bqkb1r/pppp1ppp/2n2n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R b KQkq - c6d4 inaccuracy none trade",
    "2kr1b1r/ppp3pp/2q2p2/4p3/3B2P1/2PQ1N1P/P4P2/R3K1R1 w Q - d3f5 inaccuracy none check",
    "r2qkb1r/ppp1pp2/2n2n2/7p/3P2b1/2PQ1B2/PP3PPP/RNB1K1NR b KQkq - g4f3 inaccuracy none trade",
    "r2qr1k1/2p2p2/p1npbp1p/1pb1p3/4P2B/1B1P1N1P/PPP2PP1/R2Q1RK1 w - - b3e6 blunder none trade",
    "r1bqkb1r/ppp2ppp/2n2n2/8/4N3/3BBN2/PP3PPP/R2QK2R b KQkq - f6e4 inaccuracy none trade",
    "5k2/7p/5n2/2R5/pP2r1pP/P3P3/2P2KP1/8 b - - f6h5 blunder missed h5",
    "r2q1rk1/2p2ppp/p2b1n2/3p4/6b1/2NPBN2/PPP2PPP/R2QR1K1 b - - g4f3 inaccuracy none trade",
    "5r1r/Q3b1k1/4q1pp/4p3/8/2PP2Pb/PP3P1P/RN2R1K1 b - - e6d5 inaccuracy missed e7",
]


@pytest.mark.parametrize("case", D2A)
def test_the_d2a_audit_receipts(case: str) -> None:
    *epd, uci, error, outcome, square = case.split()
    found = moment(move(" ".join(epd), uci, cast(ErrorClass, error)))

    if outcome == "none":
        assert found is None
    else:
        assert found is not None
        assert (found.outcome, found.square) == (outcome, square)


# The receipt


def test_no_moment_gives_no_receipt() -> None:
    assert build_receipt([]) is None
    assert build_receipt([move(QUIET, "e1d1")]) is None


def test_the_newest_game_with_a_moment_shows() -> None:
    newest, older = uuid4(), uuid4()
    moves = [
        move(QUIET, "e1d1", game_id=newest),
        move(THREAT, "f3d4", game_id=older, played_at=PLAYED - timedelta(days=1)),
    ]

    receipt = build_receipt(moves)

    assert receipt is not None
    assert receipt.shown.move.game_id == older


def test_a_miss_shows_before_a_held_moment() -> None:
    game = uuid4()
    held = move(THREAT, "f3d4", ply=21, game_id=game)
    missed = move(QUIET, "f3g5", "mistake", ply=27, game_id=game)

    receipt = build_receipt([held, missed])

    assert receipt is not None
    assert receipt.shown.move == missed


def test_the_sample_counts_every_game_and_moment() -> None:
    first, second, third = uuid4(), uuid4(), uuid4()
    moves = [
        move(THREAT, "f3d4", ply=21, game_id=first),
        move(QUIET, "f3g5", "mistake", ply=27, game_id=first),
        move(BLACK_THREAT, "f6d5", ply=28, game_id=second),
        move(QUIET, "e1d1", game_id=third),
    ]

    receipt = build_receipt(moves)

    assert receipt is not None
    assert (receipt.games, receipt.came_up, receipt.held) == (3, 3, 2)


# The receipt text


def test_held_text() -> None:
    found = moment(move(THREAT, "f3d4"))

    assert found is not None
    assert receipt_text(found) == (
        "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose."
    )


def test_missed_text() -> None:
    found = moment(move(QUIET, "f3g5", "mistake"))

    assert found is not None
    assert receipt_text(found) == "Move 14. After Ng5, your knight on g5 was loose."


def test_sample_text() -> None:
    assert sample_text(1, 1, 0) == "In your last game, it came up once. Held: 0 of 1."
    assert sample_text(3, 5, 4) == "In your last 3 games, it came up 5 times. Held: 4 of 5."


# GET /focus/receipt, real database


async def test_receipt_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/focus/receipt")).status_code == 401


async def test_no_completed_session_gives_no_receipt(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    game = await insert_game(db, await account_of(db, user_id), PLAYED)
    await insert_move(db, game, 27, epd=THREAT, move="f3d4", classification="good")

    response = await api.get("/focus/receipt")

    assert (response.status_code, response.json()) == (200, {"receipt": None})


async def test_receipt_reads_own_games_after_the_first_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await sign_in(db, api, username="Hikaru")
    other_game = await insert_game(db, await account_of(db, other), PLAYED + timedelta(hours=1))
    await insert_move(db, other_game, 27, epd=QUIET, move="f3g5", classification="mistake")
    await add_session(db, other, PLAYED - timedelta(days=3), (PLAYED - timedelta(days=3)).date())

    user_id = await sign_in(db, api)
    account = await account_of(db, user_id)
    first = PLAYED - timedelta(days=2)
    await add_session(db, user_id, first, first.date())
    await add_session(db, user_id, PLAYED - timedelta(days=1), (PLAYED - timedelta(days=1)).date())
    before = await insert_game(db, account, first - timedelta(hours=1))
    await insert_move(db, before, 27, epd=QUIET, move="f3g5", classification="mistake")
    game = await insert_game(db, account, PLAYED)
    await insert_move(db, game, 27, epd=THREAT, move="f3d4", classification="good")
    # An opponent move in the same game: the side to move is not the owner's colour.
    await insert_move(db, game, 28, epd=BLACK_THREAT, move="f6d5", classification="good")

    response = await api.get("/focus/receipt")

    assert response.status_code == 200
    assert response.json() == {
        "receipt": {
            "played_at": PLAYED.isoformat().replace("+00:00", "Z"),
            "speed": "blitz",
            "color": "white",
            "outcome": "held",
            "move_number": 14,
            "move_uci": "f3d4",
            "fen": "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
            "text": (
                "Move 14. Your knight on f3 was under attack."
                " You played Nd4 and left no piece loose."
            ),
            "sample": "In your last game, it came up once. Held: 1 of 1.",
        }
    }
