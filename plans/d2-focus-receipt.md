# D2 Focus and game receipt

Design queue row D2 (`plans/design-queue.md`, evidence section #proof). Branch `feat/focus-receipt`.

## Goal

The session end shows one focus cue for the next real game, written as an if-then plan. After the next import, the signed-in home shows a game receipt. It names the move where the cue came up, says whether it held, and shows the sample beside it. Hanging pieces come first, because they have a certified detector (`hanging_pieces` in `premove_chess`).

## Rules

- The focus cue is the hanging-pieces cue for every session: "When they move, ask: what does it attack?" Then: "If it hits a piece of yours, save that piece before you plan your own move." Other cues wait for their own detectors.
- A loose piece is a knight, bishop, rook or queen that `hanging_pieces` lists: attacked, and either undefended or attacked by a cheaper piece. Pins are ignored, as in the report.
- One owner move is a moment when either rule holds. Every other move is not counted.
  - Missed: the engine grades the move inaccuracy or worse, and a piece of the mover is loose after it. This is the stored `motif:hangs-piece` rule. The piece may have been loose before the move.
  - Held: a piece of the mover is loose before the move, none is loose after it, and the engine grades the move good.
- A loose piece after a move graded good is not counted: the engine approves, so it is likely a sacrifice or a trade. A loose piece saved by an inaccuracy is not counted either.
- The named piece is the most valuable loose piece. Ties go to the first square in sort order.
- The receipt reads the owner's moves in the newest 5 analyzed games played after the user's first completed session. Before that session the user never saw the cue.
- The receipt shows the newest game that has a moment. In it, the first missed moment shows, else the first held one. Misses come first so the receipt never hides one.
- The sample counts every moment in those 5 games: "In your last 3 games it came up 5 times. You held it 4 times."
- No moment in those games: no receipt. The card stays hidden.

## API

- `api/src/premove/focus/receipt.py`, pure: `ReceiptMove` (one stored owner move with its game's played time and speed), `Moment`, `moment(move)` (the rules above), `build_receipt(moves)`.
- `api/src/premove/focus/templates.py`: `receipt_text(moment)` and `sample_text(games, came_up, held)`. Fixed text with board facts only. No LLM.
  - Held: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose."
  - Missed: "Move 14. After Ng5, your knight on g5 was loose."
- `api/src/premove/focus/store.py`: `receipt_moves(conn, user_id)`. One statement: the first `completed_at`, the newest 5 analyzed games after it, and their owner moves.
- `GameReceipt` and `ReceiptAnswer` in `focus/schemas.py`. `ReceiptAnswer.receipt` is null when there is none.
- `GET /focus/receipt` in `focus/router.py`. `CurrentUser` checks auth. No setup needed: the route reads no timezone. A Google user with no games gets 200 and null.
- No migration. No new table. No cache: one small read per home open.

## Web

- `web/lib/session/focus.ts`: `FOCUS_CUE` (the two lines) replaces the per-kind `FOCUS` map and `nextGameFocus`. `ItemResult` stays.
- `web/app/session/session-run.tsx`: the end screen "Next game" card shows the cue. Signed in, it adds "Premove looks for it in your next game. After the import, Today shows one moment where it came up."
- `web/lib/focus/receipt.ts`: `getReceipt()`, the browser call, never throws.
- `web/app/game-receipt.tsx`: the "Game receipt" card on the signed-in home, above the session button. Header: speed and date, then Held or Missed. A read-only `Board` shows the position after the move, from the user's side, with the move marked. Then the receipt line and the sample line. Errors and no receipt render nothing. No motion, so reduced motion needs nothing.
- `web/e2e/session.spec.ts`: the end-screen text constant changes to the cue.

## Tests (first)

- `api/tests/test_focus_receipt.py`, pure, written before the code:
  - A threatened knight that steps to a safe square is held.
  - A knight that moves onto a pawn's attack in a mistake is missed, on its new square.
  - A loose knight left loose in a blunder is missed, on its old square.
  - A loose piece left loose in a move graded good is not counted.
  - A safe position is not counted.
  - A loose piece saved by an inaccuracy is not counted.
  - Black moves get the black side and the "14..." move number.
  - The queen is named before a knight.
  - `build_receipt`: no moments give None. The newest game with a moment shows. A miss shows before a held moment. The sample counts every game and moment.
  - The text of each template, singular and plural.
- Same file, database (CI): 401 signed out, null with no completed session, games before the first session ignored, only own games, the full answer.
- `api/tests/test_authz.py` and `api/tests/test_no_lichess.py`: a case for `GET /focus/receipt`.
- `web/lib/focus/receipt.test.ts`: answer, 401 and network error.
- `web/app/game-receipt.test.tsx`: the card text, Held and Missed, nothing on null or error.
- `web/app/session/session-client.test.tsx`: the end screen shows the cue, and the receipt line only when signed in.
- `web/lib/session/focus.test.ts` is deleted with `nextGameFocus`.

## Audit plan (done means: 2 or fewer wrong in 50)

No real user data exists yet, and Docker stays off on this laptop. The audit runs as a follow-up, D2a.

1. Build 50 receipts with the same `moment` and `build_receipt` code. Source: moves from the Lichess dump month that `ml/` already extracts, which carry Lichess evals. Grade them with `premove_chess.error_class`. Query with DuckDB. Never read the files directly.
2. Take 25 held and 25 missed receipts, one per game, from different players.
3. Claude labels each receipt on the board: is the move number right, is the named piece on that square, is it loose as stated, and does held or missed match the position. One wrong fact makes the receipt wrong.
4. Shrish samples 10 of the 50 and checks Claude's labels.
5. Gate: 2 or fewer wrong of 50. A fail names the failing rule, for example pins, and the fix goes into `moment` before D9 uses receipts.

## Dependencies

None. `python-chess` already serves the API through `premove_chess`.

## Size

About 230 API code lines and 150 web code lines, plus about 330 test lines, the generated client and docs. One PR: a route with no screen would ship nothing.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy api/src` pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_focus_receipt.py -k "not db"` passes locally. Database tests run in CI. Docker stays off: the desktop app is open.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check` and `npx vitest run lib/focus/receipt.test.ts app/game-receipt.test.tsx app/session/session-client.test.tsx` pass.
- `git diff --exit-code -- packages/api-client` after regeneration.

## Docs

- `ARCHITECTURE.md`: the focus module row names `receipt`. The web focus rows name the receipt card.
- `docs/reference/glossary.md`: a "Game receipt" row. The "Focus cue" row names `FOCUS_CUE`.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one line.
- `plans/design-queue.md`: the D2 row taken, then the result.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only the D2 row. D9 card ladder and D3 stay out. The audit run is a named follow-up.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The engine grade and a board detector decide every claim. No LLM writes receipt text.
3. Dependencies: pass. None.
4. License: pass. No GPL code. The board is our own `Board` component.
5. Security: pass. The route takes `CurrentUser` and reads only the caller's games. The authz test covers it. No client database access.
6. Tests: pass. Named above. The moment rules are tested before the code.
7. Done means: pass. Each check has a command. The 50-receipt gate has a plan.
8. Size: pass. About 380 code lines.
9. No speculative code: pass. One cue, one detector. No cue table, no stored receipts.
10. Plain language: pass. Choices made are listed below. One decision is open for Shrish.
11. Docs: pass. Listed above.

## Choices made

- One cue for everyone. The per-kind sentence at the session end goes. Only hanging pieces can be proven in a game today.
- No migration. The cue is the same for every session, so the receipt needs no record of which cue the user saw. Games after the first completed session count.
- The receipt names no opponent. `games` stores no opponent name. The header shows speed and date.
- Rated and casual games both count. `games` stores no rated flag.

## Decisions for Shrish

- Keep the per-kind sentence for users whose sessions miss other kinds? Options: (a) one hanging-pieces cue for all (built), (b) per-kind cue, with a receipt only for hanging pieces. Recommendation: (a), until a second detector exists. A cue without a receipt breaks the "proof in real games" promise.

## Status

Built on `feat/focus-receipt`. Local checks pass: ruff, mypy, the 16 pure receipt tests, the route walk in `test_auth.py` and the authz and no-Lichess coverage checks. Web typecheck, lint, format and 40 vitest tests pass. Database tests (route, authz, no-Lichess cases) run in CI. Docker stayed off. No screenshots: no local dev server. The 50-receipt audit is follow-up D2a.
