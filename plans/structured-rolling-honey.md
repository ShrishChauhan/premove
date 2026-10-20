# Plan: worker skeleton

- Status: in progress
- Session: 3
- Task: Taskiq broker on Valkey, `ping` task, API endpoint that enqueues it
- Branch: feat/worker-skeleton (from main at d1bcb8b)
- Date: 2026-10-20

## Context
- Session 2 merged as d1bcb8b. `workers/` holds only an empty `pyproject.toml`.
- Scope is docs/phase-b-decisions.md Session plan row 3.
- Row 3 "Done means": the test with the in-memory broker passes. Against local Valkey, the worker runs `ping` from the API.
- Cowork left uncommitted edits in HANDOFF.md and docs/issues-log.md. They go in the first commit on the branch.
- Every endpoint checks auth. `require_user` still rejects every request, so the new route returns 401 for now.
- Docker 29.8.2 is installed. `compose.yaml` comes in Session 4, so this session starts Valkey with one `docker run`.

## Goal
- The API sends a `ping` job to Valkey. A native Taskiq worker picks it up and runs it.
- Unit tests use Taskiq's `InMemoryBroker`, so they need no Valkey.

## Design (plain language)
- **Task name in one place.** `premove/jobs/names.py` holds `PING = "premove.ping"`. The API and the worker both import it.
- **API sends by name.** The API kicks the job with Taskiq's `AsyncKicker(task_name=PING, broker=...)`. It never imports worker code. That avoids a circular dependency (workers already depend on `premove-api`). It also keeps future heavy worker libraries (python-chess, Stockfish) out of the API.
- **The app owns its broker.** `create_app(broker: AsyncBroker | None = None)` stores the broker on `app.state`. The lifespan calls `broker.startup()` and `broker.shutdown()`. With no broker passed, the lifespan builds `RedisStreamBroker(str(settings.valkey_url))`. A stream broker acknowledges each job and redelivers unacknowledged ones after a worker crash. Tests pass an `InMemoryBroker`.
- **No broker at import time.** The worker writes `ping` as a plain async function in `tasks.py`. `worker.py` builds the Valkey broker and calls `broker.register_task(ping, task_name=PING)`. Tests register the same function on an `InMemoryBroker`. So no test needs `VALKEY_URL`, and CI needs no change.
- **Route.** `POST /jobs/ping` returns 202 with `{"task_id": "..."}`. It sits in `MODULE_ROUTERS`, so `require_user` guards it.

## Steps (in order, with file paths)
1. `git switch -c feat/worker-skeleton` from main. Commit Cowork's HANDOFF.md and docs/issues-log.md edits: "docs: record Session 2 merge".
2. Add dependencies with uv (exact versions pinned by the lock):
   - `uv add --package premove-api taskiq taskiq-redis`
   - `uv add --package premove-workers premove-api taskiq`
   - Check `uv.lock` resolves taskiq 0.13.x. Note the resolved taskiq-redis version in HANDOFF.md.
3. `settings.py`: add `valkey_url: RedisDsn`. No default, so a missing value fails loudly. `.env.example` already has `VALKEY_URL`.
4. Write tests first (see Tests). Run them and see them fail.
5. `api/src/premove/jobs/__init__.py`, `names.py` (`PING`), `router.py`:
   - `get_broker(request) -> AsyncBroker` reads `request.app.state.broker`.
   - `POST /jobs/ping`, status 202, response model `JobQueued(task_id: str)`. Body: `await AsyncKicker(task_name=PING, broker=broker, labels={}).kiq()`.
6. `main.py`: add the jobs router to `MODULE_ROUTERS`. Add the `broker` parameter and a lifespan that starts and stops it.
7. `api/tests/conftest.py`: `Settings(...)` gets a `valkey_url` too. The `app` fixture passes `InMemoryBroker()` to `create_app`.
8. Worker package (uv_build, same layout as `api/`):
   - `workers/pyproject.toml`: build-system and `module-name = "premove_workers"`.
   - `workers/src/premove_workers/__init__.py`, `tasks.py` (`async def ping() -> str` logs and returns "pong"), `worker.py` (builds the broker from `get_settings().valkey_url`, registers `ping`).
9. Root `pyproject.toml`: add `premove-workers` to `[tool.uv.sources]` and the `dev` group. Add `workers/src` to ruff `src`, `workers/src` and `workers/tests` to mypy `files`, `workers/tests` to pytest `testpaths`.
10. Run `uv sync`, `uv run pytest -q --tb=short`, `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`, `pre-commit run --all-files`. Fix until all pass.
11. Manual check against local Valkey (see Done means). Record the output in HANDOFF.md.
12. Write the worker run command in `workers/README.md` (3 lines). Record the stream broker choice in one dated line in docs/design-notes.md and one line under "Worker queue" in docs/phase-b-decisions.md. Commit in small commits: deps, api jobs, worker, config.
13. Shrish pushes and opens the PR. CI goes green. Cowork reviews the diff. Then /handoff.

