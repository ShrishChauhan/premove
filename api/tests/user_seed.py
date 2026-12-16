"""Users A and B with one row in every user table, for privacy and authorization tests."""

from datetime import UTC, date, datetime, time
from uuid import UUID

import httpx
from conftest import sign_in
from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import (
    Attempt,
    AuthToken,
    Concept,
    CueReminder,
    Event,
    FocusOffer,
    Game,
    GameExport,
    GameSeam,
    GuestUpload,
    Item,
    LinkedAccount,
    MoveAnalysis,
    Plan,
    PushSubscription,
    ReminderChoice,
    RetestCard,
    SkillMastery,
    TrainingSession,
    TrainingSettings,
    User,
    UserConcept,
    UserFocus,
)
from premove.importer.store import game_key

EPD = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"


async def seed(db: AsyncConnection, user_id: UUID, name: str, game_keys: list[str]) -> None:
    """Give the user one row in every user table, and one game per key."""
    await db.execute(update(User).where(User.id == user_id).values(email=f"{name}@example.test"))
    await db.execute(
        insert(AuthToken).values(
            email=f"{name}@example.test",
            token_hash=name.encode().ljust(32, b"0"),
            purpose="sign_in",
            expires_at=func.now() + func.make_interval(0, 0, 0, 0, 1),
        )
    )
    upload_id = await db.scalar(
        insert(GuestUpload)
        .values(user_id=user_id, client_id=func.gen_random_uuid(), report={})
        .returning(GuestUpload.id)
    )
    account_id = await db.scalar(
        select(LinkedAccount.id).where(
            LinkedAccount.user_id == user_id, LinkedAccount.provider == "lichess"
        )
    )
    # A Chess.com link and game too. Deletion and export must cover both sites.
    chesscom_id: UUID = (
        await db.execute(
            insert(LinkedAccount)
            .values(user_id=user_id, provider="chesscom", provider_user_id=name, username=name)
            .returning(LinkedAccount.id)
        )
    ).scalar_one()
    chesscom_key = game_key("chesscom", f"c-{name}", chesscom_id)
    await db.execute(insert(GameExport).values(key=chesscom_key, body="{}"))
    await db.execute(
        insert(Game).values(
            linked_account_id=chesscom_id,
            provider_game_id=f"c-{name}",
            played_at=func.now(),
            speed="correspondence",
            color="black",
            result="draw",
            game_key=chesscom_key,
        )
    )
    game_ids = []
    for key in game_keys:
        await db.execute(pg_insert(GameExport).values(key=key, body="{}").on_conflict_do_nothing())
        game_id = await db.scalar(
            insert(Game)
            .values(
                linked_account_id=account_id,
                provider_game_id=key.rsplit("/", 1)[-1],
                played_at=func.now(),
                speed="blitz",
                color="white",
                result="win",
                game_key=key,
            )
            .returning(Game.id)
        )
        game_ids.append(game_id)
    game_id = game_ids[0]
    for analyzed in game_ids:
        await db.execute(
            insert(MoveAnalysis).values(
                game_id=analyzed,
                ply=1,
                epd=EPD,
                move_uci="e2e4",
                best_move_uci="e2e4",
                eval_cp=20,
                classification="good",
                lines=[],
            )
        )
    # One seam (design row D22) between the user's two Lichess games.
    await db.execute(
        insert(GameSeam).values(
            user_id=user_id,
            missed_game_id=game_ids[0],
            missed_ply=1,
            held_game_id=game_ids[1],
            held_ply=1,
            piece="knight",
            missed_text="Move 1. After e4, your knight on f3 was loose.",
            held_text="Move 1. Your knight on f3 was under attack. You played e4.",
        )
    )
    item_id = await db.scalar(
        insert(Item)
        .values(
            source="user_game",
            kind="better_move",
            epd=EPD,
            solution_uci=["e2e4"],
            origin_game_id=game_id,
            origin_ply=1,
        )
        .returning(Item.id)
    )
    plan_id = await db.scalar(
        insert(Plan).values(user_id=user_id, week_start=date(2026, 11, 30)).returning(Plan.id)
    )
    await db.execute(
        insert(TrainingSettings).values(
            user_id=user_id, cue_time=time(19), session_minutes=10, weekly_target=3
        )
    )
    session_id = await db.scalar(
        insert(TrainingSession)
        .values(
            user_id=user_id,
            plan_id=plan_id,
            scheduled_for=date(2026, 12, 3),
            status="scheduled",
            item_ids=[item_id],
            item_roles=["core"],
            guest_upload_id=upload_id,
        )
        .returning(TrainingSession.id)
    )
    await db.execute(
        insert(Attempt).values(
            user_id=user_id,
            session_id=session_id,
            item_id=item_id,
            correct=True,
            hints_used=0,
            time_ms=1000,
        )
    )
    concept_key = await db.scalar(select(Concept.key).limit(1))
    await db.execute(
        insert(UserConcept).values(user_id=user_id, concept_key=concept_key, item_id=item_id)
    )
    await db.execute(
        insert(RetestCard).values(
            user_id=user_id,
            theme="fork",
            seed_item_id=item_id,
            stability=0.212,
            difficulty=6.4,
            reviews=0,
            lapses=0,
            reviewed_on=date(2026, 12, 3),
            due_on=date(2026, 12, 4),
        )
    )
    await db.execute(
        insert(UserFocus).values(
            user_id=user_id,
            focus="conversion",
            source="chosen",
            misses=0,
            starts_on=date(2026, 12, 3),
            ends_on=date(2026, 12, 9),
        )
    )
    await db.execute(
        insert(FocusOffer).values(
            user_id=user_id,
            day=date(2026, 12, 3),
            arm="choice",
            pick="conversion",
            other="better_move",
            reason="In your last 3 games, 2 winning or drawn positions slipped away.",
        )
    )
    await db.execute(insert(SkillMastery).values(user_id=user_id, skill_key="tactics", score=0.5))
    await db.execute(insert(Event).values(user_id=user_id, name="session_started"))
    await db.execute(
        insert(PushSubscription).values(
            user_id=user_id,
            endpoint=f"https://push.test/{name}",
            p256dh=f"{name}-key",
            auth=f"{name}-auth",
        )
    )
    await db.execute(
        insert(CueReminder).values(
            user_id=user_id,
            day=date(2026, 12, 16),
            arm="send",
            message="plain",
            body="Today's session is ready",
            cue_at=datetime(2026, 12, 16, 14, tzinfo=UTC),
        )
    )
    # A keep leaves the reminder on, so the route statuses stay as without the row.
    await db.execute(insert(ReminderChoice).values(user_id=user_id, choice="keep", source="fade"))


async def two_users(db: AsyncConnection, api: httpx.AsyncClient) -> tuple[UUID, UUID]:
    """Seed users A and B. The client holds A's cookie. A owns k1 alone and shares k2 with B."""
    b = await sign_in(db, api, "Bob")
    await seed(db, b, "bob", ["lichess/k2", "lichess/b1"])
    a = await sign_in(db, api, "Alice")
    await seed(db, a, "alice", ["lichess/k1", "lichess/k2"])
    return a, b
