# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-02
- Task: F5 production hardening, PR 1 of 2. Plan `plans/phase-f-session-f5-breezy-wozniak-of-b022b074-7d36-4179-8568-2afd79ca8274.md`.
- Branch: feat/prod-hardening. PR #124 open, CI green.
- Status: PR 1 done. Waits for Cowork diff review and merge. PR 2 not started.

## Done
- `settings.py`: `AppMode` (`app_env`), `production_problems()`, `ProductionConfigError`. `get_settings()` raises in production.
- `premove/config_check.py`: `main()` applies the rules in any mode. Prints field names only.
- `main.py`: docs routes off in production. Calls `access_log.install()`.
- `premove/access_log.py`: `StripQueryFilter` on `uvicorn.access`. `api/Dockerfile` adds `--log-level info`.
- Cookies: `session_cookie_name()`, `oauth_cookie_name()`. `__Host-` names when Secure. Web `lib/auth/session-cookie.ts` reads both.
- Docs: `.env.example` `APP_ENV`, `environment.md`, ARCHITECTURE.md, glossary.

## In progress (exact stopping point)
- None. PR 2 starts from main after #124 merges.

## Decisions made
- Decisions 1 to 4 as recommended: two PRs, per-user limit 120/min (PR 2), config_check always strict, Valkey password required.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-02 F5 PR 1, 3 lines (size, DB tests CI-only, unlisted files).

## Tests
- Local: 279 API tests passed. 478 DB tests errored on connection refused only (Postgres down, no Docker).
- ruff, mypy, web vitest `lib/auth` (10), typecheck, lint, format: clean. API client export: no diff.
- `config_check` with local `.env`: exit 1, 8 field names. CI on #124: all jobs green.

## Next step (first thing the next session does)
1. Shrish merges #124 with tools/merge-pr.ps1 after Cowork review.
2. /pickup F5 PR 2 `feat/prod-limits` from main. Carry the plan's Cowork Review notes:
   - `rate-limits.md`: list the public OAuth routes. Add a generous Cloudflare rule on `/api/auth/*` for F8.
   - `rate-limits.md`: the fixed one-minute window allows up to 240 across a window edge.
   - Cloudflare request logs keep the OAuth code. Note it for the F9 logging work.
