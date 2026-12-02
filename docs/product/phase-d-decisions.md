# Phase D Decisions: Daily Coaching

Written by Cowork on Oct 22, 2026, before C9. Scope: Phase D only. Phase D turns the instant report into a daily 10-minute habit. It adds sign-in, setup, reminders, a rule-based session generator, nightly sync and the first proof of transfer.

## What Phase D delivers
- A visitor gets the report and plays the first session without sign-in. Lichess sign-in saves both.
- Setup asks three things: the cue (when to train), the session length and the weekly target.
- A web push reminder arrives at the cue time.
- Each day a session waits, built by rules from the user's own games: warm-up, core items, close.
- Wrong answers get the hint ladder and "why not my move". Each session ends on a win and gives one focus for the next real game.
- A nightly job imports new games. A weekly transfer check and a Monday recap show if training shows up in real games.
- Capacity governor and waitlist tables exist, switched off.
- Exit test 1: a signed-in test user gets a fresh session each day for 3 days from their own games, with a reminder at the cue.
- Exit test 2: the Monday recap for a fixture user matches a golden JSON.

## UI rule while C6b is paused
- Logic first, plain unstyled screens, as in C7a. Playwright tests check behavior, not looks.
- C7b and C8 restyle the report. A later session restyles the Phase D screens to the C6b design.

## Technical decisions

### Sign-in: Lichess OAuth with PKCE (recommended)
- Lichess uses the authorization code flow with PKCE (S256). The token request has no client secret. The `client_id` is a free string that names the app. D1 confirms in code that no app registration is needed.
- Lichess tokens last about one year and have no refresh token.
- We need only the identity. `GET /api/account` works with no scope. Request no scopes. Do not ask for `email:read`.
- Do not store the Lichess token. The API reads the account, links it, then drops the token. Games are public, so sync needs no token.
- Our own session: a random token in an httpOnly, Secure, SameSite=Lax cookie. Postgres stores its SHA-256 hash in a new `auth_sessions` table (the name `sessions` is the training sessions table). Expiry 30 days, renewed on use.
- The magic-link `auth_tokens` table stays unused in Phase 1. No email sending is needed.
- The OAuth callback runs in the API (FastAPI). The web app only links to `/auth/lichess/start`.

### Guest mode and upload on sign-in
- Shrish's direction (Oct 22): no sign-in for the report and the first session.
- The first session is built in the browser from the IndexedDB report. No server call.
- On sign-in the browser uploads the report summary and the first session's attempts once. The API is idempotent on a client-made id.
- If sign-in never happens, nothing leaves the browser.

### Where analysis runs (recommended)
- Settled: engines run in the browser. The server never runs Stockfish.
- The nightly job imports new games and stores the moves, clocks and any Lichess evals.
- Games without Lichess evals are analyzed in the browser when the user next opens the app. A day has few new games, so this takes seconds. The browser uploads move facts in bulk.
- The session for tomorrow uses the facts that exist at precompute time. A new game joins the plan the day after it is analyzed.

### Game storage
- Schema v1 points `pgn_key` at R2. Local dev needs an S3-compatible store. Option: MinIO in Docker Compose. Option: store PGN in Postgres until Phase F and move to R2 at deploy.
- Cowork recommends Postgres `text` for now, behind one storage interface. It removes a container and R2 setup work until deploy. The interface keeps the move to R2 one class.

### Python tags: port chess-core to Python (D0)
- The server needs the tags for the planner, the transfer check and the recap.
- New uv workspace member `packages/chess-core-py/` (import name `premove_chess`). The API, workers and `ml/` use it.
- It reads the same JSON fixtures in `packages/chess-core/fixtures/`. A CI job fails if either port disagrees with a fixture.
- Library: python-chess (GPL-3.0), server side only. See `phase-e-decisions.md`.

### Session generator: rules first
- Inputs: the user's move facts, the five report cards, skill mastery and the Lichess puzzle table from E1.
- Item sources: (1) the user's own mistakes, re-asked as "find the better move", (2) "which move is the blunder" from the user's games, (3) Lichess puzzles matched by theme and rating, (4) "anything here?" positions where the right answer is a quiet move, (5) conversion misses: positions where the user's move turned a winning evaluation into a draw or a loss, or a draw into a loss. Move facts already hold the evaluation before and after each move. Coaches keep such positions as a review set (input from coach videos, Oct 27).
- Mix rule for 10 minutes: 1 warm-up item from the last game, 4 to 6 core items, 1 close item the user solved before. Length setting scales the core count.
- Difficulty: aim at about 85 % success. Use the puzzle rating against an estimated user rating, adjusted by the last 20 attempts. Stretch item (decided in the D4 review): one item at about 50 % success, in 10-minute sessions only, placed mid-core and never last. Calculation coaches (Aagaard) train at 110 to 120 % of current level. The 85 % rule keeps the session a win. The stretch item keeps it hard enough to grow.
- User rating start: the median Lichess game rating of the last 20 games, no offset. Attempts correct it.
- Puzzle catalog: `premove_ml.puzzle_catalog` writes a filtered gzip CSV (deviation at most 80, popularity at least 90, at least 500 plays). `premove.puzzles.load` copies it into `lichess_puzzles` with `COPY` into a temporary table, then an upsert by `puzzle_id`. No new dependency. Local dev loads a 50,000 sample. The full load runs once at deploy. The file never goes in git.
- D4 ships in parts: (1) puzzle catalog, (2) pure planner, (3a) focus and session store, (3b) `GET /sessions/today`.
- Precompute: replaced by coach-and-scale-design.md (Nov 24). The API builds today's session on open and caches it. The D6 reminder job prewarms it before the cue.
- Planner rules (D4 part 2, `premove.sessions`):
  - Core: 5 items at 10 minutes (the stretch item included), 2 at 5 minutes. At most 3 own-game items at 10 minutes, 1 at 5. Puzzles fill the rest.
  - Own-game sources take turns: conversion miss, better move, which blunder, anything here.
  - Conversion miss: winning (at least 70 % win chance) to 65 % or less, or a draw (35 to 65 %) to 25 % or less.
  - Better move: a mistake or blunder whose best move is forcing (capture, check, promotion). Anything here: an error whose best move is quiet.
  - Which blunder: the position before the user's blunder. The user picks among the played move and the top engine moves.
  - Warm-up: the newest game's error with a forcing best move and the highest drop. Then its worst error. Then its first critical move the user got right.
  - Rating estimate: the median of the newest 20 game ratings, then an Elo update with K = 32 over the newest 20 attempts. The estimate mixes speeds, and attempts correct it.
  - Puzzle target: `estimate - 400 * log10(p / (1 - p))`. Core at 85 %, about 301 below. Stretch at 50 %. Puzzle window 100, then 200, then 400.
  - Theme map: hangs piece and missed capture to `hangingPiece`. Missed mate to `mateIn1` and `mateIn2`. Endgame to `endgame`. Critical to `defensiveMove`.
