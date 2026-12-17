"""User A against user B for every signed-in route.

Each case sends one request as A. The runner then checks that the status matches, that
B's rows did not change, and that the answer holds nothing of B's. The guard test fails
when a signed-in route ships without a case here.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import APP_URL, make_test_settings, signed_in_routes
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection
from taskiq import InMemoryBroker
from test_coach_gateway import GOOD, FakeLlm, FakeStore, llm_reply
from test_coach_route import body as coach_body
from test_games import upload_body
from user_seed import two_users

from premove.coach.router import get_coach_client
from premove.coach.store import get_coach_store
from premove.db.models import LinkedAccount, TrainingSession
from premove.jobs.names import PING
from premove.jobs.router import get_broker
from premove.main import create_app
from premove.privacy.tables import USER_TABLES
from premove.settings import get_settings

pytestmark = pytest.mark.anyio

# State-changing routes check the Origin header. Every case sends it, so none stops there.
APP_ORIGIN = {"Origin": APP_URL}


@dataclass(frozen=True)
class World:
    """Ids the cases need. The client holds A's cookie."""

    app: FastAPI
    a: UUID
    b: UUID
    a_session: UUID
    b_session: UUID
    b_game: UUID
    b_item: UUID


Send = Callable[[httpx.AsyncClient, World], Awaitable[httpx.Response]]
Setup = Callable[[AsyncConnection, httpx.AsyncClient, World], Awaitable[None]]


@dataclass(frozen=True)
class Case:
    """One request as A. `status` is what the route returns today with A's own data."""

    name: str
    send: Send
    status: int
    # Checked when set, to tell a handler 422 from a body validation 422.
    detail: str | None = None
    setup: Setup | None = None


def get(path: str) -> Send:
    return lambda api, _: api.get(path, headers=APP_ORIGIN)


def post(path: str, body: Any = None) -> Send:
    return lambda api, _: api.post(path, json=body, headers=APP_ORIGIN)


def put(path: str, body: Any) -> Send:
    return lambda api, _: api.put(path, json=body, headers=APP_ORIGIN)


async def fake_coach(_: AsyncConnection, __: httpx.AsyncClient, world: World) -> None:
    # The coach case must not call an LLM. Same fakes as test_coach_route.
    client = httpx.AsyncClient(transport=httpx.MockTransport(FakeLlm(lambda _: llm_reply(GOOD))))
    store = FakeStore()
    world.app.dependency_overrides[get_coach_client] = lambda: client
    world.app.dependency_overrides[get_coach_store] = lambda: store


async def memory_broker(_: AsyncConnection, __: httpx.AsyncClient, world: World) -> None:
    # ASGITransport runs no lifespan, so app.state has no broker.
    broker = InMemoryBroker(await_inplace=True)

    async def ping() -> str:
        return "pong"

    broker.register_task(ping, task_name=PING)
    world.app.dependency_overrides[get_broker] = lambda: broker


async def start_a_session(_: AsyncConnection, api: httpx.AsyncClient, world: World) -> None:
    response = await api.post(f"/sessions/{world.a_session}/start", headers=APP_ORIGIN)
    assert response.status_code == 200


async def b_offer_today(db: AsyncConnection, _: httpx.AsyncClient, world: World) -> None:
    # Moves B's seeded offer to B's local today. A has none today, so A's pick finds nothing.
    await db.execute(
        text(
            "UPDATE focus_offers o SET day = (now() AT TIME ZONE u.timezone)::date"
            " FROM users u WHERE u.id = o.user_id AND o.user_id = :b"
        ),
        {"b": world.b},
    )


def attempt(item: UUID) -> dict[str, Any]:
    return {"item_id": str(item), "correct": True, "hints_used": 0, "time_ms": 1000}


