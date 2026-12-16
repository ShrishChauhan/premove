"""How sure? (design row D20): the arm, the trial window and the event props. Pure."""

from datetime import date, timedelta
from uuid import UUID, uuid4

from premove.sessions.end_card import end_card_arm
from premove.sessions.how_sure import TRIAL_DAYS, how_sure_arm, how_sure_props, in_trial

USER = UUID("0193f0a0-0000-7000-8000-000000000001")
DAY = date(2026, 12, 16)


def test_the_arm_is_stable_for_one_user() -> None:
    assert {how_sure_arm(USER) for _ in range(5)} == {how_sure_arm(USER)}


def test_both_arms_occur_near_half_each_over_200_users() -> None:
    arms = [how_sure_arm(uuid4()) for _ in range(200)]
    assert 70 <= arms.count("sure") <= 130
    assert set(arms) == {"sure", "plain"}


def test_the_salt_keeps_the_arm_apart_from_the_end_card_arm() -> None:
    users = [uuid4() for _ in range(200)]
    same = [(how_sure_arm(u) == "sure") == (end_card_arm(u) == "card") for u in users]
    assert not all(same)


def test_the_trial_starts_with_no_event_yet() -> None:
    assert in_trial(None, DAY)


def test_the_trial_runs_21_local_days_from_the_first_event() -> None:
    assert TRIAL_DAYS == 21
    assert in_trial(DAY, DAY)
    assert in_trial(DAY, DAY + timedelta(days=20))
    assert not in_trial(DAY, DAY + timedelta(days=21))


def test_the_props_name_ids_day_arm_and_confidence() -> None:
    session, item = UUID(int=1), UUID(int=2)
    assert how_sure_props("sure", session, item, DAY, "guess") == {
        "session_id": str(session),
        "item_id": str(item),
        "day": "2026-12-16",
        "arm": "sure",
        "confidence": "guess",
    }


def test_the_plain_arm_logs_no_confidence() -> None:
    props = how_sure_props("plain", UUID(int=1), UUID(int=2), DAY, "sure")
    assert props["confidence"] is None


def test_an_untouched_toggle_in_the_sure_arm_logs_no_confidence() -> None:
    props = how_sure_props("sure", UUID(int=1), UUID(int=2), DAY, None)
    assert (props["arm"], props["confidence"]) == ("sure", None)
