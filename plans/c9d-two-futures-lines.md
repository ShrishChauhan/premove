# Plan: c9 PR D, two futures as engine lines

- Status: built 2026-12-17. Self-reviewed. Build thread, no Cowork step.
- Source: the fallback in `plans/c9c-two-futures.md` (rounds 1 and 2 failed the gate). Shape C in `plans/research-c9-lesson-structures.md`.
- Branch `feat/two-futures-lines` from main.

## Why
- Two rounds could not name a visible change that a person would agree with. Engine facts are always true, so the fallback shows the lines and their win chances and names nothing.

## Slide items are not in sessions yet
- Slides live only on the report leak card (c8 PR 2). No session item is a slide.
- So the reveal attaches to own-game items that carry the user's game move and an engine best move:
  1. Which-blunder items: the game move is `solution_uci[0]`. Every such item has it.
  2. Better-move items in the ghost arm (D11): the game move is `ghost.uci`. The none arm gets no ghost, so no game move and no reveal.
- Puzzles have no game move and get no reveal.

## The line builder (tests first)
- `packages/chess-core/src/two-futures.ts`: `twoFutures({ fen, played, lines, after })`.
  - `lines`: MultiPV lines in `fen`, best first. `after`: the best line after the played move.
  - Best future: the first line. When its first move is the played move, the second line.
  - Played future: the played move, then the `after` line.
  - Each future keeps up to 6 plies and the mover's win chance from its line eval.
  - No best line or no `after` line: undefined. The reveal then does not show.
- `packages/chess-core/src/two-futures.test.ts`: the first line as best, MultiPV 2 when the played move is best, the 6 ply cap, a line with no pv, win chances for Black, undefined with no second line, undefined with no `after`.

## The session player step
- `web/lib/session/engine.ts`: `searchDeep(fen, multiPv)` at depth 12, memoized like the other searches.
- `web/lib/session/player.ts`: a `futures` phase. `initPlayer` takes the flag. An item with a game move ends in `futures` instead of `done`, after the ghost when the ghost shows. Next ends it. Skipped and dropped items end as now.
- `web/app/session/two-futures.tsx`: the reveal.
  - It runs the depth 12 MultiPV 2 search in the start position and a depth 12 search after the game move.
  - Frames: the start board, then the game move line, then the engine line, one ply per tap.
  - The last frame gives both win chances for the user.
  - Text: "The engine's line keeps more win chance." When the game move line keeps as much or more, "Your game move keeps as much win chance." No concept names.
  - A failed search or no lines ends the step with no reveal.
- `web/app/session/item-player.tsx`: renders the step in the `futures` phase. The clock does not run in it.
- Flag `NEXT_PUBLIC_TWO_FUTURES_ENABLED`, build-time, default false, in `.env.example`.
- Reuse: `Board`, `refutationSteps`, the worked card button pattern. No new design.
- Reduced motion: the board swaps with no animation, so it needs nothing.

## Tests
- chess-core: `two-futures.test.ts` above.
- web: `engine.test.ts` (depth 12, MultiPV, memo), `player.test.ts` (futures after a which-blunder pick and after the ghost, none without the flag or game move, Next ends), `two-futures.test.tsx` (frames, numbers and text, a failed search ends the step).

## Done means
- `npm run typecheck`, `lint`, `format:check`, `test` in `packages/chess-core`: pass.
- In `web`: `npx eslint` and `npx prettier --check` on touched files, `npx vitest run app/session lib/session`: pass.
- CI green on the PR.

## Size
- Planned: builder about 50 lines, tests about 90. Web about 200 lines with tests.
- Built: 434 changed code lines, about 200 of them tests. Near the 400 line limit. The parts only work together, so one PR.

## Docs
- This plan. `docs/product/design-notes.md` and `docs/process/session-log.md`, one dated line each. `.env.example`.

## Self-review (docs/process/review-checklist.md)
1. Scope: the fallback only. No named change, no slide items in sessions. Pass.
2. Fixed decisions: Stockfish WASM in the browser gives lines and evals. No LLM. Pass.
3. Dependencies: none. Pass.
4. License: own code. Pass.
5. Security: no endpoint, no secret. A public build flag only. Pass.
6. Tests: named above. Builder tests come first. Pass.
7. Done means: each check has a command. Pass.
8. Size: 434 code lines, about half tests. Near the limit. Pass.
9. No speculative code: slide items wait for their own row. Pass.
10. Plain language: one rule per line. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None to build. Later, with the flag on: keep the reveal on ghost-arm better-move items, or wait for slide items in sessions. Recommendation: keep it, since it costs two searches per item.

## Risks
- Two depth 12 searches per item take a few seconds on a slow phone. The step shows "Analyzing the position" while it waits.
- The reveal shows on the ghost arm only for better-move items. That mixes with the D11 test while the flag is on.
