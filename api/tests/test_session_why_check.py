"""Why check before the answer (row G4): the arm per item and the stored values. Pure."""

import hashlib
from datetime import date
from uuid import UUID, uuid4

import pytest

from premove.sessions.punish import punish_arm
from premove.sessions.schemas import TodayItem, TodaySession, WhyArm, WhySent, WorkedExample
from premove.sessions.why_check import why_arm, why_values, with_why

USER = UUID("0193f0a0-0000-7000-8000-000000000001")


def item(kind: str, *, worked: bool = False) -> TodayItem:
    return TodayItem.model_validate(
        {
            "item_id": uuid4(),
            "role": "core",
            "kind": kind,
            "source": "lichess_puzzle" if kind == "puzzle" else "user_game",
            "epd": "8/8/8/8/8/8/8/K6k w - -",
            "solution_uci": ["a1a2"],
            "themes": [],
            "rating": 1500 if kind == "puzzle" else None,
            "worked": WorkedExample(concept_key="fork", idea="x") if worked else None,
        }
    )


# why_arm


def test_the_arm_is_stable_for_one_user_and_item() -> None:
    item_id = uuid4()

    assert {why_arm(USER, item_id) for _ in range(5)} == {why_arm(USER, item_id)}


def test_both_arms_occur_near_half_each_over_200_items() -> None:
    arms = [why_arm(USER, uuid4()) for _ in range(200)]

    assert 70 <= arms.count("on") <= 130


def test_the_arm_follows_the_first_byte_of_the_g4_digest() -> None:
    for _ in range(20):
        item_id = uuid4()
        byte = hashlib.sha256(f"g4/{USER}/{item_id}".encode()).digest()[0]
        assert why_arm(USER, item_id) == ("on" if byte % 2 == 0 else "off")


def test_the_arm_is_salted_apart_from_d3() -> None:
    pairs = {(why_arm(USER, i), punish_arm(USER, i)) for i in (uuid4() for _ in range(50))}

    assert ("on", "show") in pairs
    assert ("off", "predict") in pairs


# with_why


def test_every_kind_but_which_blunder_gets_an_arm() -> None:
    kinds = ["better_move", "conversion", "anything_here", "puzzle", "which_blunder"]
    session = TodaySession(
        day=date(2026, 12, 16),
        session_id=uuid4(),
        status="scheduled",
        items=[item(k) for k in kinds],
    )

    out = with_why(session, USER)

    for before, after in zip(session.items, out.items, strict=True):
        expected = None if before.kind == "which_blunder" else why_arm(USER, before.item_id)
        assert after.why_arm == expected


def test_a_worked_example_gets_no_arm() -> None:
    session = TodaySession(
        day=date(2026, 12, 16),
        session_id=uuid4(),
        status="scheduled",
        items=[item("puzzle", worked=True)],
    )

    assert with_why(session, USER).items[0].why_arm is None


# why_values


@pytest.mark.parametrize(
    ("arm", "sent", "expected"),
    [
        ("on", "right", ("on", True)),
        ("on", "wrong", ("on", False)),
        ("off", "unpicked", ("off", None)),
        # A pick that does not match the arm stores nothing.
        ("on", "unpicked", (None, None)),
        ("off", "right", (None, None)),
        ("off", "wrong", (None, None)),
        ("on", None, (None, None)),
        ("off", None, (None, None)),
    ],
)
def test_values_follow_the_arm_and_the_pick(
    arm: WhyArm, sent: WhySent | None, expected: tuple[WhyArm | None, bool | None]
) -> None:
    assert why_values(arm, sent, kind="puzzle", worked=None) == expected


def test_a_which_blunder_item_stores_nothing() -> None:
    assert why_values("on", "right", kind="which_blunder", worked=None) == (None, None)


def test_a_worked_item_stores_nothing() -> None:
    assert why_values("on", "right", kind="puzzle", worked="known") == (None, None)
    assert why_values("off", "unpicked", kind="puzzle", worked="watched") == (None, None)
