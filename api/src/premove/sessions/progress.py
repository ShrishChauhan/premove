"""Session progress (D5 part 1): start a session, save item results, complete it.

A played attempt, solved or not, unlocks the item's concept cards. A skip unlocks nothing,
so skipping cannot fill the Collection. A new attempt on an own-game item logs its D3 arm
in `events`. A new correct attempt on an item with a game move to show logs its D11 arm.
A new correct attempt on a practised card offers its D17 rule prompt once, in either arm.
The first completion of a daily session logs its D18 end card in `events`, inside the
user's 14-day trial. A new attempt in a daily session logs its D20 arm inside the 21-day trial.
In the D21 name arm, a played attempt does not unlock the asked card. A right name does.
An attempt on the first item of a new tactics card, and on its later items, logs D23 `worked_item`.
The user's first rated attempt at an item moves both Elo ratings (row G8).
Each function runs inside the caller's transaction. Every query filters by
`user_id`, so another user's session reads as missing. Start, save and complete are safe to
retry: a repeat call changes nothing and answers as the first one did.
"""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Uuid, and_, any_, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts import naming, worked
from premove.concepts.match import concepts_for
from premove.concepts.rules import (
    PROMPT_EVENT,
    RETEST_EVENT,
    open_keys,
    retest_card,
    rule_arm,
    rule_card,
    rule_props,
)
from premove.concepts.store import practised_keys, rule_rows
from premove.db.models import Attempt, Event, Item, MoveAnalysis, UserConcept
from premove.db.models import TrainingSession as Session
from premove.sessions import end_card, how_sure, item_rating, success_target, why_check
from premove.sessions.ghost import EVENT as GHOST_EVENT
from premove.sessions.ghost import ghost_arm, ghost_props, has_ghost
from premove.sessions.human_hint import EVENT as HINT_EVENT
from premove.sessions.human_hint import hint_arm, hint_props
from premove.sessions.play_it_out import EVENT as PLAY_EVENT
from premove.sessions.play_it_out import play_arm, play_props
from premove.sessions.punish import EVENT, punish_arm, punish_props
from premove.sessions.retest_store import record_try
from premove.sessions.schemas import AttemptBody, EndRating, NameBody, NameResult
from premove.sessions.store import (
    first_event_day,
    first_how_sure_day,
    fresh_moves,
    has_end_rating,
    met_keys,
    rating_median,
    save_own_item,
    worked_log,
)

_LOGGED_ONLY = {
    "refutations",
    "punishments_found",
    "worked",
    "why_check",
    "human_hint",
    "play_it_out",
    "score",
}
"""Body fields that go to events, or to `attempts` only through a server rule."""


class SessionNotFound(Exception):
    """No session with that id belongs to the user."""


class WrongStatus(Exception):
    """The session's status does not allow the call."""


class ItemNotInSession(Exception):
    """The attempt names an item the session does not hold."""