- Planner focus (D4 part 3a-1):
  - `PlannerInput.focus` is one of the four own-game kinds, or None. With None the session is unchanged.
  - The focus source takes the own-game core slots first. The other sources fill the rest in round order.
  - Core and stretch puzzles prefer the focus themes. Warm-up and close do not change.
  - Focus themes, a first guess that D7 measures: conversion to `advantage` and `crushing`. Better move to `hangingPiece`, `fork` and `pin`. Which blunder to `defensiveMove`. Anything here to `quietMove`.
  - `targets(estimate)` gives the warm-up, core, stretch and close puzzle targets. The store fetches its pool near them.
- Game ratings: the sync reads the owner's rating from each export line and stores it in `games.rating`. All speeds count. A missing, non-integer or out-of-range rating reads as None. The part 3a-2 migration backfilled old rows from `game_exports` with the same rule.
- Session store (D4 part 3a-2, `premove.sessions.store`):
  - `load_inputs(conn, user_id, day)` runs six queries: game ratings, moves, rated attempts, solved items, used items and the puzzle pool. No Lichess calls.
  - Moves come from the newest 20 analyzed games. `eval_before` is the first engine line's eval. Both evals stay in White's view, as stored.
  - Used-move rule: a move stays out when its item sat in a session of the user in the last 14 days. A move the user ever solved stays out too.
  - Used-puzzle rule (part 3b): a puzzle stays out when it sat in a session of the user in the last 180 days. Older puzzles can return. The scan reads an index range, so its cost grows with the window, not with account age.
  - Item rows are shared, so solved, used and rated reads filter attempts and sessions by `user_id`.
  - Pool: per target, the 30 nearest puzzles at or above it, the 30 nearest below it and 20 with a preferred theme within 100. At most 320 rows. A `NOT EXISTS` against the 180-day session window keeps used puzzles out. The SQL text and parameter count stay the same for any number of used puzzles.
  - `save_session(conn, user_id, day, items)` reuses an item row for a puzzle or own-game move that has one. A second save for the same day raises `SessionExists`. 3b catches it and reads the first build's row.
- Session today (D4 part 3b, `premove.sessions.today`, `GET /sessions/today`):
  - Build on open. Today is the user's local date from `users.timezone`. The first open builds and saves the session. Later opens read the saved row.
  - Seed: the first 8 bytes of SHA-256 over the user id and the day. The same user and day give the same seed in every process.
  - Parallel opens: the build and save run in one savepoint. The second save raises `SessionExists`, rolls back its new item rows and reads the first build's row.
  - No training settings: 409 "Setup not done".
  - Empty case: no moves and no puzzles give 200 with status `empty`, no id and no items. Nothing is saved, so the next open retries.
  - Stale rule, checked on open: a saved row is `scheduled` and has no attempts. One of the user's games has `analyzed_at` after the row's `created_at`. Then the row is stale. One `EXISTS` query decides it. An upload writes nothing to sessions.
  - A stale row is deleted and rebuilt in one savepoint. The DELETE itself checks `scheduled` and no attempts, because attempts cascade. A parallel open whose DELETE finds nothing reads the other open's row. A rebuild that finds nothing to train keeps the old row.
  - Index: `ix_games_analyzed` on games `(linked_account_id, analyzed_at)` where `analyzed_at` is set. It serves the stale `EXISTS`, so the check no longer scans every game of the user. A test checks the plan with `EXPLAIN`.
  - Cache (part 3b-2, `premove.sessions.cache`): Valkey key `session-today:{user_id}` holds the answer plus the timezone, for 86,400 s. A hit whose day equals the local day now answers with no session query. Another day is a miss.
  - The empty case is not cached. The cache write and every drop run as background tasks, after `get_db` commits.
  - Drops: an analysis upload that stores, `PUT /training-settings`, a session start and a session complete.
  - A Valkey error logs a warning and counts as a miss. One try, 0.5 s timeout. The route then reads the database.
  - Known race: an open that read the row before an upload commits can write the old answer after the drop. The next upload or the TTL clears it. Accepted.
  - Client order (D5, Nov 24): `/session` calls `GET /sessions/today` once and plays the session it gets. It does not wait for the import and analysis. Their results rebuild an unstarted session on the next open. Waiting would hold a 10-minute habit on engine work and could swap items during play.
