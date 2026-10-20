# Session 5c: schema v1 training tables

- Status: in progress (Cowork Review changes 1 and 2 applied, Decisions 1 to 5 accepted)
- Session: 5c (row 5c in docs/phase-b-decisions.md)
- Task: `plans`, `sessions`, `attempts`, `skill_mastery`, `events` with constraint tests
- Branch: feat/schema-v1-training
- Date: 2026-10-20

## Handoff summary
- Session 5b merged to main as PR #6 (`fefb32d`). Tree is clean on main.
- 7 tables exist: 3 account tables (5a) and 4 game tables (5b). 54 tests pass.
- Open issues carry over: browser-sent evals in `eval_cache` (for the session that writes it).
- No failing tests.
- Next step: Session 5c, the five training tables. This closes schema v1.

## Context
Row 5 of Phase B was split into 5a, 5b, 5c. This last part adds the tables that drive daily training: the weekly hidden plan, the daily session, each answer to an item, per-skill mastery, and product events. Tooling, naming convention, fixtures and CI from 5a are reused unchanged. Only models, one migration, tests and docs change.

## Goal
- `uv run alembic upgrade head` adds `plans`, `sessions`, `attempts`, `skill_mastery`, `events` on top of revision `46451aad172d`. `downgrade base` removes all 12 tables.
- Constraint tests prove each rule in the database.
- CI stays green with the existing migrate step and DB tests.

