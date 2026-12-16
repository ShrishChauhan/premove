"""Watch the first one (design row D23): the arm, the band, the example pick. Pure."""

from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from premove.concepts.match import THEME_CARDS
from premove.concepts.naming import FOUND, name_arm
from premove.concepts.worked import (
    BASIC_ABOVE,
    FOLLOW_DAYS,
    TRIAL_DAYS,
    follows,
    in_trial,
    mode_of,
    with_worked,
    worked_arm,
    worked_pick,
)
from premove.sessions.schemas import AttemptBody, StoredKind, TodayItem, TodaySession

USER = UUID("0193f0a0-0000-7000-8000-000000000001")
DAY = date(2026, 12, 16)
TACTICS = set(THEME_CARDS.values())


def item(keys: list[str], kind: StoredKind = "puzzle") -> TodayItem:
    """A core item with these cards."""
    return TodayItem(
        item_id=uuid4(),
        role="core",
        kind=kind,
        source="lichess_puzzle",
        epd="8/8/8/8/8/8/8/K6k w - -",
        solution_uci=["a1a2"],
        themes=[],
        rating=1500,
        concepts=keys,
    )


# Arm


def test_the_arm_is_stable_for_one_user_and_card() -> None:
    assert {worked_arm(USER, "fork") for _ in range(5)} == {worked_arm(USER, "fork")}


def test_both_arms_occur_near_half_each_over_200_pairs() -> None:
    arms = [worked_arm(uuid4(), "fork") for _ in range(200)]
    assert 70 <= arms.count("example") <= 130


def test_one_user_holds_both_arms_across_cards() -> None:
    users = [uuid4() for _ in range(20)]
    assert any(len({worked_arm(u, key) for key in TACTICS}) == 2 for u in users)


def test_the_salt_keeps_the_arm_apart_from_the_name_arm() -> None:
    users = [uuid4() for _ in range(200)]
    assert not all((worked_arm(u, "pin") == "example") == (name_arm(u) == "name") for u in users)


def test_the_trial_runs_21_days_and_a_card_is_followed_14() -> None:
    assert (TRIAL_DAYS, FOLLOW_DAYS) == (21, 14)
    assert in_trial(None, DAY)
    assert in_trial(DAY, DAY + timedelta(days=20))
    assert not in_trial(DAY, DAY + timedelta(days=21))
    assert follows(DAY, DAY + timedelta(days=13))
    assert not follows(DAY, DAY + timedelta(days=14))


def test_only_the_example_arm_keeps_the_sent_mode() -> None:
    assert mode_of("example", "watched") == "watched"
    assert mode_of("example", "known") == "known"
    assert mode_of("example", None) == "played"
    assert mode_of("plain", "watched") == "played"


# Band


def test_every_tactics_card_has_a_band_from_the_curriculum_range() -> None:
    assert set(BASIC_ABOVE) == TACTICS
    assert set(BASIC_ABOVE.values()) == {1200, 1500, 1800}
    assert BASIC_ABOVE["mate-in-1"] < BASIC_ABOVE["fork"] < BASIC_ABOVE["skewer"]


# Pick


def test_the_first_item_of_each_new_card_is_picked() -> None:
    first, second, other = item(["fork"]), item(["fork"]), item(["pin"])
    picks = worked_pick([first, second, other], met=set(), started=set(), rating=None)
    assert picks == {first.item_id: "fork", other.item_id: "pin"}


def test_the_asked_card_follows_the_naming_order() -> None:
    mate = item(["mate-in-1", "back-rank-mate"])
    assert worked_pick([mate], set(), set(), None) == {mate.item_id: "back-rank-mate"}


def test_a_met_or_started_card_gets_no_example() -> None:
    items = [item(["fork"]), item(["pin"])]
    assert worked_pick(items, met={"fork"}, started={"pin"}, rating=None) == {}


def test_only_items_with_a_line_to_play_are_picked() -> None:
    items = [item(["fork"], "which_blunder"), item(["fork"], "anything_here")]
    assert worked_pick(items, set(), set(), None) == {}
    assert len(worked_pick([item(["fork"], "better_move")], set(), set(), None)) == 1


def test_an_item_without_a_tactics_card_is_never_picked() -> None:
    assert worked_pick([item(["open-center"]), item([])], set(), set(), None) == {}


def test_a_rating_above_the_band_skips_the_example() -> None:
    fork, skewer = item(["fork"]), item(["skewer"])
    assert worked_pick([fork, skewer], set(), set(), 1600) == {skewer.item_id: "skewer"}
    assert len(worked_pick([fork], set(), set(), 1500)) == 1
    assert worked_pick([skewer], set(), set(), 1801) == {}


# Session


def test_only_example_arm_picks_carry_the_detector_line() -> None:
    items = [item([key]) for key in sorted(TACTICS)]
    session = TodaySession(day=DAY, session_id=uuid4(), status="started", items=items)
    picks = worked_pick(items, set(), set(), None)
    shown = with_worked(session, USER, picks)
    for before, after in zip(items, shown.items, strict=True):
        key = before.concepts[0]
        if worked_arm(USER, key) == "example":
            assert after.worked is not None
            assert (after.worked.concept_key, after.worked.idea) == (key, FOUND[key])
        else:
            assert after.worked is None


# Attempt body


def test_a_watched_attempt_must_be_a_skip_with_no_hint() -> None:
    base = {"item_id": uuid4(), "hints_used": 0, "time_ms": 1000}
    AttemptBody.model_validate({**base, "correct": False, "skipped": True, "worked": "watched"})
    AttemptBody.model_validate({**base, "correct": True, "worked": "known"})
    with pytest.raises(ValidationError):
        AttemptBody.model_validate({**base, "correct": False, "worked": "watched"})
    with pytest.raises(ValidationError):
        AttemptBody.model_validate(
            {**base, "hints_used": 1, "correct": False, "skipped": True, "worked": "watched"}
        )
