# Schema v1

The Postgres schema, built in three sessions (5a, 5b, 5c in docs/product/phase-b-decisions.md). Schema v1 is complete with 12 tables. Session D1 adds `auth_sessions` and `guest_uploads`. Models live in `api/src/premove/db/models.py`. Migrations live in `api/migrations/versions/`.

## Rules
- Primary keys: `uuid DEFAULT uuidv7()`. Postgres 18 has it built in. Ids are time-ordered and not guessable.
- All times are `timestamptz`. Every table has `created_at DEFAULT now()`.
- Status and kind fields are `text` with a `CHECK`, not Postgres enums. Adding a value is a one-line migration.
- Strings are `text`. Postgres stores `text` and `varchar` the same way.
- Deleting a user deletes their rows (`ON DELETE CASCADE`). Account deletion must remove personal data.
- Constraint names follow a fixed convention, so tests and migrations can name them:
  - `pk_<table>`, `fk_<table>_<column>_<referred table>`, `uq_<table>_<columns>`, `ck_<table>_<name>`, `ix_<table>_<column>`.
- Every rule lives in the database, and a test in `api/tests/test_schema_*.py` proves it.

## Tables

### users
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, `uuidv7()` |
| email | text, nullable | Unique. Must be lowercase (`ck_users_email_lowercase`). Google sign-in writes it on every sign-in, or NULL when another user holds it. Lichess users have none |
| google_sub | text, nullable | Unique (`uq_users_google_sub`). Google's stable account id. Set only for Google sign-in, which matches on it and never on email |
| display_name | text, nullable | A magic-link sign-up has an email before a name |
| age_confirmed_at | timestamptz, nullable | The first sign-in with the 18+ box ticked. Later sign-ins keep it |
| timezone | text | Default `UTC`. An IANA name such as `Asia/Kolkata`. `PUT /training-settings` sets it and rejects other names |
| created_at | timestamptz | Default `now()` |

### auth_tokens
Magic sign-in links. No foreign key to `users`, because the email may not have an account yet.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| email | text | Must be lowercase |
| token_hash | bytea | SHA-256 of the token, exactly 32 bytes. Unique. The raw token is never stored |
| purpose | text | `sign_in` only |
| expires_at | timestamptz | Must be later than `created_at` |
| used_at | timestamptz, nullable | Set when the link is used |
| created_at | timestamptz | Default `now()` |

### auth_sessions
Signed-in browsers (D1). The cookie holds the raw token. Named so it does not clash with `sessions`.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | References `users`, cascade on delete. Indexed |
| token_hash | bytea | SHA-256 of the token, exactly 32 bytes. Unique. The raw token is never stored |
| expires_at | timestamptz | Must be later than `created_at`. Moves to now + 30 days on use, at most once a day |
| created_at | timestamptz | Default `now()` |

### guest_uploads
What a guest made before sign-in (D1). The browser uploads it once. Once the games behind the attempts are stored, they become one completed session with `items` and `attempts` rows (D3 follow-up part 4). The JSONB stays as the raw record.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | References `users`, cascade on delete |
| client_id | uuid | Made in the browser. Unique together with `user_id`, so a repeat upload stores nothing |
| report | jsonb | The instant report. Must be a JSON object |
| attempts | jsonb | The first session's attempts. Must be a JSON array. Default `[]`. Each holds `kind`, `role`, `game_id`, `ply`, `epd`, `solution_uci`, `correct`, `hints_used`, `time_ms` and `skipped`. The API checks them (D5 guest part 3) |
| created_at | timestamptz | Default `now()` |

### linked_accounts
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | References `users`, cascade on delete. Indexed. Unique together with `provider`: one link per site per user |
| provider | text | `lichess` or `chesscom` |
| provider_user_id | text | Lichess: the Lichess id, unique per provider through the partial index `uq_linked_accounts_lichess_user`. Chess.com: the lowercased username. Two users may link one Chess.com name |
| username | text | Display name on the provider |
| last_synced_at | timestamptz, nullable | Drives the incremental `since` import |
| created_at | timestamptz | Default `now()` |

