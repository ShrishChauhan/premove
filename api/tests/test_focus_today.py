"""Today's focus (design row D13): the pick, its reason, the other theme and the arm. Pure."""

from datetime import date, timedelta
from uuid import UUID, uuid4

from session_builders import row

from premove.focus import KindEvidence, evidence, evidence_text
from premove.focus.today import TRIAL_DAYS, TodayOffer, assign_arm, in_trial, today_offer


def entry(kind: str, misses: int, lost: float) -> KindEvidence:
    return KindEvidence(kind=kind, misses=misses, lost=lost)  # type: ignore[arg-type]


ENTRIES = [
    entry("conversion", 2, 30.0),
    entry("better_move", 4, 80.0),
    entry("which_blunder", 1, 90.0),
    entry("anything_here", 0, 0.0),
]

# today_offer


def test_the_pick_is_the_top_ranked_kind() -> None:
    offer = today_offer(ENTRIES, games=12)

    assert offer is not None
    assert offer.pick == "better_move"


def test_the_reason_is_the_evidence_sentence_of_the_pick() -> None:
    offer = today_offer(ENTRIES, games=12)

    assert offer is not None
    assert offer.reason == evidence_text("better_move", 4, 12)


def test_the_other_theme_may_sit_below_the_miss_floor() -> None:
    # which_blunder has 1 miss, too few to propose, but lost the most after the pick.
    offer = today_offer(ENTRIES, games=12)

    assert offer == TodayOffer(
        pick="better_move", other="which_blunder", reason=evidence_text("better_move", 4, 12)
    )


def test_the_other_theme_breaks_ties_by_round_order() -> None:
    entries = [
        entry("conversion", 3, 50.0),
        entry("better_move", 0, 0.0),
        entry("which_blunder", 0, 0.0),
        entry("anything_here", 0, 0.0),
    ]

    offer = today_offer(entries, games=3)

    assert offer is not None
    assert (offer.pick, offer.other) == ("conversion", "better_move")


def test_no_ranked_kind_gives_no_offer() -> None:
    entries = [entry(kind, 1, 40.0) for kind in ("conversion", "better_move")]

    assert today_offer(entries, games=5) is None


def test_no_moves_give_no_offer() -> None:
    assert today_offer(evidence([]), games=0) is None


def test_the_offer_reads_stored_moves() -> None:
    # Two missed forcing moves. No other kind has a miss, so round order names the other.
    moves = [row(ply=1), row(ply=3)]

    offer = today_offer(evidence(moves), games=1)

    assert offer == TodayOffer(
        pick="better_move", other="conversion", reason=evidence_text("better_move", 2, 1)
    )


# assign_arm


def test_the_arm_is_stable_for_a_user() -> None:
    user_id = UUID("01930000-0000-7000-8000-000000000001")

    assert {assign_arm(user_id) for _ in range(5)} == {assign_arm(user_id)}


def test_both_arms_occur_in_near_equal_shares() -> None:
    arms = [assign_arm(uuid4()) for _ in range(400)]

    assert set(arms) == {"choice", "assigned"}
    assert 140 <= arms.count("choice") <= 260


# in_trial


DAY = date(2026, 12, 15)


def test_a_user_with_no_offer_is_in_the_trial() -> None:
    assert in_trial(None, DAY)


def test_the_trial_holds_on_its_last_day() -> None:
    assert in_trial(DAY - timedelta(days=TRIAL_DAYS - 1), DAY)


def test_the_trial_ends_after_14_days() -> None:
    assert TRIAL_DAYS == 14
    assert not in_trial(DAY - timedelta(days=TRIAL_DAYS), DAY)
