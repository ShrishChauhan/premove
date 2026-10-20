from collections.abc import Callable
from typing import Any

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from premove import main
from premove.auth.dependencies import require_user
from premove.main import create_app

PUBLIC_PATHS = {"/healthz"}


def _add_protected_route(app: FastAPI) -> None:
    router = APIRouter(dependencies=[Depends(require_user)])

    @router.get("/test-protected")
    async def protected() -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(router)


def test_protected_route_401_without_token(app: FastAPI) -> None:
    _add_protected_route(app)

    response = TestClient(app).get("/test-protected")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_protected_route_401_with_any_token(app: FastAPI) -> None:
    _add_protected_route(app)

    response = TestClient(app).get("/test-protected", headers={"Authorization": "Bearer abc"})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_module_router_route_401_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    sample = APIRouter()

    @sample.get("/sample")
    async def sample_route() -> dict[str, str]:
        return {"ok": "yes"}

    monkeypatch.setattr(main, "MODULE_ROUTERS", [sample])

    response = TestClient(create_app()).get("/sample")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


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
