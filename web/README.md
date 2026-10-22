# Web

## What it is

The Premove web app: Next.js with the App Router. It calls the API through `@premove/api-client`.

## Entry points

- `app/layout.tsx` and `app/page.tsx`: root layout and landing page. The landing page shows the Lichess sign-in state.
- `app/status/`: the status page and its API health check.
- `app/report/`: the report flow on a plain screen (C7a). `?user=` shows the saved report after a reload.
- `app/lab/`: the engine lab (Session C2 spike). It imports a user's games and benchmarks engine builds. A production build returns 404 for it.
- `lib/engine/`: the engine pool and the Stockfish worker wrapper.
- `lib/lichess/`: the Lichess games export.
- `lib/auth/me.ts`: `getMe` calls `GET /me` with the session cookie, on the Next.js server.
- `lib/report/`: the report flow (`runReport`). It connects the export, the pool and `buildReport`. `store.ts` saves reports in IndexedDB.
- `scripts/copy-engine.mjs`: copies the Stockfish files into `public/engine/`. Run `npm run engine:copy -w @premove/web`. `dev` and `build` run it first.
- `e2e/`: Playwright specs. `report-flow.spec.ts` mocks the Lichess export and runs the real engine. `sign-in.spec.ts` signs in against `fake-lichess.mjs`, a fake Lichess on port 8090.

## How to run it

Run `npm ci` once at the repo root. Then run:

`npm run dev -w @premove/web`

The app reads `API_URL` to find the API. `next.config.ts` rewrites `/api/*` to it, so the browser calls the API on the web origin. The rewrite is fixed at build time.

## How to test it

- Unit tests: `npm test -w @premove/web`.
- Lint, format and types: `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`, `npm run typecheck -w @premove/web`.
- End to end: `npm run build -w @premove/web`, then `npm run e2e -w @premove/web`. Stop a local API first, because Playwright reuses it and the sign-in spec needs its fake Lichess settings.
- Engine bench (slow, local only): in `web/`, run `LAB_BENCH=1 npx playwright test lab-bench`. It writes `test-results/lab-bench.json`.

## Where to read more

- `docs/tutorials/getting-started.md`
- `docs/reference/documentation-style.md` for TSDoc rules
