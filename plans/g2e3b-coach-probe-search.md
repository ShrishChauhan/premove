# Plan: G2e3b, the browser searches the coach probe positions

- Status: done 2026-12-11.
- Session: G2e3b (Phase G). G2e3a (#174) is merged.
- Branch: `feat/coach-probe-search`

## Goal
- Fill the coach request's `positions` and `forbids`, so the API states threat and refutation facts.

## Design
- `web/lib/coach/why.ts`: `whyProbes(engine, fen, move, reply, limit)`.
  - Threat: the null-move position after the move, then the position after its best move.
  - Refutation: the position after the move, searched without the best reply (`searchmoves`).
  - Prevention is held on the server, so its three positions are not searched.
- `Engine.analyze` takes optional `searchMoves`. The worker engine sends `go ... searchmoves`.
- Up to 3 extra searches per explained move, at the caller's limit.

## Steps (tests first)
1. `why.test.ts` with a scripted fake engine: the threat pair, the forbid probe and its move list, check and no-line skips.
2. `why.ts`, the engine option.
3. Docs, PR, merge.

## Size
- About 150 lines with tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2e wiring, browser side. Pass. 2. Fixed decisions: engines in the browser. Pass. 3. Dependencies: none. Pass.
4. License: Stockfish stays a separate worker. Pass. 5. Security: no new endpoint. Pass. 6. Tests first. Pass.
7. Done means: the request carries the probes. Phone timing joins the G2c check. Pass. 8. Size: under 400. Pass.
9. No speculative code: prevention searches left out while held. Pass. 10. Plain language. Pass. 11. Docs. Pass.
