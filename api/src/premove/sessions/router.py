"""Session routes: today's training session, card sessions, their progress, and the week."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status

from premove.auth.dependencies import CurrentUser
from premove.concepts import naming, worked
from premove.concepts.match import CARD_KEYS
from premove.concepts.rules import open_keys, rule_arm, with_rules
from premove.concepts.store import practised_keys, rule_rows
from premove.db.session import Db
from premove.sessions import how_sure, play_it_out
from premove.sessions.cache import TodayCacheDep
from premove.sessions.ghost import with_ghosts
from premove.sessions.human_hint import needs_rating, with_hint
from premove.sessions.loss_review import review_arm
from premove.sessions.loss_review_store import own_loss
from premove.sessions.progress import (
    ItemNotInSession,
    NotAChoice,
    SessionNotFound,
    WrongStatus,
    complete_session,
    save_attempt,
    save_end_rating,
    save_name,
    start_session,
)
from premove.sessions.punish import with_arms
from premove.sessions.schemas import (
    AttemptBody,
    Calibration,
    CardBody,
    EndCard,
    EndRatingBody,
    LossReviewBody,
    NameBody,
    NameResult,
    SessionStatus,
    TodaySession,
    WeekRhythm,
)
from premove.sessions.slide_items import without_ideas
from premove.sessions.store import (
    calibration,
    current_rating,
    first_event_day,
    first_how_sure_day,
    met_keys,
    rating_median,
    read_end_card,
    worked_log,
)
from premove.sessions.today import (
    SetupMissing,
    card_session,
    local_day,
    loss_review_session,
    today_session,
)
from premove.sessions.week import load_week
from premove.sessions.why_check import with_why
from premove.settings import Settings, get_settings

router = APIRouter(prefix="/sessions", tags=["sessions"])


def utc_now() -> datetime:
    """The current instant. Tests override it to fix the user's local day."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(utc_now)]

PROGRESS_ERRORS: dict[int | str, dict[str, str]] = {
    404: {"description": "No such session for this user"},
    409: {"description": "The session status does not allow the call"},
}


