# Plan: G5f reach, knight routes and levers

- Status: built 2026-12-13 in three parts. Self-reviewed, build thread, no Cowork step.
- Source plan: `plans/research-c1-concept-reach.md` (approved). Branch `feat/concept-reach`.

## Goal
Add a reach test for squares and files to both concept ports. Use it for knight routes (STS3) and add pawn levers (STS1). Run the fixed checks and record them.

## Pre-check (run before coding)
A scratch reach on the G5d label folder decided rule 1 before any code.
- With the filter "report when reach is 2 or less", 5 of 11 meaningful holes and outposts drop. The fixed check needs 0.
- Reach adds 2 drops among the 17 not meaningful findings. Both are rim a4 outposts.
- So rule 1 ships as a function, not a filter. Holes and outposts keep their G5e output.

## Rules as built
1. `square_reach(board, color, square)`: fewest moves for a knight or same-coloured bishop of `color`. Breadth-first search on the current board, capped at 3. A piece already there gives 0. None past the cap.
2. Search rules: the moving piece leaves its square. Sliders stop at the first piece. No move lands on an own piece. Each square in the middle of the route is empty and not attacked by an enemy pawn. The last square may hold an enemy piece.
3. `file_reach(board, color, file)`: the same search for rooks and queens to any square of the file. `usable_open_files` and `usable_half_open_files` keep a file at reach 1 or less. Output stays the same as G5e.
4. `knight_routes(board)`: a knight move to a safe empty square that lowers its reach to an own outpost from 2 to 1. Rim outposts and outposts held by an own piece do not count. One knight move lowers reach by one at most, so "3 to 1" cannot occur.
5. `levers(board)`: a pawn push (one or two squares) after which the pawn attacks an enemy pawn. Kept because STS1 lift is 21 in the pre-check.

## Files
- `packages/chess-core-py/src/premove_chess/concepts.py`, `packages/chess-core/src/concepts.ts`: the functions above.
- `packages/chess-core/fixtures/concepts.json`: route and lever cases, and a `reach` list of square and file cases.
- Tests: `packages/chess-core-py/tests/test_concepts.py`, `packages/chess-core/src/concepts.test.ts`.
- `ml/src/premove_ml/sts_agreement.py`: STS3 counts routes, STS1 counts levers. Findings get `route` and `lever`.
- `ml/src/premove_ml/label_rounds.py`, `ml/labels/guide.md`, `ml/tests/test_label_rounds.py`, `ml/tests/test_sts_agreement.py`: checker rules for the two new kinds.
- Docs: `ml/model-cards/concepts.md` (G5f section), `docs/product/design-notes.md`, `docs/process/session-log.md`, `plans/research-queue.md`.

## Checks
- Label check: scratch script over `ml/data/sts/label-audit-v1`. Report the plan's 12-of-17 count, what reach adds, and every meaningful drop.
- `uv run --package premove-ml python -m premove_ml.sts_agreement`: STS3 best 40% or more, lift 3 or more.
- Runtime: node on 200 STS positions, reach work under 1 ms per position. The phone probe page is out of reach this session.
- `uv run ruff format --check`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`, pytest for chess-core-py and ml.
- In `packages/chess-core`: `npx vitest run`, `npm run typecheck`, `npm run lint`, `npm run format:check`.

## Size and split
About 450 lines. Split by rule, both languages together. PR 1: reach, files, routes, STS3. Local commit 2: levers, the two finding kinds, checker and guide.

## Self-review (docs/process/review-checklist.md)
1. Scope: G5f row only. Pass.
2. Fixed decisions: board code, no engine, runs in the browser. Pass.
3. Dependencies: none.
4. License: own code. Pioneer and linguistic geometry are ideas, not code. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: shared fixtures first, both ports, mirror test. Pass.
7. Done means: each check above has a command and a target. Pass.
8. Size: over 400, so split as above. Pass.
9. No speculative code: rule 1 adds no field to holes or outposts. Pass.
10. Plain language: Decisions below. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- Rule 1 filter fails its check. Options: keep reach as a function for wording (recommended), or drop holes and outposts past reach 3. The second loses c5 and d5 that you marked correct.
