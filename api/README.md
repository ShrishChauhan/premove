# API

## What it is
The Premove API: a FastAPI app on PostgreSQL. It owns all data access. It puts slow work on the Valkey queue for the worker.

## Entry points
- `src/premove/main.py`: `create_app` and the `app` that uvicorn runs.
- `src/premove/<module>/`: one folder per module. The module table is in `ARCHITECTURE.md`.
- `migrations/`: Alembic migrations for schema v1.
- `src/premove/openapi_export.py`: writes `openapi.json` for the API client.

## How to run it
Start Postgres and Valkey with `docker compose up -d`. Then run these commands from the repo root:

```
uv run alembic upgrade head
uv run uvicorn premove.main:app --reload --host 127.0.0.1
```

## Sign-in
Lichess OAuth with PKCE, in `src/premove/auth/`. No scopes and no client secret. The API reads the account, links it and revokes the Lichess token. Our own session is a random token in the `premove_session` cookie. Its SHA-256 sits in `auth_sessions`.

- `GET /auth/lichess/start` and `GET /auth/lichess/callback` are public, like `/healthz`.
- Google sign-in: `GET /auth/google/start` and `GET /auth/google/callback`, also public. Scope `openid email`, PKCE plus the client secret. The API reads the account id and email from Google's userinfo endpoint and keeps no Google token. The identity lives in `users.google_sub`.
- The Google redirect URI is `{APP_URL}/api/auth/google/callback`. While `GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_SECRET` is `changeme`, the start route redirects to `/?signin=unavailable`.
- Both flows share the `premove_oauth` cookie. It names the provider, and each callback refuses the other provider's cookie.
- The browser reaches them through the web app's `/api` rewrite, so the cookie lives on the web origin.
- Settings: `APP_URL`, `COOKIE_SECURE`, `LICHESS_URL`, `LICHESS_CLIENT_ID`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (see `docs/reference/environment.md`).
- Manual check: run the API and web app, open `http://127.0.0.1:3000`, choose "Sign in with Lichess" and approve. The page shows your username.

## How to test it
- `uv run pytest -q --tb=short` from the repo root. Database tests need `TEST_DATABASE_URL`.
- `uv run mypy` for types.

## Where to read more
- `docs/tutorials/getting-started.md`
- `docs/how-to/` for a new module, migration or API client update
- `docs/reference/schema-v1.md` and `docs/reference/environment.md`