## Steps (in order, with file paths)
1. Create `feat/schema-v1-training` from main.
2. Precondition: `docker compose up -d --wait`. Confirm `uv run pytest -q --tb=short` gives 54 passed on main.
3. Write the tests first: `api/tests/test_schema_training.py` (see Tests). Add the 5 new names to `TABLES` in `api/tests/test_migrations.py`. Run `uv run pytest -q --tb=short` and confirm the new tests fail because the tables do not exist.
4. `api/src/premove/db/models.py`: add `Plan`, `TrainingSession`, `Attempt`, `SkillMastery`, `Event` (design below). Reuse `uuidv7_pk()`, `created_at()` and the naming convention. Arrays use `ARRAY(Text)` or `ARRAY(Uuid)`. `props` uses `sqlalchemy.dialects.postgresql.JSONB`. The class is `TrainingSession` and its table is `sessions`, so it never clashes with SQLAlchemy's `Session` (Review change 2).
5. `uv run alembic upgrade head` on the dev DB, then `uv run alembic revision --autogenerate -m "schema v1 training"`. Strip CR, then `uv run ruff format` (lesson in CLAUDE.md). Review by hand: `down_revision = "46451aad172d"`, every CHECK, every FK `ondelete`, the composite FK, array and jsonb defaults, and drop order in `downgrade()`.
6. Run `uv run pytest -q --tb=short` until all pass.
7. `docs/schema-v1.md`: add the 5 tables and a "Training conventions" note (week starts Monday, `scheduled_for` is the user's local date). Change the intro: schema v1 is complete.
8. `docs/phase-b-decisions.md`: update the `sessions`, `attempts`, `skill_mastery`, `plans`, `events` rows to match the accepted Decisions. Log the Decisions in `docs/design-notes.md`.
9. Run every Done check locally. Commit.
10. Push `feat/schema-v1-training`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Table design (built this session)
`id` columns: `uuid PRIMARY KEY DEFAULT uuidv7()`. Times: `timestamptz`. Every table has `created_at timestamptz NOT NULL DEFAULT now()`. Every column not marked NULL is NOT NULL. Snake case below means `~ '^[a-z][a-z0-9_]*$'`.

| Table | Columns | Constraints |
|---|---|---|
| plans | id, user_id FK users ON DELETE CASCADE, week_start date, focus_skills text[] DEFAULT '{}', focus_cue text NULL, created_at | UNIQUE (user_id, week_start). CHECK `extract(isodow FROM week_start) = 1` (a Monday) |
| sessions | id, user_id FK users ON DELETE CASCADE, plan_id FK plans ON DELETE SET NULL NULL, scheduled_for date, status text, item_ids uuid[], completed_at timestamptz NULL, created_at | UNIQUE (user_id, scheduled_for). UNIQUE (id, user_id), the target of the attempts composite FK. CHECK status IN ('scheduled','started','completed','missed'). CHECK `(status = 'completed') = (completed_at IS NOT NULL)`. CHECK `cardinality(item_ids) >= 1`. Index on plan_id |
| attempts | id, user_id, session_id, item_id FK items ON DELETE CASCADE, correct boolean, hints_used integer, time_ms integer, created_at | FK (session_id, user_id) to sessions (id, user_id) ON DELETE CASCADE. CHECK hints_used BETWEEN 0 AND 3. CHECK time_ms >= 0. Indexes on user_id, session_id, item_id |
| skill_mastery | user_id FK users ON DELETE CASCADE, skill_key text, score double precision, attempt_count integer DEFAULT 0, updated_at timestamptz DEFAULT now(), created_at | PRIMARY KEY (user_id, skill_key). CHECK skill_key is snake case. CHECK score BETWEEN 0 AND 1. CHECK attempt_count >= 0 |
| events | id, user_id FK users ON DELETE CASCADE, name text, props jsonb DEFAULT '{}', created_at | CHECK name is snake case. CHECK `jsonb_typeof(props) = 'object'`. Index on user_id |

Notes in plain language:
- Every table hangs off `users` with a cascade, so deleting a user removes all training rows.
- `week_start` is a Monday in the user's timezone. The CHECK stops two plans for one week that start on different days.
- `scheduled_for` is the user's local date, not a timestamp. One session per user per day makes the overnight job safe to rerun (Decision 2).
- `plan_id` is NULL for sessions before the first weekly plan exists, such as the onboarding session (Decision 1). Deleting a plan sets `plan_id` to NULL and keeps the sessions and their attempts (Review change 1).
- `item_ids` keeps the ordered item list in one row, as the doc says. Postgres cannot put a foreign key on array elements. `attempts.item_id` has a real FK, so answers always point at a real item (Decision 3).
- `completed_at` is set exactly when `status` is `completed`.
- `attempts.user_id` duplicates `sessions.user_id` so ML queries skip a join. The composite FK forces them to match, so an attempt can never land in another user's session (Decision 4). It also gives the cascade from users through sessions.
- `hints_used` runs 0 to 3, the three steps of the hint ladder in docs/coaching-and-curriculum.md.
- `score` is mastery from 0 to 1. `updated_at` is set by the code that writes the row. The DB only gives the first value.
- `skill_key` and `events.name` get a snake case CHECK, not a fixed list. The taxonomy is still a draft. A typo like `Forks` would create a second row, and the format CHECK blocks that.
- Indexes: a FK column needs one when no unique key starts with it, so a cascade delete finds rows without a full scan. `plans`, `sessions` and `skill_mastery` already start a unique key with `user_id`.

## Files to create or change
- Create: `api/tests/test_schema_training.py`, `api/migrations/versions/<rev>_schema_v1_training.py`
- Change: `api/src/premove/db/models.py`, `api/tests/test_migrations.py`
- Change: `docs/schema-v1.md`, `docs/phase-b-decisions.md`, `docs/design-notes.md`
- Estimate: about 650 changed lines. About 190 are the generated migration and about 300 are tests. Hand-written model code is about 110 lines (Decision 5).

## Tests (written first)
`api/tests/test_schema_training.py`. Helpers `insert_user`, `insert_plan`, `insert_session`, `insert_attempt`, `insert_skill`, `insert_event` take overrides, like `insert_game` in `test_schema_games.py`. Each insert that breaks a rule expects `IntegrityError` matching the constraint name. Items come from a small `insert_item` helper (puzzle source, no game needed).

plans
- `test_plan_unique_per_user_and_week`
- `test_plan_week_starts_on_monday` (a Tuesday fails `ck_plans_week_start_monday`)

sessions
- `test_session_unique_per_user_and_day`
- `test_session_accepts_no_plan`
- `test_session_status_rejects_unknown`
- `test_session_completed_at_matches_status` (parametrized: completed without time, scheduled with time)
- `test_session_needs_items` (empty `item_ids` fails)
- `test_deleting_plan_keeps_sessions` (session stays, `plan_id` becomes NULL. Review change 1)

attempts
- `test_attempt_session_must_belong_to_user` (user B's attempt in user A's session fails `fk_attempts_session_id_sessions`)
- `test_attempt_item_must_exist` (random uuid fails `fk_attempts_item_id_items`)
- `test_attempt_hints_in_range` (parametrized: -1, 4)
- `test_attempt_time_not_negative`

skill_mastery
- `test_skill_mastery_unique_per_user_and_skill`
- `test_skill_mastery_score_in_range` (parametrized: -0.1, 1.1)
- `test_skill_mastery_attempt_count_not_negative`
- `test_skill_key_must_be_snake_case` (`Forks` fails)

events
- `test_event_props_default_to_empty`
- `test_event_props_must_be_object` (a JSON array fails)
- `test_event_name_must_be_snake_case`

cascade
- `test_deleting_user_deletes_training_rows` (plans, sessions, attempts, skill_mastery, events all empty)

About 23 test cases. `api/tests/test_migrations.py`: the round trip now expects 12 tables plus `alembic_version`. `test_models_match_migration` covers the new models unchanged.

## Done means (each check has a command and its expected result)
- `docker compose up -d --wait`: postgres and valkey healthy.
- `uv run alembic upgrade head`: exit 0. `docker compose exec postgres psql -U <user> -d premove -c '\dt'` lists 12 tables plus `alembic_version`.
- `uv run alembic downgrade 46451aad172d`: exit 0. `\dt` lists the 7 tables from 5a and 5b plus `alembic_version`.
- `uv run alembic downgrade base`: exit 0. `\dt` lists only `alembic_version`. Then `upgrade head` again.
- `uv run pytest -q --tb=short`: 54 old plus about 23 new tests pass, 0 skipped.
- `uv run mypy`: no errors. `uvx pre-commit run --all-files`: passes.
- CI on the PR: `secrets`, `lint`, `python`, `docker` green.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Can a session exist without a plan?** (a) Yes, `plan_id` nullable. (b) No, every session needs a plan. **Recommend (a).** The onboarding session and the first days run before a weekly plan exists. design-notes says "general training while data is thin".
2. **One session per user per day?** (a) UNIQUE (user_id, scheduled_for). (b) No limit. **Recommend (a).** The overnight job can rerun without making duplicates, like the games import. "One more set" can append items to the same session. Dropping the rule later is a one-line migration.
3. **How sessions store their items.** (a) `item_ids uuid[]`, as the doc says. (b) A `session_items` join table with real FKs. **Recommend (a).** The list is written once and read in order. Integrity matters on answers, and `attempts.item_id` has a real FK. (b) adds a sixth table not in the session row.
4. **Stop an attempt from landing in another user's session.** (a) Composite FK (session_id, user_id) to sessions (id, user_id). (b) Plain FK on session_id and trust the API. **Recommend (a).** It costs one extra unique key and one test. It enforces "user A cannot touch user B's data" in the DB.
5. **Diff size.** About 650 lines, over the 400 guideline. Most is the generated migration and tests, as in 5a and 5b. (a) Accept. (b) Split into two PRs. **Recommend (a).** Cowork accepted the same shape twice. Hand-written code is about 110 lines.

## Risks and things out of scope
- Out of scope: any session builder, mastery update, event logging code or endpoint. Partitioning `attempts` (Stage 2). Waitlist tables (Phase D). Indexes for queries that do not exist yet, such as events by name.
- `item_ids` can point at a deleted item. Items are deleted only with their game, which happens only on user deletion, so the session goes too. Logged as accepted in docs/design-notes.md.
- Deleting an item deletes its attempts (cascade). Same reason: it happens only on user deletion.
- `extract(isodow ...)` and `jsonb_typeof` CHECKs: autogenerate copies the text as written. Tests prove each one.
- `compare_metadata` does not compare server defaults. `test_event_props_default_to_empty` covers the jsonb default.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope matches row 5c, no new dependencies, every table cascades from users, tests first. Size about 650 lines, mostly generated migration and tests, same shape as 5a and 5b: accepted. The composite FK on attempts is a strong choice.

Required changes:
1. `sessions.plan_id`: use `ON DELETE SET NULL`, not `CASCADE`. The planner may replace a week's plan. With CASCADE, deleting the old plan would delete that week's sessions and every attempt in them, which is training history the ML models need. Add `test_deleting_plan_keeps_sessions` (the session stays, `plan_id` becomes NULL).
2. Model class name: call the class `TrainingSession` (table name stays `sessions`). Later repository code will import both the model and SQLAlchemy's `Session`. One name per thing avoids that clash.

Notes (no change needed):
- Accept all five Decisions as recommended.
- `events` needs a user, so pre-signup events (landing page, instant report) are not stored here. PostHog covers those, as docs/architecture-stack-and-costs.md plans. No change now.
- Add one line to docs/schema-v1.md: `events.props` must not hold personal data such as email or names.
