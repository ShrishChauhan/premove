"""Focus routes: home status, check-in turns, the agreed focus and the game receipt."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status

from premove.auth.dependencies import CurrentUser
from premove.db.session import Db
from premove.focus.checkin import check_in
from premove.focus.proposal import evidence, source_for
from premove.focus.receipt import build_receipt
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
)
from premove.focus.store import (
    FocusRow,
    active_row,
    focus_status,
    insert_focus,
    read_timezone,
    receipt_moves,
)
from premove.focus.templates import LABELS, confirm_text, receipt_text, sample_text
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


@router.get("/receipt")
async def get_receipt(user: CurrentUser, db: Db) -> ReceiptAnswer:
    """Return where the focus cue came up in the user's newest games, and the sample.

    Reads the newest 5 analyzed games played after the first completed session. Null
    when none of them has a moment. Needs no setup: no local day is involved.
    """
    receipt = build_receipt(await receipt_moves(db, user.user_id))
    if receipt is None:
        return ReceiptAnswer(receipt=None)
    shown = receipt.shown
    return ReceiptAnswer(
        receipt=GameReceipt(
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
    )


def _active(row: FocusRow | None) -> FocusActive | None:
    if row is None:
        return None
    return FocusActive(kind=row.focus, label=LABELS[row.focus], ends_on=row.ends_on)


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