- Deferred: the master-game story beat and micro-lessons. They need curated content. Later phase.

### Hint ladder and "why not my move"
- Hint 1 and 2 are templates from engine facts (threat, key square). Hint 3 shows the engine line.
- "Why not my move" plays the engine refutation in the browser, step by step.
- No LLM in Phase D. Explanations are templates from engine facts. The grounded LLM coach waits for the E7 result.
- Changed in part (Nov 24): the coach gateway and position chat join Phase D after D5. See coach-and-scale-design.md.

### Session player (D5)
- Progress API (part 1, `premove.sessions.progress`):
  - `POST /sessions/{id}/start` moves `scheduled` to `started`. A second start returns `started`. A completed or missed session gives 409.
  - `POST /sessions/{id}/attempts` saves one row per item when the item ends. It needs a started session and an item of that session. A new row gives 201. A repeat keeps the first row and gives 200.
  - `POST /sessions/{id}/complete` needs a started session with one attempt per item. It sets `completed_at`. A second call returns `completed`.
  - Another user's session gives 404. Start and complete drop the today cache after the commit.
  - Schema: `attempts.skipped`, check `skipped_not_correct`, unique `(session_id, item_id)`.
- `correct` means the user solved the item with no wrong move and no hint. Lichess also counts a hint as a failure. The API rejects `correct` with `hints_used` above 0. `hints_used` is kept as recorded.
- `time_ms` is the item clock: it starts when the board first accepts moves, so engine waits never count. It pauses while the tab is hidden and stops when the item is solved or skipped. The why check is not timed. No time limit. The API accepts up to one hour.
- Skip: any item except the close item. It saves `skipped = true` and `correct = false`.
- Rating estimate input: the user's first non-skipped attempt on each rated item, newest 20. A skip says the user chose not to try. The close item replays a solved item, so a repeat solve must not raise the estimate.
- One attempt row per item, not one per try. Wrong tries show in `correct` and `hints_used`.
- Correct move: for own-game items, the solution or any move within `INACCURACY_DROP` (5 points) of the best win chance. For puzzles, the stored line, and any mate on the last move. The opponent's replies play themselves.
- Which blunder: the played move plus the engine's top 2 moves from one MultiPV 3 search. Duplicates drop.
- Which-blunder drop (part 2): the browser search runs deeper than the analysis pass. The item drops when the played move is among its top 2. The close item never drops: it was valid when it first showed.
- A dropped item saves a skipped attempt with 0 hints. A skipped own-game attempt with `time_ms = 0` means a dropped item.
- Rules code (part 2): pure functions in `web/lib/session/`. They take engine `Line[]` results and start no engine.
- Threat (part 2): the null-move search swaps the side to move and clears en passant. It is skipped when the mover is in check, so hint 1 falls to the next template. A threat is a null-move mate for the opponent, or a gain of `THREAT_CP` (200 cp) over the real eval. Mates are compared before centipawns. The mover's own mate means no threat.
- Hint ladder, questions first. Hint 1 asks about a threat when a null-move search finds 2 pawns or mate. Else it asks about checks and captures for a forcing best move. Else it asks about the least active piece. Hint 2 asks what the piece to move can do. Hint 3 shows the engine line in SAN.
- "Why not my move" steps the engine refutation one move per tap. Then the user retries.
- "Why" check: after a correct first move on a `critical` or `obvious` position. One true fact from the best line and two false ones. Fact order: gives mate, promotes, wins material, stops a threat. The answer is the first true fact. Promotes comes before material because a promotion also raises the material balance. No true fact means no check. Answers are not saved in D5.
- "Why" facts (part 2): material and promotion count over the first 6 plies of a line. Material means a gain of 2 pawns or more. A false choice must be false for the whole position: every engine line, a hanging opponent piece, a legal promotion and an existing threat.
- End on a win: the close item cannot be skipped. A wrong move there runs the ladder until the user plays the move.
- Next-game focus: one sentence from a fixed table, keyed by the kind with the most misses. Ties and no misses use the warm-up kind.
- Board: a plain grid of buttons. Tap a piece, then a square. No board library. `react-chessboard` (MIT) stays an option for the C6b restyle.
- Board (part 3a, `web/app/session/board.tsx`): 64 buttons, each labeled with square and piece. Black orientation reverses ranks and files. A pawn move to the last rank opens a picker with queen, rook, bishop, knight and Cancel. The board is read-only when disabled or without a move handler.
- Clock (part 3a, `web/lib/session/clock.ts`): pure start, pause, resume and read functions, plus `useItemClock`. The hook pauses on `visibilitychange` and updates its `m:ss` display once per second.
- Refutation stepper (part 3a, `web/app/session/refutation.tsx`): a read-only board shows one more ply of the engine line per tap. "Try again" works at any step.
- Item player (part 3b, `web/lib/session/player.ts`): a pure reducer per item. Engine answers come in as actions. An action that does not fit the phase changes nothing, so a late answer is dropped. An after-move answer must match the position and move it was asked for.
- Move to find: puzzles use the stored line. Own-game items use the first solution move. Hints 2 and 3 point at it. Hint 3 shows the item search line that starts with it, or the move alone. So a hinted move is always correct.
- Threat on demand: hint 1 waits in `threat-pending` for the threat search in the current position. A failed or skipped search sends no threat, so hint 1 uses the forcing or quiet question.
- Which blunder in the player: a wrong pick is marked, and the user picks again until right. `correct` means the first pick was right. No hints and no why check.
- Close which-blunder with fewer than 2 choices: it plays as "find the better move" with the browser's best move, judged like an own-game item.
- Dropped item: it ends at once, skipped, with 0 hints and `time_ms = 0`.
- Wrong move: own-game moves other than the target wait for the after-move search. Within `INACCURACY_DROP` counts as correct. Else the refutation shows, then the user retries. A wrong puzzle move gets the same search for its refutation.
- No legal reply after a user move: checkmate is correct. Stalemate is judged at 0 cp.
- Close item: each wrong move counts as one hint, up to 3. Three wrong moves show the line. Skip does nothing.
- Why check in the player: only after an item ends correct on a critical item position, never mid-puzzle. The answer is not saved.
- `correct` is true only with no wrong try, no hint and no skip.
- Engine adapter (part 3c, `web/lib/session/engine.ts`): every session search runs at 100,000 nodes. The item search is MultiPV 3 in the item position. The after-move and threat searches are MultiPV 1.
- Each answer is kept for the session: item and threat per position, after-move per position and move. So a repeat search never changes an item mid-play. A failed search is not kept, so the next call searches again.
- One search at a time: all searches share one promise queue. The worker engine has one listener, so parallel searches would mix lines.
- Threat search on demand: only for hint 1 and before the why check. It reuses the item search for the real eval. In check it runs no search.
- Threat after the best move (why check only): only when a threat existed before. One null-move search after the first two plies of the best line. The best line's eval is the real eval, so no second search.
- After-move with no legal reply: no search. The player judges mate or stalemate.
- Engine owner: the page that starts the engine ends it. The session page (part 4) calls `engine.quit()`, the worker's `terminate`, on unmount. `itemEngine` never starts or ends it.
- Item player (part 3c, `web/app/session/item-player.tsx`): runs each search in an effect by phase and drops answers after unmount. A failed item or after-move search shows "Search again". A failed threat search sends `threat-searched` with no threat. A failed why search skips the why check.
- Progress sync (part 4a, `web/lib/session/api.ts`, `web/lib/session/sync.ts`):
  - One serial queue per session holds start, every attempt and complete. Calls run one at a time, in order.
  - Adding a call never waits. The page shows the next item at once.
  - A 5xx or network error retries after 1, 2 and 4 seconds. Then the queue pauses as `failed` until the user taps Retry.
  - A 401 stops the queue as `signed-out`. A 404, 409 or 422 stops it as `refused`. Nothing after it runs.
  - Complete runs only after every attempt is saved. All three calls are idempotent, so a retry is safe.
  - A started session replays from item 1 when reopened. Saved items resend, and the API keeps the first row.
