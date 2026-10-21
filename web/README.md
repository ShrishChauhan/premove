# Web

## What it is

The Premove web app: Next.js with the App Router. It calls the API through `@premove/api-client`.

## Entry points

- `app/layout.tsx` and `app/page.tsx`: root layout and landing page.
- `app/status/`: the status page and its API health check.
- `e2e/`: the Playwright smoke test.

## How to run it

Run `npm ci` once at the repo root. Then run:

`npm run dev -w @premove/web`

The app reads `API_URL` to find the API.

## How to test it

- Unit tests: `npm test -w @premove/web`.
- Lint, format and types: `npm run lint -w @premove/web`, `npm run format:check -w @premove/web`, `npm run typecheck -w @premove/web`.
- End to end: `npm run build -w @premove/web`, then `npm run e2e -w @premove/web`.

## Where to read more

- `docs/tutorials/getting-started.md`
- `docs/reference/documentation-style.md` for TSDoc rules
