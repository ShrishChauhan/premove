"""Find the punishment first (design row D3): the arm per item and the logged props. Pure."""

from datetime import date
from uuid import UUID, uuid4

from premove.sessions.punish import punish_arm, punish_props, with_arms
from premove.sessions.schemas import TodayItem, TodaySession

USER = UUID("0193f0a0-0000-7000-8000-000000000001")


def item(source: str, kind: str) -> TodayItem:
    return TodayItem.model_validate(
        {
            "item_id": uuid4(),
            "role": "core",
            "kind": kind,
            "source": source,
            "epd": "8/8/8/8/8/8/8/K6k w - -",
            "solution_uci": ["a1a2"],
            "themes": [],
            "rating": 1500 if source == "lichess_puzzle" else None,
        }
    )


# punish_arm


def test_the_arm_is_stable_for_one_user_and_item() -> None:
    item_id = uuid4()

    assert {punish_arm(USER, item_id) for _ in range(5)} == {punish_arm(USER, item_id)}


def test_the_arm_is_a_known_name() -> None:
    assert punish_arm(USER, uuid4()) in {"predict", "show"}


def test_both_arms_occur_near_half_each_over_200_items() -> None:
    arms = [punish_arm(USER, uuid4()) for _ in range(200)]

    assert 70 <= arms.count("predict") <= 130


def test_the_same_item_can_get_another_arm_for_another_user() -> None:
    item_id = uuid4()
    arms = {punish_arm(uuid4(), item_id) for _ in range(50)}

    assert arms == {"predict", "show"}


def test_the_arm_is_fixed_across_processes() -> None:
    # SHA-256 of "d3/<user>/<item>": first bytes 155 and 152. An even byte means predict.
    assert punish_arm(USER, UUID("0193f0a0-0000-7000-8000-0000000000aa")) == "show"
    assert punish_arm(USER, UUID("0193f0a0-0000-7000-8000-0000000000bb")) == "predict"


# with_arms


def test_with_arms_sets_own_game_items_only() -> None:
    own = item("user_game", "better_move")
    blunder = item("user_game", "which_blunder")
    puzzle = item("lichess_puzzle", "puzzle")
    session = TodaySession(
        day=date(2026, 12, 16),
        session_id=uuid4(),
        status="scheduled",
        items=[own, blunder, puzzle],
    )

    armed = with_arms(session, USER)

    assert [i.punish_arm for i in armed.items] == [
        punish_arm(USER, own.item_id),
        punish_arm(USER, blunder.item_id),
        None,
    ]
    assert session.items[0].punish_arm is None


# punish_props


def test_props_keep_found_in_the_predict_arm() -> None:
    session_id, item_id = uuid4(), uuid4()

    props = punish_props("predict", session_id, item_id, refutations=2, found=1)

    assert props == {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "arm": "predict",
        "refutations": 2,
        "found": 1,
    }


def test_props_store_found_zero_in_the_show_arm() -> None:
    props = punish_props("show", uuid4(), uuid4(), refutations=2, found=2)

    assert props["found"] == 0
