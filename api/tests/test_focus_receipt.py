"""The game receipt (design row D2): the moment rules, the receipt, then `GET /focus/receipt`."""

from datetime import UTC, datetime, timedelta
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
