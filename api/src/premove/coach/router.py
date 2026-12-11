"""Coach routes: `POST /coach/explain`."""

from typing import Annotated, ClassVar

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status

from premove.auth.dependencies import CurrentUser
from premove.coach.facts import InvalidRequest
from premove.coach.gateway import CoachDeps, explain
from premove.coach.schemas import ExplainAnswer, ExplainRequest
from premove.coach.store import CoachStoreDep
from premove.profile.router import LimitedBodyRoute
from premove.settings import Settings, get_settings

MAX_BODY_BYTES = 8 * 1024
"""The largest valid request, with every probe, position and forbid, is about 5.5 KB (G2e3a)."""


class CoachBodyRoute(LimitedBodyRoute):
    """Refuse bodies over `MAX_BODY_BYTES` before FastAPI reads them."""

    max_body_bytes: ClassVar[int] = MAX_BODY_BYTES


router = APIRouter(prefix="/coach", tags=["coach"], route_class=CoachBodyRoute)


def get_coach_client(request: Request) -> httpx.AsyncClient:
    """The app's client for LLM calls. The lifespan in `main` builds it. Tests override this."""
    client: httpx.AsyncClient = request.app.state.coach_client
    return client


@router.post("/explain")
async def explain_move(
    body: ExplainRequest,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    store: CoachStoreDep,
    client: Annotated[httpx.AsyncClient, Depends(get_coach_client)],
) -> ExplainAnswer:
    """Explain one move from the browser engine's output.

    The server rebuilds the board facts and trusts the browser only for evals and lines. The
    answer cites the facts it uses. When the LLM is off, a budget is spent, the provider fails
    or the claim check drops every sentence, the answer is the facts as template text.
    Returns 422 when the FEN, the move or an engine line is not legal.
    """
    try:
        return await explain(body, user.user_id, CoachDeps(settings, client, store))
    except InvalidRequest as err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(err)) from None