## Files to create or change
- Create: `api/src/premove/jobs/__init__.py`, `names.py`, `router.py`
- Create: `api/tests/test_jobs.py`
- Create: `workers/src/premove_workers/__init__.py`, `tasks.py`, `worker.py`
- Create: `workers/tests/test_tasks.py`, `workers/README.md`
- Change: `api/src/premove/main.py`, `api/src/premove/settings.py`, `api/tests/conftest.py`
- Change: `pyproject.toml`, `api/pyproject.toml`, `workers/pyproject.toml`, `uv.lock`
- Change: HANDOFF.md, docs/issues-log.md (Cowork's edits, step 1)
- Change: docs/design-notes.md, docs/phase-b-decisions.md (broker choice)
- Estimate: about 150 changed lines, not counting `uv.lock`.

## Tests (written first)
- `workers/tests/test_tasks.py::test_ping_returns_pong_on_in_memory_broker`: register `ping` on `InMemoryBroker`, kick it by `PING`, `wait_result`, assert "pong". Uses `@pytest.mark.anyio` (anyio ships with Starlette, no new plugin).
- `api/tests/test_jobs.py::test_ping_route_401_without_token`: `POST /jobs/ping` returns 401 with `WWW-Authenticate: Bearer`.
- `api/tests/test_jobs.py::test_ping_route_queues_job`: override `require_user`. Use an `InMemoryBroker` with a stub task under `PING`. Assert 202 and a non-empty `task_id`. Assert the stub ran.
- Existing `test_every_route_requires_auth_except_public` now covers `/jobs/ping` too.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short`: all pass (7 old plus 3 new).
- `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`, `pre-commit run --all-files`: all pass.
- Manual check, three terminals:
  1. `docker run --rm -d -p 127.0.0.1:6379:6379 --name premove-valkey valkey/valkey:9` (localhost only, Valkey has no password)
  2. `uv run taskiq worker premove_workers.worker:broker --log-level INFO`
  3. A one-line `uv run python -c` that builds `create_app()`, overrides `require_user`, enters `TestClient` and posts `/jobs/ping`. `DATABASE_URL` and `VALKEY_URL` come from environment variables, not a `.env` file. Expected: it prints a `task_id`. The worker log shows `ping` ran with that id.
  4. `docker stop premove-valkey`.
- CI run on the branch is green: secrets, lint, python.

## Decisions for Shrish (plain language: options, recommendation, why)
- All four accepted as recommended (Cowork review, 2026-10-20).
1. **How the API names the task.** (a) Send by name with `AsyncKicker`. (b) API imports the worker's task object. Recommend (a). Option (b) makes api and workers depend on each other.
2. **Route protection.** (a) `/jobs/ping` stays behind `require_user`. The manual check overrides auth in a one-off script. (b) A public dev-only route. Recommend (a). CLAUDE.md says every endpoint checks auth. A dev flag could leak to production.
3. **Result backend.** (a) None now. The worker log proves the job ran. (b) Add the taskiq-redis result backend and a `GET /jobs/{id}` route. Recommend (a). No feature needs results yet. Add it when the importer reports progress.
4. **Keep the ping route after this session?** Recommend keep. It is guarded, small, and a handy queue smoke test later.

## Risks and things out of scope
- Taskiq workers use multiprocessing. On Windows this uses spawn. If the worker fails to start natively, try `--workers 1`, then log it in docs/issues-log.md.
- Taskiq type hints may not pass mypy strict. If not, add a narrow mypy override and log it.
- Out of scope: `compose.yaml`, Dockerfiles, Valkey in CI (Session 4). Retries, priorities, idempotency keys and the importer job (later sessions).
- `require_user` still rejects every token, so no real client can call the route yet. That is expected until sign-in exists.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `taskiq` (MIT): the worker queue chosen in docs/phase-b-decisions.md. Added to `premove-api` and `premove-workers`.
- `taskiq-redis` (MIT): the Valkey broker (`RedisStreamBroker`) named in the same decision. Pulls `redis` (MIT) as the client. Added to `premove-api`, which workers already depend on.
- `premove-api` as a workspace dependency of `premove-workers`: planned in phase-b-decisions.md (workers import from `api/`).
- Service: Valkey via a one-off `docker run` for the manual check only. Already a fixed decision.
- No new top-level folders. `workers/` exists.

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope matches row 3, fixed decisions respected (Taskiq on Valkey), licenses MIT, every route behind auth, tests first, size about 150 lines. The plan stopped at draft with no branch, so the new build gate worked.

Required changes:
1. Broker type: use `RedisStreamBroker` from taskiq-redis, not `ListQueueBroker`. A list queue drops a job if the worker dies mid-task. A stream broker acknowledges each job and redelivers unacknowledged ones. docs/architecture-stack-and-costs.md asks for safe retries after a worker crash. If the resolved taskiq-redis has no `RedisStreamBroker`, stop and tell Shrish before falling back.
2. Manual check: bind Valkey to localhost only. Use `docker run --rm -d -p 127.0.0.1:6379:6379 --name premove-valkey valkey/valkey:9`. Plain `-p 6379:6379` exposes a password-less Valkey to the whole network.
3. Record the broker choice: one dated line in docs/design-notes.md and one line under "Worker queue" in docs/phase-b-decisions.md.

Notes (no change needed):
- Accept all four Decisions as recommended. Sending by task name keeps api free of worker code, which matters once python-chess and Stockfish arrive.
- The manual check script needs `DATABASE_URL` and `VALKEY_URL` as environment variables. Do not create a `.env` file for it.
- `@pytest.mark.anyio` works without a new plugin. anyio registers its pytest plugin itself.
- Tests that use `TestClient(app)` without `with` skip the lifespan, so the broker never starts there. That is fine for the 401 tests.
