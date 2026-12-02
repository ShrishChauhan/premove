# D7: Transfer check v1 and Monday recap

- Status: draft
- Session: D7 PR 1 of 3 (the plan covers the row, this session builds PR 1)
- Task: Transfer check v1, Monday recap job, recap card and push
- Branch: feat/transfer-recap (PR 1). Later: feat/transfer-recap-job (PR 2), feat/transfer-recap-web (PR 3), each from main after the previous merge
- Date: 2026-12-02

## Context
- The coach loop has Diagnose, Propose, Agree and Train. Measure and Review are missing (coach-and-scale-design.md section 2).
- The focus check-in (#120 to #122) stores every agreed focus in `user_focus`. Old rows stay as history for this check.
- phase-d-decisions.md "Transfer check v1 and Monday recap": compare the focus miss rate in real games before and after training. Use `rate` and `MIN_SAMPLE`. Show a change only above the noise floor and with at least 5 games.
- Done means (D7 row): a golden recap for a fixture user. Noise and sample rules have tests.
- The draft phase-f-decisions.md lists the D7 recap as out until after the soft launch. It also lets Phase D rows run in parallel when they block no Phase F session. See Decision 5.

## Goal
- A pure Python transfer check and recap builder, proven by a golden recap and rule tests (PR 1).
- A Monday job builds each active user's recap once and pushes it (PR 2).
- `GET /recap` and a recap card on the home page (PR 3).

## Size estimate and split
- #120 to #122 ran 421 to 441 source lines each. The whole row is about 950 source lines. Three PRs, each under 400.

| PR | Branch | Content | Source lines (est.) |
|---|---|---|---|
| 1 | feat/transfer-recap | `rate` port, transfer check, recap builder, texts, golden | ~300 |
| 2 | feat/transfer-recap-job | `weekly_recaps` table, store queries, Monday cron, build and push jobs | ~380 |
| 3 | feat/transfer-recap-web | `GET /recap`, client regen, `RecapCard` on home, Playwright | ~290 plus generated client |

## Rules (shared by all three PRs)
- Week: Monday to Sunday in the user's timezone (schema-v1 convention, `plans.week_start` check).
- The recap for week W is built on the Monday after W. It covers the focus row that overlaps W, newest `agreed_at` wins.
- Miss: a move that the kind's item source rule picks. Reuse `_SOURCES` in `api/src/premove/focus/proposal.py:31`. Move it to a public name `SOURCES` so recap code imports no private name.
- Base (denominator), Decision 2: owner moves in analyzed games. For `conversion` the base is chances: moves where the mover's win chance before was at least 70 (`WINNING_MIN`) or 35 to 65. Constants come from `sessions/candidates.py`.
- Miss rate: `rate(misses, base)` from the new Python port. `MIN_SAMPLE = 20` base moves.
- Before window: the newest 20 analyzed games played before the focus `starts_on` (local midnight).
- After window: analyzed games played from `starts_on` up to the end of the earlier of `ends_on` and the week's Sunday.
- Verdict, in this order:
  1. `too_few`: either window has fewer than 5 games, or either rate is not `enough`.
  2. `better`: the after rate is lower by more than `NOISE_PP = 3` percentage points.
  3. `worse`: higher by more than 3 points.
  4. `flat`: anything else. Exactly 3 points is `flat`.
- `NOISE_PP = 3` is the pass bar fixed before the C6 noise run (ADR 0012 follow-up). Decision 3.
- Process metric: completed sessions in the week (`status = 'completed'`, `guest_upload_id IS NULL`) against `weekly_target`.
- Texts are templates. No LLM. They name moves, not the person, as in `focus/templates.py`. Examples:
  - "You trained 4 of 5 planned days."
  - "Conversion misses: 18% of chances before, 9% after, over 7 games."
  - "Too few games to judge conversion yet: 3 of 5."
  - "No clear change in conversion yet."
- "A flat measure changes the method" stays out of D7. The recap only reports.

## Steps for PR 1 (this session, in order)
1. `git switch main && git pull`, then `git switch -c feat/transfer-recap`.
2. Tests first: `packages/chess-core-py/tests/test_report_rates.py`. Mirror `packages/chess-core/src/report-rates.test.ts` cases (19 not enough, 20 enough with share, 0 of 20).
3. `packages/chess-core-py/src/premove_chess/report_rates.py`: `MIN_SAMPLE = 20`, frozen dataclass `Rate(enough, count, total, share)`, `rate(count, total)`. Export from `__init__.py`. Update the README line 36 note.
4. Rename `_SOURCES` to `SOURCES` in `api/src/premove/focus/proposal.py`. No behavior change.
5. Tests first: `api/tests/test_transfer.py`. Build moves with `api/tests/session_builders.py` (`row`, `conversion_rows`). Cases:
   - 4 games after gives `too_few`. 5 games gives a verdict.
   - 19 base moves gives `too_few`. 20 gives a verdict.
   - A drop of 3.0 points gives `flat`. 3.1 gives `better`. A rise of 3.1 gives `worse`.
   - Conversion counts only chances in the base. Other kinds count all owner moves.
   - A move in two kinds counts once per kind.
6. `api/src/premove/recap/__init__.py` and `api/src/premove/recap/transfer.py`:
   - `Window(games: int, moves: tuple[MoveRow, ...])`.
   - `Transfer(focus, before: Rate, after: Rate, games_before, games_after, verdict)`.
   - `check_transfer(focus: Focus, before: Window, after: Window) -> Transfer`. Pure. Uses `SOURCES` for misses. Uses the `candidates.py` thresholds and `premove_chess.win_chance` for the conversion base.
7. Tests first: `api/tests/test_recap.py` with the golden. Fixtures `api/tests/fixtures/recap/fixture_user_input.json` and `expected_recap.json`. One case per verdict on the text, plus the no-focus week and the zero-session week.
8. `api/src/premove/recap/build.py`: `RecapInput(week_start, weekly_target, sessions_completed, focus: FocusWeek | None, before, after)` and `Recap(week_start, sessions_completed, weekly_target, transfer: Transfer | None, lines: tuple[str, str])`. `build_recap(input) -> Recap`. Asserts `week_start` is a Monday.
9. `api/src/premove/recap/texts.py`: the two line templates. Percent rounding: whole percent.
10. Run the checks in "Done means". Update docs.
11. Push `feat/transfer-recap`, open the PR, confirm CI is green, run /handoff.

## Steps for PR 2 (later session, summary)
- Migration `weekly_recaps`: `user_id` FK cascade, `week_start` date with a Monday check, `sessions_completed`, `weekly_target`, `focus` nullable, `verdict` nullable, `lines text[]`, `created_at`. Unique `(user_id, week_start)`. Add to `api/tests/test_migrations.py`.
- `api/src/premove/recap/store.py`: `window_moves(conn, user_id, start, end, limit)` as a ranged variant of `sessions/store.py:230 recent_moves`, sharing its owner-move filter. `week_focus`, `week_sessions`, `load_input`, `save_recap` with `INSERT ... ON CONFLICT DO NOTHING RETURNING`. The insert is the claim: only the inserting job pushes.
- `jobs/names.py`: `RECAP_TICK`, `BUILD_RECAP`. `workers/.../tasks.py`: `RECAP_TICK_CRON = "5 * * * *"`. Due: local day is Monday, local time at or after 08:00, no row for last week, active user (`ACTIVE_DAYS` rule from `push/cues.py`). Fan out one `build_recap(user_id, week_start)` per user.
- Push payload `{"title": "Premove", "body": <line 2>, "url": "/"}`. The service worker needs no change. Reuse `WebPusher.send` and delete on `gone`.
- Tests: store tests against Postgres, a second run inserts nothing and sends nothing, a Sunday tick does nothing, unreadable timezones are skipped.

## Steps for PR 3 (later session, summary)
- `api/src/premove/recap/router.py`: `GET /recap` returns the newest recap with `week_start` in the last 7 days, or `due: false` with no recap. Auth required. Register in `main.py`. Regenerate the client (docs/how-to/regenerate-the-api-client.md).
- `web/lib/recap/api.ts` (`getRecap`, pattern of `web/lib/focus/api.ts`). `web/app/recap-card.tsx` (`RecapCard`, pattern of `focus-link.tsx`, `h-6` placeholder). Place it above `FocusLink` in `web/app/page.tsx`.
- Tests: `web/lib/recap/api.test.ts`, `web/app/recap-card.test.tsx`, `web/e2e/recap.spec.ts`, API router tests.

## Files to create or change (PR 1)
- Create `packages/chess-core-py/src/premove_chess/report_rates.py`, `packages/chess-core-py/tests/test_report_rates.py`.
- Change `packages/chess-core-py/src/premove_chess/__init__.py`, `packages/chess-core-py/README.md`.
- Change `api/src/premove/focus/proposal.py` (rename only) and its test imports if any.
- Create `api/src/premove/recap/__init__.py`, `transfer.py`, `build.py`, `texts.py`.
- Create `api/tests/test_transfer.py`, `api/tests/test_recap.py`, `api/tests/fixtures/recap/fixture_user_input.json`, `expected_recap.json`.
- Docs: `ARCHITECTURE.md` (recap row), `docs/product/phase-d-decisions.md` (D7 split and rules, PR 1 done line), `docs/reference/glossary.md` (transfer check, chance).

## Tests (written first for chess logic)
- `test_report_rates.py`: the three rate cases.
- `test_transfer.py`: games floor, sample floor, noise edges at 3.0 and 3.1, conversion base, double-kind moves.
- `test_recap.py`: the golden recap matches `expected_recap.json`. Week start must be a Monday. No focus gives one process line and a "no focus" line.
- Every fixture move is legal chess (same check as `test_session_compose.py:265`).

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short -p no:cacheprovider packages/chess-core-py/tests`: all pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_transfer.py api/tests/test_recap.py api/tests/test_focus_proposal.py api/tests/test_session_compose.py`: all pass. Run from the repo root.
- `uv run ruff check . && uv run ruff format --check .`: clean.
- `uv run mypy api/src packages/chess-core-py/src`: no errors.
- PR 1 CI green: python, web, e2e, docker, lint, secrets.

## Docs (what this change updates)
- Docstrings on `check_transfer`, `build_recap`, `rate`.
- ARCHITECTURE.md row for `api/src/premove/recap/`.
- phase-d-decisions.md: D7 split table, the rules above, a PR 1 done line.
- glossary.md: "transfer check", "chance" (conversion base).

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split. Option A: three PRs as in the table. Option B: two PRs (logic plus job, then web). Recommend A. Each PR stays under 400 source lines, and PR 1 is pure logic you can review alone.
2. Miss rate base. Option A: conversion counts chances (winning or level positions), other kinds count all owner moves. Option B: all owner moves for every kind. Recommend A. Few moves are conversion chances, so B dilutes the rate and hides real change.
3. Noise floor. Option A: a fixed 3 point bar plus 20 base moves and 5 games on each side. Option B: a per-user gap measured by two engine runs. Recommend A. It is the bar fixed before the C6 run. B needs a second analysis per user, which the browser cannot afford.
4. Push time. Option A: Monday 08:00 local, own hourly job. Option B: Monday at the user's cue time, inside the cue tick. Recommend A. B sends two notifications at once or changes the reminder code, which D6 tests cover.
5. Phase F cut line. The draft phase-f doc puts the D7 recap after the soft launch. Option A: build D7 now, since no Phase F session has started. Option B: pause D7 and start Phase F. Recommend A only if Phase F waits on design input anyway. Otherwise B.

## Risks and things out of scope
- Engine noise: two runs disagree on 1 label in 5. The 3 point bar and the 20 move floor limit false "better" lines. Judge on rates, never single moves.
- Few games: a casual user may stay `too_few` for weeks. The text says so plainly. No fake progress.
- Before window overlap: a user who changes focus mid-week has two rows. The newest overlapping row wins. Its before window may include earlier training weeks. Accepted for v1.
- Out of scope: changing the item mix on a flat measure, monthly before and after positions, milestones, LLM wording, styling (Phase F), D8.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. `api/src/premove/recap/` is a package inside the API, not a top-level folder.

## Review (Cowork, 2026-12-02)

Verdict: sound plan, but defer it. Decision 5: Option B. Start Phase F now. Apply the required changes below when D7 resumes after the soft launch.

### Why defer
- The transfer check measures real games over weeks. Before launch there are no users, so D7 shows nothing. The soft launch is what produces its data.
- The Phase F scope already put concept cards and the focus check-in after launch, and both got built. The cut line has slipped twice. Hold it now.
- F5, F6 and F7 need no design input. They can run while the design pass (F1) finishes in Claude Design.

### Decisions 1 to 4
- Agreed as recommended: three PRs, chances as the conversion base, Monday 08:00 local in its own job.
- Decision 3 needs the change in required change 2.

### Required changes when D7 resumes
1. Regression to the mean. The focus is proposed because its kind was high in the newest 20 games, and the before window is those same games. The after rate will fall on average even with no training, so the check is biased toward "better". Fix: compute the same before and after change for the other three kinds as a control. "better" needs the focus kind to improve by more than the control change plus the noise bar. Add a golden case where every kind improves equally and the verdict is "flat".
2. A fixed 3 point bar is noise at small samples. At 20 base moves, one move is 5 points. Keep the 3 point minimum effect, and also require a two-proportion z test with |z| of at least 1.64 (one sided 5 percent). Pure Python, no dependency. Test both edges.
3. Wording never claims cause. Use "since your focus started", never "because you trained".
4. `build_recap` raises on a non-Monday `week_start`. No assert (python -O strips asserts, as in #121).
5. The TypeScript and Python `rate` ports must agree. Run both against one shared JSON case file.
