"""Seams on old games (design row D22): the arm, the trial and the repair matching rule.

Every moment is built from a real position through `focus.receipt.moment`, so a seam can
only join certified receipts.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from test_focus_receipt import BLACK_THREAT, QUIET, THREAT, move

from premove.concepts.naming import name_arm
from premove.focus.receipt import Moment, ReceiptMove, moment
from premove.games.seams import (
    TRIAL_DAYS,
    in_trial,
    match_repairs,
    seam_arm,
    seams_shown,
)
from premove_chess import ErrorClass

OLD = datetime(2026, 11, 1, 18, tzinfo=UTC)
FIRST_SESSION = datetime(2026, 12, 1, 9, tzinfo=UTC)
NEW = datetime(2026, 12, 10, 18, tzinfo=UTC)

# White to move. A pawn on b4 attacks the bishop on a3. Bb2 is safe.
BISHOP_THREAT = "4k3/8/8/8/1p6/B7/8/4K3 w - -"
# White to move. The rook on a1 is safe. Ra5 lands on the b6 pawn's attack.
ROOK_QUIET = "4k3/8/1p6/8/8/8/8/R3K3 w - -"
# White to move. Nxe5 dxe5 trades knights (D2c table): no moment.
TRADE = "4k3/8/3p4/4n3/8/5N2/8/4K3 w - -"


def certified(
    epd: str,
    uci: str,
    error: ErrorClass = "good",
    *,
    played_at: datetime = NEW,
    game_id: UUID | None = None,
    ply: int = 27,
) -> Moment:
    found = moment(move(epd, uci, error, played_at=played_at, game_id=game_id, ply=ply))
    assert found is not None
    return found


def crack(played_at: datetime = OLD, game_id: UUID | None = None, ply: int = 27) -> Moment:
    """A Not yet knight: Ng5 walks onto the h6 pawn's attack in a mistake."""
    return certified(QUIET, "f3g5", "mistake", played_at=played_at, game_id=game_id, ply=ply)


def mend(played_at: datetime = NEW, game_id: UUID | None = None, ply: int = 27) -> Moment:
    """A Held knight: the threatened knight on f3 steps to d4."""
    return certified(THREAT, "f3d4", played_at=played_at, game_id=game_id, ply=ply)


def rated(*found: Moment) -> set[UUID]:
    return {f.move.game_id for f in found}


# The arm and the trial


def test_the_arm_is_stable_per_user() -> None:
    user = uuid4()
    assert seam_arm(user) == seam_arm(user)


def test_the_arms_split_near_half() -> None:
    arms = [seam_arm(uuid4()) for _ in range(200)]
    assert 70 <= arms.count("seams") <= 130


def test_the_arm_is_salted_apart_from_d21() -> None:
    users = [uuid4() for _ in range(50)]
    same = [(seam_arm(u) == "seams") == (name_arm(u) == "name") for u in users]
    assert not all(same)
    assert any(same)


def test_the_trial_lasts_four_weeks() -> None:
    first = date(2026, 12, 1)
    assert TRIAL_DAYS == 28
    assert in_trial(None, first)
    assert in_trial(first, first + timedelta(days=27))
    assert not in_trial(first, first + timedelta(days=28))


def test_the_plain_arm_sees_seams_only_after_the_trial() -> None:
    first = date(2026, 12, 1)
    inside, after = first + timedelta(days=3), first + timedelta(days=28)
    assert seams_shown("seams", first, inside)
    assert seams_shown("seams", first, after)
    assert not seams_shown("plain", first, inside)
    assert not seams_shown("plain", None, first)
    assert seams_shown("plain", first, after)


# The matching rule


def test_a_later_rated_held_of_the_same_piece_mends_a_not_yet() -> None:
    old, new = crack(), mend()

    repairs = match_repairs([old], [new], rated(new), FIRST_SESSION)

    assert [(r.missed, r.held) for r in repairs] == [(old, new)]
    assert repairs[0].piece == "knight"


def test_a_held_of_another_piece_does_not_mend() -> None:
    bishop = certified(BISHOP_THREAT, "a3b2")
    assert bishop.piece == "bishop"

    assert match_repairs([crack()], [bishop], rated(bishop), FIRST_SESSION) == []


