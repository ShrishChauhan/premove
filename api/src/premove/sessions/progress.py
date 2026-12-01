"""Session progress (D5 part 1): start a session, save item results, complete it.

A played attempt, solved or not, unlocks the item's concept cards. A skip unlocks nothing,
so skipping cannot fill the Collection. Each function runs inside the caller's transaction. Every query filters by `user_id`, so
another user's session reads as missing. Start, save and complete are safe to retry: a
repeat call changes nothing and answers as the first one did.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Uuid, any_, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts.match import concepts_for
from premove.db.models import Attempt, Item, UserConcept
from premove.db.models import TrainingSession as Session
from premove.sessions.schemas import AttemptBody


class SessionNotFound(Exception):
    """No session with that id belongs to the user."""


class WrongStatus(Exception):
    """The session's status does not allow the call."""


class ItemNotInSession(Exception):
    """The attempt names an item the session does not hold."""


async def start_session(
    conn: AsyncConnection, user_id: UUID, session_id: UUID
) -> Literal["started"]:
    """Moves a `scheduled` session to `started`. A started session stays as it is.

    A started session never rebuilds, so the items the user plays stay fixed.

    Raises:
        SessionNotFound: The session is missing or another user's.
        WrongStatus: The session is `completed` or `missed`.
    """
    statement = (
        update(Session)
        .where(Session.id == session_id, Session.user_id == user_id, Session.status == "scheduled")
        .values(status="started")
        .returning(Session.status)
    )
    if (await conn.execute(statement)).scalar_one_or_none() is not None:
        return "started"
    current = await _status(conn, user_id, session_id)
    if current != "started":
        raise WrongStatus(f"A {current} session cannot start.")
    return "started"


async def save_attempt(
    conn: AsyncConnection, user_id: UUID, session_id: UUID, body: AttemptBody
) -> bool:
    """Saves the result of one item. A second save for the same item keeps the first.

    A new attempt that is not skipped also unlocks the item's concept cards. A card the user
    already has keeps its first item and time.

    Returns:
        True when the row is new, False when the item already had one.

    Raises:
        SessionNotFound: The session is missing or another user's.
        WrongStatus: The session is not `started`.
        ItemNotInSession: The session does not hold `body.item_id`.
    """
    holds = literal(body.item_id, Uuid) == any_(Session.item_ids)
    statement = select(Session.status, holds).where(
        Session.id == session_id, Session.user_id == user_id
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None:
        raise SessionNotFound("Session not found")
    status, holds_item = row
    if status != "started":
        raise WrongStatus(f"A {status} session takes no attempts.")
    if not holds_item:
        raise ItemNotInSession("The item is not in this session.")
    saved = await conn.execute(
        insert(Attempt)
        .values(user_id=user_id, session_id=session_id, **body.model_dump())
        .on_conflict_do_nothing(index_elements=[Attempt.session_id, Attempt.item_id])
        .returning(Attempt.id)
    )
    is_new = saved.scalar_one_or_none() is not None
    if is_new and not body.skipped:
        await _unlock_concepts(conn, user_id, body.item_id)
    return is_new


async def _unlock_concepts(conn: AsyncConnection, user_id: UUID, item_id: UUID) -> None:
    """Records the item's concept cards as met by the user. Known cards stay as they are."""
    item = (
        await conn.execute(
            select(Item.epd, Item.solution_uci, Item.themes, Item.kind).where(Item.id == item_id)
        )
    ).one()
    keys = concepts_for(item.epd, item.solution_uci, item.themes, item.kind)
    # An insert with no rows would write one row of defaults.
    if not keys:
        return
    await conn.execute(
        insert(UserConcept)
        .values([{"user_id": user_id, "concept_key": key, "item_id": item_id} for key in keys])
        .on_conflict_do_nothing(index_elements=[UserConcept.user_id, UserConcept.concept_key])
    )


async def complete_session(
    conn: AsyncConnection, user_id: UUID, session_id: UUID, now: datetime
) -> Literal["completed"]:
    """Moves a `started` session with a result for every item to `completed` at `now`.

    A completed session stays as it is.

    Raises:
        SessionNotFound: The session is missing or another user's.
        WrongStatus: The session is not `started`, or an item has no attempt.
    """
    # Attempts only name items of the session, one row each, and `compose` never repeats
    # a position. So equal counts mean every item has a result.
    attempts = (
        select(func.count())
        .where(Attempt.session_id == Session.id)
        .correlate(Session)
        .scalar_subquery()
    )
    statement = (
        update(Session)
        .where(
            Session.id == session_id,
            Session.user_id == user_id,
            Session.status == "started",
            attempts == func.cardinality(Session.item_ids),
        )
        .values(status="completed", completed_at=now)
        .returning(Session.status)
    )
    if (await conn.execute(statement)).scalar_one_or_none() is not None:
        return "completed"
    current = await _status(conn, user_id, session_id)
    if current == "completed":
        return "completed"
    if current == "started":
        raise WrongStatus("Every item needs an attempt before the session completes.")
    raise WrongStatus(f"A {current} session cannot complete.")


async def _status(conn: AsyncConnection, user_id: UUID, session_id: UUID) -> str:
    """The session's status. Raises `SessionNotFound` when the user has no such session."""
    status = (
        await conn.execute(
            select(Session.status).where(Session.id == session_id, Session.user_id == user_id)
        )
    ).scalar_one_or_none()
    if status is None:
        raise SessionNotFound("Session not found")
    return status
