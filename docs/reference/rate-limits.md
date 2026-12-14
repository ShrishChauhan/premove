# Rate limits

Every API route and the limits that apply to it. Recheck this table when a route is added.

## Per-user limit

- Every signed-in route counts requests per user per fixed UTC minute in Valkey.
- Above `RATE_LIMIT_PER_MINUTE` (default 120) the API answers 429 with `Retry-After`. The header gives the seconds to the next minute.
- The window is fixed, so a client can send up to 240 requests across a minute edge. The limit caps runaway clients. It is not a hard ceiling.
- A Valkey error lets the request through with a warning. The limiter then skips Valkey for 30 s, so an outage costs one timeout, not one per request.
- Code: `api/src/premove/auth/rate_limit.py`. The `protected` router in `main.py` runs it after `require_user`.

## Routes

"Per user" means the per-user limit above. Body caps refuse larger bodies with 413 before FastAPI reads them.

| Route | Auth | Limits | Source |
|---|---|---|---|
| `GET /healthz` | Public | Postgres checked at most once per 5 s per process | `health/router.py` |
| `GET /auth/lichess/start` | Public | Cloudflare rule in F8 | `auth/oauth.py` |
| `GET /auth/lichess/callback` | Public | Cloudflare rule in F8 | `auth/oauth.py` |
| `GET /me` | Session | Per user | `auth/router.py` |
| `POST /auth/sign-out` | Session | Per user | `auth/router.py` |
| `POST /me/delete` | Session | Per user. `Origin` must equal `APP_URL`, else 403 | `privacy/router.py` |
| `GET /me/export` | Session | Per user | `privacy/router.py` |
| `POST /coach/explain` | Session | Per user. 4 KB body. 20 LLM answers per user per UTC day. 900 requests and 150,000 tokens per UTC day for all users | `coach/router.py`, `coach/gateway.py` |
| `GET /concepts` | Session | Per user | `concepts/router.py` |
| `GET /focus` | Session | Per user | `focus/router.py` |
| `PUT /focus` | Session | Per user | `focus/router.py` |
| `GET /focus/check-in` | Session | Per user | `focus/router.py` |
| `GET /games/import` | Session | Per user. Answers 429 during the import cooldown of the next row | `games/imports.py` |
| `POST /games/import` | Session | Per user. 8 MB body. One import per Lichess account per 5 minutes, else 429 | `games/imports.py` |
| `GET /games/pending` | Session | Per user | `games/router.py` |
| `POST /games/{game_id}/analysis` | Session | Per user. 512 KB body | `games/router.py` |
| `POST /guest-upload` | Session | Per user. 256 KB body | `profile/router.py` |
| `POST /jobs/ping` | Session | Per user. Local only: production leaves it out | `jobs/router.py` |
| `GET /push/key` | Session | Per user | `push/router.py` |
| `PUT /push/subscription` | Session | Per user. 4 KB body | `push/router.py` |
| `GET /sessions/today` | Session | Per user | `sessions/router.py` |
| `GET /sessions/week` | Session | Per user | `sessions/router.py` |
| `POST /sessions/{session_id}/attempts` | Session | Per user | `sessions/router.py` |
| `POST /sessions/{session_id}/complete` | Session | Per user | `sessions/router.py` |
| `POST /sessions/{session_id}/start` | Session | Per user | `sessions/router.py` |
| `GET /training-settings` | Session | Per user | `profile/training_settings.py` |
| `PUT /training-settings` | Session | Per user. 256 KB body | `profile/training_settings.py` |

## Public routes

- `/healthz` is never counted. Its cache keeps an uptime monitor off the database.
- The two sign-in routes have no user yet, so the API cannot count them.
- F8 adds one Cloudflare rate rule on `/api/auth/*` only. Set it generously: a shared campus IP must not lock out sign-in.
- The Cloudflare logs keep the OAuth code in the callback URL. The F9 entry in the issues log tracks it.
