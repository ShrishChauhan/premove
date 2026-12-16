# Architecture

This page is a map of the Premove code. Read it before you change code in an area that is new to you. It tells you what each part does, how data moves and which rules you must not break.

For the reasons behind each choice, read the decision records in `docs/explanation/decisions/`. For words with a project meaning, read `docs/reference/glossary.md`.

## Bird's eye view

Premove is a chess trainer. A player gives a Lichess username. Premove reads the player's games, finds the habits that lose points and trains them in short daily training sessions.

The system has three running parts and two data stores:

```mermaid
flowchart LR
  B[Browser: web app, engine workers] -->|HTTPS| L[Lichess API]
  B -->|HTTPS, typed client| A[API: FastAPI]
  A --> P[(PostgreSQL)]
  A -->|jobs| V[(Valkey)]
  W[Worker: Taskiq] -->|jobs| V
  W --> P
```

- The web app runs in the browser. Chess engines also run in the browser, in Web Workers. Analysis costs the server nothing.
- The API owns all data access. The browser never talks to the database.
- The worker runs slow jobs from a queue in Valkey. The API puts jobs on the queue and returns at once.

## Code map

| Path | What it is | Entry point |
|---|---|---|
| `web/` | Next.js app (App Router). Pages, components, browser-side analysis | `web/app/layout.tsx`, `web/app/page.tsx` |
| `packages/api-client/` | Typed TypeScript client for the API, generated from `openapi.json` | `packages/api-client/src/index.ts` |
| `web/lib/engine/` | Engine pool in the browser: Stockfish workers, UCI parsing, progress, cancel | `web/lib/engine/pool.ts` (`analyzeGames`) |
| `web/lib/lichess/` | The Lichess games export, called from the browser | `web/lib/lichess/games.ts` (`fetchGames`, `fetchLines`, `exportUrl`) |
| `web/lib/import/` | Browser import on open, Lichess then Chess.com: ask the API for the site's window first, fetch the raw games from the site, upload them in one request. A 429 or 404 plan skips the site quietly, with no site request | `web/lib/import/run-import.ts` (`runImport`, `browserImport`), `web/lib/import/api.ts` |
| `web/lib/chesscom/` | Chess.com from the browser. `games.ts`: `playerExists`, and `fetchArchiveLines` reads monthly archives one request at a time, newest first, and stops at `max`, the `since` month or 24 archives. `copy.ts`: `NOT_AFFILIATED`, which every app file naming Chess.com shows | `web/lib/chesscom/games.ts`, `web/lib/chesscom/copy.ts` |
| `web/lib/push/` | Web push in the browser: support check, turn on reminders, save the subscription again, the reminder state calls. The end screen `PushPrompt` shows the on and off control and the fade ask. The service worker is `web/public/sw.js` | `web/lib/push/push.ts` (`enablePush`, `refreshPush`), `web/lib/push/reminder.ts` (`getReminder`, `setReminder`), `web/app/session/push-prompt.tsx` |
| `web/lib/concepts/` | The concept cards API calls, the category names and the D17 rule step and label, and the D21 naming step and coach line | `web/lib/concepts/api.ts` (`getCollection`, `saveRule`, `CATEGORY_LABELS`), `web/lib/concepts/rule.ts` (`ruleStep`, `ruleLabel`), `web/lib/concepts/naming.ts` (`nameStep`, `nameLine`) |
| `web/app/collection/` | The `/collection` page: unlocked over available per category, then each card. Locked cards show their text marked Locked. A met card leads with its proof line and ladder. A card seen in your games gets the accent edge and lists its game moments. A met card links to its card session. Empty categories are hidden | `web/app/collection/collection-client.tsx` (`CollectionClient`) |
| `web/app/train/` | The `/train?card=` page (design row D10): posts the card session and plays it with `SessionRun`. Says so plainly with fewer than 4 positions or a card trained today | `web/app/train/train-client.tsx` (`TrainClient`) |
| `web/lib/focus/` | The focus API calls, the day format of the confirm line, the check-in reducer, the receipt call and today's focus calls | `web/lib/focus/api.ts` (`getFocus`, `getCheckIn`, `saveFocus`, `formatDay`), `web/lib/focus/check-in.ts` (`checkIn`), `web/lib/focus/receipt.ts` (`getReceipt`), `web/lib/focus/today.ts` (`getTodayFocus`, `pickTodayFocus`) |
| `web/app/focus/` | The `/focus` page: the propose and ask turns, then the confirm line. `web/app/focus-link.tsx` puts the home focus link around "Today's session". `web/app/game-receipt.tsx` shows the game receipt card above it. `web/app/today-focus.tsx` shows today's focus card between them | `web/app/focus/focus-client.tsx` (`FocusClient`), `web/app/focus-link.tsx` (`FocusLink`) |
| `web/app/account/` | The `/account` page: the data download link and the delete form with its checkbox gate. `web/app/clear-device-data.tsx` deletes the device database on `/?deleted=1` | `web/app/account/account-view.tsx` (`AccountView`), `web/app/account/delete-form.tsx` (`DeleteForm`), `web/app/clear-device-data.tsx` (`ClearDeviceData`) |
| `web/app/privacy/` | The `/privacy` page: static text on what Premove stores, export, deletion and backups | `web/app/privacy/page.tsx` |
| `web/lib/setup/` | Training settings: read them on the server, save them from the browser, form defaults | `web/lib/setup/training-settings.ts` (`getTrainingSettings`, `saveTrainingSettings`) |
| `web/lib/analysis/` | Analyze pending games on open: fetch them, run the engine pool, build and upload one body per game | `web/lib/analysis/run-pending.ts` (`runPending`) |
| `web/lib/report/` | The report flow: fetch, analyze, partial and full report, error states | `web/lib/report/run-report.ts` (`runReport`) |
| `web/lib/session/` | Session player rules as pure functions: move judging, puzzle lines, threats, the hint ladder (coach question, marked squares, the move after one try), the why check, which-blunder choices, the focus cue (`FOCUS_CUE`). The item player reducer. The item clock and its hook. The session engine adapter: one search queue, answers kept per position. The session API calls and the progress sync queue. The guest session planner, a port of the Python planner without puzzles, and its moves from the report. The guest record in IndexedDB and its session calls. The guest upload after sign-in. The weekly knight journey: the 3 by 3 ring and `getWeek`. `web/app/week-journey.tsx` shows it on the signed-in home | `web/lib/session/judge.ts`, `web/lib/session/player.ts`, `web/lib/session/clock.ts`, `web/lib/session/engine.ts` (`itemEngine`), `web/lib/session/api.ts`, `web/lib/session/sync.ts` (`createSync`), `web/lib/session/guest-plan.ts` (`planGuest`), `web/lib/session/guest-moves.ts`, `web/lib/session/guest-store.ts` (`loadGuest`, `guestCalls`), `web/lib/session/guest-upload.ts` (`uploadGuest`), `web/lib/session/week.ts` (`journey`, `getWeek`), `web/lib/session/end-card.ts` (`getEndCard`) |
| `web/app/session/` | Session player components: the tap board with its promotion picker, the refutation stepper, the item player. The `/session` page and `SessionClient`, which load today's session or the guest session. `SessionRun` owns the engine and plays each item. A signed-in open imports new games with no engine. The signed-in end screen quits the engine, then analyzes pending games once. A signed-in run reads the collection once and shows a card after a played item for each new concept. The end screen names the concepts met. Before those cards, `rule-card.tsx` asks for the player's own rule after a correct answer on a practised card, or quotes a saved one back (design row D17). Before the rule, `name-card.tsx` asks "Which idea was it?" after a correct answer in the D21 name arm. In the D18 card arm, the signed-in end screen shows the knight hop and tomorrow's first position, blurred, with its question. The intro says "You left off here." Dev page `/lab/session` plays fixtures and measures engine time | `web/app/session/board.tsx` (`Board`), `web/app/session/refutation.tsx` (`Refutation`), `web/app/session/item-player.tsx` (`ItemPlayer`), `web/app/session/session-client.tsx` (`SessionClient`), `web/app/session/session-run.tsx` (`SessionRun`), `web/app/session/concept-card.tsx` (`ConceptCard`), `web/app/session/end-card.tsx` (`EndCard`), `web/app/lab/session/lab-session-client.tsx` |
| `packages/chess-core/` | Chess logic as pure TypeScript functions. Parses the Lichess games export into typed games and lists the moves to analyze | `packages/chess-core/src/index.ts` |
| `packages/chess-core-py/` | Python port of `packages/chess-core` for the server: parser, win chance, tags and move facts. Reads the same fixtures. Also holds Python-only code for `ml/` and the API: theme rules, coach facts and the claim check | `packages/chess-core-py/src/premove_chess/__init__.py`, `packages/chess-core-py/src/premove_chess/themes.py` (`tag_puzzle`), `packages/chess-core-py/src/premove_chess/coach_check.py` (`claim_check`) |
| `api/src/premove/` | FastAPI app. One folder per module | `api/src/premove/main.py` (`create_app`) |
| `api/migrations/` | Alembic migrations for the database schema | `api/migrations/versions/` |
| `workers/src/premove_workers/` | Taskiq worker and scheduler. Task functions and their registration. The scheduler sends the cue tick every 15 minutes. The cue tick kicks one `prewarm_session` and one `send_reminder` job per due row. ADR 0014: it will run the ONNX models from `ml/` (Phase D, not built yet) | `workers/src/premove_workers/worker.py` |
| `ml/` | ML workspace: data builds, frozen split, MLflow helpers, theme tagger scoring, the puzzle table, theme features and their sharded job, the dump extraction job, the Kaggle runner, theme LightGBM, think-time line search and model, blunder labels and model, the hand check, ONNX export, the coach eval, model cards. Never in the images. ADR 0013 | `ml/src/premove_ml/puzzles.py` (`main`), `ml/src/premove_ml/theme_eval.py` (`main`), `ml/src/premove_ml/puzzle_table.py` (`main`), `ml/src/premove_ml/features.py` (`puzzle_features`), `ml/src/premove_ml/theme_features.py` (`main`), `ml/src/premove_ml/dump_extract.py` (`main`), `ml/src/premove_ml/kaggle_run.py` (`main`), `ml/src/premove_ml/theme_lgbm.py` (`main`), `ml/src/premove_ml/think_lines.py` (`main`), `ml/src/premove_ml/think_time.py` (`main`), `ml/src/premove_ml/blunder_labels.py` (`main`), `ml/src/premove_ml/blunder_risk.py` (`main`), `ml/src/premove_ml/hand_check.py` (`main`), `ml/src/premove_ml/onnx_export.py` (`main`), `ml/src/premove_ml/coach_eval.py` (`main`), `ml/kaggle/kernel.py` |
| `compose.yaml` | Postgres and Valkey for local work. The `full` profile adds api, worker, scheduler and web | |
| `compose.prod.yaml` | Production override, merged after `compose.yaml` on the VM: restart policy, log limits, memory limits from a size preset, no host ports, the Valkey password, tagged images. The `tunnel` profile adds `cloudflared` | |
| `tools/deploy/` | Production deploy on the VM. `deploy.sh` checks out a commit, builds missing images, checks the config, migrates, restarts and smoke tests. `rollback.sh` redeploys an earlier commit without migrating. `sizes/` holds the 1g, 12g and 24g presets. `check_sizes.py` checks them. `ci-prod.env` holds fake values for the CI deploy | `tools/deploy/deploy.sh`, `tools/deploy/rollback.sh` |
| `tools/dev-up.ps1`, `tools/dev-down.ps1` | Local hand testing. `dev-up.ps1` checks RAM, Docker and ports, starts Postgres and Valkey, migrates, then starts api, worker, scheduler and web as hidden processes with logs in `.dev/`. `dev-down.ps1` stops them. Guide: `docs/how-to/test-locally.md` | `tools/dev-up.ps1` |
| `.github/` | CI workflow, the CI path rules and Dependabot | `.github/workflows/ci.yml` |
| `docs/` | Documentation, sorted by reader need (see `docs/README.md`) | |

