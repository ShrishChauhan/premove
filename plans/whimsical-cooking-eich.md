# Plan: Compose and Dockerfiles

- Status: done
- Session: 4
- Task: `compose.yaml` (deps by default, `full` profile), Dockerfiles for api and worker, CI arm64 image build
- Branch: feat/compose (from main at bee891e)
- Date: 2026-10-20

## Context
- Session 3 merged as bee891e. No `compose.yaml` or Dockerfile exists yet.
- Scope is docs/phase-b-decisions.md Session plan row 4.
- Row 4 "Done means": `docker compose up -d` gets Postgres and Valkey healthy. The `full` profile gets all services healthy. CI builds arm64 images.
- Cowork left uncommitted edits in HANDOFF.md and docs/issues-log.md. They go in the first commit on the branch.
- Session 3 started Valkey with a one-off `docker run` bound to 127.0.0.1. Compose replaces that and keeps the localhost binding.
- Local tools: Docker 29.8.2, Compose v5.6.0, uv 0.13.1.
- `web/` holds only an empty `package.json`. The web app arrives in Session 6. See Decision 1.

## Goal
- One command starts Postgres and Valkey for native dev: `docker compose up -d`.
- `docker compose --profile full up --build` also runs api and worker from built images, all healthy.
- CI builds both images on an arm64 runner, the same CPU type as the Oracle VM.

## Steps (in order, with file paths)
1. `git checkout -b feat/compose main`. Commit Cowork's edits to HANDOFF.md and docs/issues-log.md.
2. Create `.dockerignore` at the repo root. Exclude `.env`, `.env.*` (keep `.env.example`), `.git`, `.venv`, `node_modules`, `data/`, caches, `docs/`, `diagrams/`, `plans/`. This keeps secrets and bulk out of the build context.
3. Create `api/Dockerfile`. Build context is the repo root, because `uv.lock` lives there.
   - Stage `uv`: `ghcr.io/astral-sh/uv:0.13.1` (same version as local uv). Copy only the `/uv` binary.
   - Stage `build`: `python:3.13-slim-trixie`. Copy root `pyproject.toml`, `uv.lock`, `api/pyproject.toml`, `workers/pyproject.toml`.
   - Run `uv sync --locked --no-dev --package premove-api --no-install-workspace`. This layer caches third-party packages until the lockfile changes.
   - Copy `api/src`, then run `uv sync --locked --no-dev --package premove-api --no-editable`.
   - Final stage: `python:3.13-slim-trixie`, copy only `/app/.venv`, add a non-root user, `EXPOSE 8000`.
   - CMD: `uvicorn premove.main:app --host 0.0.0.0 --port 8000`.
4. Create `workers/Dockerfile` with the same pattern. Package `premove-workers`. It also copies `api/src`, because the worker imports `premove.settings` and `premove.jobs.names`.
   - CMD: `taskiq worker premove_workers.worker:broker --log-level INFO`.
5. Create `compose.yaml` at the repo root.
   - `postgres`: `postgres:18`. User, password and database come from `.env` with `${VAR:?}`, so a missing value fails loudly. Port `127.0.0.1:5432:5432`. Named volume `pgdata` at `/var/lib/postgresql` (Postgres 18 images moved the data path there). Healthcheck: `pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB`.
   - `valkey`: `valkey/valkey:9`. Port `127.0.0.1:6379:6379` (no password, so localhost only). Named volume `valkeydata` at `/data`. Healthcheck: `valkey-cli ping`.
   - `api` (profile `full`): builds `api/Dockerfile`. `DATABASE_URL` and `VALKEY_URL` point at the `postgres` and `valkey` service names, built from the same `.env` values. Port `127.0.0.1:8000:8000`. `depends_on` both deps with `condition: service_healthy`. Healthcheck: a Python one-liner that opens `/healthz` and fails on any non-200.
   - `worker` (profile `full`): builds `workers/Dockerfile`. Same env and `depends_on`. Healthcheck per Decision 2.
   - api and worker set `DATABASE_URL` and `VALKEY_URL` under `environment:` only. No `env_file: .env` (its values point at `localhost`). (Review change 1)
   - Each healthcheck sets interval, timeout, retries and `start_period` (20s postgres, 10s others). No `restart` policy yet (deploy is Session 7). (Review change 2)
6. Add a `docker` job to `.github/workflows/ci.yml` on `ubuntu-24.04-arm`:
   - `uname -m` (prints the runner CPU, expected `aarch64`).
   - `docker compose --env-file .env.example config --quiet` (validates the Compose file).
   - `docker build -f api/Dockerfile -t premove-api:ci .`
   - `docker build -f workers/Dockerfile -t premove-worker:ci .`
   - Smoke: run each image with placeholder `DATABASE_URL` and `VALKEY_URL` and import its entry module (`premove.main`, `premove_workers.worker`). This proves the venv is complete without starting services.
   - Plain `docker build`, no new Actions. Build caching waits for Session 7 (CI caching task).
7. Update `workers/README.md`: one line saying `docker compose up -d` starts Valkey and Postgres.
8. Docs: add the Postgres 18 volume path and the web deferral (Decision 1) to docs/design-notes.md and docs/phase-b-decisions.md.
9. Run the Done checks below. Push `feat/compose`. Open the PR.
10. Record the `docker` job duration from the first green CI run in HANDOFF.md. Over 4 minutes: log it as open in docs/issues-log.md for Session 7 caching. (Review change 3)

