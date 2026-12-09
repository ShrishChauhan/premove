# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2c2, probe results on the coach request (plan `plans/g2c1-coach-probes.md`, split section).
- Branch: feat/coach-probe-request, in its PR. G2c1 (#163) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `packages/chess-core/src/probes.ts`: probe positions and effect, exported.
- `web/lib/coach/probes.ts`: runs base, key, pair and null probes at 20,000 nodes each.
- `/lab/probes` (dev only): times the probes on three fixtures.
- G2c2: `ExplainRequest.probes` (up to 40 `CoachProbe`), API client regenerated, `toCoachProbes` in web. The API stores nothing new and G2d reads them.

## In progress (exact stopping point)
- Phone timing: Shrish opens /lab/probes on his phone over Wi-Fi (dev server in his terminal).

## Decisions made
- Probes cover knights, bishops, rooks and queens. Pairs use the top 5 by effect.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core TS 248, web 662, API coach input 33 pass. Route tests need Postgres and run in CI.

## Next step (first thing the next session does)
1. G2d (answer plan: fact graph, conformal filter, ranking, plan-driven prompt).
2. Then an H session (H3).