### games
One row per linked account. Two of our users who play each other each get their own row.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| linked_account_id | uuid | References `linked_accounts`, cascade on delete |
| provider_game_id | text | Unique together with `linked_account_id`. Imports stay idempotent |
| played_at | timestamptz | When the game started |
| speed | text | `ultra_bullet`, `bullet`, `blitz`, `rapid`, `classical` or `correspondence`. Our names, not Lichess spellings |
| color | text | `white` or `black`, the account owner's side |
| result | text | `win`, `loss` or `draw`, from the account owner's view. The importer skips aborted and unfinished games |
| rating | smallint, nullable | The owner's rating at game time, all speeds. 0 to 4000. NULL when the export has none. The D4 part 3a-2 migration backfilled it from `game_exports` |
| game_key | text | Store key of the raw export line, `lichess/<game id>`. A shared game is stored once. Renamed from `pgn_key` in D3 part 1 |
| analyzed_at | timestamptz, nullable | Set once, when the analysis upload is stored. NULL means the game is pending |
| engine_sha256 | text, nullable | sha256 of the engine file that analyzed the game. Set exactly when `analyzed_at` is set |
| created_at | timestamptz | Default `now()` |

Partial index `ix_games_pending` on `(linked_account_id, played_at DESC) WHERE analyzed_at IS NULL` serves `GET /games/pending`.

### game_exports
The raw Lichess export line of each game, as JSON text. `importer.store.PostgresGameStore` reads and writes it. R2 replaces this table at deploy.
| Column | Type | Rule |
|---|---|---|
| key | text | Primary key. Equals `games.game_key` |
| body | text | One JSON game from the export, with clocks, evals, opening and division. A stored key keeps its first body |
| created_at | timestamptz | Default `now()` |

### move_analysis
One row per move of an analyzed game.
| Column | Type | Rule |
|---|---|---|
| game_id | uuid | References `games`, cascade on delete. Primary key with `ply` |
| ply | integer | 1 is White's first move. At least 1 |
| epd | text | Position before the move |
| move_uci | text | The move played, in UCI such as `e2e4` or `e7e8q` |
| best_move_uci | text | The engine's best move in `epd`. UCI |
| eval_cp | integer, nullable | Eval after the played move, in centipawns |
| mate | integer, nullable | Moves to mate after the played move. Exactly one of `eval_cp`, `mate` is set |
| clock_ms | integer, nullable | Clock after the move, from the stored export. Not negative. NULL when the game had no clock |
| think_ms | integer, nullable | Time spent on the move: `time_spent_cs` on the stored export. Not negative |
| classification | text | `good`, `inaccuracy`, `mistake` or `blunder` |
| tags | text[] | Move facts from the upload, one string each: `phase:<v>`, `center:<v>`, `clock:<v>`, `criticality:<v>`, `time:<v>`, `motif:<v>` and `missed-mate`. Values are the `premove_chess` names. Default empty |
| lines | jsonb | The engine lines in `epd`, as uploaded: each has an eval and a PV in UCI (ADR 0014). Always a JSON array |
| created_at | timestamptz | Default `now()` |

### eval_cache
Engine evals keyed by position, filled on demand.
| Column | Type | Rule |
|---|---|---|
| epd | text | Primary key. FEN without move counters, the same key as the Lichess eval DB |
| depth | integer | Search depth. At least 1 |
| eval_cp | integer, nullable | Eval of `epd` itself |
| mate | integer, nullable | Exactly one of `eval_cp`, `mate` is set |
| best_move_uci | text | UCI |
| source | text | `lichess` (eval DB or cloud eval) or `stockfish` (our browser engine) |
| created_at | timestamptz | Default `now()` |