class NotAChoice(Exception):
    """The pick is not one of the item's D21 chips."""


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
    conn: AsyncConnection, user_id: UUID, session_id: UUID, body: AttemptBody, graded: bool = False
) -> bool:
    """Saves the result of one item. A second save for the same item keeps the first.

    A new attempt that is not skipped also unlocks the item's concept cards. A card the user
    already has keeps its first item and time. A new attempt on an own-game item writes one
    `punish_first` event with the arm the server computes. A new correct attempt on an item
    whose game move differs from the answer writes one `ghost_move` event with its D11 arm.
    A new attempt in a daily session inside the D20 trial writes one `how_sure` event. The
    confidence is stored only in the sure arm inside that trial. The G4 why arm and pick are
    stored by the arm the server computes. An own-game attempt with a G12 hint source writes
    one `human_hint` event with the server's arm. A G16 play-it-out report writes one
    `play_it_out` event the same way. The user's first rated attempt at an item moves
    the user's and the item's Elo ratings (row G8). In a daily session it writes one
    `success_target` event with the user's arm and the predicted success before the update.
    The same first rated try opens or reviews the retest cards of its themes (row G9).
    With `graded` on, an own-game attempt stores its score (c9 PR A), and G9 reads it.

    Returns:
        True when the row is new, False when the item already had one.

    Raises:
        SessionNotFound: The session is missing or another user's.
        WrongStatus: The session is not `started`.
        ItemNotInSession: The session does not hold `body.item_id`.
    """
    holds = literal(body.item_id, Uuid) == any_(Session.item_ids)
    daily = and_(Session.guest_upload_id.is_(None), Session.concept_key.is_(None))
    statement = select(Session.status, holds, Session.scheduled_for, daily).where(
        Session.id == session_id, Session.user_id == user_id
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None:
        raise SessionNotFound("Session not found")
    status, holds_item, day, is_daily = row
    if status != "started":
        raise WrongStatus(f"A {status} session takes no attempts.")
    if not holds_item:
        raise ItemNotInSession("The item is not in this session.")
    sure_arm = None
    if is_daily and how_sure.in_trial(await first_how_sure_day(conn, user_id), day):
        sure_arm = how_sure.how_sure_arm(user_id)
    values = body.model_dump(exclude=_LOGGED_ONLY)
    values["confidence"] = body.confidence if sure_arm == "sure" else None
    if graded and body.score is not None:
        source = select(Item.source).where(Item.id == body.item_id)
        own = (await conn.execute(source)).scalar_one() == "user_game"
        values["score"] = body.score if own else None
    if body.why_check is not None:
        kind = (await conn.execute(select(Item.kind).where(Item.id == body.item_id))).scalar_one()
        values["why_arm"], values["why_right"] = why_check.why_values(
            why_check.why_arm(user_id, body.item_id), body.why_check, kind=kind, worked=body.worked
        )
    saved = await conn.execute(
        insert(Attempt)
        .values(user_id=user_id, session_id=session_id, **values)
        .on_conflict_do_nothing(index_elements=[Attempt.session_id, Attempt.item_id])
        .returning(Attempt.id)
    )
    is_new = saved.scalar_one_or_none() is not None
    if not is_new:
        return False
    item = (
        await conn.execute(
            select(
                Item.source,
                Item.epd,
                Item.solution_uci,
                Item.themes,
                Item.kind,
                MoveAnalysis.move_uci,
            )
            .outerjoin(
                MoveAnalysis,
                and_(
                    MoveAnalysis.game_id == Item.origin_game_id,
                    MoveAnalysis.ply == Item.origin_ply,
                ),
            )
            .where(Item.id == body.item_id)
        )
    ).one()
    if item_rating.is_rated(body.skipped, body.worked):
        chance = await item_rating.rate_attempt(conn, user_id, body.item_id, body.correct)
        await record_try(
            conn, user_id, body.item_id, body.correct, body.time_ms, day, values.get("score")
        )
        if is_daily and chance is not None:
            props = success_target.success_props(
                user_id, session_id, body.item_id, day, chance, body.correct
            )
            event = insert(Event).values(user_id=user_id, name=success_target.EVENT, props=props)
            await conn.execute(event)
    if item.source == "user_game":
        await _log_arm(conn, user_id, session_id, body)
    if item.source == "user_game" and body.human_hint is not None:
        props = hint_props(hint_arm(user_id, body.item_id), session_id, body)
        await conn.execute(insert(Event).values(user_id=user_id, name=HINT_EVENT, props=props))
    if item.source == "user_game" and body.play_it_out is not None:
        sent = body.play_it_out
        props = play_props(play_arm(user_id, body.item_id), session_id, body.item_id, sent)
        await conn.execute(insert(Event).values(user_id=user_id, name=PLAY_EVENT, props=props))
    if sure_arm is not None:
        props = how_sure.how_sure_props(
            sure_arm, session_id, body.item_id, day, values["confidence"]
        )
        await conn.execute(insert(Event).values(user_id=user_id, name=how_sure.EVENT, props=props))
    if body.correct and has_ghost(item.source, item.move_uci, item.solution_uci):
        arm = ghost_arm(user_id, body.item_id)
        props = ghost_props(arm, session_id, body.item_id)
        await conn.execute(insert(Event).values(user_id=user_id, name=GHOST_EVENT, props=props))
    keys = concepts_for(item.epd, item.solution_uci, item.themes, item.kind)
    target = naming.name_target(keys)
    name_arm = await _name_arm(conn, user_id, day) if is_daily and target else None
    mode = None
    if is_daily and target is not None:
        mode = await _log_worked(conn, user_id, session_id, body, day, item.kind, keys)
    # A watched example is the coach's item, not the user's, so D21 does not count it.
    if name_arm is not None and target is not None and mode != "watched":
        await _log_seen(conn, user_id, session_id, body, day, name_arm, target)
    if not body.skipped:
        held = naming.held_back(name_arm, keys)
        await _unlock_concepts(conn, user_id, body.item_id, [k for k in keys if k != held])
    await _log_rule(conn, user_id, session_id, body, keys)
    return True


async def _log_worked(
    conn: AsyncConnection,
    user_id: UUID,
    session_id: UUID,
    body: AttemptBody,
    day: date,
    kind: str,
    keys: list[str],
) -> worked.WorkedMode | None:
    """Writes D23 `worked_item` on a card's first item and later ones, and returns the mode.

    The first item needs the trial, a card the user has not met and a rating at or under the
    band, as the today route picks it. Later items are logged for 14 days after the first.
    """
    key = naming.name_target(keys)
    if key is None:
        return None
    log = await worked_log(conn, user_id)
    arm = worked.worked_arm(user_id, key)
    mode: worked.WorkedMode = "played"
    if key in log:
        start, count = log[key]
        if not worked.follows(start, day):
            return None
        n = count + 1
    else:
        first = min((start for start, _ in log.values()), default=None)
        if not worked.in_trial(first, day):
            return None
        met = await met_keys(conn, user_id, {key})
        rating = await rating_median(conn, user_id)
        if worked.starts_card(kind, keys, met, set(), rating) is None:
            return None
        n, mode = 1, worked.mode_of(arm, body.worked)
    props = worked.worked_props(arm, session_id, body.item_id, day, key, n)
    props |= {"mode": mode, "correct": body.correct, "skipped": body.skipped}
    await conn.execute(insert(Event).values(user_id=user_id, name=worked.EVENT, props=props))
    return mode


async def _name_arm(conn: AsyncConnection, user_id: UUID, day: date) -> naming.NameArm | None:
    """The user's D21 arm on this local day, or None after the 21-day trial."""
    first = await first_event_day(conn, user_id, naming.SEEN_EVENT)
    return naming.name_arm(user_id) if naming.in_trial(first, day) else None


async def _log_seen(
    conn: AsyncConnection,
    user_id: UUID,
    session_id: UUID,
    body: AttemptBody,
    day: date,
    arm: naming.NameArm,
    key: str,
) -> None:
    """Writes `idea_seen`: the asked card, whether it was new to the user, and the result."""
    met = await conn.execute(
        select(UserConcept.concept_key).where(
            UserConcept.user_id == user_id, UserConcept.concept_key == key
        )
    )
    props = naming.name_props(arm, session_id, body.item_id, day, key)
    props |= {"new": met.first() is None, "correct": body.correct, "skipped": body.skipped}
    await conn.execute(insert(Event).values(user_id=user_id, name=naming.SEEN_EVENT, props=props))


async def save_name(
    conn: AsyncConnection, user_id: UUID, session_id: UUID, body: NameBody
) -> NameResult:
    """Saves the pick of a D21 quiz and logs `idea_named`. A right name meets the asked card.

    The server works out the arm, the asked card and the chips again, so a client cannot meet
    a card it did not name. A repeat for the item answers as the first did and logs nothing.

    Raises:
        SessionNotFound: The session is missing or another user's.
        ItemNotInSession: The session does not hold `body.item_id`.
        WrongStatus: A card session, the plain arm, after the trial, or no correct attempt.
        NotAChoice: The pick is not one of the item's chips.
    """
    holds = literal(body.item_id, Uuid) == any_(Session.item_ids)
    daily = and_(Session.guest_upload_id.is_(None), Session.concept_key.is_(None))
    row = (
        await conn.execute(
            select(holds, Session.scheduled_for, daily).where(
                Session.id == session_id, Session.user_id == user_id
            )
        )
    ).one_or_none()
    if row is None:
        raise SessionNotFound("Session not found")
    holds_item, day, is_daily = row
    if not holds_item:
        raise ItemNotInSession("The item is not in this session.")
    if not is_daily or await _name_arm(conn, user_id, day) != "name":
        raise WrongStatus("This session does not ask for the idea.")
    correct = (
        await conn.execute(
            select(Attempt.correct).where(
                Attempt.session_id == session_id,
                Attempt.item_id == body.item_id,
                Attempt.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if not correct:
        raise WrongStatus("Only a solved item asks for its idea.")
    item = (
        await conn.execute(
            select(Item.epd, Item.solution_uci, Item.themes, Item.kind).where(
                Item.id == body.item_id
            )
        )
    ).one()
    quiz = naming.quiz_of(body.item_id, concepts_for(*item))
    if quiz is None or body.picked not in quiz.choices:
        raise NotAChoice("The pick is not one of the chips.")
    prior = (
        await conn.execute(
            select(Event.props["right"].as_boolean()).where(
                Event.user_id == user_id,
                Event.name == naming.NAMED_EVENT,
                Event.props["session_id"].astext == str(session_id),
                Event.props["item_id"].astext == str(body.item_id),
            )
        )
    ).first()
    if prior is not None:
        return NameResult(right=bool(prior[0]), concept_key=quiz.answer)
    right = body.picked == quiz.answer
    props = naming.name_props("name", session_id, body.item_id, day, quiz.answer)
    props |= {"picked": body.picked, "right": right}
    await conn.execute(insert(Event).values(user_id=user_id, name=naming.NAMED_EVENT, props=props))
    if right:
        await _unlock_concepts(conn, user_id, body.item_id, [quiz.answer])
    return NameResult(right=right, concept_key=quiz.answer)


async def _log_rule(
    conn: AsyncConnection, user_id: UUID, session_id: UUID, body: AttemptBody, keys: list[str]
) -> None:
    """Logs a D17 re-test of an offered card, then offers the rule card once, in either arm.

    The offer needs a correct attempt and a met card that is practised from earlier sessions
    and was never offered. It sets `rule_offered_at` and writes `rule_prompt` with the arm.
    """
    rows = await rule_rows(conn, user_id, set(keys))
    retest = retest_card(keys, rows)
    if retest is not None:
        props = rule_props(rule_arm(user_id, retest), session_id, body.item_id, retest)
        props |= {"correct": body.correct, "skipped": body.skipped}
        await conn.execute(insert(Event).values(user_id=user_id, name=RETEST_EVENT, props=props))
    if not body.correct or not open_keys(rows):
        return
    card = rule_card(keys, rows, await practised_keys(conn, user_id, session_id))
    if card is None or rows[card].offered_at is not None:
        return
    await conn.execute(
        update(UserConcept)
        .where(UserConcept.user_id == user_id, UserConcept.concept_key == card)
        .values(rule_offered_at=func.now())
    )
    props = rule_props(rule_arm(user_id, card), session_id, body.item_id, card)
    await conn.execute(insert(Event).values(user_id=user_id, name=PROMPT_EVENT, props=props))


async def _log_arm(
    conn: AsyncConnection, user_id: UUID, session_id: UUID, body: AttemptBody
) -> None:
    """Writes the attempt's D3 arm and its refutation counts to `events`."""
    arm = punish_arm(user_id, body.item_id)
    props = punish_props(
        arm,
        session_id,
        body.item_id,
        refutations=body.refutations,
        found=body.punishments_found,
    )
    await conn.execute(insert(Event).values(user_id=user_id, name=EVENT, props=props))


async def _unlock_concepts(
    conn: AsyncConnection, user_id: UUID, item_id: UUID, keys: list[str]
) -> None:
    """Records the item's concept cards as met by the user. Known cards stay as they are."""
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

    A completed session stays as it is. The first completion of a daily session writes its
    end card event (design row D18). Guest and card sessions write none. A repeat call
    writes nothing.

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
        .returning(Session.scheduled_for, Session.guest_upload_id, Session.concept_key)
    )
    done = (await conn.execute(statement)).one_or_none()
    if done is not None:
        if done.guest_upload_id is None and done.concept_key is None:
            await _log_end_card(conn, user_id, session_id, done.scheduled_for)
        return "completed"
    current = await _status(conn, user_id, session_id)
    if current == "completed":
        return "completed"
    if current == "started":
        raise WrongStatus("Every item needs an attempt before the session completes.")
    raise WrongStatus(f"A {current} session cannot complete.")


async def _log_end_card(conn: AsyncConnection, user_id: UUID, session_id: UUID, day: date) -> None:
    """Writes the session's end card event, with tomorrow's item in the card arm."""
    first = (
        await conn.execute(
            select(func.min(Event.props["day"].astext)).where(
                Event.user_id == user_id, Event.name == end_card.EVENT
            )
        )
    ).scalar_one()
    if not end_card.in_trial(None if first is None else date.fromisoformat(first), day):
        return
    arm = end_card.end_card_arm(user_id)
    pick = None
    if arm == "card":
        pick = end_card.tomorrow_pick(await fresh_moves(conn, user_id, day))
    item_id = None if pick is None else await save_own_item(conn, pick.item)
    question = None if pick is None else pick.question
    props = end_card.end_card_props(arm, session_id, day, item_id, question)
    await conn.execute(insert(Event).values(user_id=user_id, name=end_card.EVENT, props=props))


async def save_end_rating(
    conn: AsyncConnection, user_id: UUID, session_id: UUID, rating: EndRating
) -> None:
    """Logs the one-tap end rating of a session with its D18 arm (design row D18b).

    Only a session with an end card can ask, so card and guest sessions never do. A repeat
    keeps the first rating and logs nothing.

    Raises:
        SessionNotFound: The user has no end card for the session.
        WrongStatus: The session does not ask for a rating.
    """
    card = (
        await conn.execute(
            select(Event.props).where(
                Event.user_id == user_id,
                Event.name == end_card.EVENT,
                Event.props["session_id"].astext == str(session_id),
            )
        )
    ).scalar_one_or_none()
    if card is None:
        raise SessionNotFound("Session not found")
    if not end_card.asks_rating(session_id):
        raise WrongStatus("This session does not ask for a rating.")
    if await has_end_rating(conn, user_id, session_id):
        return
    day = date.fromisoformat(card["day"])
    props = end_card.rating_props(card["arm"], session_id, day, rating)
    await conn.execute(
        insert(Event).values(user_id=user_id, name=end_card.RATING_EVENT, props=props)
    )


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
