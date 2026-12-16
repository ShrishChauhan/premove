"""Focus routes: home status, check-in, the agreed focus, today's focus, receipt and start."""

from dataclasses import replace

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status

from premove.auth.dependencies import CurrentUser
from premove.db.session import Db
from premove.focus.checkin import check_in
from premove.focus.proposal import evidence, source_for
from premove.focus.receipt import Receipt, build_receipt
from premove.focus.schemas import (
    CheckInAnswer,
    FocusActive,
    FocusBody,
    FocusChoice,
    FocusProposal,
    FocusSaved,
    FocusStatus,
    GameReceipt,
    ReceiptAnswer,
    StartAnswer,
    ThinStart,
    TodayFocus,
    TodayFocusAnswer,
)
from premove.focus.start import START_CARD, start_bar, start_moment
from premove.focus.store import (
    FocusRow,
    OfferRow,
    active_row,
    choose_offer,
    day_offer,
    first_offer_day,
    focus_status,
    imported_games,
    insert_focus,
    insert_offer,
    log_start,
    meet_start_card,
    read_timezone,
    receipt_moves,
    session_started,
    start_moves,
)
from premove.focus.templates import LABELS, confirm_text, receipt_text, sample_text
from premove.focus.today import assign_arm, in_trial, today_offer
from premove.sessions.cache import TodayCacheDep
from premove.sessions.router import Now
from premove.sessions.store import recent_moves
from premove.sessions.today import SetupMissing, local_day

router = APIRouter(prefix="/focus", tags=["focus"])

SETUP_MISSING: dict[int | str, dict[str, str]] = {409: {"description": "Setup not done"}}


@router.get("", responses=SETUP_MISSING)
async def get_focus(user: CurrentUser, db: Db, now: Now) -> FocusStatus:
    """Return the focus that covers the user's local today, or `due` when none does.

    One query. No moves load, so the home page can call it on every open.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    try:
        return await focus_status(db, user.user_id, now)
    except SetupMissing as error:
        raise _setup_missing(error) from error


@router.get("/check-in", responses=SETUP_MISSING)
async def get_check_in(user: CurrentUser, db: Db, now: Now) -> CheckInAnswer:
    """Return the focus status and both check-in turns, built from the newest 20 games.

    Every sentence comes from a template filled with counts from stored engine facts.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    try:
        timezone = await read_timezone(db, user.user_id)
    except SetupMissing as error:
        raise _setup_missing(error) from error
    active = await active_row(db, user.user_id, local_day(timezone, now))
    recent = await recent_moves(db, user.user_id)
    turn = check_in(recent.moves, recent.games)
    return CheckInAnswer(
        due=active is None,
        active=_active(active),
        state=turn.state,
        games=turn.games,
        proposals=[
            FocusProposal(kind=p.kind, label=p.label, misses=p.misses, evidence=p.evidence)
            for p in turn.proposals
        ],
        choices=[FocusChoice(kind=c.kind, label=c.label) for c in turn.choices],
        propose_text=list(turn.propose_text),
        ask_text=list(turn.ask_text),
    )


@router.put(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={
        **SETUP_MISSING,
        200: {"model": FocusSaved, "description": "That focus is already active"},
    },
)
async def put_focus(
    body: FocusBody,
    user: CurrentUser,
    db: Db,
    now: Now,
    response: Response,
    cache: TodayCacheDep,
    background: BackgroundTasks,
) -> FocusSaved:
    """Save the focus the user agreed to, for 7 local days from today.

    When the active focus is already this kind, nothing is saved and the answer is 200
    with the active row. A repeat tap, even days later, keeps the week. A new save drops
    the cached session after the commit, so the next open builds with the focus.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    try:
        # Locks the user row, so a parallel double tap waits and then sees this save.
        timezone = await read_timezone(db, user.user_id, lock=True)
    except SetupMissing as error:
        raise _setup_missing(error) from error
    day = local_day(timezone, now)
    active = await active_row(db, user.user_id, day)
    if active is not None and active.focus == body.focus:
        response.status_code = status.HTTP_200_OK
        return _saved(active)
    recent = await recent_moves(db, user.user_id)
    source, misses = source_for(body.focus, evidence(recent.moves))
    saved = await insert_focus(db, user.user_id, body.focus, source, misses, day)
    background.add_task(cache.drop, user.user_id)
    return _saved(saved)


@router.get("/today", responses=SETUP_MISSING)
async def get_today_focus(
    user: CurrentUser, db: Db, now: Now, cache: TodayCacheDep, background: BackgroundTasks
) -> TodayFocusAnswer:
    """Return today's focus offer: two themes, the coach's pick and its reason (design row D13).

    The first call of a local day stores the offer with the user's trial arm. Later calls
    read it. No offer shows while a weekly focus is active, after the 14-day trial, or
    when no kind has enough misses. A new assigned offer drops the cached session after
    the commit, so the next open builds with the pick.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    try:
        timezone = await read_timezone(db, user.user_id)
    except SetupMissing as error:
        raise _setup_missing(error) from error
    day = local_day(timezone, now)
    if await active_row(db, user.user_id, day) is not None:
        return TodayFocusAnswer(offer=None)
    stored = await day_offer(db, user.user_id, day)
    if stored is not None:
        return TodayFocusAnswer(offer=_today(stored))
    if not in_trial(await first_offer_day(db, user.user_id), day):
        return TodayFocusAnswer(offer=None)
    recent = await recent_moves(db, user.user_id)
    offer = today_offer(evidence(recent.moves), recent.games)
    if offer is None:
        return TodayFocusAnswer(offer=None)
    arm = assign_arm(user.user_id)
    if await insert_offer(db, user.user_id, day, arm, offer) and arm == "assigned":
        background.add_task(cache.drop, user.user_id)
    stored = await day_offer(db, user.user_id, day)
    return TodayFocusAnswer(offer=None if stored is None else _today(stored))