### API modules

Each folder in `api/src/premove/` is one module with one job. Empty modules hold a place for a later phase.

| Module | Job | Status |
|---|---|---|
| `health` | `GET /healthz`: is the API up, can it reach Postgres. Caches the check for 5 s per process | Done |
| `jobs` | Put jobs on the queue | `POST /jobs/ping` only. Local only: production leaves it out |
| `auth` | Lichess and Google sign-in (OAuth PKCE), cookie sessions, `require_user`, the per-user rate limit, `GET /me`, `POST /auth/sign-out` | Done (D1) |
| `db` | SQLAlchemy engine and models for schema v1 | Done |
| `games` | `GET /games/pending`: the user's games with no analysis yet, newest first, with their raw export lines. `POST /games/{game_id}/analysis`: stores one game's move facts and engine lines after a server replay. `schemas.py`: the upload bodies and `ENGINE_SHA256`. `imports.py`: `GET /games/import` gives the browser its export window, `POST /games/import` stores the raw lines it fetched. `GET` and `POST /games/import/chesscom` do the same for Chess.com archive games. `linked.py`: `GET /linked-accounts` lists the user's links, `PUT /linked-accounts/chesscom` links a Chess.com username with no server call to Chess.com. The pending list names each game's provider, and the analysis replay picks the parser by it | Pending list and upload done (D3 parts 3a and 3b). Browser import endpoint done (D3 follow-up part 1) |
| `importer` | Import games from Lichess on the server. `store.py`: `GameStore` and `PostgresGameStore`. `lichess.py`: `export_lines` with 429 back-off. `sync.py`: `import_lines` stores export lines from the browser upload and from `sync_account`. It takes the provider and a row reader. `chesscom.py`: `chesscom_row` reads one Chess.com archive game and keeps only whitelisted fields. `sync_account` runs a server export for one account. No job calls it yet | Store, export client and import done (D3 parts 1 and 2). Nightly sync removed (D3 follow-up part 3) |
| `profile` | `POST /guest-upload`: the guest report and first-session attempts, once per client id. `GET` and `PUT /training-settings`: cue time, session length, weekly target and timezone | Upload done (D1). Training settings API done (D2 part 1). Setup page `/setup` done (D2 part 2) |
| `push` | `GET /push/key`: the VAPID public key, 404 while push is off. `PUT /push/subscription`: saves a browser subscription. `store.py`: the push host allowlist and the cap of 5 per user. `sender.py`: `WebPusher` sends one message with pywebpush, follows no redirects and logs no endpoints. `keys.py`: prints a new VAPID pair. `cues.py`: due reminders and prewarms at a tick, the claim, `send_reminder` and `prewarm`. `reminder.py`: the D7 draw, send on 70% of user-days and hold the rest, seeded by the user-day, and the message, a fresh receipt moment as an offer or the plain text. `send_reminder` logs both arms in `cue_reminders`. `GET` and `PUT /push/reminder`: the reminder on and off state and the fade ask, logged in `reminder_choices`. `fade.py`: the D14 rule, 5 local days in a row with a session started in the hour before the cue. The cue query skips a reminder turned off | Done (D6 parts 1, 2a and 2b). Random hold (design row D7). Reminders that fade (design row D14) |
| `puzzles` | `load.py`: loads the `ml` puzzle catalog into `lichess_puzzles` with `COPY` and an upsert. Run as `python -m premove.puzzles.load` | Done (D4 part 1) |
| `sessions` | `compose`: the pure rule planner. It turns one user's planner inputs into an ordered session: warm-up, core, stretch, close. `returns`: `due_returns`, the pure rule that brings an item back in one core slot: solved at hint step 3 after 3 days, a sure miss after 7 days, a guessed solve after 2 days. `punish`: the design row D3 arm per own-game item, predict or show, from SHA-256 of the user and item. `GET /sessions/today` sets it on each own-game item. A new own-game attempt logs it with its refutation counts as a `punish_first` event. `ghost`: the design row D11 arm per own-game item, ghost or none, salted apart from D3. `GET /sessions/today` sends the game move and date on ghost-arm items. A new correct attempt on an item whose game move differs from the answer logs a `ghost_move` event in both arms. `end_card`: the design row D18 arm per user, card or plain, for 14 days, tomorrow's item and its coach question from stored engine facts. The first completion of a daily session logs it as an `end_card` event. The next session opens on that item until the user plays it. With no close item, `compose` ends on the likeliest puzzle. `how_sure`: the design row D20 arm per user, sure or plain, for 21 days. `GET /sessions/today` sends it. A new attempt in a daily session logs it as a `how_sure` event, and the sure arm stores `attempts.confidence`. `GET /sessions/calibration` counts the sure answers. `store`: `load_inputs` fills the planner inputs in nine queries, with the active focus or the day's chosen theme, the due return items and the left-off item. `recent_moves` and `active_focus` also serve the check-in. `save_session` stores the session. `today`: returns the session of the user's local day, builds it on first open and rebuilds a stale one. A new analysis, a newly agreed focus or a newly chosen theme makes an unstarted row stale. `progress`: start a session, save one attempt per item, complete it. `guest`: `convert_guest_uploads` turns a guest upload's attempts into one completed session once its games are stored. `card`: `card_items`, the design row D10 rule for a card session: 4 positions of one card's idea, own games first, then puzzles, matched by `concepts_for`. `today.card_session` reads or builds it, one per card per local day, stored with `sessions.concept_key`. It is an extra session: one knight hop, no end card, and daily reads skip it. `router`: `GET /sessions/today`, `POST /sessions/card`, `GET /sessions/{id}/end-card`, `GET /sessions/calibration` and `POST /sessions/{id}/start`, `/attempts`, `/complete`. `cache`: the Valkey cache of today's answer. `week`: `week_rhythm`, the pure weekly knight journey rules (Monday weeks in the user's timezone, one hop per completed session, weeks kept, the fresh start, positions solved this week), and `GET /sessions/week` | Planner (D4 part 2), store (part 3a), today and router (part 3b-1), cache (part 3b-2), progress (D5 part 1), guest (D3 follow-up part 4), week (design row D4) |
| `coach` | The coach gateway. `facts.py`: checks the browser's FEN, move and engine lines with python-chess, then builds the facts with `premove_chess.coach_facts`. `provider.py`: one OpenAI-compatible chat call, no retry. `gateway.py`: `explain` runs facts, cache, budget, LLM call and `claim_check`, and returns the template text on every failure. `store.py`: the Valkey cache of checked answers (30 days) and the daily counters per user and for all users. `router.py`: `POST /coach/explain`. Off while `COACH_LLM_API_KEY` or `COACH_LLM_MODEL` is the placeholder. | Gateway logic (coach gateway PR 4), store and route (PR 5). No web UI calls the route yet |
| `concepts` | Concept cards. `match.py`: `concepts_for` picks an item's cards from our theme detector, its move tags and its kind. Lichess labels never pick a card. `router.py`: `GET /concepts` returns the library, the user's unlocks, ladder steps and counts per category. `ladder.py`: met, practised (3 solves on 2 days), seen (a held receipt in a rated game). `store.py`: solves per card and held moments, rated read from the stored export line. `rules.py`: the design row D17 rule card, the prompt or none arm per user and card, the ask and quote on today's items, text cleaning. `PUT /concepts/{key}/rule` saves the user's own rule. A new correct attempt on a practised card offers it once and logs `rule_prompt`. Later attempts log `rule_retest`. `naming.py`: the design row D21 name or plain arm per user for 21 days, the asked tactics card, two look-alikes and the coach line from the detector rule. `GET /sessions/today` sends the quiz in the name arm. Attempts log `idea_seen`. `POST /sessions/{id}/name` logs `idea_named`, and a right name meets the asked card. The migration seeds the card text. `sessions` adds each item's cards to today's answer and unlocks them on a played attempt | API (concept cards PR 1). Web card and `/collection` (PR 2) |
| `focus` | Focus check-in. `proposal.py`: counts the user's misses per focus kind with the item source rules and ranks them by win chance lost. `templates.py`: the fixed check-in text. `checkin.py`: `check_in` builds the propose and ask turns. `store.py`: the one-query home status, the user row lock and the focus insert. `router.py`: `GET /focus`, `GET /focus/check-in`, `PUT /focus`, `GET /focus/receipt`. `receipt.py`: the game receipt, where the hanging-pieces focus cue came up in a game after the first completed session, held or missed by engine grade and `hanging_pieces`. `today.py`: today's focus, the coach's pick with its evidence sentence, the other theme and the trial arm. `GET` and `PUT /focus/today` store the offer in `focus_offers`. The chosen theme steers today's session. No LLM writes check-in, receipt or pick text | Proposal, templates and `user_focus` (focus check-in PR 1). Store and routes (PR 2). Receipt (design row D2). Today's focus (design row D13) |
| `privacy` | Account deletion and data export. `tables.py`: `USER_TABLES` (owner filter per user table) and `SHARED_TABLES`. `store.py`: `delete_user` and `export_user`. `router.py`: `POST /me/delete` (with the `Origin` check) and `GET /me/export`. Reference: `docs/reference/data-deletion.md` | API (F6 PR 2). Web pages (PR 3) |
| `planner` | Weekly plan | Phase D |