- Session page (part 4b, `web/app/session/page.tsx`, `web/app/session/session-client.tsx`):
  - Load states: signed out (sign-in link), setup not done (settings link), load error (Try again), empty, completed and missed (home link).
  - Only a scheduled or started session with items starts the engine. Unmount calls `quit()`. A start that settles after unmount quits at once.
  - "Start" shows once the engine is ready. A failed load shows "The engine did not load." and Try again. A started session shows "Continue" and replays from item 1.
  - "Start" creates the sync queue and posts start with item 1. Each item's result goes to the queue, and the next item shows at once.
  - After the last item the queue posts complete, and the end screen shows the next-game focus and the save state. A paused queue shows Retry.
  - The e2e spec plays stored moves only. Its which-blunder move hangs the queen, so no engine run ranks it in the top 2.
- Phone check (part 3c): Samsung Galaxy F55, Chrome 158, `/lab/session` Measure, second run. USB debugging would not authorise, so the phone loaded the dev server over home Wi-Fi. Dev only: `next dev -H 0.0.0.0`, `allowedDevOrigins` for `192.168.*.*`, a firewall rule for port 3000 from the local subnet.
- Phone medians: item search 421 ms, threat search 421 ms, after-move search 426 ms, all three per item 1,251 ms. Engine load was 1,188 ms. Slowest single search was 978 ms. All pass the mark (item 2 s, after-move 1 s, threat 1 s), so part 4 needs no prefetch for speed.

  | item | item_ms | threat_ms | after_ms | total_ms |
  |---|---|---|---|---|
  | 1 better_move | 522 | 545 | 560 | 1627 |
  | 2 better_move | 368 | 379 | 393 | 1140 |
  | 3 which_blunder | 478 | 917 | 978 | 2372 |
  | 4 puzzle | 473 | 463 | 426 | 1362 |
  | 5 anything_here | 369 | 27 | 397 | 792 |
  | 6 better_move | 77 | 21 | 0 | 99 |
  | median | 421 | 421 | 426 | 1251 |

- The medians leave out searches that did not run (0 ms). Fixture 6's after-move test move mates, so it ran no search. Laptop medians for the same run were 377, 381 and 384 ms.
- Moved out of D5: "concept met" cards go to Concept cards. The guest first session goes to D5 guest.

### Guest session (D5 guest)

Plan: plans/d5-guest-per-docs-product-phas-wiggly-snail-of-ac0f2501-cabc-49c2-895b-bcebc220d6a9.md. Three PRs, each from main after the previous one merges.

