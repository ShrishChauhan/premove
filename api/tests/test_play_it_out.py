"""Play it out (row G16): the arm per slide item, the mark, the rating, the props and the body."""

import hashlib
from datetime import date
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from premove.sessions.human_hint import hint_arm
from premove.sessions.play_it_out import (
    mark_slides,
    needs_rating,
    play_arm,
    play_props,
    with_rating,
)
from premove.sessions.schemas import PlayItOutSent, PlayOut, TodayItem, TodaySession

USER = UUID("0193f0a0-0000-7000-8000-000000000001")


def item(role: str = "core", item_id: UUID | None = None) -> TodayItem:
    return TodayItem.model_validate(
        {
            "item_id": item_id or uuid4(),
            "role": role,
            "kind": "anything_here",
            "source": "user_game",
            "epd": "8/8/8/8/8/8/8/K6k w - -",
            "solution_uci": ["a1a2"],
            "themes": [],
            "rating": None,
        }
    )


def session(*items: TodayItem) -> TodaySession:
    return TodaySession(
        day=date(2026, 12, 18), session_id=uuid4(), status="scheduled", items=list(items)
    )


# play_arm


def test_the_arm_is_stable_and_follows_the_g16_digest() -> None:
    for _ in range(20):
        item_id = uuid4()
        byte = hashlib.sha256(f"g16/{USER}/{item_id}".encode()).digest()[0]
        expected = "play" if byte % 2 == 0 else "control"
        assert {play_arm(USER, item_id) for _ in range(3)} == {expected}


def test_both_arms_occur_near_half_each_over_200_items() -> None:
    arms = [play_arm(USER, uuid4()) for _ in range(200)]

    assert 70 <= arms.count("play") <= 130


def test_the_arm_is_salted_apart_from_g12() -> None:
    pairs = {(play_arm(USER, i), hint_arm(USER, i)) for i in (uuid4() for _ in range(50))}

    assert ("play", "engine") in pairs
    assert ("control", "human") in pairs


# mark_slides, needs_rating, with_rating


def test_only_the_slide_item_gets_an_arm() -> None:
    slide, other = item(), item()

    marked = mark_slides(session(slide, other), USER, {slide.item_id})

    assert marked.items[0].play_out == PlayOut(arm=play_arm(USER, slide.item_id))
    assert marked.items[1].play_out is None


def test_the_close_item_never_gets_an_arm() -> None:
    slide = item()
    close = item("close", slide.item_id)

    marked = mark_slides(session(slide, close), USER, {slide.item_id})

    assert marked.items[1].play_out is None


def test_a_rating_is_needed_only_with_a_slide_item() -> None:
    slide = item()

    assert not needs_rating(session(slide))
    assert needs_rating(mark_slides(session(slide), USER, {slide.item_id}))


def test_the_rating_rounds_onto_marked_items_only() -> None:
    slide, other = item(), item()
    marked = mark_slides(session(slide, other), USER, {slide.item_id})

    rated = with_rating(marked, 1512.6)

    assert rated.items[0].play_out is not None
    assert rated.items[0].play_out.elo == 1513
    assert rated.items[1].play_out is None
    assert with_rating(marked, None).items[0].play_out == marked.items[0].play_out


# The body and the props


def done(**overrides: Any) -> dict[str, Any]:
    return {
        "outcome": "done",
        "moves": 8,
        "start_win": 52.0,
        "end_win": 41.0,
        "best_win": 63.0,
    } | overrides


def test_a_done_step_carries_all_three_win_chances() -> None:
    assert PlayItOutSent.model_validate(done()).end_win == 41.0
    with pytest.raises(ValidationError):
        PlayItOutSent.model_validate(done(best_win=None))


def test_other_outcomes_carry_no_win_chance() -> None:
    assert PlayItOutSent.model_validate({"outcome": "gate"}).moves == 0
    with pytest.raises(ValidationError):
        PlayItOutSent.model_validate({"outcome": "failed", "end_win": 40.0})


@pytest.mark.parametrize("field", ["moves", "end_win"])
def test_bounds_hold(field: str) -> None:
    with pytest.raises(ValidationError):
        PlayItOutSent.model_validate(done(**{field: 101}))
    with pytest.raises(ValidationError):
        PlayItOutSent.model_validate(done(**{field: -1}))


def test_the_props_take_the_server_arm_and_the_browser_report() -> None:
    session_id, item_id = uuid4(), uuid4()

    props = play_props("control", session_id, item_id, PlayItOutSent.model_validate(done()))

    assert props == {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "arm": "control",
        "outcome": "done",
        "moves": 8,
        "start_win": 52.0,
        "end_win": 41.0,
        "best_win": 63.0,
    }