## Data flow

### Now (end of Phase B)
1. The browser opens `/status`.
2. The Next.js server calls `GET /healthz` through `createApiClient`.
3. The API opens a Postgres connection and runs `SELECT 1`.
4. The page shows "API: ok, Postgres: up", "API: ok, Postgres: down" or "API: unreachable".

### Instant report (Phase C)
1. The browser downloads the last 50 games from Lichess as ndjson.
2. `packages/chess-core` parses the games into typed objects.
3. `analysisJobs` lists the player's moves from the middlegame. `analyzeGames` in `web/lib/engine/` runs them on 1 to 4 Stockfish workers. Moves with Lichess evals keep those evals. They get a line search after all engine moves, for their criticality. The partial report is ready after 20 games and never waits for line searches.
4. `packages/chess-core` tags each move and builds the report data.
5. The web app shows the report. Now: `/report` shows it as JSON on a plain screen (C7a). C8 adds the report cards. The report stays in the browser, in IndexedDB (`web/lib/report/store.ts`).

Details: `docs/product/phase-c-decisions.md`.

### Sign-in (Phase D, Google added for Chess.com players)
1. Every sign-in goes through the `SignIn` form (`web/app/sign-in.tsx`). It has one "I am 18 or older" box and two buttons, "Sign in with Lichess" and "Sign in with Google". Both stay disabled until the tick. The form GETs `/api/auth/lichess/start?age_confirmed=true`. The Google button swaps the target to `/api/auth/google/start` with `formAction`. Without the tick, the API redirects to `/?signin=age`. `web/next.config.ts` rewrites `/api/*` to the API, so the browser sees one origin.
2. The API stores the provider, a state and a PKCE verifier in the `premove_oauth` cookie (`__Host-premove_oauth` when Secure) and redirects to Lichess or Google. While the Google client values are placeholders, the Google route redirects to `/?signin=unavailable` instead.
3. The provider sends the browser back to `/api/auth/<provider>/callback`. The API trades the code for a token and reads the account. It revokes a Lichess token. It reads Google's `sub` and verified email, and keeps no Google token.
4. The API finds or creates the user, sets `users.age_confirmed_at` on the first sign-in, stores a session hash in `auth_sessions` and sets the `premove_session` cookie (`__Host-premove_session` when Secure). Lichess users get a `linked_accounts` row. Google users get `users.google_sub` and `users.email`, and no linked account.
5. The Next.js server reads that cookie and calls `GET /me` (`web/lib/auth/me.ts`). The page shows the username, or the email for a Google user. Each button makes its own account, so the form says "Use the same button each time."
6. A Google user links a Chess.com username through `PUT /linked-accounts/chesscom`. `api/tests/test_no_lichess.py` checks every signed-in route for a Google user: no 500, and 404 or 422 where a Lichess account is needed.