## Files to create or change
- Create: `.dockerignore`, `compose.yaml`, `api/Dockerfile`, `workers/Dockerfile`
- Change: `.github/workflows/ci.yml`, `workers/README.md`, docs/design-notes.md, docs/phase-b-decisions.md
- Change at session end: HANDOFF.md, docs/session-log.md, docs/issues-log.md (if issues), this plan's Status
- Estimate: about 200 changed lines.

## Tests (written first for chess logic)
- No chess logic and no Python code changes. Existing `uv run pytest -q` must still pass (10 tests).
- The Compose and image checks below act as tests. CI runs the build and import smoke on arm64.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short` → 10 passed.
- `docker compose --env-file .env.example config --quiet` → exit 0, no output.
- `docker compose up -d` then `docker compose ps` → `postgres` and `valkey` show `healthy`. api and worker are not started.
- `docker compose --profile full up -d --build` then `docker compose --profile full ps` → all four services `healthy`.
- `curl -s http://127.0.0.1:8000/healthz` → `{"status":"ok","postgres":"up"}`.
- `docker compose --profile full logs worker` → the worker started and connected to Valkey.
- `docker compose --profile full exec api whoami` → not `root`.
- `docker compose --profile full down` → all containers stop. Volumes stay. `docker volume ls` lists `pgdata` and `valkeydata` with the project prefix.
- CI on the pushed branch → `secrets`, `lint`, `python` and `docker` jobs green. The `docker` job log shows arm64 (`uname -m` prints `aarch64`). Its duration is in HANDOFF.md.

## Decisions for Shrish (plain language: options, recommendation, why)
1. The `web` service in Compose.
   - Options: (a) leave it out until Session 6 builds the web app, (b) add a placeholder service now.
   - Recommendation: (a). There is no web app to build yet. A placeholder is speculative code, and the checklist forbids it. Session 6 adds `web` to the `full` profile.
2. Worker healthcheck. Taskiq workers have no HTTP port to probe.
   - Options: (a) a Python one-liner that pings Valkey with the `redis` client already installed by taskiq-redis, (b) no healthcheck on the worker.
   - Recommendation: (a). It proves the container has network and config to reach Valkey. If the worker process dies, the container exits, and Compose shows it as stopped. Row 4 asks for every service healthy, so (b) would miss the Done check.
3. Image base: `python:3.13-slim-trixie` with a pinned uv image `0.13.1`.
   - Options: (a) official Python slim image plus the uv binary, (b) Astral's `uv:python3.13-trixie-slim` combined image.
   - Recommendation: (a). The final image holds no uv at all, only Python and the venv. Smaller and fewer moving parts. Tags, not digests, until Dependabot arrives in Session 7.

## Risks and things out of scope
- Out of scope: web image (Session 6), migrations (Session 5), CI path filters, caching and Dependabot (Session 7), deploy and restart policies (Session 7), Valkey password (needed before the VM exposes anything, Session 7).
- A Postgres password with URL-special characters (`@`, `/`, `:`) breaks the `DATABASE_URL` built in Compose. `.env.example` placeholders are safe. Note this in a comment.
- Port clash: native api on 8000 and the `full` api cannot run at once. Stop one first.
- Docker Desktop on Windows builds amd64 locally. Arm64 is only proven in CI. Emulated local arm64 builds are not needed.
- `uv sync --package ... --no-install-workspace` behavior in a workspace: if it fails, fall back to `--frozen` export of the package's deps. Log any change in docs/issues-log.md.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None new. postgres:18 and valkey/valkey:9 are already fixed decisions.
- Build-only images: `python:3.13-slim-trixie` (PSF license, official image) and `ghcr.io/astral-sh/uv:0.13.1` (MIT/Apache-2.0, the uv already in use). No new Python or npm package. No new GitHub Action.
- New root files (not folders): `compose.yaml`, `.dockerignore`. Both are named in row 4 or required by it.

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope matches row 4, fixed decisions respected (postgres:18, valkey:9, arm64, native dev), no new packages or Actions, ports bound to 127.0.0.1, non-root images, secrets kept out of the build context, size about 200 lines.

Required changes:
1. api and worker services: set `DATABASE_URL` and `VALKEY_URL` under `environment:` only. Do not add `env_file: .env` to them. The `.env` values point at `localhost`, which inside a container means the container itself. Compose reads `.env` for `${VAR}` substitution anyway.
2. Healthchecks: give every service a `start_period` (about 10s for api and worker, 20s for postgres). Without it a slow first start on Windows can mark a service unhealthy and block `depends_on`.
3. CI minutes: record the `docker` job duration from the first green run in HANDOFF.md. If it takes more than 4 minutes, log it in docs/issues-log.md as open for Session 7 caching. The repo has 2,000 free minutes a month and this job runs on every push.

Notes (no change needed):
- Accept all three Decisions as recommended.
- In both Dockerfiles set `ENV PATH="/app/.venv/bin:$PATH"` in the final stage so `uvicorn` and `taskiq` resolve, and `UV_COMPILE_BYTECODE=1` plus `UV_LINK_MODE=copy` in the build stage.
- The final stage must use the same Python base image as the build stage. The venv's `python` points at `/usr/local/bin/python`.
- The Postgres 18 volume path `/var/lib/postgresql` is right for the new image layout.
