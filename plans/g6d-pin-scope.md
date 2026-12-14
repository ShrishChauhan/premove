# Plan: G6d pin scope, created pins that hold something

- Status: built 2026-12-15, gate fail on pin. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/g6c-relation-fixes.md`, "Decisions for Shrish (after the build)", option B.
- Branch `feat/pin-scope`.
- Problem: G6c fails the gate on untagged pin only (27.0%). The checker's used-pin rule adds most of it. The created-pin fact alone fires on 11.8% of untagged puzzles. Many of those pins hold nothing: the pinned piece can step away and lose nothing.

## Decision (option B)
- The checker scores pin on created pins only. That matches what the coach says.
- The checker drops the "move uses an existing pin" rule.
- The pin fact in both ports gets a "holds nothing" rule.

## The rule (fixed before the rerun)
A pin from `pinner` through `pinned` to `behind`, all as today, counts only when one of these holds:
1. The piece behind is the king.
2. The escape loses material. Take the pinned piece off the board and give the pinner's side the move. The pinner takes the piece behind. That capture gains more than 0 after SEE. A pinner capture that is not legal there gains 0.
3. The pinned piece is attacked more times than it is defended. Count direct attackers of each side, as `board.attackers`.

Notes on the rule:
- Rule 2 covers "worth more than the pinned piece and not defended enough". A bishop pinning a knight to a queen counts. A rook pinning a knight to a defended rook does not, by rule 2.
- Rule 3 keeps pins of a loose or outnumbered piece. The pinner itself counts as an attacker.
- The pawn rule from G6c stays: a pawn counts as pinned only to its king.
- An existing pin can become a counting pin after a move, for example when the move attacks the pinned piece. The fact graph then states it as a new pin. That is a created pin under this rule.

## Product facts that change
- `pin` drops pins that hold nothing: the pinned piece can step off the line and lose nothing.
- The coach cache key holds the fact texts. No version bump.

## Build
1. Tests first.
   - Shared fixtures in `packages/chess-core/fixtures/relations.json`: a pin to a defended equal rook (dropped), the same pin with the knight outnumbered (kept), a bishop pin of a knight to a queen (kept), a pin to a rook the pinner wins (kept). A scratch script writes expected outputs from the Python port. Each new case is checked by hand.
   - `test_relations.py`: one test per rule.
   - `test_puzzle_theme_check.py`: the used-pin test turns into "an existing pin the move uses does not fire pin".
2. Python `pins` in `relations.py`. Then TypeScript `pins` in `relations.ts`. Both pass the shared file.
3. Checker: remove `_used_pins` from `puzzle_theme_check.py`.
4. Rerun the G6b check on the same 2,000 puzzles, seed 7, same strata. Report before (G6c code) and after for every fact. No tuning after the rerun.

## Gate (G6b, unchanged)
- Fork, pin and skewer facts agree with their theme on 80% or more of tagged puzzles, any solver move.
- They fire on 10% or less of untagged puzzles.

## Files
- `packages/chess-core-py/src/premove_chess/relations.py`, `packages/chess-core/src/relations.ts`.
- `packages/chess-core/fixtures/relations.json`, `packages/chess-core-py/tests/test_relations.py`.
- `ml/src/premove_ml/puzzle_theme_check.py`, `ml/tests/test_puzzle_theme_check.py`.
- Tests whose positions hold a pin that holds nothing, if any fail.
- Docs: `ml/model-cards/coach-eval.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests`, the affected `ml/tests` and the pure API coach tests, `-p no:cacheprovider`, `--basetemp` in the worktree: all pass.
- In `packages/chess-core`: `npx vitest run`, `npm run typecheck`, `npm run lint`, `npm run format:check`: clean.
- The rerun writes `ml/data/puzzle-themes-v1/agreement.json`. Target: under 10 minutes.

## Size
About 60 changed lines of code, 50 of tests, plus fixture JSON.

## Self-review (docs/process/review-checklist.md)
1. Scope: option B only. No new fact kind, no other fact change. Pass.
2. Fixed decisions: the facts stay engine-free rules. Both ports stay in step. Pass.
3. Dependencies: none. Pass.
4. License: no Lichess code read or copied. Themes come from the CC0 data file. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: well under 400 lines. Pass.
9. No speculative code: the rule answers the counted G6c failure. Pass.
10. Plain language: each rule is one or two sentences. Pass.
11. Docs: named above. Pass.
- Risk: dropping the used-pin rule lowers the tagged pin rate toward the created-pin 56.7%. The gate may now fail on tagged pin. The rule stays as written. The result goes to Shrish.

## Decisions for Shrish
- None before the build. Option B was chosen after G6c.

## Result (2026-12-15)
- Before is a fresh run of the G6c code on main. It matches the G6c rates.
- Pin, any move: tagged 56.4% (193 of 342), was 94.2%. Untagged 11.8% (196 of 1,658), was 27.0%.
- Pin, first move: tagged 34.2%, was 67.5%. Untagged 6.5%, was 14.4%.
- Fork, skewer, discovered and hanging: no change.
- Gate: fail on pin, both rates. Fork and skewer still pass.
- The created-pin fact under G6c fired on 56.7% tagged and 11.8% untagged. The new rule moves it by one puzzle each way.
- The rule dropped 21 pin texts and added 23. The added ones are old pins that start to hold after the move.
- Of the 196 untagged puzzles with a pin fact, 102 pin to the king, 69 to a rook and 30 to a queen. A puzzle can count twice. The rule keeps every pin to the king by design.
- No tuning after the rerun.

## Decisions for Shrish (after the build)
- Pin fails the gate on both rates under option B. The theme marks pins the solution uses. Our fact states pins a move creates. These differ in scope, not in truth.
- Option 1: keep pin out of the theme gate. Score fork and skewer only. Pin keeps its G6c read as its check.
- Option 2: a read of 50 untagged created pins to the king. If most are real pins the theme skips, record pin as scope-limited and pass it on the read.
- Option 3: return to option A, a coach fact for used pins.
- Recommendation: option 2. It is cheap and it tests whether the 102 king pins are true facts.
