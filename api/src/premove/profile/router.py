"""Guest upload: what a visitor made before sign-in, sent once after sign-in."""

import json
import re
from collections.abc import Callable, Coroutine
from typing import Annotated, Any, ClassVar, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from premove.auth.dependencies import CurrentUser
from premove.db.models import UCI_MOVE, GuestUpload, LinkedAccount
from premove.db.session import Db
from premove.sessions.guest import convert_guest_uploads
from premove.sessions.schemas import MAX_ITEM_MS, check_unaided

# Checked from the header, before the body is read.
MAX_BODY_BYTES = 256 * 1024
MAX_REPORT_BYTES = 64 * 1024
MAX_ATTEMPTS = 30

UciMove = Annotated[str, StringConstraints(pattern=f"^{UCI_MOVE}$")]
# A Lichess game id or a Chess.com game uuid. `GuestUploadIn` checks it fits the report site.
LICHESS_GAME_ID = re.compile(r"[A-Za-z0-9]{8}")
CHESSCOM_GAME_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
GameId = Annotated[
    str, StringConstraints(pattern=f"^({LICHESS_GAME_ID.pattern}|{CHESSCOM_GAME_ID.pattern})$")
]
GAME_IDS = {"lichess": LICHESS_GAME_ID, "chesscom": CHESSCOM_GAME_ID}


class LimitedBodyRoute(APIRoute):
    """A route that refuses a large or unsized body before FastAPI reads it.

    FastAPI parses the whole body before any check runs, so the check sits here.
    A subclass sets its own `max_body_bytes`.
    """

    max_body_bytes: ClassVar[int] = MAX_BODY_BYTES

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """Wrap the handler with the `Content-Length` check."""
        handler = super().get_route_handler()

        async def limited(request: Request) -> Response:
            # GET and HEAD carry no body, so they send no Content-Length.
            if request.method in ("GET", "HEAD"):
                return await handler(request)
            length = request.headers.get("content-length")
            if length is None:
                return JSONResponse(
                    {"detail": "Content-Length required"}, status.HTTP_411_LENGTH_REQUIRED
                )
            if not length.isdigit() or int(length) > self.max_body_bytes:
                return JSONResponse({"detail": "Body too large"}, status.HTTP_413_CONTENT_TOO_LARGE)
            return await handler(request)

        return limited


router = APIRouter(route_class=LimitedBodyRoute)


class GuestAttempt(BaseModel):
    """One try at one item of the guest's first session. Built in the browser.

    `correct` follows the `AttemptBody` rule: solved with no skip and no hint.
    `game_id` and `ply` name the item's origin, so a later task can turn it into rows.
    """

    model_config = ConfigDict(extra="forbid")

    # A guest has own-game items only. No puzzles.
    kind: Literal["better_move", "which_blunder", "anything_here", "conversion"]
    # The guest session has no stretch item.
    role: Literal["warm_up", "core", "close"]
    game_id: GameId
    ply: int = Field(ge=1)
    # The position, without move counters.
    epd: str = Field(min_length=1, max_length=100)
    solution_uci: list[UciMove] = Field(min_length=1, max_length=20)
    correct: bool
    hints_used: int = Field(ge=0, le=3)
    time_ms: int = Field(ge=0, le=MAX_ITEM_MS)
    skipped: bool = False

    @model_validator(mode="after")
    def _correct_means_unaided(self) -> "GuestAttempt":
        check_unaided(correct=self.correct, skipped=self.skipped, hints_used=self.hints_used)
        return self


class GuestReport(BaseModel):
    """The instant report. Only `provider` and `username` are checked. The rest is stored as sent.

    A report without `provider` comes from a client before Chess.com, so it is Lichess.
    """

    model_config = ConfigDict(extra="allow")

    provider: Literal["lichess", "chesscom"] = "lichess"
    username: str


class GuestUploadIn(BaseModel):
    """Body of `POST /guest-upload`."""

    client_id: UUID
    report: GuestReport
    attempts: list[GuestAttempt] = Field(max_length=MAX_ATTEMPTS)

    @field_validator("report")
    @classmethod
    def report_fits(cls, report: GuestReport) -> GuestReport:
        """Reject a report over 64 KB as JSON."""
        if len(json.dumps(report.model_dump()).encode()) > MAX_REPORT_BYTES:
            raise ValueError(f"report is over {MAX_REPORT_BYTES} bytes")
        return report

    @model_validator(mode="after")
    def _game_ids_fit_the_site(self) -> "GuestUploadIn":
        pattern = GAME_IDS[self.report.provider]
        for attempt in self.attempts:
            if not pattern.fullmatch(attempt.game_id):
                raise ValueError(f"game id {attempt.game_id} is not a {self.report.provider} id")
        return self


class GuestUploadSaved(BaseModel):
    """Answer to a guest upload. `stored` is False when the client id was seen before."""

    client_id: UUID
    stored: bool


@router.post(
    "/guest-upload",
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": GuestUploadSaved, "description": "Uploaded before"},
        409: {"description": "No linked account for the report site yet"},
    },
)
async def guest_upload(
    body: GuestUploadIn, user: CurrentUser, db: Db, response: Response
) -> GuestUploadSaved:
    """Store the guest's report and attempts once per client id.

    The report must match the user's linked account on the report site. Both sites
    compare lowercase names. A Chess.com link stores the lowercase name as its id.

    Raises:
        HTTPException: 409 when the user has no link on the report site yet. The client
            keeps the report and sends it again after linking. 422 when the report is for
            another player.
    """
    linked = (
        await db.execute(
            select(LinkedAccount.username).where(
                LinkedAccount.user_id == user.user_id,
                LinkedAccount.provider == body.report.provider,
            )
        )
    ).scalar_one_or_none()
    if linked is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="No linked account for this site"
        )
    if body.report.username.lower() != linked.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The report is for another player",
        )
    # Stored as sent. A report without `provider` stays without it and reads as Lichess.
    report: dict[str, Any] = body.report.model_dump(exclude_unset=True)
    attempts = [attempt.model_dump() for attempt in body.attempts]
    result = await db.execute(
        insert(GuestUpload)
        .values(user_id=user.user_id, client_id=body.client_id, report=report, attempts=attempts)
        .on_conflict_do_nothing(index_elements=["user_id", "client_id"])
        .returning(GuestUpload.id)
    )
    stored = result.scalar_one_or_none() is not None
    # Rows need the stored games. Without them the next import converts the attempts.
    await convert_guest_uploads(db, user.user_id)
    if not stored:
        response.status_code = status.HTTP_200_OK
    return GuestUploadSaved(client_id=body.client_id, stored=stored)