Part 1, the planner port (`web/lib/session/guest-plan.ts`, `guest-moves.ts`):
- `planGuest` ports the Python planner for a user with no puzzles, attempts or solved items. That leaves the warm-up and own-game core items.
- No random choice is left, so both ports must give the same plan. `api/tests/fixtures/sessions/guest_sessions.json` holds 5 cases. The Python test and the web test both read it.
- A fixture change runs the web job in CI (`.github/scripts/ci-changes.sh`).
- Not ported: puzzles, the rating estimate, targets, themes, focus, stretch and the Python close.
- `withGuestClose` adds a guest-only close: a replay of the warm-up, so the first session ends on a likely win. No warm-up means no close. The Python planner has no such rule.
- Item ids: `${gameId}:${ply}:${kind}`. The close item adds `:close`.
- `guestMoves` uses the rule of `store.load_inputs`: the user's moves of the newest 20 analyzed games. A move without an engine line stays out.
- Its fields match the upload's `move_analysis` row: 1-based ply, the EPD, and the best move and eval from the first engine line. The only tag is criticality.
- The guest session is 10 minutes.

Part 2, guest play (`web/lib/session/guest-store.ts`, `web/app/session/session-run.tsx`):
- The full report plans the session (`withGuestClose(planGuest(moves, 10))`) and saves one guest record in IndexedDB. The report page then links to `/session`.
- The `premove` database moves to version 2 with a `guest` store. The upgrade creates missing stores, so version 1 reports stay.
- Rebuild rule: a new report replaces the record when there is none, it is for another username, or it is still scheduled with no attempts. A started session never changes, as on the server.
- The record holds the items as `TodayItem` plus `game_id` and `ply`, the status, the upload state (`pending`) and at most one attempt per item. The first attempt per item wins.
- Status moves scheduled to started to completed, one step at a time.
- `/session` reads the record only when `GET /sessions/today` gives 401. `SessionRun` plays it with guest calls that write IndexedDB. A storage failure gives `error`, so Retry works.
- A completed record shows "First session done" and the sign-in link. No record or no items shows the sign-in screen and a link to `/report`.

Part 3, upload on sign-in (`web/lib/session/guest-upload.ts`, `web/app/guest-upload.tsx`):
- Each guest attempt carries `kind`, `role`, `game_id` and `ply`, so the D3 follow-up can turn it into rows.
- `kind` is one of the four own-game kinds. `role` is `warm_up`, `core` or `close`. `game_id` is a Lichess id of 8 letters and digits.
- The attempt follows the `AttemptBody` rules: `time_ms` at most one hour, and a skipped or hinted attempt is never correct. `check_unaided` in `sessions/schemas.py` holds the rule for both.
- Storage stays JSONB in `guest_uploads`. No migration. The browser item id stays on the device.
- The signed-in home page uploads a `pending` record once, with the saved report for its username.
- Upload states: 201 or 200 saves `done`. 422 saves `refused`, as the report is for another player, and it stays on the device. A 401, another status or a network failure keeps `pending`, so the next open retries.

### Web push
- Standard Web Push with VAPID keys. A service worker in `web/` receives pushes. The worker sends them with pywebpush (MPL-2.0).
- iOS delivers web push only when the PWA is on the home screen, and the permission prompt needs a tap. Setup asks for push after the first session, never on first load.
- VAPID keys go in `.env.example` as placeholders. Real keys go in before production.
- Scheduling: a Taskiq cron job every 15 minutes sends pushes whose cue time falls in that window, in each user's timezone. taskiq-redis `ListRedisScheduleSource` supports cron.
- Fallback: no push permission means no reminder. The app shows the streak on open. No email in Phase 1.

Part 1 (`feat/web-push`), collect subscriptions:
- Table `push_subscriptions`: one row per browser endpoint, with its keys and `last_cue_on`. Part 2 claims each day's send with that column.
- `GET /push/key` returns the VAPID public key. It answers 404 while the keys are placeholders, so the prompt hides itself.
- `PUT /push/subscription` upserts on the endpoint. A known endpoint moves to the user who sent it.
- Only browser push hosts pass: FCM, Mozilla autopush, `*.push.apple.com` and `*.notify.windows.com`. The worker POSTs to stored endpoints, so other hosts get a 422. This blocks blind SSRF.
- Apple's docs name `*.push.apple.com`, wider than `web.push.apple.com`. The list follows Apple.
- At most 5 subscriptions per user. A sixth new endpoint gets 409 "Too many devices".
- `web/public/sw.js` shows the push and opens its `url` only for a path on this site. Anything else opens `/session`.
- The end screen shows "Remind me at my cue time" to signed-in users only. The tap asks for permission. With permission granted, each end screen saves the subscription again.

Part 2a (`feat/web-push-sender`), browser fixes and the sender:
- `enablePush` asks for permission before any network call. Safari drops the user gesture across an await. The prompt button shows only after `pushAvailable()`, so push off still shows no ask.
- A stored subscription whose `applicationServerKey` differs from the server key is unsubscribed and made again. A missing stored key keeps the subscription, so endpoints do not fill the cap of 5.
- `WebPusher` in `api/src/premove/push/sender.py` sends with pywebpush, a TTL of 1 hour and a 10 second timeout. 2xx is `sent`, 404 or 410 is `gone`, anything else is `failed`.
- The sender session follows no redirects. A 3xx is `failed`. The sender checks the host allowlist again before each send.
- Logs carry the subscription id and the result, never the endpoint or the keys. An endpoint works as a secret.
- `uv run python -m premove.push.keys` prints a new VAPID pair as `.env` lines.

