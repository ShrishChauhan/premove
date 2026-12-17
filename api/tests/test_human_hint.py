"""Human-optimal hint (row G12): the arm per item, the rating, the props and the body. Pure."""

import hashlib
from datetime import date
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from premove.sessions.human_hint import hint_arm, hint_props, needs_rating, with_hint
from premove.sessions.schemas import AttemptBody, TodayItem, TodaySession
from premove.sessions.why_check import why_arm

USER = UUID("0193f0a0-0000-7000-8000-000000000001")


def item(kind: str, item_id: UUID | None = None) -> TodayItem:
    return TodayItem.model_validate(
        {
            "item_id": item_id or uuid4(),
            "role": "core",
            "kind": kind,
            "source": "lichess_puzzle" if kind == "puzzle" else "user_game",
            "epd": "8/8/8/8/8/8/8/K6k w - -",
            "solution_uci": ["a1a2"],
            "themes": [],
            "rating": 1500 if kind == "puzzle" else None,
        }
    )


def session(*items: TodayItem) -> TodaySession:
    return TodaySession(
        day=date(2026, 12, 17), session_id=uuid4(), status="scheduled", items=list(items)
    )


def item_in(arm: str) -> TodayItem:
    """An own-game item whose arm for USER is `arm`."""
    while True:
        found = item("better_move")
        if hint_arm(USER, found.item_id) == arm:
            return found


# hint_arm


def test_the_arm_is_stable_for_one_user_and_item() -> None:
    item_id = uuid4()

    assert {hint_arm(USER, item_id) for _ in range(5)} == {hint_arm(USER, item_id)}


def test_both_arms_occur_near_half_each_over_200_items() -> None:
    arms = [hint_arm(USER, uuid4()) for _ in range(200)]

    assert 70 <= arms.count("human") <= 130


def test_the_arm_follows_the_first_byte_of_the_g12_digest() -> None:
    for _ in range(20):
        item_id = uuid4()
        byte = hashlib.sha256(f"g12/{USER}/{item_id}".encode()).digest()[0]
        assert hint_arm(USER, item_id) == ("human" if byte % 2 == 0 else "engine")


def test_the_arm_is_salted_apart_from_g4() -> None:
    pairs = {(hint_arm(USER, i), why_arm(USER, i)) for i in (uuid4() for _ in range(50))}

    assert ("human", "off") in pairs
    assert ("engine", "on") in pairs


# with_hint


def test_only_own_game_moves_get_an_arm() -> None:
    kinds = ["better_move", "conversion", "anything_here", "puzzle", "which_blunder"]
    items = with_hint(session(*[item(k) for k in kinds]), USER, 1500.0).items

    assert [i.hint_arm is not None for i in items] == [True, True, True, False, False]


def test_human_items_carry_the_rounded_rating_and_engine_items_none() -> None:
    human, engine = item_in("human"), item_in("engine")
    items = with_hint(session(human, engine), USER, 1349.6).items

    assert [(i.hint_arm, i.hint_elo) for i in items] == [("human", 1350), ("engine", None)]


def test_no_rating_leaves_the_elo_empty() -> None:
    (found,) = with_hint(session(item_in("human")), USER, None).items

    assert (found.hint_arm, found.hint_elo) == ("human", None)


def test_the_rating_is_read_only_with_a_human_item() -> None:
    assert needs_rating(session(item_in("human"), item("puzzle")), USER)
    assert not needs_rating(session(item_in("engine"), item("puzzle")), USER)
    assert not needs_rating(session(item("which_blunder")), USER)


# The attempt body and the props


def body(**fields: Any) -> AttemptBody:
    base = {"item_id": uuid4(), "correct": False, "hints_used": 1, "time_ms": 1}
    return AttemptBody.model_validate(base | fields)


@pytest.mark.parametrize(
    ("hints", "sent"),
    [
        (0, {"source": None, "fallback": None}),
        (2, {"source": "human", "fallback": None}),
        (1, {"source": "engine", "fallback": "slow"}),
        (3, {"source": "engine", "fallback": None}),
    ],
)
def test_a_consistent_hint_source_is_accepted(hints: int, sent: dict[str, Any]) -> None:
    assert body(hints_used=hints, human_hint=sent).human_hint is not None


@pytest.mark.parametrize(
    ("hints", "sent"),
    [
        (1, {"source": "human", "fallback": "gate"}),
        (1, {"source": None, "fallback": "off"}),
        (1, {"source": None, "fallback": None}),
        (0, {"source": "engine", "fallback": None}),
        (1, {"source": "engine", "fallback": "later"}),
    ],
)
def test_an_inconsistent_hint_source_is_rejected(hints: int, sent: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        body(hints_used=hints, human_hint=sent)


def test_the_props_carry_the_server_arm_and_the_browser_source() -> None:
    session_id = uuid4()
    sent = body(hints_used=2, skipped=True, human_hint={"source": "engine", "fallback": "gate"})

    assert hint_props("human", session_id, sent) == {
        "session_id": str(session_id),
        "item_id": str(sent.item_id),
        "arm": "human",
        "source": "engine",
        "fallback": "gate",
        "hints_used": 2,
        "skipped": True,
    }
