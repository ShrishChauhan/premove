"""A Google-only user, with no Lichess account, against every signed-in route.

Each case sends one request and checks the status the route returns today. No route may
answer 500. Routes that need a Lichess account answer 404 or 422. The guard test fails
when a signed-in route ships without a case here.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import APP_URL, signed_in_routes
from fastapi import FastAPI
from sqlalchemy import func, insert
from sqlalchemy.ext.asyncio import AsyncConnection
from taskiq import InMemoryBroker
from test_authz import GUEST_UPLOAD, SUBSCRIPTION, TRAINING_SETTINGS
from test_coach_gateway import GOOD, FakeLlm, FakeStore, llm_reply
from test_coach_route import body as coach_body
from test_games import upload_body

from premove.auth.sessions import SESSION_COOKIE, create_session
from premove.coach.router import get_coach_client
from premove.coach.store import get_coach_store
from premove.db.models import User
from premove.jobs.names import PING
from premove.jobs.router import get_broker
from premove.main import create_app

pytestmark = pytest.mark.anyio

APP_ORIGIN = {"Origin": APP_URL}
# Any id. The Google user owns no games and no sessions.
SOME_ID = uuid4()

Send = Callable[[httpx.AsyncClient], Awaitable[httpx.Response]]
Setup = Callable[[FastAPI], None]


@dataclass(frozen=True)
class Case:
    """One request as the Google user, and the status the route returns today."""

    send: Send
    status: int
    setup: Setup | None = None


def get(path: str) -> Send:
    return lambda api: api.get(path, headers=APP_ORIGIN)


def post(path: str, body: Any = None) -> Send:
    return lambda api: api.post(path, json=body, headers=APP_ORIGIN)


def put(path: str, body: Any) -> Send:
    return lambda api: api.put(path, json=body, headers=APP_ORIGIN)


def fake_coach(app: FastAPI) -> None:
    # The coach case must not call an LLM. Same fakes as test_coach_route.
    client = httpx.AsyncClient(transport=httpx.MockTransport(FakeLlm(lambda _: llm_reply(GOOD))))
    store = FakeStore()
    app.dependency_overrides[get_coach_client] = lambda: client
    app.dependency_overrides[get_coach_store] = lambda: store


def memory_broker(app: FastAPI) -> None:
    # ASGITransport runs no lifespan, so app.state has no broker.
    broker = InMemoryBroker(await_inplace=True)

    async def ping() -> str:
        return "pong"

    broker.register_task(ping, task_name=PING)
    app.dependency_overrides[get_broker] = lambda: broker


ATTEMPT = {"item_id": str(SOME_ID), "correct": True, "hints_used": 0, "time_ms": 1000}

# One case per signed-in route, keyed as the app lists it.
EXPECTED: dict[tuple[str, str], Case] = {
    ("GET", "/me"): Case(get("/me"), 200),
    ("POST", "/auth/sign-out"): Case(post("/auth/sign-out"), 303),
    ("POST", "/coach/explain"): Case(post("/coach/explain", coach_body()), 200, fake_coach),
    ("GET", "/concepts"): Case(get("/concepts"), 200),
    ("PUT", "/concepts/{key}/rule"): Case(put("/concepts/no-such-card/rule", {"text": "x"}), 404),
    ("GET", "/focus"): Case(get("/focus"), 200),
    ("GET", "/focus/check-in"): Case(get("/focus/check-in"), 200),
    ("GET", "/focus/receipt"): Case(get("/focus/receipt"), 200),
    ("GET", "/focus/start"): Case(get("/focus/start"), 200),
    ("GET", "/focus/column"): Case(get("/focus/column"), 200),
    ("PUT", "/focus"): Case(put("/focus", {"focus": "better_move"}), 201),
    # No games, so no offer today.
    ("GET", "/focus/today"): Case(get("/focus/today"), 200),
    ("PUT", "/focus/today"): Case(put("/focus/today", {"focus": "better_move"}), 404),
    ("GET", "/games/pending"): Case(get("/games/pending"), 200),
    ("POST", "/games/{game_id}/analysis"): Case(
        post(f"/games/{SOME_ID}/analysis", upload_body()), 404
    ),
    ("GET", "/games/strips"): Case(get("/games/strips"), 200),
    ("POST", "/games/{game_id}/open"): Case(post(f"/games/{SOME_ID}/open"), 404),
    # Lichess import needs a Lichess account.
    ("GET", "/games/import"): Case(get("/games/import"), 404),
    ("POST", "/games/import"): Case(post("/games/import", {"lines": []}), 404),
    # Chess.com import needs a Chess.com link.
    ("GET", "/games/import/chesscom"): Case(get("/games/import/chesscom"), 404),
    ("POST", "/games/import/chesscom"): Case(post("/games/import/chesscom", {"lines": []}), 404),
    # The Google user has no sessions, so no item is theirs.
    ("GET", "/items/{item_id}/memory"): Case(get(f"/items/{SOME_ID}/memory"), 404),
    ("GET", "/linked-accounts"): Case(get("/linked-accounts"), 200),
    ("PUT", "/linked-accounts/chesscom"): Case(
        put("/linked-accounts/chesscom", {"username": "gina_plays"}), 200
    ),
    ("POST", "/jobs/ping"): Case(post("/jobs/ping"), 202, memory_broker),
    ("POST", "/me/delete"): Case(post("/me/delete"), 303),
    ("GET", "/me/export"): Case(get("/me/export"), 200),
    # The guest report waits until the user links an account on the report site.
    ("POST", "/guest-upload"): Case(post("/guest-upload", GUEST_UPLOAD), 409),
    ("GET", "/push/key"): Case(get("/push/key"), 404),
    ("PUT", "/push/subscription"): Case(put("/push/subscription", SUBSCRIPTION), 204),
    ("GET", "/push/reminder"): Case(get("/push/reminder"), 200),
    ("PUT", "/push/reminder"): Case(
        put("/push/reminder", {"choice": "off", "source": "control"}), 200
    ),
    ("GET", "/sessions/today"): Case(get("/sessions/today"), 200),
    ("GET", "/sessions/week"): Case(get("/sessions/week"), 200),
    ("GET", "/sessions/calibration"): Case(get("/sessions/calibration"), 200),
    ("POST", "/sessions/loss-review"): Case(
        post("/sessions/loss-review", {"game_id": str(SOME_ID)}), 404
    ),
    ("POST", "/sessions/card"): Case(post("/sessions/card", {"concept_key": "fork"}), 200),
    ("POST", "/sessions/{session_id}/start"): Case(post(f"/sessions/{SOME_ID}/start"), 404),
    ("POST", "/sessions/{session_id}/attempts"): Case(
        post(f"/sessions/{SOME_ID}/attempts", ATTEMPT), 404
    ),
    ("POST", "/sessions/{session_id}/complete"): Case(post(f"/sessions/{SOME_ID}/complete"), 404),
    ("GET", "/sessions/{session_id}/end-card"): Case(get(f"/sessions/{SOME_ID}/end-card"), 404),
    ("POST", "/sessions/{session_id}/end-rating"): Case(
        post(f"/sessions/{SOME_ID}/end-rating", {"rating": "good"}), 404
    ),
    ("POST", "/sessions/{session_id}/name"): Case(
        post(f"/sessions/{SOME_ID}/name", {"item_id": str(SOME_ID), "picked": "fork"}), 404
    ),
    ("GET", "/training-settings"): Case(get("/training-settings"), 200),
    ("PUT", "/training-settings"): Case(put("/training-settings", TRAINING_SETTINGS), 200),
}


async def sign_in_google_only(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    """Create a user as Google sign-in does, with no display name and no linked account."""
    query = (
        insert(User)
        .values(google_sub="google-sub-1", email="gina@example.com", age_confirmed_at=func.now())
        .returning(User.id)
    )
    user_id: UUID = (await db.execute(query)).scalar_one()
    api.cookies.set(SESSION_COOKIE, await create_session(db, user_id))
    # Finish setup, so each case shows the missing Lichess account, not "Setup not done".
    response = await api.put("/training-settings", json=TRAINING_SETTINGS, headers=APP_ORIGIN)
    assert response.status_code == 200


@pytest.mark.parametrize(
    "case", [pytest.param(case, id=f"{m} {p}") for (m, p), case in EXPECTED.items()]
)
async def test_google_only_user(
    case: Case, app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in_google_only(db, api)
    if case.setup is not None:
        case.setup(app)

    response = await case.send(api)

    assert response.status_code != 500
    assert response.status_code == case.status, response.text


@pytest.mark.parametrize("app_env", ["local", "production"])
def test_every_signed_in_route_has_a_case(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    routes = signed_in_routes(create_app())

    # A partial or empty walk must fail, not pass with nothing to check.
    assert ("GET", "/me") in routes
    assert len(routes) >= 20
    # Production leaves out the dev check route POST /jobs/ping.
    expected = set(EXPECTED) if app_env == "local" else set(EXPECTED) - {("POST", "/jobs/ping")}
    assert routes == expected