Part 2b (`feat/web-push-cues`), cue job and prewarm:
- The scheduler sends `premove.cue_tick` every 15 minutes. A tick is `floor(now, 15 min)` in UTC.
- A reminder is due when the cue instant lies in `(tick - 30 min, tick]`. Each cue is eligible in two ticks.
- The claim sets `last_cue_on` to the local day of the cue. Only the first claim sends, so the second tick and a redelivered job send nothing.
- A lost tick sends at most 30 minutes late. A send that fails after the claim is not retried that day.
- The cue instant is the local date plus `cue_time` in the user's zone. Midnight and daylight saving changes need no minute math.
- A prewarm is due when the cue lies in `[tick + 30 min, tick + 45 min)`. It builds and caches the session of the cue's local day.
- The tick kicks one `premove.prewarm_session` per prewarm and one `premove.send_reminder` per subscription. Each send runs as its own job.
- Only active users count: a `started` or `completed` session in the last 14 local days. A prewarmed row stays `scheduled`, so a prewarm alone never keeps a user active.
- A completed session for the cue day means no reminder. A prewarm needs at least one subscription.
- The queries skip a user whose timezone Postgres cannot read. The tick logs the count, with `push_enabled`.
- `WebPusher.send` ends with a catch-all. Any other error is `failed` and logs only the error class.

### Nightly sync
- Replaced by coach-and-scale-design.md (Nov 24). The browser imports new games on open. The D3 follow-up notes under the session plan record the change. Part 3 removed this job on Dec 1. The notes below record the D3 build.
- One Taskiq cron job per night. For each linked account, call the games export with `since=last_synced_at`.
- Lichess asks for one request at a time. The job runs accounts one by one with a short pause, and backs off on 429 for a full minute.
- Bulk inserts with `INSERT ... ON CONFLICT DO NOTHING` (issues log scaling item). Imports stay idempotent on `provider_game_id`.

### Transfer check v1 and Monday recap
- Transfer check: for each focus the user trained, compare the matching move-fact rate in real games after training with the rate before. Use the same `rate` and `MIN_SAMPLE` rules as the report.
- Show a change only if it beats the noise floor (C6) and the sample has at least 5 games (design notes).
- Monday recap: one process metric and one performance metric for the week, built by a Monday morning job. Push plus an in-app card.

### Focus check-in
- The proposal reads the owner's moves of the newest 20 analyzed games. No used or solved filter applies.
- Each move counts with the item source rules, so the proposal names what the focus trains.
- Kinds rank by win chance lost. Ties follow the round order. A kind needs 2 misses to be proposed.
- The evidence sentence shows the count. It names moves, not the person.
- With no proposal, the check-in starts on the pick list. The user picks one of the four kinds. Free text waits for the LLM.
- An agreed focus covers 7 local days. The newest agreed row that covers a day wins.
- A focus agreed after today's build makes an unstarted session stale. A started session never changes.
- `GET /focus` returns the active focus or `due` in one query. Postgres computes the local day. No moves load.
- `GET /focus/check-in` returns the status and both turns in one call. The `/focus` page calls it.
- `PUT /focus` saves the agreed focus and drops the today cache. A new save answers 201.
- A repeat save of the active kind writes nothing and answers 200 with the active row, on any day of its week.
- A lock on the user row makes parallel saves run one after the other. A, B, A on one day adds three rows.

### Capacity governor and waitlist
- Tables and config only: `capacity_config` (seat limit, mode) and `waitlist` (user, joined_at, released_at).
- Mode is `open` and stays there. The signup path reads the mode, so the switch exists before it is needed.
- Scaling items from the issues log land here: database pool size, query rules (no N+1, indexed filters).

## Session plan (Phase D)