### items
Training positions. Rows are shared: one per puzzle, and one per own-game move and kind. Per-user history lives in `sessions` and `attempts`, so every read of them filters by `user_id`.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| source | text | `user_game` or `lichess_puzzle` |
| kind | text | `better_move`, `which_blunder`, `anything_here`, `conversion` or `puzzle`. `puzzle` exactly when `source` is `lichess_puzzle`. The close item's `review` kind is never stored: it reuses a row |
| epd | text | Starting position |
| solution_uci | text[] | One or more UCI moves, in order |
| themes | text[] | Theme tags. Default empty |
| origin_game_id | uuid, nullable | References `games`, cascade on delete. Indexed. Set exactly when `source` is `user_game` |
| origin_ply | smallint, nullable | The move's ply in `move_analysis`. Set exactly when `source` is `user_game` |
| puzzle_id | text, nullable | References `lichess_puzzles`, no cascade. Unique. Set exactly when `source` is `lichess_puzzle` |
| rating | smallint, nullable | The puzzle rating. Set exactly when `source` is `lichess_puzzle` |
| created_at | timestamptz | Default `now()` |

Partial unique index `ix_items_user_game_move` on `(origin_game_id, origin_ply, kind) WHERE source = 'user_game'`. Two sessions that offer the same move share one row, so its attempts add up.

### lichess_puzzles
The filtered Lichess puzzle catalog (D4). `premove.puzzles.load` fills it from the `ml` export. Raw Lichess form. The planner copies a picked puzzle into `items`.
| Column | Type | Rule |
|---|---|---|
| puzzle_id | text | Primary key. The Lichess puzzle ID |
| fen | text | The position before the opponent's move |
| moves | text[] | UCI moves. The first is the opponent's move. At least 2 |
| rating | integer | Lichess puzzle rating. Indexed |
| rating_deviation | integer | At most 80 in the catalog |
| popularity | integer | At least 90 in the catalog |
| nb_plays | integer | At least 500 in the catalog |
| themes | text[] | Lichess themes. GIN index |

The load upserts by `puzzle_id` and never deletes, because later `items` rows refer to puzzles.

### puzzle_keys
The similarity keys of each catalog puzzle (G7), from `premove_chess.similarity`. `premove.puzzles.keys` fills it after a load. No personal data.
| Column | Type | Rule |
|---|---|---|
| puzzle_id | text | Primary key. References `lichess_puzzles`, cascade on delete |
| themes | text[] | Our detector themes on the solution, sorted. Lichess labels never set them. GIN index `ix_puzzle_keys_themes` |
| structures | text[] | Pawn structure classes as `<kind>:own` or `<kind>:enemy`, from the solver's side |
| material | text | Queens, rooks and minors per side, the solver first, such as `QRRMMvQRRMM`. Check `material_shape` |
| phase | text | `opening`, `middlegame` or `endgame`, from the board (`phase_known`) |
| version | smallint | `KEYS_VERSION` of the rules. At least 1 (`version_positive`). The backfill recomputes older rows |

Index `ix_puzzle_keys_material_phase` on `(material, phase)` serves sibling retrieval.

### plans
The weekly hidden plan.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | References `users`, cascade on delete |
| week_start | date | A Monday (`ck_plans_week_start_monday`). Unique together with `user_id` |
| focus_skills | text[] | Skill keys. Default empty |
| focus_cue | text, nullable | One focus for the next real game |
| created_at | timestamptz | Default `now()` |

### training_settings
The user's setup choices. One row per user. These values outlive a week, so they do not live in `plans`.
| Column | Type | Rule |
|---|---|---|
| user_id | uuid | Primary key. References `users`, cascade on delete |
| cue_time | time | Local time of the daily reminder, in `users.timezone` |
| session_minutes | smallint | 5 or 10 (`ck_training_settings_session_minutes_known`) |
| weekly_target | smallint | Training days per week, 1 to 7 (`ck_training_settings_weekly_target_range`). The setup screen offers 3, 4 and 5 |
| updated_at | timestamptz | Default `now()`. Set again on every save |

### push_subscriptions
One browser that accepted web push reminders. The browser's push service gives the endpoint and keys.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, `uuidv7()` |
| user_id | uuid | References `users`, cascade on delete. Indexed |
| endpoint | text | The push service URL. Unique. Starts with `https://` (`ck_push_subscriptions_endpoint_https`). The API also checks the host |
| p256dh | text | The browser's public key, base64url |
| auth | text | The browser's auth secret, base64url |
| last_cue_on | date, nullable | The user's local day of the last reminder. The cue job claims a send with it |
| created_at | timestamptz | Default `now()` |

