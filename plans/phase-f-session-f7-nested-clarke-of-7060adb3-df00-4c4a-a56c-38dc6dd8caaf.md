# F7: user A against user B for every endpoint

- Status: done (PR #129, all 9 steps)
- Session: F7
- Task: Authorization tests. For every signed-in endpoint, user A cannot read or change user B's data.
- Branch: feat/authz-tests (from main, after #128 merges)
- Date: 2026-12-03

## Context
- Phase F row F7 (`docs/product/phase-f-decisions.md:116`): "User A against user B for every endpoint". Done means "Every endpoint covered".
- Cross-user tests exist today, but scattered (`test_session_progress.py`, `test_games.py`, `test_concepts_routes.py`, `test_privacy.py`). Nothing fails when a new route ships without one.
- **Finding: the deny-by-default guard is empty.** FastAPI 0.163 wraps each included router in a private `_IncludedRouter`. `create_app().routes` now holds 0 `APIRoute` objects. So `test_every_route_requires_auth_except_public` (`api/tests/test_auth.py:62`) checks nothing and always passes. Checked this session with a script on the real app.
- `fastapi.routing.iter_route_contexts(app.routes)` lists every route with its full path. Its `.dependant` holds the router-level `require_user`. FastAPI's own OpenAPI code uses it. Checked: it finds all 26 routes, and 23 carry `require_user`.

## Routes (listed from the app this session, not from memory)
Public (3): `GET /healthz`, `GET /auth/lichess/start`, `GET /auth/lichess/callback`.
Signed in (23):
`GET /me`, `POST /auth/sign-out`, `POST /coach/explain`, `GET /concepts`, `GET /focus`, `GET /focus/check-in`, `PUT /focus`, `GET /games/pending`, `POST /games/{game_id}/analysis`, `GET /games/import`, `POST /games/import`, `POST /jobs/ping`, `POST /me/delete`, `GET /me/export`, `POST /guest-upload`, `GET /push/key`, `PUT /push/subscription`, `GET /sessions/today`, `POST /sessions/{session_id}/start`, `POST /sessions/{session_id}/attempts`, `POST /sessions/{session_id}/complete`, `GET /training-settings`, `PUT /training-settings`.
Docs routes (`/openapi.json`, `/docs`, `/redoc`) are plain Starlette routes, not `APIRoute`. They hold no user data. The walk skips them, as today.

## Goal
- One test module, `api/tests/test_authz.py`, with one A-versus-B case per signed-in route.
- A guard test that fails when a signed-in route has no case, or a case names a route that no longer exists.
- Fix the empty deny-by-default guard so it walks the real routes.

## Design (plain language)
- **Setup.** Reuse `two_users` from `test_privacy.py`. It seeds Alice (A) and Bob (B) with one row in every user table. The client holds A's cookie. Bob owns a session, a game, an item, a push subscription and more.
- **One rule for every case.** Each case sends one request as A. Then the runner checks three things:
  1. The status equals the case's expected status. This proves the handler ran (not a 422 that tests nothing).
  2. Bob's rows are unchanged. The runner snapshots every Bob row through `USER_TABLES` owner filters before and after.
  3. The response body holds no Bob marker: Bob's user id, any id column from Bob's rows, or "bob" in any case.
- **Path ids use Bob's ids.** `POST /sessions/{session_id}/start` uses Bob's session id and expects 404. `POST /games/{game_id}/analysis` uses Bob's game id and expects 404. Same for attempts and complete.
- **Body ids too.** One extra case for `POST /sessions/{id}/attempts`: A's own started session with Bob's item id. Expected status is set from what the route returns today (likely 409 or 422). Any 2xx fails.
- **Registry.** `CASES: dict[tuple[str, str], list[Case]]`, keyed by `(method, path)` as the app lists it. `Case` holds a name, an async request builder and the expected status. The runner is one parametrized test over all cases.
- **Guard.** `test_every_signed_in_route_has_a_case`: the set of signed-in `(method, path)` pairs from the app equals `set(CASES)`. It also asserts the walk finds `/me`, so it can never go empty again.
- **Route walk helper.** `signed_in_routes(app)` and `dependency_calls` move to `conftest.py`. They use `iter_route_contexts`. `test_auth.py` and `test_authz.py` both call them.
- **Coach.** The coach case overrides `get_coach_client` and `get_coach_store` with the fakes in `test_coach_route.py`, so no LLM call runs.
- **Push.** The case subscribes a new endpoint for A. See Decision 2 for Bob's endpoint.

## Steps (in order, with file paths)
1. After #128 merges: `git switch main`, `git pull`, `git switch -c feat/authz-tests`.
2. `api/tests/conftest.py`: add `dependency_calls(dependant)` and `api_routes(app)` (yields method, path, dependant per `APIRoute` via `iter_route_contexts`).
3. `api/tests/test_auth.py`: replace the `create_app().routes` walk with `api_routes`. Add an assert that `/me` is in the walk. Run it red first: temporarily confirm the old walk yields 0 routes (no commit), then green.
4. `api/tests/test_authz.py`: `Case`, the Bob snapshot and marker helpers, the 23 route entries plus the attempt body-id case, the runner, the guard.
5. Run each case. Where a case finds a real leak, stop and report it before fixing (Risks).
6. Docs (below). Add one lesson to CLAUDE.md.
7. `ruff check`, `ruff format --check`, `mypy` on `api/tests`, `pytest -q --tb=short` (commands in Done means).
8. Stage named paths only: `git add api/tests/conftest.py api/tests/test_auth.py api/tests/test_authz.py ARCHITECTURE.md docs/how-to/add-an-api-module.md docs/process/issues-log.md CLAUDE.md`. Commit.
9. Push `feat/authz-tests`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create `api/tests/test_authz.py` (about 300 lines).
- Change `api/tests/conftest.py` (about 25 lines), `api/tests/test_auth.py` (about 15 lines).
- Docs: `ARCHITECTURE.md` (deny-by-default line names `test_authz.py`), `docs/how-to/add-an-api-module.md` (step 5: add an A-versus-B case), `docs/process/issues-log.md`, `CLAUDE.md` lesson.
- No file under `api/src/` changes unless a case finds a leak.

## Size estimate
- #120 to #128 ran 409 to 1634 added lines. Test-heavy PRs (#127) sit near 950.
- This PR: about 340 test lines, about 30 doc lines, 0 source lines. One PR. No split.
- If a case finds a real leak, the fix goes in a separate PR after this one merges. The failing case gets `xfail(strict=True)` with the issue line until then.

## Tests
- `test_authz.py::test_a_cannot_reach_b[<method path case>]` for each case (24 cases).
- `test_authz.py::test_every_signed_in_route_has_a_case`.
- `test_auth.py::test_every_route_requires_auth_except_public`, now real.
- Guard check by hand once: comment out one `CASES` entry, see the guard fail, restore.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_authz.py api/tests/test_auth.py` from repo root: all pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests` from repo root: all pass. Needs Docker Postgres (3 GB cap, stop after).
- `uv run ruff check api` and `uv run ruff format --check api`: clean.
- `uv run mypy api/src api/tests`: clean.
- CI on the PR: python job green.

## Docs
- ARCHITECTURE.md, add-an-api-module.md, issues-log.md, CLAUDE.md lesson: "FastAPI 0.163 nests included routers. Walk routes with iter_route_contexts."

## Decisions for Shrish
1. **Where the seed helpers live.** (A) Import `two_users` and `seed` from `test_privacy.py`. (B) Move them to a new `api/tests/user_seed.py`, like `session_builders.py`. Recommend A: no move diff now. Move them when a third module needs them.
2. **Bob's push endpoint.** `PUT /push/subscription` with Bob's endpoint moves that row to A. This is designed: an endpoint is a secret URL only the browser holds, and a browser belongs to whoever subscribes last. Recommend: keep it, test A with a new endpoint, and write the reason as a comment on that case. The other option is a 409 for an endpoint owned by another user, which breaks shared-browser sign-in.
3. **`iter_route_contexts` is undocumented.** Recommend using it. The `/me` assert fails loudly if a FastAPI upgrade changes it. The other option, `app.openapi()["paths"]`, has no dependency info and misses hidden routes.

## Risks and things out of scope
- A shared row (game key `lichess/k2`, its `game_exports` row) belongs to both users. If A's import legitimately touches it, the snapshot check flags it. Then the snapshot leaves out shared game keys, with a comment.
- A real leak found here gets its own fix PR. This PR does not grow past test code.
- Out of scope: OAuth callback account takeover, guest flows, the web app (it has no route handlers), rate-limit fairness between users.
- The CLAUDE.md lesson "include_router copies routes at call time" may be stale on FastAPI 0.163. Not verified. Leave it.

## New dependencies, services or top-level folders
- None

## Review (Cowork, 2026-12-03)

Verdict: approved. No required changes. The empty-guard finding is the most valuable result of F7 so far: a test that always passes is worse than no test, because it reads as cover.

### Decisions for Shrish
- Decision 1: Cowork leans to B, a small `api/tests/user_seed.py`. Two modules use the seed now, and importing fixtures from one test module into another ties the files together in ways pytest does not show. A is acceptable if the move would grow the diff a lot.
- Decision 2: keep the designed takeover, and comment the reason on the case. Agreed. The endpoint is a secret only the browser holds.
- Decision 3: `iter_route_contexts` with the `/me` assert. Agreed. Also assert the walk finds at least 20 signed-in routes, so a partial walk fails too.

### Notes, not blocking
- `POST /jobs/ping` lets any signed-in user enqueue a worker job. It is a dev check route. Log an issue: hide it when `APP_ENV=production`, like the docs routes. Fix in a small PR, not here.
- Since the guard was empty, confirm once in the PR description that all 23 routes reject a signed-out request with 401 today. The deny-by-default rule held in code; only its test was blind.
- Update the stale CLAUDE.md lesson ("include_router copies routes at call time") only after checking it. Do not leave two lessons that disagree.
