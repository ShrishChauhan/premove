"""The D7 hold draw and reminder copy. Pure, no database."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from premove.focus.receipt import Moment, Outcome, Receipt, ReceiptMove
from premove.push.reminder import (
    FRESH,
    PLAIN,
    SEND_SHARE,
    cue_arm,
    reminder_message,
)

USER = UUID("0190a000-0000-7000-8000-000000000001")
DAY = date(2026, 12, 16)
CUE = datetime(2026, 12, 16, 14, tzinfo=UTC)


def receipt(outcome: Outcome, played_at: datetime) -> Receipt:
    move = ReceiptMove(
        game_id=uuid4(),
        played_at=played_at,
        speed="blitz",
        ply=45,
        epd="8/8/8/8/8/8/8/8 w - -",
        move_uci="g1f3",
        error="good",
    )
    shown = Moment(
        move=move,
        outcome=outcome,
        piece="knight",
        square="f3",
        san="Nf3",
        fen_after="8/8/8/8/8/8/8/8 b - - 0 1",
        color="white",
        move_number=23,
    )
    return Receipt(shown=shown, games=1, came_up=1, held=int(outcome == "held"))


# The draw


def test_the_draw_is_seeded_by_the_user_day() -> None:
    assert cue_arm(USER, DAY) == cue_arm(USER, DAY)
    assert {cue_arm(USER, DAY + timedelta(days=n)) for n in range(30)} == {"send", "hold"}


def test_the_draw_sends_about_70_percent() -> None:
    draws = [cue_arm(UUID(int=n), DAY) for n in range(2000)]

    share = draws.count("send") / len(draws)

    assert SEND_SHARE == 0.7
    assert 0.66 < share < 0.74


def test_the_draw_matches_fixed_seed_values() -> None:
    # The first 8 bytes of sha256("d7/<user>/<day>") over 2^64, compared with 0.7.
    days = [DAY + timedelta(days=n) for n in range(6)]

    assert [cue_arm(USER, day) for day in days] == ["hold", "send", "send", "send", "hold", "send"]


# The message


def test_no_receipt_gives_the_plain_reminder() -> None:
    message = reminder_message(None, CUE)

    assert message == PLAIN
    assert message.kind == "plain"
    assert message.body == "Today's session is ready"
    assert message.url == "/session"


def test_a_fresh_held_moment_is_named() -> None:
    message = reminder_message(receipt("held", CUE - timedelta(hours=3)), CUE)

    assert message.kind == "held"
    assert message.body == (
        "Move 23 of a recent game: your knight on f3 was under attack"
        " and you kept it safe. Want to look at it?"
    )
    assert message.url == "/"


def test_a_fresh_not_yet_moment_is_an_offer() -> None:
    message = reminder_message(receipt("missed", CUE - timedelta(hours=3)), CUE)

    assert message.kind == "missed"
    assert message.body == (
        "Move 23 of a recent game has a moment with your knight on f3. Want to look at it?"
    )
    assert message.url == "/"


@pytest.mark.parametrize(
    ("age", "kind"), [(FRESH, "held"), (FRESH + timedelta(seconds=1), "plain")]
)
def test_fresh_means_played_within_48_hours_of_the_cue(age: timedelta, kind: str) -> None:
    assert FRESH == timedelta(hours=48)
    assert reminder_message(receipt("held", CUE - age), CUE).kind == kind


@pytest.mark.parametrize("outcome", ["held", "missed"])
def test_no_copy_implies_a_deficit(outcome: Outcome) -> None:
    body = reminder_message(receipt(outcome, CUE), CUE).body.lower()

    for word in ("miss", "mistake", "blunder", "lost", "loose", "error", "wrong", "fail"):
        assert word not in body
    assert body.endswith("want to look at it?")