### sessions
One daily session, built when the user opens the app, one converted guest session, or one card session (design row D10). The model class is `TrainingSession`, so it never clashes with SQLAlchemy's `Session`.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key. Unique together with `user_id`, the target of the `attempts` FK |
| user_id | uuid | References `users`, cascade on delete |
| plan_id | uuid, nullable | References `plans`. Set to NULL when the plan is deleted. Indexed. NULL before the first plan exists |
| scheduled_for | date | The user's local date. Unique together with `user_id`, `guest_upload_id` and `concept_key`, with NULLS NOT DISTINCT: one daily row per day. A guest row and one row per card may share its day |
| status | text | `scheduled`, `started`, `completed` or `missed` |
| item_ids | uuid[] | Items in order. At least one. No FK on array elements |
| item_roles | text[] | The role of each item, in the same order: `warm_up`, `core`, `stretch` or `close`. Same length as `item_ids` |
| completed_at | timestamptz, nullable | Set exactly when `status` is `completed` |
| guest_upload_id | uuid, nullable | References `guest_uploads`, cascade on delete. Unique. Set on a converted guest session. NULL on daily sessions |
| concept_key | text, nullable | The card of a card session, an extra session. NULL on daily and guest sessions. No FK, so a deleted card never turns the row daily. Check `one_kind`: never set together with `guest_upload_id` |
| created_at | timestamptz | Default `now()` |

### attempts
One answer to one item inside a session.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | Copied from the session. Indexed |
| session_id | uuid | With `user_id`, references `sessions (id, user_id)`, cascade on delete. Indexed |
| item_id | uuid | References `items`, cascade on delete. Indexed |
| correct | boolean | |
| hints_used | integer | 0 to 3, the steps of the hint ladder |
| confidence | text, nullable | `sure` or `guess` in the How sure? sure arm (D20), else NULL. Check `confidence_known` |
| why_arm | text, nullable | `on` or `off` when the browser built a why check before the answer (G4), else NULL. Check `why_arm_known` |
| why_right | boolean, nullable | Whether the on-arm pick named the true reason (G4). Set exactly when `why_arm` is `on`. Check `why_right_on_arm` |
| score | double precision, nullable | c9 PR A: the graded score of an own-game solve, 0 to 1. 1 within 2 win-chance points of best, 0 at 5. Stored only with `graded_scoring_enabled` on. Checks `score_range` and `score_needs_correct` |
| time_ms | integer | Not negative |
| created_at | timestamptz | Default `now()` |

### concepts
The verified concept card library. Migrations seed and edit every row.
| Column | Type | Rule |
|---|---|---|
| key | text | Primary key, such as `fork` |
| category | text | `tactics`, `middlegame`, `endgame` or `practical` (`ck_concepts_category_known`) |
| title | text | |
| summary | text | A general definition of 1 to 2 sentences. Names no square, move or eval |
| example_fen | text, nullable | Raw Lichess puzzle FEN, before the opponent's move. Tactics cards only |
| example_uci | text[], nullable | Raw Lichess puzzle moves, the opponent's move first |
| source | text | `lichess-puzzle:<id>` or `principle` |
| created_at | timestamptz | Default `now()` |

### user_concepts
The concept cards a user has met. A played attempt adds them. A skip adds nothing.
| Column | Type | Rule |
|---|---|---|
| user_id | uuid | References `users`, cascade on delete. Primary key with `concept_key` |
| concept_key | text | References `concepts` |
| item_id | uuid, nullable | The item that unlocked the card. References `items`, set NULL on delete. Indexed |
| first_met_at | timestamptz | Default `now()` |
| rule_text | text, nullable | The user's own one-line rule for the card (design row D17). Check `rule_length`: 1 to 140 characters |
| rule_saved_at | timestamptz, nullable | When the rule was saved. Check `rule_dated`: set exactly when `rule_text` is set |
| rule_offered_at | timestamptz, nullable | When a correct attempt first offered the rule prompt, in either arm |

