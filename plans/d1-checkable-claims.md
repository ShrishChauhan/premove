# Plan: D1 checkable coach claims

- Status: blocked before build, 2026-12-14. The panel shows no coach answer yet. Needs a decision (below).
- Branch: `feat/checkable-claims` from `origin/main` at c67be81.

## Task as given
- In "Why not my move", each sentence built from a certified engine fact becomes a chip.
- Tapping a chip marks the fact's squares on the panel's board.
- One short line under the answer says the claims are engine checked.
- Done: a test fails when a certified fact has no squares.

## What the code does today
- The panel is `web/app/session/refutation.tsx`. It steps the engine refutation line on a read-only board. It renders no coach text.
- No web code calls `POST /coach/explain`. No web code calls `whyProbes` (`web/lib/coach/why.ts`) outside its test. `runProbes` runs only on the probe lab page.
- The design doc says G1 to G2f change no screen (`plans/coach-verified-fact-graph-design-2026-12-09.md`, section 10).
- So the panel has zero certified-fact sentences. The done rule would pass with no chip at all.

## Where facts come from
- Facts come from the Python API coach. `api/src/premove/coach/facts.py` calls `premove_chess.coach_facts.facts`.
- The wire fact `CoachFact` holds `id`, `kind` and `text`. It holds no squares.
- Relation and reason facts keep a typed `claim` inside Python. `coach_why.claim_squares` reads the squares from it. The API drops the claim on the wire.
- Eval, quality, best, line and quiet facts name no square. The move's own from and to squares fit them.

## Verification, for the check line
- The API passes no deeper engine to `facts`. Its docstring says: "Without it, one depth is trusted, as the API does."
- So the API checks each fact at one depth. The line must not say "two depths".
- The claim check (`coach_check.claim_check`) drops any LLM sentence its cited facts do not support.
- Proposed line: "Tap a phrase to see it on the board. The engine checked each one."

## Options
1. Wire the coach first (new task, D1a). The panel runs probes, calls `/coach/explain` and shows the sentences. It needs a coach-on setting, since the privacy page says "when the coach is on". It spends LLM budget. Then D1b adds the chips.
2. Build the chips now behind an optional `answer` prop that nothing passes. Fails checklist item 9 (no speculative code). The done rule stays empty.
3. Add `squares` to `CoachFact` now (Python and API client), no screen. Small and testable. Still serves no screen until option 1 lands.

Recommendation: option 1, then D1b. Wiring the coach is a screen change, a spend and a privacy step. The design loop and Shrish settle it.

## D1b sketch, once the panel shows the answer
- Python: `fact_squares(board, move, fact)` in `coach_facts.py`. It returns claim squares, squares named in the text, and the move squares as a fallback. `CoachFact` gains `squares`. Regenerate the API client.
- Test: every fact of the golden fixtures has at least one square (pytest), and the TS chip test fails on a fact with no squares.
- Web: `ClaimChip` buttons with `aria-pressed`. `Board` gains one `marks` prop that reuses the last-move highlight style. Motion off under reduced motion.
- Size: about 250 lines.

## Self-review (docs/process/review-checklist.md)
1. Scope: pass. This plan builds nothing. It reports the gap.
2. Fixed decisions: pass. The engine stays the source of truth.
3. Dependencies: none.
4. License: pass. No Lichess code.
5. Security: pass. No endpoint change.
6. Tests: named in the D1b sketch.
7. Done means: fails today. The done rule is empty until the panel shows coach text.
8. Size: pass.
9. No speculative code: option 2 would fail it. That is why it is not recommended.
10. Plain language: pass. Options and a recommendation are listed.
11. Docs: design-notes and session-log lines wait for the build.
