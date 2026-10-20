# Plan: Session 6b, web API client

- Status: in progress
- Session: 6b
- Task: OpenAPI export, generated API client, page that shows `/healthz`, one Playwright test, web Dockerfile, `web` in the `full` profile
- Branch: feat/web-api-client
- Date: 2026-10-20

## Context
- Row 6b in docs/phase-b-decisions.md. Session 6a (PR #8) is merged as a331780.
- The web app cannot call the API yet. This session adds a typed client generated from FastAPI's schema.
- A status page proves the path: browser, Next.js server, API, Postgres.
- Done means for the row: CI fails on client drift. Playwright smoke test passes.

## Goal
- `packages/api-client` exports a typed client built with openapi-fetch from the committed API schema.
- `/status` in the web app renders the `/healthz` result from the server side.
- CI regenerates the client and fails when the committed files differ.
- One Playwright test passes against a real API and Postgres in CI.
- `docker compose --profile full up --build` runs five healthy services, `web` included.

## Steps (in order, with file paths)
1. `git switch main && git pull`, then `git switch -c feat/web-api-client`.
2. OpenAPI export. Create `api/src/premove/openapi_export.py`.
   - `main()` imports `create_app`, calls `app.openapi()`, writes JSON with `indent=2`, sorted keys and a trailing LF.
   - Pass `newline="\n"` on write (Windows CRLF lesson). Output path comes from argv.
   - Import of `premove.main` needs no env vars. The broker is built only in the lifespan.
   - Run: `uv run python -m premove.openapi_export packages/api-client/openapi.json`.
3. API test first: `api/tests/test_openapi_export.py`. It runs `main()` into `tmp_path` and checks:
   - the file parses as JSON, contains `/healthz`, ends with one LF and has no CR.
4. Client package `packages/api-client/`:
   - `package.json`: name `@premove/api-client`, `"type": "module"`, `exports` pointing at `./src/index.ts`.
   - Script `generate`: `openapi-typescript openapi.json -o src/schema.d.ts`.
   - Dependency `openapi-fetch`. Dev dependency `openapi-typescript`.
   - `src/index.ts`: `createApiClient(baseUrl)` returns `createClient<paths>({ baseUrl })`. Re-export `paths` and `components`.
   - Commit `openapi.json` and `src/schema.d.ts`. Both are generated. The drift check needs them in git.
   - Install: `npm install openapi-fetch -w @premove/api-client` and `npm install -D openapi-typescript -w @premove/api-client`.
5. Web wiring:
   - `npm install @premove/api-client@* -w @premove/web` (a workspace link, not a registry package).
   - `web/next.config.ts`: add `transpilePackages: ["@premove/api-client"]`, because the package ships TypeScript source.
   - `web/next.config.ts`: `output: "standalone"` only when `NEXT_OUTPUT=standalone`. The Dockerfile sets it. `next start` and Playwright keep the normal build.
   - `outputFileTracingRoot` set to the repo root, so the standalone build finds workspace files.
   - If the build warns that `turbopack.root` and `outputFileTracingRoot` differ, set both to the repo root (Review 6).
6. Status logic, tests first:
   - `web/app/status/health.test.ts` first. Cases: 200 ok, 503 with body, thrown network error.
   - `web/app/status/health.ts`: `getApiHealth(baseUrl, fetch?)` uses `createApiClient` from `@premove/api-client` to call `GET /healthz` with a 3 s `AbortSignal.timeout` (Review 1).
   - It returns one of three typed states: `ok`, `postgres-down`, `unreachable`. Tests inject a fake through openapi-fetch's `fetch` option.
7. Status page `web/app/status/page.tsx`:
   - Static heading "Status". A `<Suspense>` wraps an async `ApiStatus` component.
   - `ApiStatus` calls `await connection()` first. Cache Components is on, so this marks the fetch as request time (issues-log note from 6a).
   - Base URL: `process.env.API_URL ?? "http://127.0.0.1:8000"`. Fetch runs on the server, so no CORS change in the API.
   - Shows "API: ok, Postgres: up", "API: ok, Postgres: down" or "API: unreachable".
8. `.env.example`: add `API_URL=http://127.0.0.1:8000` with a one-line comment. The code default matches it, because Next reads `.env` from `web/`, not the repo root.
9. Playwright:
   - `npm install -D @playwright/test -w @premove/web`. Script `e2e`: `playwright test`.
   - `web/playwright.config.ts`: Chromium only. `use.baseURL: "http://127.0.0.1:3000"`. Each `webServer` entry has a `url`: `http://127.0.0.1:8000/healthz` and `http://127.0.0.1:3000` (Review 4). `webServer` array starts the API (`uv run uvicorn premove.main:app --host 127.0.0.1 --port 8000`, cwd repo root) and the web app (`npm run start`).
   - `reuseExistingServer: !process.env.CI`, so local runs reuse servers already up.
   - `web/e2e/status.spec.ts`: open `/status`, expect text "Postgres: up".
   - Vitest must skip `e2e/`: add `include: ["**/*.test.{ts,tsx}"]` in `web/vitest.config.mts`.
   - `.gitignore`: add `test-results/` and `playwright-report/`. Add both to `web/.prettierignore`.
10. Web Dockerfile `web/Dockerfile` (build from repo root, like api):
    - Stage deps: `node:24-slim`, copy root `package.json`, `package-lock.json` and both workspace `package.json` files, `npm ci`.
    - Stage build: copy `web/` and `packages/api-client/`, `NEXT_OUTPUT=standalone npm run build -w @premove/web`.
    - Stage run: `node:24-slim`, `USER node`. Copy `.next/standalone`, `.next/static` to `web/.next/static` and `web/public` to `web/public` if it exists. `NEXT_TELEMETRY_DISABLED=1` in build and run stages (Review 2). `HOSTNAME=0.0.0.0`, `PORT=3000`, `CMD ["node", "web/server.js"]`.
    - `.dockerignore`: add `**/node_modules`, `**/.next`, `web/test-results`, `web/playwright-report`.
11. `compose.yaml`: add `web` under `profiles: [full]`.
    - `API_URL: http://api:8000`. Port `127.0.0.1:3000:3000`. `depends_on: api: condition: service_healthy`.
    - Healthcheck: `node -e "fetch('http://127.0.0.1:3000/').then(r => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"`.
    - Update the header comment to name five services.
12. CI `.github/workflows/ci.yml`:
    - `web` job: add `astral-sh/setup-uv@v7`, `uv sync --locked`, then "Check API client drift":
      export the schema, `npm run generate -w @premove/api-client`, `git diff --exit-code -- packages/api-client`.
    - New `e2e` job on `ubuntu-24.04`: postgres:18 and valkey/valkey:9 service containers, setup-node, setup-uv.
      Job `env` sets `DATABASE_URL`, `VALKEY_URL` and the Postgres vars, because CI has no `.env` (Review 5).
      Steps: `npm ci`, `uv sync --locked`, `uv run alembic upgrade head`, `npx playwright install --with-deps --only-shell chromium`, `npm run build -w @premove/web`, `npm run e2e -w @premove/web`.
      On failure, upload `web/playwright-report` with `actions/upload-artifact`.
    - `docker` job: build `web/Dockerfile` on arm64 and run `docker run --rm premove-web:ci node -e "require('fs').statSync('web/server.js')"`.
13. Docs: docs/phase-b-decisions.md CI job list gains `e2e`. Log decisions in docs/design-notes.md. Add `/status` to the Session 7 hardening line in docs/issues-log.md. Cowork's uncommitted docs/issues-log.md edit goes in the first commit (Review 7).
13a. Run `pre-commit run --files packages/api-client/openapi.json packages/api-client/src/schema.d.ts`. If a hook rewrites them, exclude both files from the hygiene hooks (Review 3).
14. Local checks (see Done means). Then `docker compose --profile full up -d --build` parity check.
15. Push `feat/web-api-client`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Create: `api/src/premove/openapi_export.py`, `api/tests/test_openapi_export.py`
- Create: `packages/api-client/{openapi.json,src/index.ts,src/schema.d.ts,tsconfig.json}`
- Create: `web/app/status/{page.tsx,health.ts,health.test.ts}`, `web/e2e/status.spec.ts`, `web/playwright.config.ts`, `web/Dockerfile`
- Change: `packages/api-client/package.json`, `web/package.json`, `package-lock.json`, `web/next.config.ts`, `web/vitest.config.mts`, `web/.prettierignore`
- Change: `compose.yaml`, `.github/workflows/ci.yml`, `.env.example`, `.gitignore`, `.dockerignore`
- Change: docs/phase-b-decisions.md, docs/design-notes.md, docs/issues-log.md

## Tests (written first for chess logic)
- No chess logic this session. Tests still come first for the export and the status mapping.
- `api/tests/test_openapi_export.py`: valid JSON, has `/healthz`, LF only.
- `web/app/status/health.test.ts`: three states from fake `fetch` responses.
- `web/e2e/status.spec.ts`: one Playwright smoke test through the full path.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short`: all pass, including the export test.
- `npm test -w @premove/web`: Vitest passes. It does not pick up `e2e/`.
- `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`: clean.
- `npm run build -w @premove/web`: compiles. `/` static, `/status` partial prerender with a dynamic hole.
- Drift: edit `HealthStatus` locally, run the CI drift steps, `git diff --exit-code` exits 1. Revert.
- With `docker compose up -d` running: `npm run e2e -w @premove/web` passes 1 test.
- `docker compose --profile full up -d --build`: `docker compose ps` shows five services healthy. `curl http://127.0.0.1:3000/status` contains "Postgres: up".
- CI: all six jobs green on the PR.

## Decisions for Shrish (plain language: options, recommendation, why)
1. What the Playwright test runs against.
   - A: web, API and Postgres plus Valkey in a new CI `e2e` job. B: web only, expect "API: unreachable".
   - Recommend A. It proves the real path. It costs about 2 to 3 CI minutes per run.
2. Commit generated files (`openapi.json`, `schema.d.ts`).
   - Recommend yes. The drift check compares against git. Reviewers see API changes in the diff.
3. Standalone output only in Docker (env switch) or always.
   - Recommend env switch. `next start` warns under standalone output, and Playwright uses `next start`.
4. Page path `/status`.
   - Recommend `/status`. It stays out of the way of later app routes.

## Risks and things out of scope
- Size: about 380 hand-written lines plus generated files and lockfile. If it passes 400, split: Dockerfile and compose move to 6c.
- `/status` is public and shows Postgres up or down. The API `/healthz` is already public. Deploy hardening in Session 7 decides.
- openapi-fetch runs on the server here. Browser calls with auth come with sign-in, not now.
- `uv run uvicorn` in Playwright needs Postgres and Valkey running locally. The config comment says so.
- Out of scope: CI path filters and caching (Session 7), sign-in, CORS, Cloudflare deploy.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `openapi-fetch` 0.17.0 (MIT): typed fetch wrapper, about 6 KB. Chosen in docs/phase-b-decisions.md. Plain fetch has no types.
- `openapi-typescript` 7.13.0 (MIT), dev only: turns the OpenAPI JSON into TypeScript types. Same doc.
- `@playwright/test` 1.64.1 (Apache-2.0), dev only: the smoke test the row requires. Vitest cannot drive a browser.
- New CI job `e2e` with postgres:18 and valkey/valkey:9 service containers. Reason: decision 1.
- New compose service `web` in the `full` profile. Planned in the row.
- No new top-level folder. `packages/api-client/` exists.

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: openapi-fetch 0.17.0 (MIT), openapi-typescript 7.13.0 (MIT), @playwright/test 1.64.1 (Apache-2.0) match npm. `/healthz` already declares its 503 model, so the client types the error body. Server-side fetch means no CORS change. Correct.

Required changes:
1. `getApiHealth` must use `createApiClient` from `@premove/api-client`, not plain `fetch`. Tests inject the fake through openapi-fetch's `fetch` option. Otherwise the generated client is unused and the session proves nothing.
2. Dockerfile run stage: also copy `web/public` to `web/public`, and `.next/static` to `web/.next/static`. Use the image's built-in `node` user (`USER node`). Set `NEXT_TELEMETRY_DISABLED=1` in build and run stages.
3. Generated files vs pre-commit: run `pre-commit run --files packages/api-client/openapi.json packages/api-client/src/schema.d.ts`. If any hook changes them, add `exclude: ^packages/api-client/(openapi\.json|src/schema\.d\.ts)$` to the hygiene hooks. Hooks must never rewrite generated output, or the drift check fails on every run.
4. Playwright config: `use.baseURL: "http://127.0.0.1:3000"`. Each `webServer` entry gets a `url` (`http://127.0.0.1:8000/healthz` and `http://127.0.0.1:3000`). Use 127.0.0.1, never localhost (Windows IPv6 lesson).
5. CI `e2e` job: set `DATABASE_URL`, `VALKEY_URL` and the Postgres vars as job `env`. There is no `.env` in CI, and settings read `.env` from the cwd only. Install with `npx playwright install --with-deps --only-shell chromium` to skip the full browser download.
6. `next.config.ts`: if the build warns that `turbopack.root` and `outputFileTracingRoot` differ, set both to the repo root.
7. Step 13: drop "close the Cache Components issue line". Cowork closed both Session 6a items in docs/issues-log.md on main (uncommitted). Commit that file in the first commit on the branch.

Decisions: accept all 4 as recommended.

Notes:
- The 400-line split rule stands. If over, Dockerfile, compose and the docker CI step move to 6c.
- `/status` being public is fine for now. Add it to the Session 7 deploy-hardening list with `/docs`.
