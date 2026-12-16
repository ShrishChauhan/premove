"""FastAPI app factory and the app that uvicorn runs."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy.ext.asyncio import create_async_engine
from taskiq import AsyncBroker
from taskiq_redis import RedisStreamBroker

from premove import access_log
from premove.auth import rate_limit
from premove.auth.dependencies import require_user
from premove.auth.google_oauth import router as google_oauth_router
from premove.auth.oauth import router as oauth_router
from premove.auth.router import router as auth_router
from premove.coach import store as coach_store
from premove.coach.router import router as coach_router
from premove.concepts.router import router as concepts_router
from premove.db.engine import asyncpg_url, engine_options
from premove.focus.router import router as focus_router
from premove.games.imports import router as games_import_router
from premove.games.linked import router as linked_accounts_router
from premove.games.router import router as games_router
from premove.games.strips import router as games_strips_router
from premove.health.router import HealthCache
from premove.health.router import router as health_router
from premove.jobs.router import router as jobs_router
from premove.privacy.router import router as privacy_router
from premove.profile.router import router as profile_router
from premove.profile.training_settings import router as training_settings_router
from premove.push.router import router as push_router
from premove.puzzles.router import router as puzzles_router
from premove.sessions.cache import connect
from premove.sessions.router import router as sessions_router
from premove.settings import AppMode, get_settings

# Module routers. Each one needs auth on every route. Add new modules here.
MODULE_ROUTERS: list[APIRouter] = [
    auth_router,
    coach_router,
    concepts_router,
    focus_router,
    games_router,
    games_import_router,
    games_strips_router,
    jobs_router,
    linked_accounts_router,
    privacy_router,
    profile_router,
    push_router,
    puzzles_router,
    sessions_router,
    training_settings_router,
]

# Dev check routes. Production leaves them out, like the docs routes.
LOCAL_ONLY_ROUTERS: list[APIRouter] = [jobs_router]


def create_app(broker: AsyncBroker | None = None) -> FastAPI:
    """Build the API app.

    Args:
        broker: Broker for queued jobs. Tests pass their own. If None, the app
            connects to Valkey at startup.

    Returns:
        The app with public routes and module routers behind `require_user`.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Build the Valkey broker here, not at import, so tests can pass their own.
        # A stream broker redelivers jobs that a crashed worker never acknowledged.
        app.state.broker = broker or RedisStreamBroker(str(get_settings().valkey_url))
        # The engine opens no connection until the first request needs one.
        app.state.db_engine = create_async_engine(
            asyncpg_url(str(get_settings().database_url)), **engine_options(get_settings())
        )
        # The cache client connects on first use. Tests override `get_today_cache`.
        app.state.today_cache = connect(str(get_settings().valkey_url))
        # The rate limiter connects on first use. Tests override `get_rate_limiter`.
        app.state.rate_limiter = rate_limit.connect(str(get_settings().valkey_url))
        # The coach store and LLM client also connect on first use.
        app.state.coach_store = coach_store.connect(str(get_settings().valkey_url))
        app.state.coach_client = httpx.AsyncClient()
        await app.state.broker.startup()
        try:
            yield
        finally:
            await app.state.broker.shutdown()
            await app.state.today_cache.close()
            await app.state.rate_limiter.close()
            await app.state.coach_store.close()
            await app.state.coach_client.aclose()
            await app.state.db_engine.dispose()

    # Production hides /docs, /redoc and /openapi.json. app.openapi() still builds
    # the schema for the API client export.
    local = AppMode().app_env == "local"
    app = FastAPI(
        title="Premove API",
        lifespan=lifespan,
        docs_url="/docs" if local else None,
        redoc_url="/redoc" if local else None,
        openapi_url="/openapi.json" if local else None,
    )
    access_log.install()
    # One cache per process. It needs no settings, so it lives outside the lifespan.
    app.state.health_cache = HealthCache()

    # Public routes. Keep this list short. test_auth.py checks it.
    app.include_router(health_router)
    app.include_router(oauth_router)
    app.include_router(google_oauth_router)

    # Deny by default: every module router goes under require_user and the per-user limit.
    # FastAPI 0.163 nests included routers, so a route added later still gets these
    # dependencies.
    protected = APIRouter(dependencies=[Depends(require_user), Depends(rate_limit.rate_limit)])
    for router in MODULE_ROUTERS:
        if local or router not in LOCAL_ONLY_ROUTERS:
            protected.include_router(router)
    app.include_router(protected)

    return app


app = create_app()
