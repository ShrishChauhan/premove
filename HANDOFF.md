# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Concept cards PR 2 (web). Plan: `plans/pasted-content-id-f1c1-pickup-atomic-penguin-of-252888b5-8fb6-40e7-b1a9-3d73cb0aa7cf.md`.
- Branch: feat/concept-cards-web. PR #119 open, CI green (web, e2e, docker, lint, secrets).
- Status: done. Waits for Cowork diff review and merge. Plan status: done.

## Done
- `web/lib/concepts/api.ts`: `getCollection` (`GET /concepts`), `CATEGORY_LABELS`, types `Card`, `Collection`.
- `web/app/session/concept-card.tsx`: `newCards`, `ConceptCard` (New card, Continue), `ConceptsMet` (end screen line).
- `web/app/session/session-run.tsx`: signed-in run reads the collection once. `meet` and `advance`. Card only for new concepts after a played item. End screen lists concepts met once, links `/collection`.
- `web/app/collection/collection-client.tsx` (`CollectionClient`) and `page.tsx`: unlocked / available per category, cards, Locked, "No cards yet".
- `web/app/page.tsx`: Collection link. `web/e2e/session.spec.ts`: item 1 carries `back-rank-mate`, card and end line checked.
- Docs: ARCHITECTURE web rows, phase-d Concept cards row done, design-notes line.

## In progress (exact stopping point)
- None. PR 2 complete.

## Decisions made
- Cowork required change 2 applied: known concepts show nothing after items.
- A skipped item shows no card and is not listed as met (matches API unlock rule).
- A card shown once in a run counts as known for the rest of the run.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Concept cards PR 2, 4 lines.

## Tests
- `vitest run` (web): 445 passed. Lint, typecheck, format:check clean. CI green on #119, e2e included.

## Next step (first thing the next session does)
1. After Shrish merges #119: /pickup the next roadmap row, or PR 3b `feat/coach-eval-card` once both v2 eval runs reach 100.
