"""Ghost of your past move (design row D11): the arm, the ghost rule and the props. Pure."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from premove.sessions.ghost import ghost_arm, ghost_props, has_ghost, with_ghosts
from premove.sessions.punish import punish_arm
from premove.sessions.schemas import GhostMove, TodayItem, TodaySession

USER = UUID("0193f0a0-0000-7000-8000-000000000001")
PLAYED_AT = datetime(2026, 12, 2, 18, 30, tzinfo=UTC)


def item(source: str, ghost: GhostMove | None = None) -> TodayItem:
    return TodayItem.model_validate(
        {
            "item_id": uuid4(),
            "role": "core",
            "kind": "better_move" if source == "user_game" else "puzzle",
            "source": source,
            "epd": "8/8/8/8/8/8/8/K6k w - -",
            "solution_uci": ["a1a2"],
            "themes": [],
            "rating": 1500 if source == "lichess_puzzle" else None,
            "ghost": ghost,
        }
    )


# ghost_arm


def test_the_arm_is_stable_for_one_user_and_item() -> None:
    item_id = uuid4()

    assert {ghost_arm(USER, item_id) for _ in range(5)} == {ghost_arm(USER, item_id)}


def test_both_arms_occur_near_half_each_over_200_items() -> None:
    arms = [ghost_arm(USER, uuid4()) for _ in range(200)]

    assert set(arms) == {"ghost", "none"}
    assert 70 <= arms.count("ghost") <= 130


def test_the_arm_salt_differs_from_d3() -> None:
    # Same user and items: a shared salt would pair ghost with predict on every item.
    pairs = {(ghost_arm(USER, i), punish_arm(USER, i)) for i in (uuid4() for _ in range(100))}

    assert len(pairs) == 4


def test_the_arm_is_fixed_across_processes() -> None:
    # SHA-256 of "d11/<user>/<item>". An even first byte means ghost.
    assert ghost_arm(USER, UUID("0193f0a0-0000-7000-8000-0000000000aa")) == "none"
    assert ghost_arm(USER, UUID("0193f0a0-0000-7000-8000-0000000000bb")) == "ghost"


# has_ghost


def test_an_own_game_item_with_another_game_move_has_a_ghost() -> None:
    assert has_ghost("user_game", "e2e4", ["d2d4"])


def test_a_game_move_equal_to_the_solution_has_no_ghost() -> None:
    # Which-blunder items and good warm-up moves ask for the game move itself.
    assert not has_ghost("user_game", "e2e4", ["e2e4"])


def test_a_puzzle_or_a_missing_move_has_no_ghost() -> None:
    assert not has_ghost("lichess_puzzle", "e2e4", ["d2d4"])
    assert not has_ghost("user_game", None, ["d2d4"])


# with_ghosts


def test_with_ghosts_keeps_the_ghost_arm_and_clears_the_none_arm() -> None:
    ghost = GhostMove(uci="a1b1", played_at=PLAYED_AT)
    own = [item("user_game", ghost) for _ in range(20)]
    puzzle = item("lichess_puzzle")
    session = TodaySession(
        day=date(2026, 12, 16), session_id=uuid4(), status="scheduled", items=[*own, puzzle]
    )

    shown = with_ghosts(session, USER)

    expected = [ghost if ghost_arm(USER, i.item_id) == "ghost" else None for i in own]
    assert [i.ghost for i in shown.items] == [*expected, None]
    assert all(i.ghost == ghost for i in session.items[:-1])


# ghost_props


def test_props_name_the_session_item_and_arm() -> None:
    session_id, item_id = uuid4(), uuid4()

    assert ghost_props("none", session_id, item_id) == {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "arm": "none",
    }