def test_a_held_before_the_not_yet_does_not_mend() -> None:
    late = crack(played_at=NEW + timedelta(days=1))
    new = mend()

    assert match_repairs([late], [new], rated(new), FIRST_SESSION) == []


def test_a_held_in_the_same_game_does_not_mend() -> None:
    game = uuid4()
    old = crack(played_at=NEW, game_id=game, ply=21)
    new = mend(played_at=NEW, game_id=game, ply=27)

    assert match_repairs([old], [new], rated(new), FIRST_SESSION) == []


def test_a_casual_held_does_not_mend() -> None:
    assert match_repairs([crack()], [mend()], set(), FIRST_SESSION) == []


def test_a_held_before_the_first_completed_session_does_not_mend() -> None:
    early = mend(played_at=FIRST_SESSION - timedelta(hours=1))

    assert match_repairs([crack()], [early], rated(early), FIRST_SESSION) == []


def test_no_completed_session_means_no_seam() -> None:
    new = mend()

    assert match_repairs([crack()], [new], rated(new), None) == []


def test_a_casual_not_yet_can_be_mended() -> None:
    # Only the newer game must be rated. The old game's flag is never read.
    old, new = crack(), mend()

    assert len(match_repairs([old], [new], rated(new), FIRST_SESSION)) == 1


def test_one_held_mends_only_the_oldest_not_yet() -> None:
    oldest = crack(played_at=OLD - timedelta(days=5))
    old = crack()
    new = mend()

    repairs = match_repairs([old, oldest], [new], rated(new), FIRST_SESSION)

    assert [(r.missed, r.held) for r in repairs] == [(oldest, new)]


def test_two_helds_mend_two_not_yets_oldest_first() -> None:
    first, second = crack(played_at=OLD - timedelta(days=5)), crack()
    early, late = mend(played_at=NEW), mend(played_at=NEW + timedelta(days=2))

    repairs = match_repairs([second, first], [late, early], rated(early, late), FIRST_SESSION)

    assert [(r.missed, r.held) for r in repairs] == [(first, early), (second, late)]


def test_stored_moments_are_not_paired_again() -> None:
    first, second = crack(played_at=OLD - timedelta(days=5)), crack()
    new = mend()
    taken = {(first.move.game_id, first.move.ply)}

    repairs = match_repairs([first, second], [new], rated(new), FIRST_SESSION, taken)

    assert [(r.missed, r.held) for r in repairs] == [(second, new)]


def test_a_stored_held_does_not_mend_again() -> None:
    new = mend()
    taken = {(new.move.game_id, new.move.ply)}

    assert match_repairs([crack()], [new], rated(new), FIRST_SESSION, taken) == []


def test_the_side_of_the_board_does_not_matter_only_the_owner() -> None:
    # A black held knight mends a white Not yet knight: both are the owner's moves.
    black = certified(BLACK_THREAT, "f6d5", ply=28)

    assert len(match_repairs([crack()], [black], rated(black), FIRST_SESSION)) == 1


# Certified receipts only


def test_outcomes_must_match_their_role() -> None:
    # A Held moment passed as a crack and a Not yet passed as a mend never pair.
    held, missed = mend(played_at=OLD), crack(played_at=NEW)

    assert match_repairs([held], [missed], rated(held, missed), FIRST_SESSION) == []


def test_a_rook_not_yet_needs_a_rook_held() -> None:
    rook = certified(ROOK_QUIET, "a1a5", "blunder", played_at=OLD)
    assert (rook.outcome, rook.piece) == ("missed", "rook")

    new = mend()
    assert match_repairs([rook], [new], rated(new), FIRST_SESSION) == []


def test_moves_moment_does_not_certify_give_no_seam() -> None:
    # A trade and a quiet good move are no moments, so nothing can be paired.
    uncertified: list[ReceiptMove] = [
        move(TRADE, "f3e5", "mistake", played_at=OLD),
        move(QUIET, "e1d1", "good", played_at=NEW),
    ]

    assert [moment(m) for m in uncertified] == [None, None]
