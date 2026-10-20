# Environment variables

All variables are listed in `.env.example` with safe local values. For local work, copy that file to `.env`. Real values go into `.env` once, before production.

The API and worker read `.env` from the working directory. Run them from the repo root.

| Variable | Used by | Local value | Meaning |
|---|---|---|---|
| `POSTGRES_USER` | Compose (`postgres`) | `changeme` | Database user that Compose creates |
| `POSTGRES_PASSWORD` | Compose (`postgres`) | `changeme` | Password of that user. Do not use `@`, `/` or `:` |
| `POSTGRES_DB` | Compose (`postgres`) | `premove` | Database that Compose creates |
| `DATABASE_URL` | api, worker, Alembic | `postgresql://changeme:changeme@127.0.0.1:5432/premove` | Connection to the main database |
| `VALKEY_URL` | api, worker | `redis://127.0.0.1:6379/0` | Connection to Valkey, the job queue |
| `TEST_DATABASE_URL` | pytest | `postgresql://changeme:changeme@127.0.0.1:5432/premove_test` | Test database. Its name must end in `_test` |
| `API_URL` | web (server side) | `http://127.0.0.1:8000` | Where the Next.js server calls the API. Compose sets `http://api:8000` |

Variables that only tools set:

| Variable | Set by | Meaning |
|---|---|---|
| `NEXT_OUTPUT` | `web/Dockerfile` | `standalone` builds the small server bundle for the container |
| `CI` | GitHub Actions | Playwright starts fresh servers and blocks `test.only` |
| `NEXT_TELEMETRY_DISABLED` | CI, `web/Dockerfile` | Turns off Next.js telemetry |

Before production:
- Write a unique Postgres user and password.
- Add a Valkey password.
- Phase F adds a startup check that rejects the placeholder values.
