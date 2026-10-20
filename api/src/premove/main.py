from fastapi import APIRouter, Depends, FastAPI

from premove.auth.dependencies import require_user
from premove.health.router import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(title="Premove API")

    # Public routes. Keep this list short. test_auth.py checks it.
    app.include_router(health_router)

    # Deny by default: module routers attach here, so every route needs auth.
    protected = APIRouter(dependencies=[Depends(require_user)])
    app.include_router(protected)

    return app


app = create_app()
