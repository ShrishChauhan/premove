"""End on a solve, tomorrow's question (design row D18): arm, trial, pick and question. Pure."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from session_builders import BLACK_CAPTURE, CAPTURE, CHECK, GAME_A, GAME_B, at, row

from premove.sessions.end_card import (
    RATING_SHARE,
    TRIAL_DAYS,
    asks_rating,
    end_card_arm,
    end_card_props,
    in_trial,
    question,
    rating_props,
    tomorrow_pick,
)
from premove_chess import Cp

USER = UUID("0193f0a0-0000-7000-8000-000000000001")
NOW = datetime(2026, 12, 16, 20, tzinfo=UTC)

# White to move, f3e5 captures. The conversion miss goes from +300 to +100.
CONVERSION = row(before=Cp(300), after=Cp(100), ply=9, played_at=at(60))
# A level game lost: 0 to -400 for White.
LEVEL_CONVERSION = row(before=Cp(0), after=Cp(-400), ply=9, played_at=at(60))
# White to move, f1b5 checks. A mistake, not a conversion miss.
BETTER = row(epd=CHECK, move="g1f3", best="f1b5", ply=7, played_at=at(60))
# Black to move, g8f6 is quiet. An inaccuracy.
QUIET = row(epd=BLACK_CAPTURE, move="e5d4", best="g8f6", error="inaccuracy", ply=8)


# end_card_arm


def test_the_arm_is_stable_for_one_user() -> None:
    assert {end_card_arm(USER) for _ in range(5)} == {end_card_arm(USER)}


def test_both_arms_occur_near_half_each_over_200_users() -> None:
    arms = [end_card_arm(uuid4()) for _ in range(200)]

    assert set(arms) == {"card", "plain"}
    assert 60 <= arms.count("card") <= 140


# in_trial


def test_the_trial_starts_with_no_end_card_yet() -> None:
    assert in_trial(None, NOW.date())


def test_the_trial_runs_14_local_days_from_the_first_end_card() -> None:
    first = NOW.date()

    assert TRIAL_DAYS == 14
    assert in_trial(first, first)
    assert in_trial(first, first + timedelta(days=13))
    assert not in_trial(first, first + timedelta(days=14))


# asks_rating (design row D18b)


def test_the_rating_ask_is_stable_for_one_session() -> None:
    session = uuid4()
    assert {asks_rating(session) for _ in range(5)} == {asks_rating(session)}


def test_about_1_in_5_sessions_ask_for_a_rating() -> None:
    asked = sum(asks_rating(uuid4()) for _ in range(2000))
    assert RATING_SHARE == 5
    assert 320 <= asked <= 480


def test_the_rating_props_name_the_session_day_arm_and_rating() -> None:
    session = UUID(int=1)
    assert rating_props("plain", session, NOW.date(), "hard") == {
        "session_id": str(session),
        "day": "2026-12-16",
        "arm": "plain",
        "rating": "hard",
    }


# tomorrow_pick


def test_no_moves_gives_no_pick() -> None:
    assert tomorrow_pick(()) is None


def test_good_moves_are_never_picked() -> None:
    assert tomorrow_pick((row(error="good"),)) is None


def test_a_blunder_asks_for_the_best_move_not_the_blunder_choice() -> None:
    pick = tomorrow_pick((row(error="blunder"),))

    assert pick is not None
    assert (pick.item.kind, pick.item.solution_uci) == ("better_move", ("f3e5",))


def test_the_newest_game_comes_first() -> None:
    older = row(game=GAME_B, ply=3, played_at=at(0))
    newer = row(epd=BLACK_CAPTURE, move="e5d4", best="g8f6", ply=8, played_at=at(60))

    pick = tomorrow_pick((older, newer))

    assert pick is not None
    assert (pick.item.game_id, pick.item.ply) == (GAME_A, 8)


def test_a_forcing_best_move_beats_a_quiet_one_in_one_game() -> None:
    pick = tomorrow_pick((QUIET, row(ply=12)))

    assert pick is not None
    assert (pick.item.kind, pick.item.ply) == ("better_move", 12)


def test_a_larger_drop_wins_then_the_lower_ply() -> None:
    small = row(ply=3, after=Cp(-100))
    large = row(ply=11, after=Cp(-250))
    tie = row(ply=13, after=Cp(-250))

    pick = tomorrow_pick((small, tie, large))

    assert pick is not None
    assert pick.item.ply == 11


def test_the_pick_keeps_the_kind_and_asks_for_the_best_move() -> None:
    pick = tomorrow_pick((CONVERSION,))

    assert pick is not None
    assert pick.item.role == "warm_up"
    assert (pick.item.kind, pick.item.epd, pick.item.solution_uci) == (
        "conversion",
        CAPTURE,
        ("f3e5",),
    )


# question


def test_the_question_of_a_winning_conversion_miss() -> None:
    pick = tomorrow_pick((CONVERSION,))

    assert pick is not None
    assert pick.question == ("Move 5 of a recent game. You were winning here. Which move keeps it?")


def test_the_question_of_a_level_conversion_miss() -> None:
    assert question("conversion", LEVEL_CONVERSION) == (
        "Move 5 of a recent game. The game was level here. Which move holds it?"
    )


def test_the_question_of_a_better_move() -> None:
    assert question("better_move", BETTER) == (
        "Move 4 of a recent game. A check, capture or promotion was better than your move."
        " Which one?"
    )


def test_the_question_of_a_quiet_move() -> None:
    assert question("anything_here", QUIET) == (
        "Move 4 of a recent game. A quiet move was better than yours. Can you find it?"
    )


# end_card_props


def test_the_props_of_the_card_arm_name_the_item_and_question() -> None:
    session, item = uuid4(), uuid4()

    props = end_card_props("card", session, NOW.date(), item, "Q?")

    assert props == {
        "session_id": str(session),
        "day": "2026-12-16",
        "arm": "card",
        "item_id": str(item),
        "question": "Q?",
    }


def test_the_props_of_the_plain_arm_hold_no_item() -> None:
    props = end_card_props("plain", uuid4(), NOW.date(), None, None)

    assert (props["arm"], props["item_id"], props["question"]) == ("plain", None, None)