### retest_cards
The FSRS card of one detector theme a user missed (row G9). One row per user and theme. A miss opens it. A later first try at an item with the theme reviews it. Days are the user's local days.
| Column | Type | Rule |
|---|---|---|
| user_id | uuid | References `users`, cascade on delete. Primary key with `theme` |
| theme | text | A detector theme from `premove_chess.themes` |
| seed_item_id | uuid | The newest missed item with the theme. References `items`, cascade on delete. Indexed |
| stability | double precision | FSRS stability in days. Greater than 0 (`ck_retest_cards_stability_positive`) |
| difficulty | double precision | FSRS difficulty, 1 to 10 (`ck_retest_cards_difficulty_range`) |
| reviews | integer | Reviews after the first miss. Not negative (`ck_retest_cards_reviews_not_negative`) |
| lapses | integer | Misses after the first one. Not negative (`ck_retest_cards_lapses_not_negative`) |
| reviewed_on | date | The day of the last miss or review |
| due_on | date | The day the card is due. After `reviewed_on` (`ck_retest_cards_due_after_review`) |

### user_focus
The training focus a user agreed to for 7 local days. A change mid-week adds a row. The newest row by `agreed_at` that covers a day is that day's focus. Old rows stay as history for the transfer check.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, default `uuidv7()` |
| user_id | uuid | References `users`, cascade on delete |
| focus | text | `conversion`, `better_move`, `which_blunder` or `anything_here` (`ck_user_focus_focus_known`) |
| source | text | `proposed` (the top kind), `alternative` (another ranked kind) or `chosen` (no proposal) (`ck_user_focus_source_known`) |
| misses | integer | The kind's misses when the user agreed. Not negative (`ck_user_focus_misses_not_negative`) |
| starts_on | date | The user's local day of the agreement |
| ends_on | date | `starts_on` plus 6. Not before `starts_on` (`ck_user_focus_ends_after_starts`) |
| agreed_at | timestamptz | Default `now()` |

Index `ix_user_focus_user_agreed` on `(user_id, agreed_at)` serves the active focus read and the stale check of today's session.

### focus_offers
Today's focus offer (design row D13), one row per user and local day it showed. The row logs the trial arm. `chosen` steers that day's session.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, default `uuidv7()` |
| user_id | uuid | References `users`, cascade on delete |
| day | date | The user's local day. Unique with `user_id` (`uq_focus_offers_user_id_day`) |
| arm | text | `choice` or `assigned` (`ck_focus_offers_arm_known`) |
| pick | text | The coach's pick, one of the four focus kinds (`ck_focus_offers_pick_known`) |
| other | text | The second theme, a focus kind (`ck_focus_offers_other_known`). Not the pick (`ck_focus_offers_pick_not_other`) |
| reason | text | The pick's evidence sentence, as shown |
| chosen | text, nullable | The pick or the other theme (`ck_focus_offers_chosen_offered`). The pick in the assigned arm (`ck_focus_offers_assigned_is_pick`) |
| offered_at | timestamptz | Default `now()` |
| chosen_at | timestamptz, nullable | Set exactly when `chosen` is set (`ck_focus_offers_chosen_with_time`) |

The unique key serves the day read, the trial start and the stale check of today's session.

### cue_reminders
The daily reminder of design row D7, one row per user and local day it was due. The row logs the drawn arm and message, sent or held.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, default `uuidv7()` |
| user_id | uuid | References `users`, cascade on delete |
| day | date | The user's local day of the cue. Unique with `user_id` (`uq_cue_reminders_user_id_day`) |
| arm | text | `send` or `hold` (`ck_cue_reminders_arm_known`) |
| message | text | `plain`, `held` or `missed` (`ck_cue_reminders_message_known`) |
| body | text | The notification text, sent or held. Every device sends it |
| cue_at | timestamptz | The cue instant |
| logged_at | timestamptz | Default `now()` |
| opted_out_at | timestamptz, nullable | Set when a send left the user with no push subscription. Only on `send` rows (`ck_cue_reminders_opt_out_after_send`) |

The unique key serves the day read. Parallel device jobs insert one row.