@router.put(
    "/today",
    responses={
        **SETUP_MISSING,
        404: {"description": "No offer today"},
        422: {"description": "That theme is not on offer"},
    },
)
async def put_today_focus(
    body: FocusBody,
    user: CurrentUser,
    db: Db,
    now: Now,
    cache: TodayCacheDep,
    background: BackgroundTasks,
) -> TodayFocusAnswer:
    """Save the theme the user picked from today's offer, in the choice arm.

    The user may change the pick until today's session starts. A save drops the cached
    session after the commit, so the next open builds with the theme.

    Raises:
        HTTPException: 404 with no offer today. 409 before setup, in the assigned arm or
            once today's session has started. 422 for a theme not on offer.
    """
    try:
        timezone = await read_timezone(db, user.user_id)
    except SetupMissing as error:
        raise _setup_missing(error) from error
    day = local_day(timezone, now)
    # The lock makes two parallel picks run one after the other.
    stored = await day_offer(db, user.user_id, day, lock=True)
    if stored is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No offer today")
    if stored.arm == "assigned":
        raise HTTPException(status.HTTP_409_CONFLICT, "Today's focus is assigned")
    if body.focus not in (stored.pick, stored.other):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "That theme is not on offer")
    if await session_started(db, user.user_id, day):
        raise HTTPException(status.HTTP_409_CONFLICT, "Today's session has started")
    await choose_offer(db, user.user_id, day, body.focus)
    background.add_task(cache.drop, user.user_id)
    return TodayFocusAnswer(offer=_today(replace(stored, chosen=body.focus)))


@router.get("/receipt")
async def get_receipt(user: CurrentUser, db: Db) -> ReceiptAnswer:
    """Return where the focus cue came up in the user's newest games, and the sample.

    Reads the newest 5 analyzed games played after the first completed session. Null
    when none of them has a moment. Needs no setup: no local day is involved.
    """
    receipt = build_receipt(await receipt_moves(db, user.user_id))
    return ReceiptAnswer(receipt=None if receipt is None else _receipt(receipt))


@router.get("/start")
async def get_start(user: CurrentUser, db: Db) -> StartAnswer:
    """Return Today's start for a user with under 5 imported games (design row D24).

    Null at 5 or more games. Else the bar and the certified moment Today leads with, from
    the newest analyzed games. A shown moment meets its card in Collection. The first start
    logs `thin_start`, and so does the first one with a moment. Needs no setup.
    """
    games = await imported_games(db, user.user_id)
    bar = start_bar(games)
    if bar is None:
        return StartAnswer(start=None)
    start = start_moment(await start_moves(db, user.user_id))
    if start is not None:
        await meet_start_card(db, user.user_id)
    await log_start(db, user.user_id, games, None if start is None else START_CARD)
    return StartAnswer(
        start=ThinStart(
            games=bar.games,
            left=bar.left,
            bar=bar.text,
            moment=None if start is None else _receipt(start),
        )
    )


def _receipt(receipt: Receipt) -> GameReceipt:
    shown = receipt.shown
    return GameReceipt(
        played_at=shown.move.played_at,
        speed=shown.move.speed,
        color=shown.color,
        outcome=shown.outcome,
        move_number=shown.move_number,
        move_uci=shown.move.move_uci,
        fen=shown.fen_after,
        text=receipt_text(shown),
        sample=sample_text(receipt.games, receipt.came_up, receipt.held),
    )


def _active(row: FocusRow | None) -> FocusActive | None:
    if row is None:
        return None
    return FocusActive(kind=row.focus, label=LABELS[row.focus], ends_on=row.ends_on)


def _today(row: OfferRow) -> TodayFocus:
    return TodayFocus(
        day=row.day,
        arm=row.arm,
        pick=FocusChoice(kind=row.pick, label=LABELS[row.pick]),
        other=FocusChoice(kind=row.other, label=LABELS[row.other]),
        reason=row.reason,
        chosen=row.chosen,
    )


def _saved(row: FocusRow) -> FocusSaved:
    return FocusSaved(
        kind=row.focus,
        label=LABELS[row.focus],
        source=row.source,
        starts_on=row.starts_on,
        ends_on=row.ends_on,
        confirm=confirm_text(row.focus, row.ends_on),
    )


def _setup_missing(error: SetupMissing) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
