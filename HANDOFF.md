# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-29
- Task: D6 part 1 of 2. Plan plans/d6-feat-web-push-per-docs-prod-resilient-rabbit-of-c0c0a037-df51-4493-8b03-d73bbc4e78fc.md
- Branch: feat/web-push (PR #96, base main)
- Status: part 1 done (steps 1 to 16) with review changes 1 to 3. CI green. Waits on Cowork review.

## Done
- `api/src/premove/push/`: `router.py` (`GET /push/key`, `PUT /push/subscription`, 4 KB body limit), `store.py` (`PUSH_HOSTS`, `is_push_endpoint`, `save_subscription`, `MAX_SUBSCRIPTIONS = 5`, 409 over the cap).
- `PushSubscription` model and migration `c2f7a9d14e60`. `Settings.push_enabled`, `vapid_*` placeholders, `.env.example`.
- Web: `web/public/sw.js` (`notificationUrl` guard), `web/lib/push/push.ts` (`pushSupport`, `enablePush`, `refreshPush`, `pushAvailable`), `web/app/session/push-prompt.tsx` on the end screen, `web/app/manifest.ts`, `web/app/icon.svg`, `/sw.js` headers in `next.config.ts`.
- Docs: phase-d "Part 1" block, schema-v1, environment, ARCHITECTURE. Plan Status and part 2 review items R4 to R7.

## In progress (exact stopping point)
- None. Part 2 (`feat/web-push-cues`, steps 17 to 25 plus R4 to R7) starts after #96 merges.

## Decisions made
- Apple host is `*.push.apple.com`, per Apple's docs. Wider than the review's `web.push.apple.com`.
- `enablePush` adds a `dismissed` result. The button stays when the user closes the prompt.
- Migration written by hand. The test_migrations drift check passes.

## Open problems / failing tests
- No failing tests.
- Manual desktop Chrome check not done: `/sw.js` no-cache, `/manifest.webmanifest`, no prompt with placeholder keys. Shrish runs the dev server.
- Android and installed iOS checks wait for the first https deploy.
- Issues: docs/process/issues-log.md, 2026-11-29 D6 part 1, 4 lines.

## Tests
- `pytest api/tests`: 479 passed (Docker Postgres, 3 GB cap). ruff, mypy clean.
- `npx vitest run lib/push app/session`: 74 passed. typecheck, lint, format:check clean.
- API client drift clean. CI on #96: all jobs pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/web-push`. Shrish merges #96.
2. /pickup D6 part 2 from the same plan file. Read "Review changes for part 2" first.
