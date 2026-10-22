from collections.abc import Callable
from typing import Any

import pytest
from conftest import no_db
from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from premove import main
from premove.auth.dependencies import require_user
from premove.db.session import get_db
from premove.main import create_app

PUBLIC_PATHS = {"/healthz", "/auth/lichess/start", "/auth/lichess/callback"}


def _add_protected_route(app: FastAPI) -> None:
    router = APIRouter(dependencies=[Depends(require_user)])

    @router.get("/test-protected")
    async def protected() -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(router)


def test_protected_route_401_without_cookie(app: FastAPI) -> None:
    _add_protected_route(app)

    response = TestClient(app).get("/test-protected")

    assert response.status_code == 401
    assert response.json() == {"detail": "Not signed in"}


def test_module_router_route_401_without_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    sample = APIRouter()

    @sample.get("/sample")
    async def sample_route() -> dict[str, str]:
        return {"ok": "yes"}

    monkeypatch.setattr(main, "MODULE_ROUTERS", [sample])
    app = create_app()
    app.dependency_overrides[get_db] = no_db

    response = TestClient(app).get("/sample")

    assert response.status_code == 401


def _dependency_calls(dependant: Dependant) -> set[Callable[..., Any]]:
    calls: set[Callable[..., Any]] = set()
    for sub in dependant.dependencies:
        if sub.call is not None:
            calls.add(sub.call)
        calls |= _dependency_calls(sub)
    return calls


def test_every_route_requires_auth_except_public() -> None:
    unprotected = [
        route.path
        for route in create_app().routes
        if isinstance(route, APIRoute)
        and route.path not in PUBLIC_PATHS
        and require_user not in _dependency_calls(route.dependant)
    ]

    assert unprotected == []
