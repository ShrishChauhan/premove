"""Transfer proof (row G10): per-family miss rates in real games and the Monday recap."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_focus_column import LAST_WEEK, clock, events, game, use_arm
from test_session_store import insert_move, insert_session

from premove.focus.column import CUE_WATCH
from premove.focus.transfer import (
    Chance,
    Family,
    FamilyRecap,
    Tally,
    Verdict,
    Window,
    build_recap,
    chance_families,
    noise_floor,
    order_flip,
    recap_line,
    recap_props,
    tally,
    training_week,
    verdict,
)
from premove.sessions.candidates import CRITICAL_TAG

__all__ = ["clock"]

FORK = "r3k3/8/8/1N6/8/8/8/4K3 w - -"
FORK_LINE = ("b5c7", "e8e7", "c7a8")
PIN = "4k3/7p/2n5/8/8/8/8/4KB2 w - -"
PIN_LINE = ("f1b5", "h7h6", "b5c6")
FREE = "4k3/8/8/3n4/8/8/8/3QK3 w - -"
FREE_LINE = ("d1d5",)
QUIET_LINE = ("e1e2",)
LINES = {"fork": (FORK, FORK_LINE), "pin": (PIN, PIN_LINE), "hangingPiece": (FREE, FREE_LINE)}
GOLDEN = Path(__file__).parent / "fixtures" / "transfer" / "golden_recap.json"


def chances(family: Family, found: int, missed: int) -> tuple[Chance, ...]:
    epd, line = LINES[family]
    return tuple(Chance(uuid4(), epd, line, n < found) for n in range(found + missed))


def window(games: int, *groups: tuple[Chance, ...]) -> Window:
    return Window(games, tuple(one for group in groups for one in group))


# Chances


@pytest.mark.parametrize(
    ("epd", "line", "families"),
    [
        (FORK, FORK_LINE, ("fork",)),
        (PIN, PIN_LINE, ("pin",)),
        (FREE, FREE_LINE, ("hangingPiece",)),
        (FORK, QUIET_LINE, ()),
        (FORK, (), ()),
        (FORK, ("a1a2",), ()),
    ],
)
def test_a_chance_counts_for_the_families_on_its_best_line(
    epd: str, line: tuple[str, ...], families: tuple[str, ...]
) -> None:
    assert chance_families(Chance(uuid4(), epd, line, found=False)) == families


def test_the_tally_counts_chances_and_finds_per_family() -> None:
    counts = tally(window(3, chances("fork", 2, 1), chances("pin", 0, 2)))

    assert counts == {"fork": Tally(3, 2), "pin": Tally(2, 0)}
    assert counts["fork"].misses == 1
    assert counts["fork"].miss_rate == pytest.approx(100 / 3)


# The lag rule


@pytest.mark.parametrize(
    ("days", "week"), [(-1, 0), (0, 0), (1, 1), (7, 1), (8, 2), (14, 2), (15, 3), (35, 5)]
)
def test_the_training_week_counts_started_weeks(days: int, week: int) -> None:
    start = date(2026, 11, 2)
    assert training_week(start, date.fromordinal(start.toordinal() + days)) == week


@pytest.mark.parametrize(("week", "expected"), [(0, "too_early"), (2, "too_early"), (3, "fewer")])
def test_no_verdict_before_week_3(week: int, expected: str) -> None:
    assert verdict(week, (20, 20), Tally(30, 0), Tally(30, 30)) == expected


# The sample rule


@pytest.mark.parametrize(
    ("games", "before", "after", "expected"),
    [
        ((3, 20), Tally(30, 0), Tally(30, 30), "too_few"),
        ((20, 3), Tally(30, 0), Tally(30, 30), "too_few"),
        ((4, 4), Tally(30, 0), Tally(30, 30), "fewer"),
        ((20, 20), Tally(4, 0), Tally(30, 30), "too_few"),
        ((20, 20), Tally(30, 0), Tally(4, 4), "too_few"),
        ((20, 20), Tally(5, 0), Tally(5, 5), "fewer"),
    ],
)
def test_too_few_games_or_chances_give_no_direction(
    games: tuple[int, int], before: Tally, after: Tally, expected: str
) -> None:
    assert verdict(3, games, before, after) == expected


# The noise rule


@pytest.mark.parametrize(
    ("chances_", "floor"),
    [(0, None), (4, None), (5, 63.1), (9, 63.1), (10, 37.3), (21, 37.3), (22, 26.5), (400, 26.5)],
)
def test_the_noise_floor_shrinks_with_chances(chances_: int, floor: float | None) -> None:
    assert noise_floor(chances_) == floor


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        # 22 chances: the floor is 26.5 points.
        (Tally(22, 11), Tally(22, 11), "unclear"),
        (Tally(40, 20), Tally(22, 11), "unclear"),
        # Half the misses to a quarter: 50 to 22.7 points, a drop of 27.3.
        (Tally(22, 11), Tally(22, 17), "fewer"),
        (Tally(22, 17), Tally(22, 11), "more"),
        # 10 chances: the floor is 37.3. A drop of 30 is noise, 40 is not.
        (Tally(10, 4), Tally(10, 7), "unclear"),
        (Tally(10, 3), Tally(10, 7), "fewer"),
        # 5 chances: the floor is 63.1. A drop of 60 is noise, 80 is not.
        (Tally(5, 1), Tally(5, 4), "unclear"),
        (Tally(5, 1), Tally(5, 5), "fewer"),
    ],
)
def test_a_direction_needs_a_change_over_the_noise_floor(
    before: Tally, after: Tally, expected: str
) -> None:
    assert verdict(3, (20, 20), before, after) == expected


def test_a_change_exactly_at_the_floor_is_noise() -> None:
    # 200 chances each: 50% missed before, 23.5% since, a drop of exactly 26.5 points.
    assert verdict(3, (20, 20), Tally(200, 100), Tally(200, 153)) == "unclear"
    assert verdict(3, (20, 20), Tally(200, 100), Tally(200, 154)) == "fewer"


# The leak order


USER = UUID("00000000-0000-4000-8000-000000000010")
MONDAY = date(2026, 12, 14)


def test_the_order_draw_is_stable_and_both_sides_occur() -> None:
    assert order_flip(USER, MONDAY) == order_flip(USER, MONDAY)
    draws = {order_flip(uuid4(), MONDAY) for _ in range(200)}
    assert draws == {True, False}


def test_a_clear_leader_keeps_its_place() -> None:
    since = window(20, chances("fork", 0, 3), chances("pin", 0, 1))
    for flip in (False, True):
        recap = build_recap(3, window(20), since, flip)
        assert recap is not None
        assert recap.order == "fixed"
        assert [one.family for one in recap.families] == ["fork", "pin"]


@pytest.mark.parametrize(
    ("flip", "order", "first"), [(False, "ranked", "fork"), (True, "swapped", "pin")]
)
def test_close_leaks_follow_the_draw(flip: bool, order: str, first: str) -> None:
    since = window(20, chances("fork", 0, 2), chances("pin", 0, 1), chances("hangingPiece", 0, 1))

    recap = build_recap(3, window(20), since, flip)

    assert recap is not None
    assert recap.order == order
    assert recap.families[0].family == first
    assert recap.families[2].family == "hangingPiece"


def test_equal_misses_rank_in_library_order() -> None:
    since = window(20, chances("pin", 0, 1), chances("fork", 0, 1))
    recap = build_recap(3, window(20), since, False)
    assert recap is not None
    assert [one.family for one in recap.families] == ["fork", "pin"]


def test_no_chance_anywhere_gives_no_recap() -> None:
    assert build_recap(5, window(20), window(20), False) is None


def test_a_family_seen_only_before_still_counts() -> None:
    recap = build_recap(3, window(20, chances("pin", 1, 1)), window(20), False)
    assert recap is not None
    assert recap.families[0].family == "pin"
    assert recap.families[0].after == Tally()


# The text


@pytest.mark.parametrize(
    ("family", "before", "after", "word", "line"),
    [
        (
            "fork",
            Tally(6, 2),
            Tally(7, 3),
            "unclear",
            (
                "One idea to watch: forks. Since you started, you found 3 of 7 fork chances in"
                " rated games. In the 4 weeks before, you found 2 of 6. No clear change yet."
            ),
        ),
        (
            "pin",
            Tally(),
            Tally(1, 0),
            "too_early",
            (
                "One idea to watch: pins. Since you started, you found 0 of 1 pin chance in rated"
                " games. In the 4 weeks before, none came up. The recap reads a change from your"
                " third week."
            ),
        ),
        (
            "hangingPiece",
            Tally(1, 1),
            Tally(),
            "too_few",
            (
                "One idea to watch: free pieces. Since you started, no free piece chance came up"
                " in rated games. In the 4 weeks before, you found 1 of 1. Too few chances to read"
                " a change yet."
            ),
        ),
        (
            "fork",
            Tally(10, 3),
            Tally(10, 7),
            "fewer",
            (
                "One idea to watch: forks. Since you started, you found 7 of 10 fork chances in"
                " rated games. In the 4 weeks before, you found 3 of 10. You miss fewer of them"
                " now. One player's games show a direction, not proof."
            ),
        ),
        (
            "fork",
            Tally(10, 7),
            Tally(10, 3),
            "more",
            (
                "One idea to watch: forks. Since you started, you found 3 of 10 fork chances in"
                " rated games. In the 4 weeks before, you found 7 of 10. You miss more of them"
                " now. One player's games show a direction, not proof."
            ),
        ),
    ],
)
def test_the_line_reports_direction_and_sample_only(
    family: Family, before: Tally, after: Tally, word: Verdict, line: str
) -> None:
    assert recap_line(FamilyRecap(family, before, after, word)) == line


# The golden recap


def golden_user() -> tuple[Window, Window]:
    """A fixture user in week 5: 8 rated games in the 4 weeks before, 9 since the start."""
    before = window(8, chances("fork", 3, 9), chances("pin", 3, 2), chances("hangingPiece", 1, 1))
    since = window(9, chances("fork", 9, 1), chances("pin", 4, 2), chances("hangingPiece", 0, 1))
    return before, since


def test_the_golden_recap() -> None:
    before, since = golden_user()

    recap = build_recap(5, before, since, order_flip(USER, MONDAY))

    assert recap is not None
    expected = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert {"props": recap_props(recap), "lines": [one.line for one in recap.families]} == expected


# Database (CI)


async def owner_move(
    db: AsyncConnection,
    game_id: UUID,
    ply: int,
    *,
    grade: str,
    opponent: str = "blunder",
    critical: bool = True,
    line: tuple[str, ...] = FORK_LINE,
) -> None:
    """The opponent's move at `ply - 1`, then the owner's move from the fork position."""
    await insert_move(db, game_id, ply - 1, epd=FORK.replace(" w ", " b "), classification=opponent)
    await db.execute(
        text(
            "INSERT INTO move_analysis (game_id, ply, epd, move_uci, best_move_uci, eval_cp,"
            " classification, tags, lines)"
            " VALUES (:game_id, :ply, :epd, 'b5d6', :best, 0, :grade, :tags,"
            " CAST(:lines AS jsonb))"
        ),
        {
            "game_id": game_id,
            "ply": ply,
            "epd": FORK,
            "best": line[0],
            "grade": grade,
            "tags": [CRITICAL_TAG] if critical else [],
            "lines": json.dumps([{"eval": {"kind": "cp", "cp": 900}, "pv": list(line)}]),
        },
    )


async def completed_session(db: AsyncConnection, user_id: UUID, day: date) -> None:
    await db.execute(
        text(
            "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles,"
            " completed_at) VALUES (:user_id, :day, 'completed', ARRAY[gen_random_uuid()],"
            " ARRAY['core'], now())"
        ),
        {"user_id": user_id, "day": day},
    )


@pytest.mark.anyio
async def test_the_monday_column_carries_the_recap(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "column")
    other = await sign_in(db, api, username="Hikaru")
    await completed_session(db, other, date(2026, 11, 2))
    stranger = await game(db, other, LAST_WEEK - timedelta(hours=5))
    await owner_move(db, stranger, 41, grade="blunder")

    user_id = await sign_in(db, api)
    await completed_session(db, user_id, date(2026, 11, 30))
    await game(db, user_id, LAST_WEEK)
    # Before the start: one fork chance missed.
    early = await game(db, user_id, datetime(2026, 11, 20, 18, tzinfo=UTC))
    await owner_move(db, early, 41, grade="mistake")
    # Since the start: one found. A calm position and a quiet line add nothing.
    late = await game(db, user_id, LAST_WEEK - timedelta(days=1))
    await owner_move(db, late, 41, grade="good")
    await owner_move(db, late, 45, grade="mistake", critical=False)
    await owner_move(db, late, 49, grade="mistake", opponent="good")
    await owner_move(db, late, 53, grade="mistake", line=QUIET_LINE)
    # A casual game does not count.
    casual = await game(db, user_id, LAST_WEEK - timedelta(days=2), rated=False)
    await owner_move(db, casual, 41, grade="mistake")

    column = (await api.get("/focus/column")).json()["column"]

    assert column["watch"] == (
        "One idea to watch: forks. Since you started, you found 1 of 1 fork chance in rated"
        " games. In the 4 weeks before, you found 0 of 1. The recap reads a change from your"
        " third week."
    )
    (logged,) = await events(db, user_id)
    assert logged["transfer"] == {
        "week": 2,
        "order": "fixed",
        "games": [1, 2],
        "families": [{"family": "fork", "verdict": "too_early", "before": [0, 1], "after": [1, 1]}],
    }


@pytest.mark.anyio
async def test_a_guest_or_open_session_starts_no_recap(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_arm(monkeypatch, "column")
    user_id = await sign_in(db, api)
    await insert_session(db, user_id, date(2026, 11, 30), [uuid4()])
    await game(db, user_id, LAST_WEEK)
    late = await game(db, user_id, LAST_WEEK - timedelta(days=1))
    await owner_move(db, late, 41, grade="good")

    column = (await api.get("/focus/column")).json()["column"]

    assert column["watch"] == CUE_WATCH
    (logged,) = await events(db, user_id)
    assert logged["transfer"] is None