Details: `docs/product/phase-d-decisions.md` and `api/README.md`.

### Analysis of synced games (Phase D)
1. The browser import stores new Lichess or Chess.com games. Each starts pending (`games.analyzed_at` is NULL). Chess.com games keep their archive JSON, and both chess-core packages parse it with `parseChesscomGame`.
2. A signed-in user opens the home page. `AnalyzeOnOpen` calls `GET /games/pending`.
3. `runPending` analyzes each game with the report's pool settings, one pool run per game, at most 20 games per open.
4. `uploadBody` sends the 10,000-node lines with their PV, the eval after each move and the move facts. `POST /games/{game_id}/analysis` stores them and marks the game analyzed.
5. A game with no moves from the middlegame uploads an empty list, so it leaves the pending list.

## Invariants

These rules hold everywhere. A change that breaks one needs a new decision record first.

- **Deny by default.** Every route in a module router needs a signed-in user. Add module routers to `MODULE_ROUTERS` in `api/src/premove/main.py`. Only `/healthz` and the four sign-in routes (`/auth/lichess/start`, `/auth/lichess/callback`, `/auth/google/start`, `/auth/google/callback`) are public. `api/tests/test_auth.py` checks this. `api/tests/test_authz.py` checks that user A cannot read or change user B's data on any signed-in route.
- **No database access from the browser.** All reads and writes go through the API.
- **The API never imports worker code.** It sends jobs by task name (`api/src/premove/jobs/names.py`). The worker imports from `premove`, not the reverse.
- **The engine is the source of truth.** Text that explains a move states only facts from the engine and the tags.
- **GPL boundary.** Stockfish ships as separate files and talks to our code only through UCI messages. Do not copy code from GPL or AGPL projects (Lichess lila, chessground, chessops).
- **Generated files match their source.** `packages/api-client/openapi.json` and `src/schema.d.ts` come from the API. CI fails when they differ.
- **Secrets live only in `.env`.** `.env.example` holds safe placeholders. gitleaks runs before each commit and in CI.
- **Local services bind to 127.0.0.1.** On Windows, `localhost` tries IPv6 first and each connection waits about 2 seconds.

## Cross-cutting concerns

- **Configuration:** `api/src/premove/settings.py` reads `.env` from the working directory. Run the API and worker from the repo root. The web app reads `API_URL`. The `/api` rewrite reads it at build time.
- **Database:** Postgres 18. Keys are `uuid DEFAULT uuidv7()`. Statuses are `text` with `CHECK` constraints. Schema reference: `docs/reference/schema-v1.md`.
- **Tests:** pytest for Python, Vitest for TypeScript, one Playwright test for the full path. Database tests use a database whose name ends in `_test`.
- **CI:** GitHub Actions. On branches, only the jobs whose files changed run. Main runs every job. Rules: `.github/scripts/ci-changes.sh`.
- **Documentation:** rules in `docs/reference/documentation-style.md`. Every pull request updates the docs its change affects.
