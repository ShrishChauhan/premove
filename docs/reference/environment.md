# Environment variables

All variables are listed in `.env.example` with safe local values. For local work, copy that file to `.env`. Real values go into `.env` once, before production.

The API and worker read `.env` from the working directory. Run them from the repo root.

| Variable | Used by | Local value | Meaning |
|---|---|---|---|
| `APP_ENV` | api | `local` | `local` or `production`. Production hides `/docs`, `/redoc` and `/openapi.json` and refuses to start with placeholder or unsafe settings |
| `POSTGRES_USER` | Compose (`postgres`) | `changeme` | Database user that Compose creates |
| `POSTGRES_PASSWORD` | Compose (`postgres`) | `changeme` | Password of that user. Do not use `@`, `/` or `:` |
| `POSTGRES_DB` | Compose (`postgres`) | `premove` | Database that Compose creates |
| `DATABASE_URL` | api, worker, Alembic | `postgresql://changeme:changeme@127.0.0.1:5432/premove` | Connection to the main database |
| `VALKEY_URL` | api, worker | `redis://127.0.0.1:6379/0` | Connection to Valkey, the job queue |
| `TEST_DATABASE_URL` | pytest | `postgresql://changeme:changeme@127.0.0.1:5432/premove_test` | Test database. Its name must end in `_test` |
| `API_URL` | web (server side) | `http://127.0.0.1:8000` | Where the Next.js server calls the API. Compose sets `http://api:8000` |
| `APP_URL` | api | `http://127.0.0.1:3000` | The web app's origin. Sign-in and sign-out redirect here. The Lichess callback is `APP_URL/api/auth/lichess/callback` |
| `COOKIE_SECURE` | api | `false` | Marks the sign-in cookies Secure. Local http needs `false`. Production sets `true`. The code default is `true`. When `true`, the cookie names carry the `__Host-` prefix |
| `LICHESS_URL` | api | `https://lichess.org` | Lichess base URL for sign-in. The Playwright run points it at a fake Lichess |
| `LICHESS_CLIENT_ID` | api | `premove-local` | A free string that names the app on the Lichess consent screen. No registration |
| `GOOGLE_CLIENT_ID` | api | `changeme` | Google OAuth web client id. Google sign-in stays off while it is `changeme`. The callback is `APP_URL/api/auth/google/callback` |
| `GOOGLE_CLIENT_SECRET` | api | `changeme` | Google OAuth web client secret. Google sign-in stays off while it is `changeme` |
| `VAPID_PUBLIC_KEY` | api | `changeme` | Web push public key, base64url. Push stays off while it is `changeme` |
| `VAPID_PRIVATE_KEY` | api, worker | `changeme` | Web push private key. Push stays off while it is `changeme` |
| `VAPID_SUBJECT` | worker | `mailto:changeme@example.com` | Contact the push services see in the VAPID claim |
| `DEPLOY_SIZE` | `tools/deploy/deploy.sh` | `12g` | Size preset: `1g`, `12g` or `24g`. Picks memory limits and process counts from `tools/deploy/sizes/`. Local dev ignores it |
| `VALKEY_PASSWORD` | `compose.prod.yaml` | `changeme` | Valkey password in production. The prod Compose file builds `VALKEY_URL` from it. Local dev ignores it |
| `CLOUDFLARE_TUNNEL_TOKEN` | `compose.prod.yaml` (`cloudflared`) | `changeme` | Token of the Cloudflare Tunnel from the Zero Trust dashboard. The deploy skips the tunnel while it is `changeme` |

Optional settings. They are not in `.env.example` because the defaults fit every mode:

| Variable | Used by | Default | Meaning |
|---|---|---|---|
| `HEALTHZ_CACHE_S` | api | `5.0` | `/healthz` checks Postgres at most once per this many seconds per process |
| `DB_POOL_SIZE` | api, worker | `5` | SQLAlchemy pool size per process. See `connection-budget.md` |
| `DB_MAX_OVERFLOW` | api, worker | `5` | Extra connections a pool opens for bursts |
| `RATE_LIMIT_PER_MINUTE` | api | `120` | Requests per user per minute on signed-in routes. See `rate-limits.md` |
| `WEB_CONCURRENCY` | `api/Dockerfile` (uvicorn) | `1` | API processes in the container. `compose.prod.yaml` sets it from the size preset: `1` at 1g, `2` at 12g and 24g |

Variables that only tools set:

| Variable | Set by | Meaning |
|---|---|---|
| `NEXT_OUTPUT` | `web/Dockerfile` | `standalone` builds the small server bundle for the container |
| `CI` | GitHub Actions | Playwright starts fresh servers and blocks `test.only` |
| `NEXT_TELEMETRY_DISABLED` | CI, `web/Dockerfile` | Turns off Next.js telemetry |

Before production:
- Write a unique Postgres user and password.
- Add a Valkey password in `VALKEY_PASSWORD`.
- Set `COOKIE_SECURE=true`, the real `APP_URL` and the real `LICHESS_CLIENT_ID`.
- Put the real `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` into `.env`. See `docs/how-to/set-up-google-sign-in.md`.
- Put a real VAPID key pair and subject into `.env`. Make the pair once in a terminal with `uv run python -m premove.push.keys`. It prints a `VAPID_PUBLIC_KEY=` and a `VAPID_PRIVATE_KEY=` line. Copy both into `.env`. Keep the private key out of chat and out of git.
- A new key pair makes every stored subscription fail. Browsers resubscribe on their next end screen. The worker deletes the old rows when their sends answer 404 or 410.
- Run `uv run python -m premove.config_check` from the repo root. It applies the production rules whatever `APP_ENV` says. It prints each failed field name, or `Production config OK`.
- Then set `APP_ENV=production`. The API refuses to start while any rule fails.
