import json
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

# Position after 1. e4, without move counters.
EPD = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"
MONDAY = date(2026, 10, 19)


async def insert_user(db: AsyncConnection) -> UUID:
    result = await db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
    user_id: UUID = result.scalar_one()
    return user_id


async def insert_item(db: AsyncConnection) -> UUID:
    # A puzzle item, so no game is needed.
    await db.execute(
        text(
            "INSERT INTO lichess_puzzles"
            " (puzzle_id, fen, moves, rating, rating_deviation, popularity, nb_plays, themes)"
            " VALUES ('p0001', :fen, ARRAY['e2e4', 'd8h4'], 1500, 80, 90, 1000, '{}')"
        ),
        {"fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"},
    )
    result = await db.execute(
        text(
            "INSERT INTO items (source, kind, epd, solution_uci, puzzle_id, rating)"
            " VALUES ('lichess_puzzle', 'puzzle', :epd, ARRAY['d8h4'], 'p0001', 1500)"
            " RETURNING id"
        ),
        {"epd": EPD},
    )
    item_id: UUID = result.scalar_one()
    return item_id


async def insert_plan(db: AsyncConnection, user_id: UUID, **overrides: Any) -> UUID:
    row = {
        "user_id": user_id,
        "week_start": MONDAY,
        "focus_skills": ["forks"],
        "focus_cue": "Check every capture before you move.",
    } | overrides
    result = await db.execute(
        text(
            "INSERT INTO plans (user_id, week_start, focus_skills, focus_cue)"
            " VALUES (:user_id, :week_start, :focus_skills, :focus_cue) RETURNING id"
        ),
        row,
    )
    plan_id: UUID = result.scalar_one()
    return plan_id


async def insert_session(db: AsyncConnection, user_id: UUID, **overrides: Any) -> UUID:
    row = {
        "user_id": user_id,
        "plan_id": None,
        "scheduled_for": MONDAY,
        "status": "scheduled",
        "item_ids": [uuid4()],
        "item_roles": ["core"],
        "completed_at": None,
        "guest_upload_id": None,
        "concept_key": None,
    } | overrides
    result = await db.execute(
        text(
            "INSERT INTO sessions (user_id, plan_id, scheduled_for, status, item_ids,"
            " item_roles, completed_at, guest_upload_id, concept_key)"
            " VALUES (:user_id, :plan_id, :scheduled_for, :status, :item_ids, :item_roles,"
            " :completed_at, :guest_upload_id, :concept_key) RETURNING id"
        ),
        row,
    )
    session_id: UUID = result.scalar_one()
    return session_id


async def insert_attempt(
    db: AsyncConnection, user_id: UUID, session_id: UUID, item_id: UUID, **overrides: Any
) -> None:
    row = {
        "user_id": user_id,
        "session_id": session_id,
        "item_id": item_id,
        "correct": True,
        "hints_used": 0,
        "time_ms": 30_000,
        "skipped": False,
    } | overrides
    await db.execute(
        text(
            "INSERT INTO attempts"
            " (user_id, session_id, item_id, correct, hints_used, time_ms, skipped)"
            " VALUES (:user_id, :session_id, :item_id, :correct, :hints_used, :time_ms, :skipped)"
        ),
        row,
    )


async def insert_skill(db: AsyncConnection, user_id: UUID, **overrides: Any) -> None:
    row = {"user_id": user_id, "skill_key": "forks", "score": 0.5, "attempt_count": 4} | overrides
    await db.execute(
        text(
            "INSERT INTO skill_mastery (user_id, skill_key, score, attempt_count)"
            " VALUES (:user_id, :skill_key, :score, :attempt_count)"
        ),
        row,
    )


async def insert_event(db: AsyncConnection, user_id: UUID, **overrides: Any) -> None:
    row = {"user_id": user_id, "name": "session_started", "props": json.dumps({"items": 5})}
    row |= overrides
    await db.execute(
        text(
            "INSERT INTO events (user_id, name, props)"
            " VALUES (:user_id, :name, CAST(:props AS jsonb))"
        ),
        row,
    )


