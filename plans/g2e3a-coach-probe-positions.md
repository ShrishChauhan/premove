# Plan: G2e3a, probe positions on the coach request

- Status: done 2026-12-11.
- Session: G2e3a (Phase G). G2e2 (#173) is merged. G2e3b then makes the browser search these positions.
- Branch: `feat/coach-probe-positions`
- Date: 2026-12-11

## Goal
- The API builds threat and refutation facts (G2e1, G2e2) only when its oracle knows the probe positions. Today it knows the before and after positions only.

## Design
- `ExplainRequest.positions`: up to 6 extra searched positions (FEN, eval, line). The null-move positions and the positions after a threat move.
- `ExplainRequest.forbids`: up to 2 forbid probes (FEN, the forbidden move, eval, line).
- The API checks each FEN is legal, each line is legal, and each forbidden move is legal in its position. A bad one is a 422, as for `before` and `after`.
- `DictOracle` takes optional forbid rows and answers `analyse_without` from them. A missing row raises KeyError, so `coach_why` skips that fact.
- The body cap rises from 4 to 8 KiB: 40 probes, 6 positions and 2 forbids with full lines need about 5.5 KiB.
- Regenerate the API client.

## Steps (tests first)
1. `api/tests/test_coach_facts_input.py`: a request with the threat positions gives the threat fact. A forbid row gives the refutation fact. Illegal FEN, line or forbidden move is refused. The largest request fits the cap. `test_coach_facts.py`: `DictOracle` forbid rows.
2. Schemas, `build_facts`, `DictOracle`, router cap. Regenerate the client.
3. Docs, PR, merge.

## Size
- About 180 lines plus tests and the generated client.

## Self-review (docs/process/review-checklist.md)
1. Scope: G2e wiring, API side. Pass. 2. Fixed decisions: the API runs no engine. Pass. 3. Dependencies: none. Pass.
4. License: pass. 5. Security: every field validated, body cap kept, auth unchanged. Pass. 6. Tests first. Pass.
7. Done means: facts reach the API. Pass. 8. Size: under 400. Pass.
9. No speculative code: the browser half follows next. Pass. 10. Plain language. Pass. 11. Docs. Pass.