### reminder_choices
One row per tap on the reminder control or the fade ask (design row D14). The reminder is on unless the latest `off` or `on` row is `off`. No row means on.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, default `uuidv7()` |
| user_id | uuid | References `users`, cascade on delete |
| choice | text | `off`, `on` or `keep` (`ck_reminder_choices_choice_known`) |
| source | text | `fade` (the end screen ask) or `control` (`ck_reminder_choices_source_known`). `fade` gives `off` or `keep`, `control` gives `off` or `on` (`ck_reminder_choices_source_offers_choice`) |
| chosen_at | timestamptz | Default `now()` |

Index `ix_reminder_choices_user_chosen` on `(user_id, chosen_at)` serves the latest choice read and the cue query.

### game_seams
One row per seam of design row D22. A seam joins a Not yet move in an old game to the later Held move that mends it. Both are certified receipts of the hanging-pieces cue with the same piece kind. Rows are never updated, so a seam never fades.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, default `uuidv7()` |
| user_id | uuid | References `users`, cascade on delete. Indexed (`ix_game_seams_user_id`) |
| missed_game_id, missed_ply | uuid, integer | The Not yet move. References `move_analysis`, cascade on delete. Unique together |
| held_game_id, held_ply | uuid, integer | The Held move. References `move_analysis`, cascade on delete. Unique together |
| piece | text | `knight`, `bishop`, `rook` or `queen` (`ck_game_seams_piece_known`) |
| missed_text, held_text | text | The receipt lines when the pair was found |
| created_at | timestamptz | Default `now()` |

The two games differ (`ck_game_seams_two_games`).

### skill_mastery
| Column | Type | Rule |
|---|---|---|
| user_id | uuid | References `users`, cascade on delete. Primary key with `skill_key` |
| skill_key | text | Snake case, such as `forks`. No fixed list yet |
| score | double precision | Mastery from 0 to 1 |
| attempt_count | integer | Default 0. Not negative |
| updated_at | timestamptz | Default `now()`. The code that writes the row sets it |
| created_at | timestamptz | Default `now()` |

### events
Product analytics for signed-in users. PostHog covers pre-signup events.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | References `users`, cascade on delete. Indexed |
| name | text | Snake case, such as `session_started` |
| props | jsonb | A JSON object. Default `{}`. Must not hold personal data such as email or names |
| created_at | timestamptz | Default `now()` |

## Training conventions
- A week starts on Monday in the user's timezone.
- `sessions.scheduled_for` is the user's local date, not a timestamp.
- Today's session is the daily row: `guest_upload_id IS NULL`. A guest session counts as activity and as seen items.
- An attempt's `user_id` always matches its session's `user_id`. The composite FK enforces it.
- Deleting a plan keeps its sessions and attempts. They hold training history.

## Eval conventions
- Evals are from White's view, as in the Lichess eval DB. Positive favors White.
- `mate` counts moves to mate. It is negative when Black mates.
- After a mating move the position has no eval. Store `mate = 0` with `eval_cp` NULL.
- `POST /games/{game_id}/analysis` sends 0-based plies, as chess-core counts. The stored `ply` is that value plus 1.
- An upload with no moves stores no rows and still sets `analyzed_at`. A game that ends before the middlegame has no moves to analyze.
- A `move_analysis` row holds the eval after its move. The eval before it is the previous row's eval. For ply 1, use the start position.
- `eval_cache` holds the eval of its own `epd`.

## Commands
Run from the repo root. Alembic reads `[tool.alembic]` in `pyproject.toml` and `DATABASE_URL` from `.env`.
- Apply all migrations: `uv run alembic upgrade head`
- Remove all tables: `uv run alembic downgrade base`
- New migration after a model change: `uv run alembic revision --autogenerate -m "<what changed>"`. Review the file by hand. Autogenerate misses changes to CHECK constraints.
- Print the SQL without connecting: `uv run alembic upgrade head --sql`

## Tests
- DB tests use `TEST_DATABASE_URL`. The fixtures drop every table there, so they refuse a database whose name lacks `_test` or matches `DATABASE_URL`.
- One-time local setup: `docker compose exec postgres createdb -U <POSTGRES_USER> premove_test`.
- Each test runs in one transaction that is rolled back.
- `test_models_match_migration` fails when a model changes without a migration.
