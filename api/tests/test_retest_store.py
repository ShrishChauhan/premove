"""Retest cards (row G9): which tries open and review a card, and the table checks."""

from datetime import date, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_attempt, insert_session, insert_user
from test_session_progress import attempt, started
from test_sessions_today import NOW, ready_user

from premove.sessions.retest_store import due_seeds, record_try
from premove.sessions.retests import new_card
from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

DAY = date(2026, 12, 1)
FORK = ("r3k3/8/8/1N6/8/8/8/4K3 w - -", ["b5c7", "e8d7", "c7a8"])
"""Detector themes: fork."""
BACK_RANK = ("6k1/5ppp/8/8/8/8/8/R5K1 w - -", ["a1a8"])
"""Detector themes: backRankMate and mateIn1."""
QUIET = ("4k3/8/8/8/8/8/8/R3K3 w - -", ["a1a2"])
"""No detector theme."""


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


async def puzzle_item(
    db: AsyncConnection, position: tuple[str, list[str]], lichess: tuple[str, ...] = ()
) -> UUID:
    """A puzzle item at the position, with its own catalog row, so each call is a new item."""
    puzzle_id = uuid4().hex[:8]
    await db.execute(
        text(
            "INSERT INTO lichess_puzzles"
            " (puzzle_id, fen, moves, rating, rating_deviation, popularity, nb_plays, themes)"
            " VALUES (:id, :fen, :moves, 1500, 80, 90, 1000, :themes)"
        ),
        {
            "id": puzzle_id,
            "fen": f"{position[0]} 0 30",
            "moves": ["a2a3", *position[1]],
            "themes": list(lichess),
        },
    )
    result = await db.execute(
        text(
            "INSERT INTO items (source, kind, epd, solution_uci, puzzle_id, rating)"
            " VALUES ('lichess_puzzle', 'puzzle', :epd, :line, :id, 1500) RETURNING id"
        ),
        {"epd": position[0], "line": position[1], "id": puzzle_id},
    )
    item_id: UUID = result.scalar_one()
    return item_id


async def play(
    db: AsyncConnection,
    user_id: UUID,
    position: tuple[str, list[str]],
    day: date,
    correct: bool,
    time_ms: int = 4_000,
    item_id: UUID | None = None,
    lichess: tuple[str, ...] = (),
) -> UUID:
    """One attempt row on `day`, then the card update, as `save_attempt` runs it."""
    item_id = item_id or await puzzle_item(db, position, lichess)
    session_id = await insert_session(db, user_id, item_ids=[item_id], scheduled_for=day)
    await insert_attempt(db, user_id, session_id, item_id, correct=correct, time_ms=time_ms)
    await record_try(db, user_id, item_id, correct, time_ms, day)
    return item_id


async def cards(db: AsyncConnection, user_id: UUID) -> dict[str, Any]:
    result = await db.execute(
        text("SELECT * FROM retest_cards WHERE user_id = :id"), {"id": user_id}
    )
    return {row.theme: row for row in result}


