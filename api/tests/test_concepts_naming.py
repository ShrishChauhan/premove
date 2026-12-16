"""Name the idea after a solve (design row D21): arm, asked card, look-alikes, copy. Pure."""

from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest

from premove.concepts.match import CARD_KEYS, THEME_CARDS
from premove.concepts.naming import (
    FOUND,
    LOOK_ALIKES,
    NEEDS,
    TARGET_ORDER,
    TRIAL_DAYS,
    held_back,
    in_trial,
    name_arm,
    name_choices,
    name_props,
    name_target,
    tell_apart,
)
from premove.sessions.how_sure import how_sure_arm

USER = UUID("0193f0a0-0000-7000-8000-000000000001")
ITEM = UUID("0193f0a0-0000-7000-8000-0000000000aa")
DAY = date(2026, 12, 16)
TACTICS = set(THEME_CARDS.values())

# Arm


def test_the_arm_is_stable_for_one_user() -> None:
    assert {name_arm(USER) for _ in range(5)} == {name_arm(USER)}


def test_both_arms_occur_near_half_each_over_200_users() -> None:
    arms = [name_arm(uuid4()) for _ in range(200)]
    assert 70 <= arms.count("name") <= 130
    assert set(arms) == {"name", "plain"}


def test_the_salt_keeps_the_arm_apart_from_the_how_sure_arm() -> None:
    users = [uuid4() for _ in range(200)]
    assert not all((name_arm(u) == "name") == (how_sure_arm(u) == "sure") for u in users)


def test_the_trial_runs_21_local_days_from_the_first_event() -> None:
    assert TRIAL_DAYS == 21
    assert in_trial(None, DAY)
    assert in_trial(DAY, DAY + timedelta(days=20))
    assert not in_trial(DAY, DAY + timedelta(days=21))


# Asked card


def test_only_tactics_cards_can_be_asked() -> None:
    assert set(TARGET_ORDER) == TACTICS
    assert name_target(["open-center", "slow-down-critical"]) is None
    assert name_target([]) is None


def test_a_specific_pattern_is_asked_before_a_broad_one() -> None:
    assert name_target(["mate-in-1", "back-rank-mate"]) == "back-rank-mate"
    assert name_target(["fork", "hanging-piece"]) == "fork"
    assert name_target(["discovered-attack", "double-check"]) == "double-check"
    assert name_target(["open-center", "pin"]) == "pin"


# Look-alikes


def test_every_tactics_card_has_three_look_alikes_from_the_tactics_cards() -> None:
    assert set(LOOK_ALIKES) == TACTICS
    for key, alikes in LOOK_ALIKES.items():
        assert len(alikes) == 3
        assert len(set(alikes)) == 3
        assert key not in alikes
        assert set(alikes) <= TACTICS


def test_the_choices_hold_the_target_and_its_first_two_look_alikes() -> None:
    choices = name_choices(ITEM, ["fork"])
    assert choices is not None
    assert sorted(choices) == sorted(["fork", *LOOK_ALIKES["fork"][:2]])


def test_a_card_the_detector_also_found_is_never_a_wrong_chip() -> None:
    keys = ["mate-in-1", "back-rank-mate"]
    choices = name_choices(ITEM, keys)
    assert choices is not None
    assert "mate-in-1" not in choices
    assert sorted(choices) == sorted(["back-rank-mate", "mate-in-2", "double-check"])


def test_the_tactics_order_fills_in_when_look_alikes_run_out() -> None:
    keys = ["fork", "skewer", "discovered-attack", "pin"]
    choices = name_choices(ITEM, keys)
    assert choices is not None
    assert len(set(choices)) == 3
    assert choices.count("skewer") == 1
    assert not set(choices) & {"fork", "discovered-attack", "pin"}


def test_no_choices_without_an_asked_card() -> None:
    assert name_choices(ITEM, ["open-center"]) is None


def test_the_chip_order_is_stable_and_not_always_target_first() -> None:
    first = name_choices(ITEM, ["fork"])
    assert first == name_choices(ITEM, ["fork"])
    leads = {(name_choices(uuid4(), ["fork"]) or [""])[0] for _ in range(60)}
    assert len(leads) == 3


# Tell-apart line


@pytest.mark.parametrize("key", sorted(TACTICS))
def test_every_tactics_card_has_a_found_and_a_needs_sentence(key: str) -> None:
    for sentence in (FOUND[key], NEEDS[key]):
        assert sentence.endswith(".")
        assert ";" not in sentence
        assert "—" not in sentence
        assert len(sentence.split()) <= 25


def test_the_line_states_the_found_rule_then_what_each_wrong_chip_needs() -> None:
    choices = ["pin", "fork", "skewer"]
    line = tell_apart("fork", choices)
    assert line == f"{FOUND['fork']} {NEEDS['pin']} {NEEDS['skewer']}"


def test_the_line_names_no_card_outside_the_choices() -> None:
    line = tell_apart("fork", ["fork", "skewer", "pin"])
    for key in CARD_KEYS:
        if key not in {"fork", "skewer", "pin"} and key in NEEDS:
            assert NEEDS[key] not in line


# Met rule


def test_the_name_arm_holds_back_the_asked_card() -> None:
    assert held_back("name", ["mate-in-1", "back-rank-mate"]) == "back-rank-mate"


def test_the_plain_arm_holds_back_nothing() -> None:
    assert held_back("plain", ["fork"]) is None
    assert held_back(None, ["fork"]) is None


def test_nothing_is_held_back_without_an_asked_card() -> None:
    assert held_back("name", ["open-center"]) is None


# Props


def test_the_props_name_ids_day_arm_and_card() -> None:
    session = UUID(int=1)
    assert name_props("name", session, ITEM, DAY, "fork") == {
        "session_id": str(session),
        "item_id": str(ITEM),
        "day": "2026-12-16",
        "arm": "name",
        "concept_key": "fork",
    }