| # | Branch | Task | Done means |
|---|---|---|---|
| D0 | feat/py-chess-core | `packages/chess-core-py/`: parsing, win chance, tags and move facts in Python. Same fixtures as the TypeScript package. CI job for both. Tests first | Python passes every chess-core fixture. CI runs both ports |
| D1 | feat/lichess-oauth | OAuth PKCE start and callback in the API, `auth_sessions` table and migration, session cookie, sign-out, `GET /me`. Guest upload endpoint for the report and first-session attempts. Tests first | API tests cover the flow with a mocked Lichess. Playwright: sign in, see the username, sign out |
| D2 | feat/setup-flow | Setup screens (unstyled): cue time, length, weekly target, timezone. `training_settings` row, timezone on `users`. Edit later from settings | API and Playwright tests pass. Values survive a reload |
| D3 | feat/nightly-sync | Taskiq scheduler, nightly import with `since`, rate-limit back-off, bulk inserts, game storage interface (Postgres first). Browser analysis of new games on open, bulk upload of move facts. The upload also carries the ML line search fields in ADR 0014 | Worker tests with a mocked Lichess. A second run imports nothing new |
| D4 | feat/session-generator | Rule-based planner and generator in Python. Item sources, mix rule, difficulty target. The session is built on open, not by a nightly job. Needs the E1 puzzle table. Tests first | Golden session for a fixture user matches the expected JSON |
| D4 part 3a-1 | feat/session-planner-focus | `games.rating` parse at sync, nullable `focus` input to the planner | Golden session unchanged. Focus tests pass |
| D4 part 3a-2 | feat/session-generator-store | Item and session columns, migration, the store that fills `PlannerInput` and saves a session | Store tests pass against Postgres |
| D4 part 3b | feat/session-today | `GET /sessions/today`: build on open, cache, invalidation | API tests cover build, reuse and a parallel build |
| D5 | feat/session-player | Session screen (unstyled): board, clock per item, hint ladder, "why not my move", skip, end on a win, next-game focus. Attempts saved. Four parts: API, logic, board, screen | Playwright plays a full session with a mocked API. Attempts rows match |
| D5 guest | feat/session-player-guest | Guest first session built in the browser: planner port, IndexedDB storage, attempts path of `POST /guest-upload`. Before D6 | Playwright plays a guest session. The upload on sign-in stores its attempts |
| D3 follow-up | feat/browser-import | Browser import on open, raw-lines upload endpoint, shared Lichess limiter. The nightly all-accounts cron goes. Convert guest attempts to `items` and `attempts` rows after the first import, from the stored `game_id`, `ply`, `kind` and `role`. Before any public traffic | A second import stores nothing new. A guest upload's attempts become rows once |
| Coach gateway | feat/coach-gateway | LLM gateway with claim check, cache and budget. E7 follow-ups | Position-chat eval passes |
| Position chat | feat/position-chat | Free-text questions inside session items, answered on the board | Eval and API tests pass |
| Concept cards | feat/concept-cards | `concepts` and `user_concepts` tables, Collection tab, first verified cards. "Concept met" cards in session items | Cards show for tagged items |
| D6 | feat/web-push | VAPID keys, service worker, push permission after the first session, pywebpush sender, 15-minute cue job. The cue job also enqueues the prewarm build | Worker test sends to a mocked push service. Manual check on Android Chrome and an installed iOS PWA |
| Focus check-in | feat/focus-check-in | `user_focus` table, check-in state machine, weekly proposal | The planner reads the agreed focus |
| D7 | feat/transfer-recap | Transfer check v1, Monday recap job, recap card and push | Golden recap for a fixture user. Noise and sample rules have tests |
| D8 | feat/capacity-governor | `capacity_config` and `waitlist` tables, mode read on signup, pool size and query rules from the issues log | Migration and tests pass. Mode switch test covers open and waitlist |

D0 done on Oct 22: `packages/chess-core-py` (`premove_chess`) passes every chess-core fixture. CI job `chess-core-py`.

D1 done on Oct 22: Lichess sign-in with PKCE, `auth_sessions`, `GET /me`, sign-out and `POST /guest-upload`. The web app reaches the API through an `/api` rewrite. Playwright signs in against a fake Lichess.

D2 part 1 done on Nov 23: `training_settings` table and `GET` and `PUT /training-settings`. Setup values live in their own row, not in `plans`, because `plans` is the weekly hidden plan. The cue is a time only. Part 2 (`feat/setup-flow-web`) adds the screens and Playwright.

D2 part 2 done on Nov 23: `/setup` page, timezone from the browser, "Training settings" link on the home page. Sign-in still lands on home, so the API needs no change. D4 can send new users to setup. Playwright checks that values survive a reload.

D3 runs in five parts, each one PR near 400 lines:
- Part 1 (`feat/nightly-sync-store`): `game_exports` table, `games.pgn_key` renamed to `game_key`, `GameStore`, Lichess export client with 429 back-off.
- Part 2 (`feat/nightly-sync-job`): map export lines to `games` rows, bulk insert, `since` import, Taskiq scheduler and nightly job. A second run imports nothing new.
- Part 3a (`feat/move-facts-upload`): live check of part 2, abort fix, analysis columns, `GameStore.get_many`, `GET /games/pending`.
- Part 3b (`feat/move-facts-upload-post`): `POST /games/{game_id}/analysis` with move facts and ADR 0014 line fields. The API depends on `premove-chess` to replay the stored game.
- Part 4 (`feat/analyze-on-open`): the browser analyzes pending games on open and uploads the results.

D3 part 1 done on Nov 23: the store holds the raw Lichess export JSON line, not PGN. Both ports parse it, and it carries what ADR 0014 needs. The first sync imports the last 100 games. Later syncs use `since` with a 24-hour overlap.

D3 part 2 done on Nov 23: `importer/sync.py` maps export lines to `games` rows and inserts 200 lines per statement. Each account runs in its own transaction, with a 2-second pause between accounts. A failed account keeps its `last_synced_at`. A second 429 stops the run. `taskiq scheduler` sends `premove.nightly_sync` at 02:00 UTC. A second run imports nothing new.

D3 part 3a done on Nov 23: the live check imported 100 games, then 0 on the second run, with no failures. The sync now skips aborted and unfinished games. `games.analyzed_at` and `games.engine_sha256` hold the analysis state. `GET /games/pending` returns up to 20 unanalyzed games with their export lines, read in one query.

D3 part 3b done on Nov 23: `POST /games/{game_id}/analysis` stores the move facts and engine lines of one game, once. The server replays the stored export with `premove_chess` for position, move and clock. It rejects a line whose first move is illegal. `web/lib/engine/engine.json` holds the engine hashes, checked by the copy script and an API test. `GET /games/pending` leaves out a game whose export is missing.

D3 part 4 done on Nov 23: the home page analyzes up to 20 pending games per open and uploads one game per request. Lines come from the 10,000-node pass with their PV. A game with no moves from the middlegame uploads an empty list and leaves the pending list. D3 is done.

D3 follow-up part 1 done on Dec 1: `GET /games/import` gives the browser its export window. It asks for 100 games at first, then 200 from the last import minus 24 hours. `POST /games/import` stores up to 200 raw lines through `import_lines`, which the server sync now shares. Both refuse with 429 within 5 minutes of the last import. New store keys carry the account id, so a forged line changes only its sender's copy. Rows stored before keep their shared key. A re-uploaded game writes no new row or line.

