# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2c1, key-piece, pair and null-move probes (plan `plans/g2c1-coach-probes.md`).
- Branch: feat/coach-probes, in its PR. H2 (#162) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `packages/chess-core/src/probes.ts`: probe positions and effect, exported.
- `web/lib/coach/probes.ts`: runs base, key, pair and null probes at 20,000 nodes each.
- `/lab/probes` (dev only): times the probes on three fixtures.

## In progress (exact stopping point)
- Phone timing: Shrish opens /lab/probes on his phone over Wi-Fi (dev server in his terminal).

## Decisions made
- Probes cover knights, bishops, rooks and queens. Pairs use the top 5 by effect.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core TS 248, web 661 pass. tsc, eslint and prettier clean.

## Next step (first thing the next session does)
1. G2c2: `probes` field on the coach request, API schema, client regeneration.
2. Then G2d (answer plan), then an H session (H3).
