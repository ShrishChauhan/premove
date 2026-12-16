"""Success target arms (row G8 part 2): the arm per user and the event props."""

import hashlib
from collections import Counter
from datetime import date
from uuid import UUID

import pytest

from premove.sessions.success_target import SUCCESS_TARGETS, success_props, success_target

USER = UUID("00000000-0000-0000-0000-000000000042")


def test_the_arms_are_70_80_and_90() -> None:
    assert SUCCESS_TARGETS == (0.70, 0.80, 0.90)


def test_the_arm_comes_from_sha256_of_g8_and_the_user() -> None:
    digest = hashlib.sha256(f"g8/{USER}".encode()).digest()
    assert success_target(USER) == SUCCESS_TARGETS[digest[0] % 3]


def test_the_arm_is_the_same_on_every_call() -> None:
    assert {success_target(USER) for _ in range(5)} == {success_target(USER)}


def test_users_spread_over_the_three_arms() -> None:
    counts = Counter(success_target(UUID(int=n)) for n in range(3000))
    assert set(counts) == set(SUCCESS_TARGETS)
    assert all(900 <= count <= 1100 for count in counts.values())


def test_props_hold_the_arm_the_chance_and_the_result() -> None:
    session_id, item_id = UUID(int=1), UUID(int=2)
    props = success_props(USER, session_id, item_id, date(2026, 12, 17), 0.81234567, True)
    assert props == {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "day": "2026-12-17",
        "arm": round(100 * success_target(USER)),
        "chance": pytest.approx(0.8123),
        "solved": True,
    }
