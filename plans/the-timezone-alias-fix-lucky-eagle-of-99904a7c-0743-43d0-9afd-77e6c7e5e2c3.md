# Timezone alias fix

- Status: done (PR #99, CI green)
- Session: D6 follow-up (alias zones)
- Task: store only canonical IANA zone names, so Postgres can read every stored zone
- Branch: `feat/timezone-aliases`, created from main after PR #98 merges
- Date: 2026-11-30

## Context
- D6 part 2b found it. Issues log, 2026-11-30, line "postgres:18 (Debian 13) lacks tzdata-legacy".
- The API accepts 597 names from the `tzdata` package `zones` file. Postgres 18 cannot read 113 of them.
- Those 113 are legacy aliases, for example Asia/Calcutta. Chrome reports that name for India.
- The cue tick drops unreadable zones, so those users get no reminder.
- `tzdata` already ships the alias table: `tzdata/zoneinfo/tzdata.zi`.
- That file has 345 `Z` (zone) lines and 253 `L target alias` lines. Zones plus links equal the `zones` file exactly. Every link target is a zone. Checked locally with tzdata 2026.6.

## Handoff summary
- Stopped at: PR #98 (`feat/web-push-cues`) is open. CI was blocked by GitHub billing. It has not merged.
- Open problem: 113 alias zones get no reminder. `test_postgres_reads_every_zone_the_api_accepts` is a strict xfail.
- Open problem: CI billing. Shrish fixes it and reruns run 46375816870.
- Prerequisite: this plan edits `api/tests/test_push_cues.py` and touches push code. Both exist only on #98. Build starts after #98 merges.
- Next step: this plan. Build on a new branch from main after the merge.

## Goal
- Every value in `users.timezone` is a canonical zone (a `Z` line in `tzdata.zi`).
- The API still accepts all 597 names. It stores and returns the canonical one.
- Existing rows and the column default become canonical.
- The strict xfail becomes a normal passing test.

## Every code path that writes users.timezone
1. `PUT /training-settings`: `api/src/premove/profile/training_settings.py:122`. Value comes from `TrainingSettingsBody.timezone`, validated by `check_timezone`.
2. Sign-in user insert: `api/src/premove/auth/oauth.py:156`. Inserts no timezone, so the column default `'UTC'` applies.
3. Column default: migration `3d6f8f3388e2_schema_v1_accounts.py` sets `server_default="UTC"`. Model `api/src/premove/db/models.py:69` matches.
4. Tests only: `add_user` helpers in DB tests write raw SQL, for example `Mars/Olympus`. Not production.
- No other writer. Grep of `api/src` and `workers/src` for `timezone=`, `.timezone` and `insert(User)` found only these. Guest code has no timezone.
- `UTC` is itself an alias of `Etc/UTC`. So path 2 needs the default changed, or it would store an alias.

## Steps (in order, with file paths)
1. After #98 merges: `git switch main`, `git pull`, `git switch -c feat/timezone-aliases`.
2. Tests first (see Tests). Run them and see them fail.
3. `api/src/premove/profile/training_settings.py`:
   - Add `zone_links() -> dict[str, str]`, cached. It reads `tzdata.zi` with `importlib.resources.files("tzdata")` and maps each `L` alias to its target.
   - `check_timezone` keeps the unknown-name check. It then returns `zone_links().get(name, name)`.
   - Docstrings say why: Postgres 18 images lack the legacy aliases.
   - `AfterValidator` returns the canonical name. So PUT stores it and returns it. GET also returns it.
4. `api/src/premove/db/models.py:69`: `server_default="Etc/UTC"`.
5. New Alembic migration `api/migrations/versions/<rev>_canonical_timezones.py`, down revision = current head.
   - Upgrade: alter `users.timezone` server default to `Etc/UTC`.
   - Upgrade: read `tzdata.zi` links with a small local parser (about 8 lines). Do not import app code, so the migration stays fixed if the app changes.
   - Upgrade: one `UPDATE users SET timezone = m.target FROM unnest(:aliases, :targets) AS m(alias, target) WHERE users.timezone = m.alias`.
   - Downgrade: restore server default `UTC`. Leave rows as they are. The old names are lost, and canonical names work on the old code.
   - Strip CR and run `ruff format` (Alembic lessons).
6. `api/tests/test_push_cues.py`: remove the xfail marker. Check the names the API stores: `sorted({check_timezone(n) for n in known_timezones()})`.
7. Run the checks under "Done means".
8. Docs (see Docs).
9. Commit, push `feat/timezone-aliases`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- `api/src/premove/profile/training_settings.py` (about 25 lines)
- `api/src/premove/db/models.py` (1 line)
- `api/migrations/versions/<rev>_canonical_timezones.py` (new, about 55 lines)
- `api/tests/test_push_cues.py` (about 5 lines)
- `api/tests/test_training_settings.py` (new tests, about 60 lines). Use the existing training settings test file if its name differs.
- `docs/process/issues-log.md`, `docs/reference/glossary.md`, `HANDOFF.md`
- Estimate: about 90 lines of code, about 70 of tests, about 15 of docs. Well under 400.

## Tests (written first)
- Unit, no DB, in `api/tests/test_training_settings.py`:
  - `Asia/Calcutta` maps to `Asia/Kolkata`. `US/Eastern` maps to `America/New_York`. `UTC` maps to `Etc/UTC`.
  - A canonical name such as `Europe/Berlin` comes back unchanged.
  - `localtime` and `Mars/Olympus` still raise `ValueError`.
  - Every link target is in `known_timezones()` and is not itself a link (no chains).
  - Link names plus targets cover `known_timezones()` (guards a tzdata format change).
- DB, in the same file:
  - `PUT /training-settings` with `Asia/Calcutta` stores `Asia/Kolkata` in `users` and returns it.
  - A new user insert without a timezone gets `Etc/UTC`.
- DB, `api/tests/test_push_cues.py`: `test_postgres_reads_every_zone_the_api_accepts` passes with no xfail.
- Migration: no automated test. Done means step checks it by hand on the dev database.

## Done means (each check has a command and its expected result)
- Shrish quits the Claude desktop app. `docker compose up -d postgres valkey` runs.
- `cd api && uv run pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp>/pt tests/test_training_settings.py tests/test_push_cues.py`: all pass, 0 xfailed.
- `cd api && uv run pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp>/pt`: all pass, 0 xfailed.
- `uv run mypy src tests` in `api`: no errors. `uv run ruff check` and `ruff format --check`: clean.
- Migration by hand: `alembic downgrade -1`, set one user to `Asia/Calcutta` with psql, `alembic upgrade head`, select it: `Asia/Kolkata`.
- `alembic check`: no pending model changes.
- Regenerate the web API client (route docstrings feed openapi.json). `git diff` on the client: only docstring text, or none.
- CI green on the PR.
- `docker compose stop` at the end.

## Docs (what this change updates)
- Docstrings of `check_timezone` and `zone_links`.
- `docs/process/issues-log.md`: mark the 2026-11-30 alias line resolved, with the PR.
- `docs/reference/glossary.md`: add "canonical zone": a `Z` zone in `tzdata.zi`, the only form stored.
- `HANDOFF.md` through /handoff.

## Decisions for Shrish
1. Which aliases to map.
   - A (recommended): map all 253 links to their target zone. One rule from tzdata data. Every stored name is a real zone, which every Postgres image ships.
   - B: map only the 113 names Postgres 18 lacks. Keeps names like `Europe/Oslo`. But the list depends on the Postgres image, so it can break on an image update.
   - Cost of A: a user in Oslo sees `Europe/Berlin` in the setup zone list. The clock rules are equal since 1970, so cue times do not change.
2. Column default.
   - Recommended: change it to `Etc/UTC`. Then "every stored zone is canonical" holds with no exception.
   - Alternative: keep `UTC` and exempt it. Postgres reads `UTC`, but the rule gains an exception.

## Risks and things out of scope
- The web setup form keeps sending the browser name. The API maps it. Web code needs no change: `timezoneOptions` already adds the stored value to the list.
- A future tzdata may add links. New aliases map at once in the API. Old rows with a newly linked name stay readable, and the push cue test would catch a gap.
- The downgrade cannot restore the old alias names. Acceptable: they mean the same zone.
- Out of scope: installing tzdata-legacy in the Postgres image. The cue tick filter for unreadable zones stays as a guard.
- Out of scope: CI billing.

## New dependencies, services or top-level folders
- None. `tzdata` is already an API dependency (`api/pyproject.toml`, `tzdata>=2026.5`).

## Review (Cowork, 2026-11-30)

Verdict: approve. No required changes. Checklist items 1 to 11 pass. Size is about 175 lines including tests and docs, well under 400. No new dependency.

Checked by Cowork: `tzdata.zi` holds 345 zones and 253 links, no link points at another link, and the sample links match the plan (`Asia/Calcutta` to `Asia/Kolkata`, `US/Eastern` to `America/New_York`, `UTC` to `Etc/UTC`). The writer list is complete: the only production writes are `PUT /training-settings` and the sign-in insert through the column default. The plan correctly notes that `UTC` is itself an alias, so the default must change.

### Decisions for Shrish
1. Map all 253 links (option A): agree. One rule from one data file, no dependency on which Postgres image runs. Known cost, confirmed in the data: `Europe/Oslo` is a link to `Europe/Berlin`, so an Oslo user sees Berlin in the setup form. The clock rules are the same since 1970, so cue times are right. Log it as a cosmetic issue.
2. Column default `Etc/UTC`: agree. It keeps the rule free of exceptions.

### Notes (no change needed)
- A user who picks `Asia/Calcutta` from the browser's list may see both `Asia/Calcutta` and `Asia/Kolkata` in the dropdown after saving, because `timezoneOptions` adds the stored value. Cosmetic. Add one line to the issues log. A later web change can hide aliases.
- The migration parses `tzdata.zi` itself so it stays fixed if the app code changes. Keep it that way.
- Run the manual migration check from "Done means" and paste the select result into the PR.
- Build only after #98 merges, because this branch edits `test_push_cues.py`, which exists only on #98.
