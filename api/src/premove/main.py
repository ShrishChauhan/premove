from fastapi import APIRouter, Depends, FastAPI

from premove.auth.dependencies import require_user
from premove.health.router import router as health_router

# Module routers. Each one needs auth on every route. Add new modules here.
MODULE_ROUTERS: list[APIRouter] = []


def create_app() -> FastAPI:
    app = FastAPI(title="Premove API")

    # Public routes. Keep this list short. test_auth.py checks it.
    app.include_router(health_router)

    # Deny by default: every module router goes under require_user.
    # include_router copies routes at call time, so fill `protected` first
    # and include it in the app last.
    protected = APIRouter(dependencies=[Depends(require_user)])
    for router in MODULE_ROUTERS:
        protected.include_router(router)
    app.include_router(protected)

    return app


app = create_app()