D3 follow-up part 2 done on Dec 1: the home page imports new games from the browser, then analyzes them. `/session` imports on open with no engine. Its signed-in end screen quits the session engine, then analyzes pending games once. A 429 or 404 from the import endpoint skips quietly. An import or analysis failure blocks no page. E2E specs mock the Lichess export.

D3 follow-up part 3 done on Dec 1: the nightly sync is gone. The worker no longer registers `premove.nightly_sync`, and the cue tick is the only cron. `sync_all` and its pause are deleted. `sync_account`, `import_lines` and `export_lines` stay. Shrish took option A: the server import fallback and the shared limiter wait until server-side analysis exists (coach-and-scale-design.md 5.3). A leftover `premove.nightly_sync` message after deploy logs "unknown task" once.

D3 follow-up part 4 done on Dec 1: a guest upload's attempts become one completed session with `items` and `attempts` rows. `POST /games/import` and `POST /guest-upload` both call `convert_guest_uploads`, so whichever lands second converts. Attempts without a stored game drop. An upload with no stored game waits for the next import. `sessions.guest_upload_id` marks the row. The daily unique is now `(user_id, scheduled_for, guest_upload_id)` with NULLS NOT DISTINCT, so a guest row may share a day. Today's reads skip guest rows. As decision 2 accepted, a guest session suppresses that day's reminder and counts under the 14-day active rule. The D3 follow-up is done.

D4 part 3a-1 done on Nov 24: the planner takes an optional focus, and the sync reads the owner's game rating. No schema change.

D4 part 3a-2 done on Nov 24: `games.rating` with a backfill, item kinds and origins, `sessions.item_roles`, and the store that fills `PlannerInput` and saves a session.

Concept cards PR 1 done on Dec 1: `concepts` and `user_concepts`, with 15 cards seeded by migration. Categories follow the four skill-tree branches: tactics, middlegame, endgame, practical. Tactics cards come only from our detector on the item's line. Each has a Lichess puzzle example that a test replays. Center tags give the middlegame cards. Time tags and the conversion kind give the practical cards. Endgame has no detector yet, so it has no cards. A played attempt unlocks the item's cards, solved or not. A skip unlocks nothing. Today's items carry their card keys. `GET /concepts` returns the library with the user's unlocks.

Concept cards done on Dec 1 (PR 2, web): the Concept cards row is done. A signed-in session reads `GET /concepts` once. After a played item, it shows a card only for concepts new to the player. Known concepts show nothing after items. The end screen names the concepts met in the session, once each. Guests and a failed read show no card, and the session still runs. `/collection` lists unlocked over available per category. Home and the end screen link to it. The screens stay plain until the Phase F design pass.

Focus check-in PR 1 done on Dec 1: `user_focus` table, the proposal, its templates and the `check_in` turns. `load_inputs` reads the active focus in a seventh query. A focus agreed after the build rebuilds an unstarted session. Routes come in PR 2, the page in PR 3.

Focus check-in PR 2 done on Dec 1: `GET /focus`, `GET /focus/check-in` and `PUT /focus`, with the API client. The source column records proposed, alternative or chosen. A repeat save of the active kind keeps its week. A test guards that every stored timezone exists in Postgres. The page comes in PR 3.

Focus check-in done on Dec 1 (PR 3, web): the Focus check-in row is done. `/focus` shows the server's turns. "Yes" saves the top proposal, and "Other options" lists every kind once. A new save and a repeat both show the confirm line and a link to today's session. `PUT /focus` now declares its 200 body. On home, a due check-in links above "Today's session". An active focus shows under it.

Each session follows the usual loop: plan, Cowork review, tests first, docs step, PR, Cowork diff review.

## Decisions for Shrish
1. Sign-in: Lichess OAuth with PKCE, no scopes, no stored Lichess token, our own cookie session (recommended).
2. Analysis of new games: in the browser on next open, as the settled rule says (recommended). The other path, Stockfish on the Oracle VM, breaks a settled choice.
3. Game storage until deploy: PGN in Postgres behind a storage interface (recommended), or MinIO now.
4. No LLM in Phase D. Template explanations from engine facts. The LLM coach waits for E7 (recommended). Changed in part on Nov 24: see coach-and-scale-design.md.
5. Reminders: web push only. No email in Phase 1 (recommended).
6. Story beat and micro-lessons move to a later phase (recommended).
7. The Python port lives in `packages/chess-core-py/` and shares fixtures with the TypeScript package (recommended).

## Risks
- iOS users who do not install the PWA get no reminder. Setup must explain the install step in one line.
- The rule-based difficulty target is a guess until attempt data exists. Log every attempt so the player model (later) can train on it.
- A nightly job over many accounts can hit Lichess rate limits. The governor's batched mode is the answer at scale.
- Two ports of the tags can drift. The shared fixtures and the CI job are the guard.

## Sources
- Lichess API, OAuth (PKCE, no client secret): https://lichess.org/api#tag/OAuth
- Arctic Lichess provider (PKCE, client id only): https://arcticjs.dev/providers/lichess
- Web push on iOS (home screen only): https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/
- taskiq-redis schedule sources: https://github.com/taskiq-python/taskiq-redis
- pywebpush: https://github.com/web-push-libs/pywebpush
- Design notes: capacity governor (Oct 18), progress display rules
