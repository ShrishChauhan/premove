# Add an API module

This guide adds a new module with one protected route to the FastAPI app. Example module: `reports`.

Before you start, read "Invariants" in `ARCHITECTURE.md` and decision record 0005 (deny by default).

## Steps

1. Create the folder `api/src/premove/reports/` with an empty `__init__.py`.
2. Create `api/src/premove/reports/router.py`:

   ```python
   """Routes for stored reports."""

   from fastapi import APIRouter
   from pydantic import BaseModel

   router = APIRouter(prefix="/reports", tags=["reports"])


   class ReportSummary(BaseModel):
       """One stored report, without its cards."""

       id: str


   @router.get(
       "",
       summary="List the user's reports",
       description="Returns the reports of the signed-in user, newest first.",
   )
   async def list_reports() -> list[ReportSummary]:
       return []
   ```

3. Open `api/src/premove/main.py`. Import the router and add it to `MODULE_ROUTERS`:

   ```python
   from premove.reports.router import router as reports_router

   MODULE_ROUTERS: list[APIRouter] = [jobs_router, reports_router]
   ```

   Do not add it with `app.include_router` directly. That makes the route public.

4. Write tests in `api/tests/test_reports.py`. Test the behavior, and test that the route returns 401 without a token.
5. Add an entry for each new route to `CASES` in `api/tests/test_authz.py`. Send the request as user A. Use user B's ids in the path and body.
6. Run `uv run pytest -q --tb=short`. `test_auth.py` and `test_authz.py` must still pass.
7. Regenerate the API client. Follow `docs/how-to/regenerate-the-api-client.md`.
8. Add the module to the table "API modules" in `ARCHITECTURE.md`.

## Result

`GET /reports` exists, needs a signed-in user and shows in `openapi.json` with its summary.