async def test_a_miss_opens_a_card_per_theme(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    item_id = await play(db, user_id, BACK_RANK, DAY, correct=False)

    found = await cards(db, user_id)
    assert set(found) == {"backRankMate", "mateIn1"}
    card = found["mateIn1"]
    assert card.seed_item_id == item_id
    assert (card.reviews, card.lapses) == (0, 0)
    assert (card.reviewed_on, card.due_on) == (DAY, new_card(DAY).due_on)


async def test_a_later_solve_reviews_the_card_and_keeps_the_seed(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    seed = await play(db, user_id, FORK, DAY, correct=False)
    later = DAY + timedelta(days=2)

    await play(db, user_id, FORK, later, correct=True)

    card = (await cards(db, user_id))["fork"]
    assert (card.reviews, card.lapses, card.seed_item_id) == (1, 0, seed)
    assert card.reviewed_on == later
    assert card.due_on > later


async def test_a_later_miss_lapses_the_card_and_moves_the_seed(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await play(db, user_id, FORK, DAY, correct=False)

    missed = await play(db, user_id, FORK, DAY + timedelta(days=2), correct=False)

    card = (await cards(db, user_id))["fork"]
    assert (card.reviews, card.lapses, card.seed_item_id) == (1, 1, missed)


async def test_a_second_try_at_the_item_changes_nothing(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    item_id = await play(db, user_id, FORK, DAY, correct=False)

    await play(db, user_id, FORK, DAY + timedelta(days=3), correct=True, item_id=item_id)

    card = (await cards(db, user_id))["fork"]
    assert (card.reviews, card.reviewed_on) == (0, DAY)


async def test_a_solve_or_a_quiet_miss_opens_no_card(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    await play(db, user_id, FORK, DAY, correct=True)
    await play(db, user_id, QUIET, DAY + timedelta(days=1), correct=False)

    assert await cards(db, user_id) == {}


async def test_a_miss_with_no_detector_theme_opens_a_card_per_motif(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    await play(db, user_id, QUIET, DAY, correct=False, lichess=("quietMove", "zugzwang", "short"))

    assert set(await cards(db, user_id)) == {"motif:quietMove", "motif:zugzwang"}


async def test_a_detector_theme_reviews_a_motif_card_but_opens_none(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await play(db, user_id, QUIET, DAY, correct=False, lichess=("quietMove",))

    later = DAY + timedelta(days=2)
    missed = await play(db, user_id, FORK, later, correct=False, lichess=("quietMove", "sacrifice"))

    found = await cards(db, user_id)
    assert set(found) == {"fork", "motif:quietMove"}
    card = found["motif:quietMove"]
    assert (card.reviews, card.lapses, card.seed_item_id) == (1, 1, missed)


async def test_a_due_motif_card_carries_the_seeds_motifs(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await play(db, user_id, QUIET, DAY, correct=False, lichess=("quietMove", "short"))
    due = new_card(DAY).due_on

    seeds = await due_seeds(db, user_id, due)
    assert [(s.theme, s.keys.themes, s.motifs) for s in seeds] == [
        ("motif:quietMove", (), frozenset({"quietMove"}))
    ]

    # A catalog reload can drop the motif. The card then has no siblings to look for.
    await db.execute(text("UPDATE lichess_puzzles SET themes = '{short}'"))
    assert await due_seeds(db, user_id, due) == ()


async def test_cards_are_per_user(db: AsyncConnection) -> None:
    first, second = await insert_user(db), await insert_user(db)
    await play(db, first, FORK, DAY, correct=False)

    await play(db, second, FORK, DAY + timedelta(days=2), correct=True)

    assert (await cards(db, first))["fork"].reviews == 0
    assert await cards(db, second) == {}


@pytest.mark.parametrize(
    ("column", "value"),
    [("stability", 0), ("difficulty", 11), ("reviews", -1), ("lapses", -1), ("due_on", DAY)],
)
async def test_the_checks_reject_a_bad_value(db: AsyncConnection, column: str, value: Any) -> None:
    user_id = await insert_user(db)
    await play(db, user_id, FORK, DAY, correct=False)

    with pytest.raises(IntegrityError):
        await db.execute(
            text(f"UPDATE retest_cards SET {column} = :value WHERE user_id = :id"),
            {"value": value, "id": user_id},
        )


# The attempts route


async def fork_items(db: AsyncConnection, items: list[str]) -> None:
    await db.execute(
        text("UPDATE items SET epd = :epd, solution_uci = :line WHERE id = ANY(:ids)"),
        {"epd": FORK[0], "line": FORK[1], "ids": [UUID(i) for i in items]},
    )


async def test_a_missed_try_opens_a_card(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await fork_items(db, items[:1])

    body = attempt(items[0], correct=False)
    await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert set(await cards(db, user_id)) == {"fork"}


async def test_a_skip_opens_no_card(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await fork_items(db, items[:1])

    body = attempt(items[0], correct=False, skipped=True)
    await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert await cards(db, user_id) == {}


async def test_due_seeds_are_the_two_earliest_due_cards(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    fork = await play(db, user_id, FORK, DAY, correct=False)
    await play(db, user_id, BACK_RANK, DAY + timedelta(days=1), correct=False)
    first_due = new_card(DAY).due_on

    assert await due_seeds(db, user_id, first_due - timedelta(days=1)) == ()
    seeds = await due_seeds(db, user_id, new_card(DAY + timedelta(days=1)).due_on)

    assert [(s.theme, s.keys.themes) for s in seeds] == [
        ("fork", ("fork",)),
        ("backRankMate", ("backRankMate",)),
    ]
    assert seeds[0].epd == FORK[0]
    assert seeds[0].puzzle_id is not None
    assert (
        await db.execute(
            text("SELECT id FROM items WHERE puzzle_id = :p"), {"p": seeds[0].puzzle_id}
        )
    ).scalar_one() == fork


async def test_due_seeds_read_only_the_users_cards(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await play(db, user_id, FORK, DAY, correct=False)

    other = await insert_user(db)

    assert await due_seeds(db, other, DAY + timedelta(days=60)) == ()
