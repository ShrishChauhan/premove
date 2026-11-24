"""Session progress (D5 part 1): start a session, save item results, complete it.

Each function runs inside the caller's transaction. Every query filters by `user_id`, so
another user's session reads as missing. Start, save and complete are safe to retry: a
repeat call changes nothing and answers as the first one did.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Uuid, any_, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Attempt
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
    return saved.scalar_one_or_none() is not None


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
