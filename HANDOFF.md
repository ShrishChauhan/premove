# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Concept cards PR 1 (API). Plan: `plans/pasted-content-id-f1c1-pickup-atomic-penguin-of-252888b5-8fb6-40e7-b1a9-3d73cb0aa7cf.md`.
- Branch: feat/concept-cards. PR #118 open, CI green.
- Status: PR 1 done, waits for Cowork review and merge. #117 also still waits for merge.

## Done
- `api/src/premove/db/models.py`: `Concept`, `UserConcept`. Migration `api/migrations/versions/b06cac2d0b03_concept_cards.py` seeds 15 cards (`CARDS`).
- `api/src/premove/concepts/match.py`: `concepts_for`, `THEME_CARDS`, `TAG_CARDS`, `KIND_CARDS`, `CARD_KEYS`.
- `concepts/router.py`: `GET /concepts` (`ConceptCollection`, `CategoryCount`, `ConceptCard` with `example_san`). Registered in `main.py`.
- `sessions/schemas.py` `TodayItem.concepts`. `sessions/today.py` `_answer` fills it.
- `sessions/progress.py` `save_attempt` calls `_unlock_concepts` on a new, not skipped attempt (Cowork required change 1).
- Regenerated API client. Web fixtures and `lib/session/guest-store.ts` set `concepts: []`.
- Docs: ARCHITECTURE concepts row, glossary, schema-v1, phase-d note, design-notes.
- Follow-up commit: reworded Pin and Back-rank mate summaries in the migration `CARDS`. CI green.

## In progress (exact stopping point)
- PR 1 complete. PR 2 `feat/concept-cards-web` not started. Plan steps PR 2 1 to 8.

## Decisions made
- Unlock on any played attempt, solved or failed. A skip unlocks nothing.
- Example stored in raw Lichess form. The API returns SAN from the solver side.
- Own-game `solution_uci` holds one move, so multi-move tactics detect less often there.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Concept cards PR 1, 2 lines.

## Tests
- `pytest api/tests`: 661 passed (Postgres in Docker, 3 GB). ruff, mypy clean. Alembic up, down -1, up on test DB: ok.
- `vitest lib/session app/session app/lab`: 239 passed. Typecheck clean. CI green on #118.

## Next step (first thing the next session does)
1. After Shrish merges #118: /pickup Concept cards PR 2 `feat/concept-cards-web` from main. Apply Cowork required change 2 (new cards only after items, end screen line).