def b_attempt_in_a_session(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    return api.post(
        f"/sessions/{world.a_session}/attempts", json=attempt(world.b_item), headers=APP_ORIGIN
    )


def b_session(action: str) -> Send:
    def send(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
        body = attempt(world.b_item) if action == "attempts" else None
        return api.post(f"/sessions/{world.b_session}/{action}", json=body, headers=APP_ORIGIN)

    return send


def b_end_card(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    return api.get(f"/sessions/{world.b_session}/end-card", headers=APP_ORIGIN)


def b_end_rating(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    body = {"rating": "good"}
    return api.post(f"/sessions/{world.b_session}/end-rating", json=body, headers=APP_ORIGIN)


def b_name(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    body = {"item_id": str(world.b_item), "picked": "fork"}
    return api.post(f"/sessions/{world.b_session}/name", json=body, headers=APP_ORIGIN)


def b_game_analysis(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    return api.post(f"/games/{world.b_game}/analysis", json=upload_body(), headers=APP_ORIGIN)


def b_item_memory(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    return api.get(f"/items/{world.b_item}/memory", headers=APP_ORIGIN)


def b_game_open(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    return api.post(f"/games/{world.b_game}/open", headers=APP_ORIGIN)


def b_loss_review(api: httpx.AsyncClient, world: World) -> Awaitable[httpx.Response]:
    return api.post(
        "/sessions/loss-review", json={"game_id": str(world.b_game)}, headers=APP_ORIGIN
    )


async def loss_review_on(_: AsyncConnection, __: httpx.AsyncClient, world: World) -> None:
    on = make_test_settings().model_copy(update={"loss_review_enabled": True})
    world.app.dependency_overrides[get_settings] = lambda: on


GUEST_UPLOAD = {
    "client_id": "6f1c9c2e-8a5b-4f7e-9d3a-2b1c0e4f5a6d",
    "report": {"username": "Alice", "sample": {"games": 50}},
    "attempts": [],
}
SUBSCRIPTION = {
    "endpoint": "https://fcm.googleapis.com/fcm/send/alice-new",
    "keys": {"p256dh": "alice-new-key", "auth": "alice-new-auth"},
}
TRAINING_SETTINGS = {
    "cue_time": "19:30",
    "session_minutes": 10,
    "weekly_target": 4,
    "timezone": "Asia/Kolkata",
}

# One entry per signed-in route, keyed as the app lists it. Path and body ids are B's
# wherever the route takes one.
CASES: dict[tuple[str, str], list[Case]] = {
    ("GET", "/me"): [Case("own profile", get("/me"), 200)],
    ("POST", "/auth/sign-out"): [Case("own session only", post("/auth/sign-out"), 303)],
    ("POST", "/coach/explain"): [
        Case("no user data", post("/coach/explain", coach_body()), 200, setup=fake_coach)
    ],
    ("GET", "/concepts"): [Case("own concepts", get("/concepts"), 200)],
    ("PUT", "/concepts/{key}/rule"): [
        Case("own cards only", put("/concepts/no-such-card/rule", {"text": "x"}), 404)
    ],
    ("GET", "/focus"): [Case("own focus", get("/focus"), 200)],
    ("GET", "/focus/check-in"): [Case("own check-in", get("/focus/check-in"), 200)],
    ("GET", "/focus/receipt"): [Case("own games", get("/focus/receipt"), 200)],
    ("GET", "/focus/start"): [Case("own games", get("/focus/start"), 200)],
    ("GET", "/focus/column"): [Case("own games", get("/focus/column"), 200)],
    ("PUT", "/focus"): [Case("own focus", put("/focus", {"focus": "better_move"}), 201)],
    ("GET", "/focus/today"): [Case("own offer", get("/focus/today"), 200)],
    ("PUT", "/focus/today"): [
        Case(
            "B's offer today",
            put("/focus/today", {"focus": "better_move"}),
            404,
            detail="No offer today",
            setup=b_offer_today,
        )
    ],
    ("GET", "/games/pending"): [Case("own games", get("/games/pending"), 200)],
    ("POST", "/games/{game_id}/analysis"): [Case("B's game id", b_game_analysis, 404)],
    ("GET", "/games/strips"): [Case("own games", get("/games/strips"), 200)],
    ("POST", "/games/{game_id}/open"): [Case("B's game id", b_game_open, 404)],
    ("GET", "/games/import"): [Case("own account", get("/games/import"), 200)],
    ("POST", "/games/import"): [Case("own account", post("/games/import", {"lines": []}), 201)],
    # A has a Chess.com link too (user_seed). The routes reach only A's own.
    ("GET", "/games/import/chesscom"): [Case("own account", get("/games/import/chesscom"), 200)],
    ("POST", "/games/import/chesscom"): [
        Case("own account", post("/games/import/chesscom", {"lines": []}), 201)
    ],
    ("GET", "/items/{item_id}/memory"): [Case("B's item id", b_item_memory, 404)],
    ("GET", "/linked-accounts"): [Case("own links", get("/linked-accounts"), 200)],
    # A signs in with Lichess, so linking is refused. B's link stays.
    ("PUT", "/linked-accounts/chesscom"): [
        Case("B's name", put("/linked-accounts/chesscom", {"username": "bob"}), 409)
    ],
    ("POST", "/jobs/ping"): [Case("no user data", post("/jobs/ping"), 202, setup=memory_broker)],
    ("POST", "/me/delete"): [Case("own account only", post("/me/delete"), 303)],
    ("GET", "/me/export"): [Case("own rows only", get("/me/export"), 200)],
    ("POST", "/guest-upload"): [Case("own upload", post("/guest-upload", GUEST_UPLOAD), 201)],
    ("GET", "/push/key"): [Case("no user data", get("/push/key"), 404)],
    # A new endpoint, not B's. Sending B's endpoint moves that row to A by design: the
    # endpoint is a secret only the browser holds, and a shared browser belongs to whoever
    # subscribed last. test_push_routes covers that move.
    ("PUT", "/push/subscription"): [
        Case("new endpoint", put("/push/subscription", SUBSCRIPTION), 204)
    ],
    ("GET", "/push/reminder"): [Case("own state", get("/push/reminder"), 200)],
    ("PUT", "/push/reminder"): [
        Case("own state", put("/push/reminder", {"choice": "off", "source": "control"}), 200)
    ],
    ("GET", "/sessions/today"): [Case("own session", get("/sessions/today"), 200)],
    ("GET", "/sessions/week"): [Case("own sessions", get("/sessions/week"), 200)],
    ("GET", "/sessions/calibration"): [Case("own attempts", get("/sessions/calibration"), 200)],
    ("POST", "/sessions/loss-review"): [
        Case("B's game id", b_loss_review, 404, setup=loss_review_on)
    ],
    ("POST", "/sessions/card"): [
        Case("own games", post("/sessions/card", {"concept_key": "hanging-piece"}), 200)
    ],
    ("POST", "/sessions/{session_id}/start"): [Case("B's session id", b_session("start"), 404)],
    ("POST", "/sessions/{session_id}/attempts"): [
        Case("B's session id", b_session("attempts"), 404),
        Case(
            "B's item id in A's session",
            b_attempt_in_a_session,
            422,
            detail="The item is not in this session.",
            setup=start_a_session,
        ),
    ],
    ("POST", "/sessions/{session_id}/complete"): [
        Case("B's session id", b_session("complete"), 404)
    ],
    ("GET", "/sessions/{session_id}/end-card"): [Case("B's session id", b_end_card, 404)],
    ("POST", "/sessions/{session_id}/end-rating"): [Case("B's session id", b_end_rating, 404)],
    ("POST", "/sessions/{session_id}/name"): [Case("B's session id", b_name, 404)],
    ("GET", "/training-settings"): [Case("own settings", get("/training-settings"), 200)],
    ("PUT", "/training-settings"): [
        Case("own settings", put("/training-settings", TRAINING_SETTINGS), 200)
    ],
}


async def snapshot(db: AsyncConnection, user_id: UUID) -> dict[str, list[dict[str, Any]]]:
    """Every row the owner filters find for the user, in a stable order."""
    result = {}
    for table, owned in USER_TABLES.items():
        rows = [dict(row) for row in (await db.execute(owned(user_id))).mappings()]
        result[table] = sorted(rows, key=repr)
    return result


def markers(user_id: UUID, rows: dict[str, list[dict[str, Any]]]) -> set[str]:
    """The user's id and every id in the user's rows."""
    values = (value for table in rows.values() for row in table for value in row.values())
    return {str(user_id)} | {str(value) for value in values if isinstance(value, UUID)}


async def make_world(app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient) -> World:
    a, b = await two_users(db, api)

    async def first_session(user_id: UUID) -> UUID:
        query = select(TrainingSession.id).where(TrainingSession.user_id == user_id)
        session_id: UUID = (await db.execute(query)).scalar_one()
        return session_id

    b_rows = await snapshot(db, b)
    b_account = await db.scalar(select(LinkedAccount.id).where(LinkedAccount.user_id == b))
    b_game = next(row["id"] for row in b_rows["games"] if row["linked_account_id"] == b_account)
    return World(
        app=app,
        a=a,
        b=b,
        a_session=await first_session(a),
        b_session=await first_session(b),
        b_game=b_game,
        b_item=b_rows["items"][0]["id"],
    )


def case_params() -> list[Any]:
    return [
        pytest.param(case, id=f"{method} {path} {case.name}")
        for (method, path), cases in CASES.items()
        for case in cases
    ]


@pytest.mark.parametrize("case", case_params())
async def test_a_cannot_reach_b(
    case: Case, app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    world = await make_world(app, db, api)
    if case.setup is not None:
        await case.setup(db, api, world)
    before = await snapshot(db, world.b)

    response = await case.send(api, world)

    assert response.status_code == case.status, response.text
    if case.detail is not None:
        assert response.json() == {"detail": case.detail}
    assert await snapshot(db, world.b) == before
    text = response.text
    # Lowercase first, so "Bob" (B's username) and any case of B's email both count.
    assert "bob" not in text.lower()
    assert [marker for marker in markers(world.b, before) if marker in text] == []


# Production leaves out the dev check routes in LOCAL_ONLY_ROUTERS.
LOCAL_ONLY = {("POST", "/jobs/ping")}


@pytest.mark.parametrize("app_env", ["local", "production"])
def test_every_signed_in_route_has_a_case(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    routes = signed_in_routes(create_app())

    # A partial or empty walk must fail, not pass with nothing to check.
    assert ("GET", "/me") in routes
    assert len(routes) >= 20
    expected = set(CASES) if app_env == "local" else set(CASES) - LOCAL_ONLY
    assert routes == expected