async def test_plan_unique_per_user_and_week(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_plan(db, user_id)

    with pytest.raises(IntegrityError, match="uq_plans_user_id_week_start"):
        await insert_plan(db, user_id)


async def test_plan_week_starts_on_monday(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_plans_week_start_monday"):
        await insert_plan(db, user_id, week_start=date(2026, 10, 20))


async def test_session_unique_per_user_and_day(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_session(db, user_id)

    with pytest.raises(IntegrityError, match="uq_sessions_user_id_scheduled_for_guest_upload_id"):
        await insert_session(db, user_id)


async def insert_guest_upload(db: AsyncConnection, user_id: UUID) -> UUID:
    result = await db.execute(
        text(
            "INSERT INTO guest_uploads (user_id, client_id, report)"
            " VALUES (:user_id, :client_id, '{}') RETURNING id"
        ),
        {"user_id": user_id, "client_id": uuid4()},
    )
    upload_id: UUID = result.scalar_one()
    return upload_id


async def test_guest_session_shares_the_day_of_the_daily_session(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_session(db, user_id)
    first = await insert_guest_upload(db, user_id)
    second = await insert_guest_upload(db, user_id)

    await insert_session(db, user_id, guest_upload_id=first)
    await insert_session(db, user_id, guest_upload_id=second)

    result = await db.execute(text("SELECT count(*) FROM sessions"))
    assert result.scalar_one() == 3


async def test_card_sessions_share_the_day_once_per_card(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_session(db, user_id)
    await insert_session(db, user_id, concept_key="fork")
    await insert_session(db, user_id, concept_key="pin")

    with pytest.raises(IntegrityError, match="uq_sessions_user_id_scheduled_for_guest_upload_id"):
        await insert_session(db, user_id, concept_key="fork")


async def test_a_session_is_never_guest_and_card_at_once(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    upload_id = await insert_guest_upload(db, user_id)

    with pytest.raises(IntegrityError, match="ck_sessions_one_kind"):
        await insert_session(db, user_id, guest_upload_id=upload_id, concept_key="fork")


async def test_one_session_per_guest_upload(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    upload_id = await insert_guest_upload(db, user_id)
    await insert_session(db, user_id, guest_upload_id=upload_id)

    with pytest.raises(IntegrityError, match="uq_sessions_guest_upload_id"):
        await insert_session(
            db, user_id, guest_upload_id=upload_id, scheduled_for=date(2026, 10, 20)
        )


async def test_deleting_a_guest_upload_deletes_its_session(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    upload_id = await insert_guest_upload(db, user_id)
    session_id = await insert_session(db, user_id, guest_upload_id=upload_id)
    await insert_attempt(db, user_id, session_id, await insert_item(db))

    await db.execute(text("DELETE FROM guest_uploads"))

    for table in ("sessions", "attempts"):
        result = await db.execute(text(f"SELECT count(*) FROM {table}"))
        assert result.scalar_one() == 0, table


async def test_session_accepts_no_plan(db: AsyncConnection) -> None:
    session_id = await insert_session(db, await insert_user(db), plan_id=None)

    result = await db.execute(
        text("SELECT plan_id FROM sessions WHERE id = :id"), {"id": session_id}
    )
    assert result.scalar_one() is None


async def test_session_status_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_sessions_status_known"):
        await insert_session(db, user_id, status="paused")


@pytest.mark.parametrize(
    ("status", "completed_at"), [("completed", None), ("scheduled", datetime.now(UTC))]
)
async def test_session_completed_at_matches_status(
    db: AsyncConnection, status: str, completed_at: datetime | None
) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_sessions_completed_at_matches_status"):
        await insert_session(db, user_id, status=status, completed_at=completed_at)


async def test_session_needs_items(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_sessions_item_ids_not_empty"):
        await insert_session(db, user_id, item_ids=[], item_roles=[])


async def test_session_needs_one_role_per_item(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_sessions_item_roles_match_items"):
        await insert_session(db, user_id, item_ids=[uuid4(), uuid4()], item_roles=["core"])


async def test_session_roles_reject_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_sessions_item_roles_known"):
        await insert_session(db, user_id, item_roles=["bonus"])


async def test_deleting_plan_keeps_sessions(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    plan_id = await insert_plan(db, user_id)
    session_id = await insert_session(db, user_id, plan_id=plan_id)

    await db.execute(text("DELETE FROM plans WHERE id = :id"), {"id": plan_id})

    result = await db.execute(
        text("SELECT plan_id FROM sessions WHERE id = :id"), {"id": session_id}
    )
    assert result.scalar_one() is None


async def test_attempt_session_must_belong_to_user(db: AsyncConnection) -> None:
    session_id = await insert_session(db, await insert_user(db))
    other_user = await insert_user(db)
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError, match="fk_attempts_session_id_sessions"):
        await insert_attempt(db, other_user, session_id, item_id)


async def test_attempt_item_must_exist(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)

    with pytest.raises(IntegrityError, match="fk_attempts_item_id_items"):
        await insert_attempt(db, user_id, session_id, uuid4())


@pytest.mark.parametrize("hints_used", [-1, 4])
async def test_attempt_hints_in_range(db: AsyncConnection, hints_used: int) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError, match="ck_attempts_hints_used_range"):
        await insert_attempt(db, user_id, session_id, item_id, hints_used=hints_used)


async def test_attempt_time_not_negative(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError, match="ck_attempts_time_not_negative"):
        await insert_attempt(db, user_id, session_id, item_id, time_ms=-1)


async def test_skill_mastery_unique_per_user_and_skill(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_skill(db, user_id)

    with pytest.raises(IntegrityError, match="pk_skill_mastery"):
        await insert_skill(db, user_id)


@pytest.mark.parametrize("score", [-0.1, 1.1])
async def test_skill_mastery_score_in_range(db: AsyncConnection, score: float) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_skill_mastery_score_range"):
        await insert_skill(db, user_id, score=score)


async def test_skill_mastery_attempt_count_not_negative(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_skill_mastery_attempt_count_not_negative"):
        await insert_skill(db, user_id, attempt_count=-1)


async def test_skill_key_must_be_snake_case(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_skill_mastery_skill_key_format"):
        await insert_skill(db, user_id, skill_key="Forks")


async def test_event_props_default_to_empty(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await db.execute(
        text("INSERT INTO events (user_id, name) VALUES (:id, 'app_opened')"), {"id": user_id}
    )

    result = await db.execute(text("SELECT props FROM events WHERE user_id = :id"), {"id": user_id})
    assert result.scalar_one() == {}


async def test_event_props_must_be_object(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_events_props_object"):
        await insert_event(db, user_id, props=json.dumps([1, 2]))


async def test_event_name_must_be_snake_case(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_events_name_format"):
        await insert_event(db, user_id, name="Session Started")


async def test_attempt_skipped_is_not_correct(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError, match="ck_attempts_skipped_not_correct"):
        await insert_attempt(db, user_id, session_id, item_id, skipped=True)


async def test_attempt_confidence_is_sure_or_guess(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError, match="ck_attempts_confidence_known"):
        await db.execute(
            text(
                "INSERT INTO attempts"
                " (user_id, session_id, item_id, correct, hints_used, time_ms, confidence)"
                " VALUES (:user_id, :session_id, :item_id, true, 0, 1000, 'certain')"
            ),
            {"user_id": user_id, "session_id": session_id, "item_id": item_id},
        )


@pytest.mark.parametrize(
    ("correct", "score", "check"),
    [
        (True, 1.5, "ck_attempts_score_range"),
        (True, -0.1, "ck_attempts_score_range"),
        (False, 0.5, "ck_attempts_score_needs_correct"),
    ],
)
async def test_attempt_score_is_a_share_of_a_solve(
    db: AsyncConnection, correct: bool, score: float, check: str
) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError, match=check):
        await db.execute(
            text(
                "INSERT INTO attempts"
                " (user_id, session_id, item_id, correct, hints_used, time_ms, score)"
                " VALUES (:user_id, :session_id, :item_id, :correct, 0, 1000, :score)"
            ),
            {
                "user_id": user_id,
                "session_id": session_id,
                "item_id": item_id,
                "correct": correct,
                "score": score,
            },
        )


async def test_attempt_skipped_defaults_to_false(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    await db.execute(
        text(
            "INSERT INTO attempts (user_id, session_id, item_id, correct, hints_used, time_ms)"
            " VALUES (:user_id, :session_id, :item_id, false, 0, 1000)"
        ),
        {"user_id": user_id, "session_id": session_id, "item_id": await insert_item(db)},
    )

    assert (await db.execute(text("SELECT skipped FROM attempts"))).scalar_one() is False


async def test_one_attempt_per_item_per_session(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    session_id = await insert_session(db, user_id)
    item_id = await insert_item(db)
    await insert_attempt(db, user_id, session_id, item_id)

    with pytest.raises(IntegrityError, match="uq_attempts_session_id_item_id"):
        await insert_attempt(db, user_id, session_id, item_id, correct=False)


async def test_deleting_user_deletes_training_rows(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    plan_id = await insert_plan(db, user_id)
    session_id = await insert_session(db, user_id, plan_id=plan_id)
    await insert_attempt(db, user_id, session_id, await insert_item(db))
    await insert_skill(db, user_id)
    await insert_event(db, user_id)

    await db.execute(text("DELETE FROM users"))

    for table in ("plans", "sessions", "attempts", "skill_mastery", "events"):
        result = await db.execute(text(f"SELECT count(*) FROM {table}"))
        assert result.scalar_one() == 0, table