@router.get("/today", responses={409: {"description": "Setup not done"}})
async def get_today(
    user: CurrentUser,
    db: Db,
    now: Now,
    cache: TodayCacheDep,
    background: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TodaySession:
    """Return today's session. The first call of the user's local day builds and saves it.

    A cached entry for the same local day answers with no session query. The empty
    case is not cached, so the next open after an import builds. The entry is stored
    in a background task, which runs after `get_db` commits the row. Own-game items carry
    their D3 arm, set here so cached entries get it too. The D11 ghost is cleared here on
    none-arm items. The D20 arm is set here inside the user's trial. The D17 rule ask and
    quote are read here too. So is the D21 naming quiz, name arm inside the trial only, and
    the D23 worked example. The G4 why arm comes after it, so worked items get none. The G12
    hint arm comes last, with the user's rating on human-arm items. The G16 slide item gets
    the same rating, and its c12c idea only with that flag on.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    cached = await cache.get(user.user_id)
    if cached is not None and local_day(cached.timezone, now) == cached.day:
        return await _finish(db, cached, user.user_id, settings)
    try:
        entry = await today_session(db, user.user_id, now, settings.slide_items_enabled)
    except SetupMissing as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    if entry.status != "empty":
        background.add_task(cache.put, user.user_id, entry)
    return await _finish(db, entry, user.user_id, settings)


async def _finish(db: Db, session: TodaySession, user_id: UUID, settings: Settings) -> TodaySession:
    """The stored or cached session with its arms and extras. The c12c flag clears ideas."""
    if not settings.slide_ideas_enabled:
        session = without_ideas(session)
    session = with_ghosts(with_arms(session, user_id), user_id)
    return await _with_extras(db, session, user_id)


async def _with_extras(db: Db, session: TodaySession, user_id: UUID) -> TodaySession:
    """The daily session with its D20, D21, D23, D17, G4 and G12 fields, and the G16 rating."""
    session = await _with_names(db, await _with_how_sure(db, session, user_id), user_id)
    session = await _with_rules(db, user_id, await _with_worked(db, session, user_id))
    rated = needs_rating(session, user_id) or play_it_out.needs_rating(session)
    rating = await current_rating(db, user_id) if rated else None
    session = play_it_out.with_rating(session, rating)
    return with_hint(with_why(session, user_id), user_id, rating)


async def _with_worked(db: Db, session: TodaySession, user_id: UUID) -> TodaySession:
    """Sets the D23 worked example on the first item of each new card, inside the trial.

    The reads run only when an item has a tactics card the user may not have met.
    """
    keys = {key for item in session.items if (key := naming.name_target(item.concepts))}
    if session.status == "empty" or not keys:
        return session
    log = await worked_log(db, user_id)
    first = min((day for day, _ in log.values()), default=None)
    if not worked.in_trial(first, session.day) or keys <= set(log):
        return session
    met = await met_keys(db, user_id, keys)
    picks = worked.worked_pick(session.items, met, set(log), await rating_median(db, user_id))
    return worked.with_worked(session, user_id, picks)


async def _with_names(db: Db, session: TodaySession, user_id: UUID) -> TodaySession:
    """Sets the D21 quiz on each item in the name arm, inside the user's 21-day trial."""
    if session.status == "empty" or naming.name_arm(user_id) != "name":
        return session
    first = await first_event_day(db, user_id, naming.SEEN_EVENT)
    return naming.with_names(session) if naming.in_trial(first, session.day) else session


async def _with_how_sure(db: Db, session: TodaySession, user_id: UUID) -> TodaySession:
    """Sets the D20 arm on a daily session with items, inside the user's 21-day trial."""
    if session.status == "empty" or not how_sure.in_trial(
        await first_how_sure_day(db, user_id), session.day
    ):
        return session
    return session.model_copy(update={"how_sure": how_sure.how_sure_arm(user_id)})


@router.post(
    "/card",
    responses={404: {"description": "No such card"}, 409: {"description": "Setup not done"}},
)
async def post_card(body: CardBody, user: CurrentUser, db: Db, now: Now) -> TodaySession:
    """Return today's session of one card, 4 positions of its idea (design row D10).

    The first call of the local day builds it: own-game positions first, then puzzles. A
    repeat returns the same row in any status. `empty` means fewer than 4 positions. It is
    an extra session: start, attempts and complete use the routes below. Its completion is
    one knight hop and writes no end card. Today's daily session does not change.

    Raises:
        HTTPException: 404 for an unknown card, 409 when the user has not finished setup.
    """
    if body.concept_key not in CARD_KEYS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such card")
    try:
        session = await card_session(db, user.user_id, body.concept_key, now)
    except SetupMissing as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    session = await _with_rules(db, user.user_id, with_arms(session, user.user_id))
    return with_why(session, user.user_id)


@router.post(
    "/loss-review",
    responses={404: {"description": "No review to offer"}, 409: {"description": "Setup not done"}},
)
async def post_loss_review(
    body: LossReviewBody,
    user: CurrentUser,
    db: Db,
    now: Now,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TodaySession:
    """Return today's review of one lost game: up to 2 critical moments (row G13).

    The first call of the local day builds it. A repeat returns the same row in any status.
    `empty` means the game has no mistake or blunder. It is an extra session like a card
    session: one knight hop, no end card.

    Raises:
        HTTPException: 404 with the flag off, in the control arm, or for a game that is not
            the user's analyzed loss. 409 when the user has not finished setup.
    """
    if (
        not settings.loss_review_enabled
        or review_arm(user.user_id) != "review"
        or not await own_loss(db, user.user_id, body.game_id)
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No review to offer")
    try:
        session = await loss_review_session(db, user.user_id, body.game_id, now)
    except SetupMissing as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    session = await _with_rules(db, user.user_id, with_arms(session, user.user_id))
    return with_why(session, user.user_id)


async def _with_rules[S: TodaySession](db: Db, user_id: UUID, session: S) -> S:
    """The session with each item's D17 rule ask and quote, from the user's met cards.

    The solves read runs only when a met card was never offered and is in the prompt arm.
    """
    rows = await rule_rows(db, user_id, {key for item in session.items for key in item.concepts})
    practised: set[str] = set()
    if session.session_id is not None and any(
        rule_arm(user_id, key) == "prompt" for key in open_keys(rows)
    ):
        practised = await practised_keys(db, user_id, session.session_id)
    return with_rules(session, user_id, rows, practised)


@router.get("/week", responses={409: {"description": "Setup not done"}})
async def get_week(user: CurrentUser, db: Db, now: Now) -> WeekRhythm:
    """Return the user's weekly knight journey: hops this week, weeks kept, the fresh start.

    Each completed session is one hop. A week starts on Monday in the user's timezone.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    try:
        return await load_week(db, user.user_id, now)
    except SetupMissing as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


@router.get("/calibration")
async def get_calibration(user: CurrentUser, db: Db) -> Calibration:
    """Return the user's How sure? answers (design row D20): all, sure, and sure and right.

    Only unskipped attempts with a confidence count. The web shows the line after 20.
    """
    return await calibration(db, user.user_id)


@router.post("/{session_id}/start", responses=PROGRESS_ERRORS)
async def start(
    session_id: UUID, user: CurrentUser, db: Db, cache: TodayCacheDep, background: BackgroundTasks
) -> SessionStatus:
    """Start a scheduled session. A started session never rebuilds. A repeat call is a no-op.

    The cached entry drops after the commit, so the next open shows `started`.

    Raises:
        HTTPException: 404 for a session that is not the user's, 409 for a completed or
            missed session.
    """
    try:
        result = await start_session(db, user.user_id, session_id)
    except (SessionNotFound, WrongStatus) as error:
        raise _http_error(error) from error
    background.add_task(cache.drop, user.user_id)
    return SessionStatus(session_id=session_id, status=result)


@router.post(
    "/{session_id}/attempts",
    status_code=status.HTTP_201_CREATED,
    responses={**PROGRESS_ERRORS, 200: {"description": "The item already had a result"}},
)
async def add_attempt(
    session_id: UUID,
    body: AttemptBody,
    user: CurrentUser,
    db: Db,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SessionStatus:
    """Save the result of one item of a started session. A repeat for the item keeps the first.

    Raises:
        HTTPException: 404 for a session that is not the user's, 409 when the session is
            not started, 422 when the session does not hold the item.
    """
    try:
        created = await save_attempt(
            db, user.user_id, session_id, body, settings.graded_scoring_enabled
        )
    except (SessionNotFound, WrongStatus, ItemNotInSession) as error:
        raise _http_error(error) from error
    if not created:
        response.status_code = status.HTTP_200_OK
    return SessionStatus(session_id=session_id, status="started")


@router.post("/{session_id}/complete", responses=PROGRESS_ERRORS)
async def complete(
    session_id: UUID,
    user: CurrentUser,
    db: Db,
    now: Now,
    cache: TodayCacheDep,
    background: BackgroundTasks,
) -> SessionStatus:
    """Complete a started session once every item has a result. A repeat call is a no-op.

    The cached entry drops after the commit, so the next open shows `completed`.

    Raises:
        HTTPException: 404 for a session that is not the user's, 409 when the session is
            not started or an item has no result.
    """
    try:
        result = await complete_session(db, user.user_id, session_id, now)
    except (SessionNotFound, WrongStatus) as error:
        raise _http_error(error) from error
    background.add_task(cache.drop, user.user_id)
    return SessionStatus(session_id=session_id, status=result)


@router.post(
    "/{session_id}/name",
    responses={
        404: {"description": "No such session for this user"},
        409: {"description": "The item asks for no name"},
        422: {"description": "The item or the pick does not fit the session"},
    },
)
async def name_idea(session_id: UUID, body: NameBody, user: CurrentUser, db: Db) -> NameResult:
    """Save the idea the user named after a correct answer (design row D21).

    A right name meets the asked card. A repeat for the item answers as the first did.

    Raises:
        HTTPException: 404 for a session that is not the user's. 409 for a card session,
            the plain arm, after the trial, or an item with no correct attempt. 422 for an
            item the session does not hold or a pick outside the chips.
    """
    try:
        return await save_name(db, user.user_id, session_id, body)
    except (SessionNotFound, WrongStatus, ItemNotInSession, NotAChoice) as error:
        raise _http_error(error) from error


@router.get("/{session_id}/end-card", responses={404: {"description": "No end card"}})
async def get_end_card(session_id: UUID, user: CurrentUser, db: Db) -> EndCard:
    """Return the end card of a completed session (design row D18): the arm, tomorrow's position.

    The first completion inside the user's 14-day trial writes it.

    Raises:
        HTTPException: 404 when the session is not the user's or has no end card.
    """
    card = await read_end_card(db, user.user_id, session_id)
    if card is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No end card")
    return card


@router.post(
    "/{session_id}/end-rating",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"description": "No end card"},
        409: {"description": "The session asks for no rating"},
    },
)
async def end_rating(session_id: UUID, body: EndRatingBody, user: CurrentUser, db: Db) -> None:
    """Save the one-tap end rating of a completed session (design row D18b).

    A repeat keeps the first rating.

    Raises:
        HTTPException: 404 when the session is not the user's or has no end card, 409 when
            the session does not ask for a rating.
    """
    try:
        await save_end_rating(db, user.user_id, session_id, body.rating)
    except (SessionNotFound, WrongStatus) as error:
        raise _http_error(error) from error


def _http_error(error: Exception) -> HTTPException:
    """Maps a progress error to its status code."""
    if isinstance(error, SessionNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(error))
    if isinstance(error, ItemNotInSession | NotAChoice):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
    return HTTPException(status.HTTP_409_CONFLICT, str(error))
