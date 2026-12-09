# Issues Log
Claude Code appends issues raised in a session at /handoff. Cowork reviews them and sets the status.
Format: `date | session | issue | status (open, answered, fixed, wontfix, closed, carried: <phase>) | note`
## Open
2026-10-22 | Session D1 | PR sizes 860, 688, 572 lines without the generated client. Part 1 includes the plan file (about 150) | open | Tests and docs are about half. Cowork: accept or ask for a split
2026-10-22 | Session D1 | Uvicorn's access log writes the callback URL with the OAuth code | fixed | F5 PR #124: `premove.access_log.StripQueryFilter` drops query strings. Cloudflare logs keep full URLs. Note in F9
2026-10-22 | Session D1 | The log hygiene test skips the test client's own request line, which logs the URL it sent | answered | That line is the test harness, not the API. Noted in PR #39
2026-10-22 | Session D1 | Guest upload answers 411 or 413 before the auth check | answered | A large unauthenticated body gets 413, not 401. It reveals nothing
2026-10-22 | Session D1 | Playwright reuses a running local API, which points at real Lichess, so sign-in.spec fails | answered | web/README.md says to stop the local API first. CI starts fresh servers
2026-10-22 | Session D1 | The e2e run leaves a fakeuser row in the dev database | open | Same as other specs that use the dev database. A separate e2e database could come later
2026-10-22 | Session D1 | Added a cancelled-consent e2e spec and a 500-from-API case in getMe tests | answered | Not in the plan. Small, covers the ?signin=failed screen
2026-10-22 | Session D1 | Real Lichess sign-in check (review note, plan step 29) | answered | Shrish signed in and out on lichess.org. No app registration needed
2026-10-22 | Session C7a | Phone run for line searches on Lichess moves not done (Cowork review change 3) | open | Steps in PR #30 body. Fill the phone table in ADR 0012, follow-up C7a
2026-10-22 | Session C7a | The partial report shows Lichess moves without lines, because line searches run last | open | By design (review change 1). Partial criticality rates can say not enough data where the full report has them
2026-10-22 | Session C7a | Laptop partial report took 9.9 s with lines against 5.1 s without | open | 2.5 s is the cold engine load of the first run. The rest looks like laptop noise. The phone run checks it
2026-10-22 | Session C7a | Size: part 1 about 530 added lines (docs and ADR about 110), part 2 408 | open | Split by Decision 2 A. Tests and TSDoc make up much of it. Cowork: accept or ask for a split
2026-10-22 | Session C7a | The eslint-web pre-commit hook lints all of web/, untracked files too. Untracked part 2 files blocked the part 1 commit | answered | Fixed the TSDoc in those files first. The first run of the hook takes about 3 minutes
2026-10-22 | Session C7a | Next.js adds a route announcer with role alert. getByRole("alert") matched 2 elements | answered | The error paragraph has data-testid report-error. Not in the plan
2026-10-22 | Session C7a | Cache Components failed the build: /report read searchParams outside Suspense | answered | The page reads searchParams in a child inside Suspense, as /status does
2026-10-22 | Session C7a | The lab's criticality and noise checks now compare engine-move lines only | answered | Lichess moves gain lines in C7a. The C5 and C6 checks keep their meaning. Not in the plan
2026-10-22 | Session C6a | Source and unit tests are about 780 lines, over the 550 line limit of decision 5 A | open | Split by 5 A: PR #27 (cards, leak, buildReport) and stacked PR #28 (golden). Much of the size is TSDoc and Prettier wrapping
2026-10-22 | Session C6a | PR #28 is stacked on #27. Squash merge of #27 leaves #28 with old commits | open | After #27 merges, merge main into `feat/report-golden` (no force-push). The diff then shows only the golden files
2026-10-22 | Session C6a | The biggest-leak card and candidates[0] repeat the same leak, with its position, in the JSON | open | Kept for a simple UI read. C8 can drop one copy
2026-10-22 | Session C6 | Diff is 626 added lines, about 516 without the plan file, over the 400 guideline | open | Code about 175, tests 105, lab 140, docs and ADR about 95. The lab mode is in its own commit. Cowork: accept or ask for a split
2026-10-22 | Session C6 | Two full runs differ by 4.5 points on `german11` rushed critical (20 to 26 positions) | open | Hash noise makes reports differ between runs. C6a cards should treat small samples with care. Clearing the hash per move is an option with an unknown time cost
2026-10-22 | Session C5b | Diff is 445 added lines, over the 400 guideline | open | The plan file is 140 of them. Code, tests and fixtures are about 230. Cowork: accept or ask for a split
2026-10-22 | Session C5b | Plan listed a `docs/README.md` change for the new how-to. Not made | answered | `docs/README.md` links the how-to folder, not single guides
2026-10-22 | Session C5 | Lichess adds no increment on each side's first move, and stores the initial clock as 30003 cs | answered | timeSpentCs leaves the increment out on plies 0 and 1 and floors at 0. Not in the plan text
2026-10-22 | Session C5 | New file `packages/chess-core/src/test-fixtures.ts` (test helper), not named in the plan | answered | Cowork (C5b review): fine as a test-only helper. Only test files import it
2026-10-22 | Session C5 | Web Vitest failed once while the 12-minute lab run used the CPU, then passed 35 of 35 | answered | Cowork (C5b review): run unit tests after bench runs, not during
2026-10-21 | Session C2 | CI lint failed on main after C1: parallel Vale runs overwrote the binary (Text file busy) | fixed | `require_serial: true` on the vale hook. Not in the C2 plan, needed for green CI
2026-10-21 | Session C2 | Diff is about 600 hand-written code lines plus 140 test lines, over the 350 estimate | open | Review change 1 (Playwright bench) and the bench fixes after two lost runs added most of it. Spike code, replaced in C3 and C4
2026-10-21 | Session C2 | `next dev` writes `web/AGENTS.md` on each start | open | Added to `.gitignore`, not in the plan. Cowork to confirm
2026-10-21 | Session C2 | The first two bench runs lost their numbers: a hung full-build worker, then a failed memory sample | fixed | Engine waits time out after 120 s. The spec writes its JSON even when a step fails
2026-10-21 | Session C2 | Chrome DevTools CPU throttle barely slows Web Workers (12 to 31 % at 4x) | answered | The phone run replaced the throttle estimate in ADR 0011
2026-10-21 | Session C2 | Lichess returns 404 to the default curl user agent | answered | Browsers are fine. Scripts must send a user agent. Recorded in ADR 0011
2026-10-21 | Session C2 | Quality check compares 50 positions with lite depth 18, not a stronger engine | open | Good enough to rank limits. C5 hand-checks tag values on fixtures
2026-10-20 | Session 4 | Local Postgres uses the placeholder user and password from .env.example | open | Reminder for Shrish: before production, write real values for every .env.example variable into .env in one run. Unique Postgres credentials, a Valkey password (Phase F). Add a startup check that rejects placeholder values in production (Phase F). F5 PR #124 adds it and `python -m premove.config_check`. Real values remain (F11)
2026-10-22 | Session D1 | Sign-in settings are local values in .env.example (Cowork review change 5) | open | Before production: `COOKIE_SECURE=true`, real `APP_URL`, real `LICHESS_CLIENT_ID`. Consider the `__Host-` cookie prefix (Phase F). F5 PR #124: `__Host-` names when Secure. `config_check` enforces the settings. Real values remain (F11)
2026-10-20 | Session 2 | /docs, /redoc, /openapi.json are public | fixed | F5 PR #125 caches the `/healthz` check for 5 s per process. F5 PR #124 hides them when `APP_ENV=production`. `/healthz` cache follows in F5 PR 2. Hide or protect in Phase F deploy hardening (moved from Session 7, Oct 21). Web `/status` joins this list (Session 6b). `/healthz` also opens a new Postgres connection per request, so a flood can use up connections. Phase F: cache the Postgres check for a few seconds or rate-limit the route (Cowork scaling review, Oct 21)
2026-10-20 | Session 2 | Starlette warns TestClient wants httpx2 instead of httpx | open | Keep httpx. Revisit when Starlette drops httpx support
2026-10-20 | Session 5b | `eval_cache` rows with source `stockfish` will come from browsers, and a client could send a false eval | open | The session that writes to `eval_cache` must validate or limit browser evals. The schema cannot
2026-10-21 | Session 7 | `npm ci` reports 9 high severity audit findings | open | Not fixed here. Dependabot security updates should open PRs once alerts are on. Review `npm audit` if they do not
2026-10-21 | Session 7 | npm skips the `unrs-resolver` postinstall script (not in allowScripts) | open | Lint, build and tests pass without it. Decide whether to allow it with `npm approve-scripts`
2026-10-21 | Session 7 | `npm ci` took 7 minutes in a fresh clone under the Windows Temp folder on C: | answered | Likely antivirus scanning Temp. Not a README problem. The fresh-clone test still passed
2026-10-21 | Session 7 | Fresh-clone test ran in Git Bash. Claude Code blocked PowerShell `cp` outside the repo | open | README claims both shells work. Shrish to run the README steps once in PowerShell
2026-10-21 | Cowork (scaling review) | No rule against queries that scan a whole table | open | Phase D, first session with real queries: add to docs/process/review-checklist.md. Every query on a large table uses an index. No `ORDER BY random()`, no `COUNT(*)` on large tables, keyset paging instead of `OFFSET`. Check new queries with `EXPLAIN`
2026-10-21 | Cowork (scaling review) | Game import will write about 4,000 `move_analysis` rows per user | open | Phase D importer: insert in bulk (one multi-row insert or COPY per game batch), not one row per statement
2026-10-21 | Cowork (scaling review) | No database connection pool size is set | fixed | F5 PR #125: `engine_options` sets 5 + 5. Budget in docs/reference/connection-budget.md (45 of 100). Earlier note: Phase D, first session that adds a SQLAlchemy engine: set pool size and max overflow on purpose. API processes plus worker processes, times pool size, must stay under Postgres `max_connections` (100 default). Write the budget in docs/reference/
2026-10-21 | Cowork (scaling review) | The API container runs one uvicorn process, so it uses one CPU core | open | F5 PR #125: `api/Dockerfile` reads `WEB_CONCURRENCY` (default 1). F8 sets 2 and measures. Phase F: run one process per core on the Oracle VM and measure. Recheck the connection budget after the change
2026-10-21 | Cowork (scaling review) | No load test or performance baseline | open | Phase F, before launch: one load test from a separate machine against the deployed API. Record p95 latency and requests per second, and which resource fills first (CPU, network, database)
2026-10-21 | Session C1 | Vale reports 449 warnings in existing docs (277 semicolons, 116 sentence length, 22 contractions, 18 terms, 12 banned words, 4 phrasal verbs) | answered | C9 fixes them and switches Vale rules to errors. Cowork confirmed the list: "set up" stays flagged. Use "install" or "configure"
2026-10-21 | Session C1 | `packages/api-client` has TSDoc, but no ESLint checks it. ESLint runs only in `web/` | fixed | C3: `packages/eslint.config.mjs` checks both packages in pre-commit and CI
2026-10-21 | Session C1 | First CI run failed: Prettier checks Markdown in `web/`, and `web/README.md` was unformatted | fixed | Ran Prettier on it. The pre-commit hooks do not run Prettier
2026-10-21 | Session C1 | The `eslint-web` pre-commit hook needs `node_modules`. A clone without `npm ci` fails the hook on web commits | closed | Cowork: the `npm ci` note in getting-started is enough
2026-10-21 | Session C1 | ESLint PR #14 (ESLint 10) stays open | open | Shrish closes it after this PR merges. Command in HANDOFF.md
2026-10-21 | Session C3 | Lichess redirects anonymous single-game PGN exports (`/game/export/{id}`) to signup after one request | answered | Use `POST /api/games/export/_ids` for several games at once. The fixtures README has the command
2026-10-21 | Session C3 | Diff is about 590 hand-written lines (230 source, 206 tests), over the 400 guideline. Tests and fixture checks make up the extra | open | Cowork: accept or ask for a split
2026-10-22 | Shrish (C6a) | Openings are not a self-rating area, because analysis starts at the middlegame | open | Later idea: the eval at the first middlegame position as "how you leave the opening" (no extra engine time), plus an Openings answer. Decide later
2026-10-22 | Shrish (design) | Idea: the style card names a famous player whose style the user's data resembles (like Wrapped's listening personality) | open | Must rest on the user's tags and show the sample. Research in docs/product/design-brief.md section 8: unnamed archetypes are lowest risk. Decide in C8 or later
2026-10-22 | Shrish (design) | Define the sandbox: what a visitor can do after the report, without a tour | open | Decide in the design session or Phase D planning
2026-12-06 | F8 | Oracle may reclaim an idle Always Free VM: CPU, network and memory all low for 7 days. A1 checks memory too. Shared buffers count only once touched | open | F8b runbook: check the instance's utilisation in the Oracle console after week one. No keep-alive load
2026-12-06 | F8 | The A1 limit of 2 OCPU and 12 GB since June 2026 has no source. Oracle's Always Free page answered 404 | open | Marked unverified in phase-f-decisions.md. F8b checks the console limit before sizing
2026-12-06 | F8 | The fonts preflight failed in CI: bare fonts.googleapis.com and fonts.gstatic.com answer 404, so curl -f failed | fixed | 0169f98: any HTTP answer passes. Only a network failure stops the deploy
2026-12-06 | F8 | pre-commit check-yaml rejects the Compose `!reset` tag | answered | check-yaml skips compose.prod.yaml. CI checks it with docker compose config. Not in the plan
2026-12-06 | F8 | rollback.sh defaults to the newest entry with a different commit, not the second-last entry. The fonts preflight runs only before a build | open | Cowork: confirm both plan changes
2026-12-06 | F8 | Alembic prints nothing in the deploy, since pyproject.toml has no logging config. Only the exit code shows success | fixed | deploy.sh runs `alembic current` after the upgrade, which prints the revision
2026-12-06 | F8 | The diff is about 500 lines with the plan file (about 150), over the 400 estimate | open | Cowork: accept or ask for a split

## Closed
2026-10-22 | Session C6a | Golden user `thibault` has 1,222 Lichess-eval moves and 180 engine moves. Only engine moves get a criticality | fixed | Sharp area (10) and rushed critical (10) say "not enough data" in the golden. Real reports with Lichess evals will often lack these rates. Cowork: decide if C7 should ignore Lichess evals for criticality. C7a: line searches on Lichess-eval moves (ADR 0012, follow-up C7a)
2026-10-22 | Cowork (C6a review) | Users who analyze their games on Lichess have few engine moves, so criticality rates (sharp area, rushed critical) often say not enough data | fixed | Option: run only the 10,000 node shallow search (MultiPV 2) on Lichess-eval moves to get their lines. Decide in C7 or a small pool session, with a phone time check. C7a adopted it. Laptop: total 53.5 s against 19.5 s for thibault. Phone run pending
2026-10-22 | Session C5 | Criticality from 10,000 node lines fails the 90 % bar: critical precision 88.6 %, recall 84.2 %. Flexible is noisier | fixed | ADR 0012 follow-up C5. C6 picks a fix with a time measurement before a card uses criticality or slow-flexible. Cowork (C5b review): cards show rates (for example "you rush 20 % of critical moves"), not single labels. C6 judges the shallow-line error on the rate a card shows. Shallow lines found 132 critical moves against 139 in the full run. C6 result (ADR 0012, follow-up C6): all six card rates pass the bar on `thibault` and `german11`. The report keeps two-pass lines
2026-10-22 | Session C5 | The criticality check does not separate hash noise from depth. The one-pass and two-pass runs had different hash states | fixed | Cowork (C5b review): C6 first measures a noise floor with two one-pass runs on the same moves, before it picks a criticality fix. C6 measured it: two full runs agree on about 79 % of labels, so most of the C5 gap is hash noise
2026-10-22 | Session C5 | Win chance treats every mate as 100 or 0, so mate in 3 to +9 grades as a 3.5 point drop (good) | fixed | Fine for v1 (Cowork review). C6: the biggest-leak card must never show a missed mate as a small error without a check. C6: `moveFacts` tags `missedMate` and grades it at least mistake
2026-10-21 | Session 6b | `web/public` did not exist, so the Dockerfile COPY would fail | closed | Cowork: keep. `public/` is the Next.js static folder and the Dockerfile copies it
2026-10-21 | Session 6b | Separate deps stage in web/Dockerfile broke the build. npm installs some packages under `web/node_modules` | closed | One build stage: manifests and `npm ci` first, then sources
2026-10-21 | Session 6b | Next.js warns `next start` does not support standalone output | closed | Standalone only when `NEXT_OUTPUT=standalone`, set in web/Dockerfile
2026-10-20 | Session 6a | shadcn init added `cn` (not in plan) | closed | Shrish: keep. npm view shows repo github.com/shadcn-ui/cn, maintainer shadcn, MIT. It replaces clsx and tailwind-merge
2026-10-20 | Session 6a | shadcn init added `shadcn` as a dependency (not in plan) | closed | Shrish: keep. globals.css imports its tailwind.css theme file
2026-10-20 | Session 6a | shadcn init added `@base-ui/react`, `lucide-react` and `components/ui/button.tsx` | closed | Shrish: removed. No page uses a component yet. Add them back with the first component
2026-10-20 | Session 6a | shadcn init added the Geist font through `next/font/google` | closed | Shrish: keep. The build fetches it, which works in CI
2026-10-20 | Session 6a | Scaffold uses `@tailwindcss/turbopack`, not `@tailwindcss/postcss` as the plan said. No postcss config | closed | Cowork: keep. Same project and license (MIT), Next 16 default, works with OpenNext
2026-10-20 | Session 6a | Scaffold enables `cacheComponents` and `partialPrefetching` in next.config.ts | closed | Cowork: keep. Session 6b /status uses `connection()` inside Suspense for the request-time fetch
2026-10-20 | Session 1 | gitleaks-system hook in v8.30.1 needs `pass_filenames: false` (upstream omits it) | fixed | Set in .pre-commit-config.yaml
2026-10-20 | Session 1 | gitleaks generic-api-key rule flagged the Data row in docs/product/architecture-stack-and-costs.md | fixed | Line reworded, facts unchanged
2026-10-20 | Session 1 | Claude Code added Co-Authored-By trailers to all 5 commits | fixed | Trailers stripped, both branches force-pushed by Shrish
2026-10-20 | Session 1 | HANDOFF.md quoted the phrase that trips generic-api-key, so the commit failed | fixed | Line reworded. Describe flagged phrases, never quote them
2026-10-20 | Session 1 | Amending the root commit failed: it has no .pre-commit-config.yaml | answered | Cowork: acceptable. One-off for the .gitignore-only root commit
2026-10-20 | Session 1 | Write(./.env) deny rule is invalid in Claude Code settings | fixed | Cowork removed it. Edit(./.env) stays
2026-10-20 | Session 1 | Claude Code still injects a Co-Authored-By instruction despite attribution off in settings | answered | Cowork: CLAUDE.md rule holds. Diff review now greps for trailers
2026-10-20 | Session 1 | ruff is not installed in the uv .venv, so uv run ruff fails | answered | Cowork: Session 2 adds ruff, mypy and pytest as dev dependencies
2026-10-20 | Session 2 | Plan was built before Cowork review after plan-mode approve | fixed | pickup.md now has a build gate. CLAUDE.md rule added
2026-10-20 | Session 2 | fastapi 0.151 pulls opentelemetry-api transitively | answered | Cowork: fine. Apache-2.0, unused by our code
2026-10-20 | Session 2 | ruff sorted `premove` as third-party, so imports moved | fixed | Added `src = ["api/src"]` to [tool.ruff]
2026-10-20 | Session 2 | Routes added to `protected` after include_router never reached the app | fixed | MODULE_ROUTERS list plus test_module_router_route_401_without_token
2026-10-20 | Session 3 | uv add wrote a [tool.uv.sources] line into workers/pyproject.toml that duplicates the root one | answered | Cowork: keep. Harmless, and workers/pyproject.toml describes its own dependency
2026-10-20 | Session 3 | Python write_text on Windows wrote CRLF into pyproject.toml and settings.py | fixed | Converted to LF before commit. Lesson added to CLAUDE.md
2026-10-20 | Session 3 | AsyncKicker is not exported from the taskiq top level | answered | Import it from taskiq.kicker
2026-10-20 | Session 4 | Local .env lacks POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, so plain `docker compose up -d` fails | fixed | Shrish added them (placeholder values kept for local dev)
2026-10-20 | Session 4 | .dockerignore also excludes .github, .claude, setup, tools (not listed in the plan) | answered | Cowork: keep. None are needed in an image
2026-10-20 | Session 5a | Diff is about 640 lines without plan and uv.lock, over the 400 estimate | answered | Cowork: accept. Generated migration and tests make up the excess. Hand-written code is within budget
2026-10-20 | Session 5a | Compose still sees no POSTGRES_* in .env, and Claude Code cannot read .env | answered | New rule: .env is a plain copy of .env.example until production. Shrish re-copies it
2026-10-20 | Session 5a | asyncpg to localhost on Windows takes about 2 s per connection (IPv6 tried first) | fixed | Cowork switched .env.example URLs to 127.0.0.1
2026-10-20 | Session 5a | Alembic pulls Mako (MIT) and MarkupSafe (BSD-3), not named in the plan | answered | Cowork: fine. Alembic needs them. MIT and BSD-3
2026-10-20 | Session 5a | pyproject_async template also wrote a root alembic.ini | fixed | Deleted. Alembic CLI now prints no INFO logs, which is acceptable
2026-10-20 | Session 5b | Diff is about 650 lines without the plan, over the 400 guideline | answered | Decision 4 accepted it. Generated migration (181) and tests (274) make up most of it
2026-10-20 | Session 5b | Plan listed three game CHECK tests. Built as one parametrized test with 3 cases | answered | Cowork: fine. Same coverage, less repetition
2026-10-20 | Session 5c | Diff is about 680 lines without the plan, over the 400 guideline | answered | Decision 5 accepted it. Generated migration (199) and tests (293) make up most of it
2026-10-20 | Session 5c | `sessions.item_ids` has no FK on array elements, so it can point at a deleted item | answered | Cowork: accept. Items die only with the user. The session builder must skip missing items
2026-10-21 | Session C0 | Link check flagged `tools/web-only/` in docs/how-to/add-a-ci-path-rule.md. It is a made-up example folder, not a broken path | answered | Example paths stay in code spans. A lasting link check is decided in C9 (handover)
2026-10-21 | Session C4 | Size rule (Review change 4) fired: about 720 added lines before step 8 (392 tests). The two-pass experiment moved to C4b | answered | Cowork approved C4b before C5. C4b ran on 2026-10-22
2026-10-21 | Session C4 | Lichess now returns 404 to the HeadlessChrome user agent. C2 headless runs were not affected | fixed | `lab-run.spec.ts` sets a Chrome user agent. Real browsers are fine
2026-10-21 | Session C4 | A dev server was already running on 192.168.1.5:3000 (PID 17000), so Playwright could not start its own | answered | The laptop run used it with a temporary config, deleted after. Process left running
2026-10-21 | Session C4 | Another process kept about 2 of 4 laptop cores busy, so the laptop lab-run time (325 s) is not a speed result | open | The phone run decides the budget. Rerun on a quiet laptop if needed
2026-10-21 | Session C4 | The planned `git mv` of lab-bench.spec.ts shows as delete plus add, because the rewrite changed most lines | answered | No action
2026-10-22 | Session C4b | Laptop busy again: a `claude` process used about 0.8 core and Chrome about 0.45 during the run | open | Laptop table is a note. The phone run decides
2026-10-22 | Session C4b | Phone run not done in the build session | answered | Shrish ran it on 2026-10-22. Table in ADR 0011
2026-10-22 | Session C4c | Laptop CPU at about 82 % from a `claude` process during the lab run (149 s partial, 224 s total) | open | Laptop numbers are a note. The phone decides
2026-10-22 | Session C4c | `npm run typecheck --workspaces` fails because `packages/api-client` has no typecheck script | fixed | Session C5 adds the script, and CI typechecks api-client
2026-10-22 | Session C4c | Phone fetch took 9.6 s (3 to 4 s before). The visitor waits about 54 s from Fetch to the partial report | open | Recorded in ADR 0012. The 60 s target counts from Analyze. Cowork decides if the fetch counts
2026-10-22 | Session E0 | The puzzle file has an 11th column, DailyDate (Unix ms, 1,787 rows), missing from the published field list. The header check stopped the first build | fixed | Read as BIGINT. Noted in phase-e-decisions.md
2026-10-22 | Session E0 | DuckDB CSV writer quoted every fixture line holding a #, so early tests passed on quoted fields | fixed | Writer uses COMMENT ''. Build reader sets comment=''. Test checks GameUrl keeps its #
2026-10-22 | Session E0 | uv 0.13 installs every workspace member on a plain uv sync, so the python CI job installs duckdb and mlflow | carried: later | Cowork: accept (uv cache keeps it fast), or limit the python job with --package
2026-10-22 | Session E0 | PR #32 has about 1,000 changed lines without uv.lock (675 in ml/src and ml/tests), over the 400 line guide | closed | Kept as one PR for one approved task. Cowork decides
2026-10-22 | Session E1 | PR #34 has 674 changed lines (theme_eval 260, tests 180, card and docs), over the 400 line guide | closed | Kept as one PR, already split from #33. Cowork decides
2026-10-22 | Session E1 | Rules v1 stay weak on pin (F1 0.44, king pins only) and hangingPiece (F1 0.58, precision 0.41) | closed | Baseline only. E2 LightGBM should beat them. Misses file lists ids for Shrish to inspect
2026-10-22 | Session E1 | DuckDB cannot detect Parquet from a .part suffix | fixed | Use read_parquet() explicitly
2026-10-22 | Session D0 | PR sizes over the 400 line guide: #35 810 (plan 140, lock 12), #36 722, #37 575. Tests are about half | open | Split in three by Decision 1. Cowork: accept or ask for a further split
2026-10-22 | Session D0 | Test helpers live in tests/fixture_data.py, not conftest.py as the plan said | answered | Tests import plain functions. Not in the plan
2026-10-22 | Session D0 | test_fixture_coverage reads case names from a set that names() fills, keyed by name only. Two files with a shared case name would mask a miss | open | No shared names today. Key by file if it happens
2026-10-22 | Session D0 | Added side_to_move(fen) in win_chance.py. TypeScript splits the FEN inline | answered | Small helper, exported. Not in the plan
2026-10-28 | Cowork | compose.yaml services have no memory limits. CLAUDE.md now requires them (dev machine limits) | fixed | D2 added the limits: mem_limit: postgres 512m, valkey 128m, api 512m, worker 512m, web 1g
2026-11-10 | Session E2a | kaggle CLI not installed on the laptop. Upload and launch not run | answered | Shrish installed kaggle 2.2.5. It needs six added: uv tool install --with six. Full run done
2026-11-10 | Session E2a | ml requires Python 3.13. The Kaggle image may run an older Python. kernel.py installs the wheel with --ignore-requires-python | answered | The Kaggle kernel ran Python 3.13.18
2026-11-10 | Session E2a | PR #50 (Kaggle runner) is 433 lines of code and tests. The addendum aimed near 300, stop at 500 | answered | Under the stop line. Reported in the PR
2026-11-10 | Session E2a | Laptop sample time is mostly DuckDB scans: 60 scans of the 330 MB Parquet, about 3 s each | answered | Small next to the full run. Features cost about 1 ms per puzzle with rules
- 2026-11-10 (E4): puzzles.py imports mlflow at top. Jobs for Kaggle must not import it. USER_AGENT moved to premove_ml/__init__.py.
- 2026-11-11 (E4): Kaggle run v2 got b"" from http.client at 1.34 GB of 31 GB. Reader now resumes with Range. Relaunched as v3.
2026-11-12 | Session E2b | PR #56 is 711 lines and #57 is 683, without uv.lock and the CSV. The plan said about 300 and 250 | closed | Tests are about half of each. Cowork: accept or ask for a split
2026-11-12 | Session E2b | Added py.typed to premove_chess. Not in the plan | answered | Strict mypy in ml/ failed on the import without it
2026-11-12 | Session E2b | Kaggle kernel installs wheels with --no-deps, so themes.py importing premove_chess would break the theme job | fixed | kaggle_run builds both wheels. Not rerun on Kaggle
2026-11-12 | Session E2b | Free RAM was 0.8 GB with the desktop app open, 1.28 GB after Shrish closed it | fixed | DuckDB capped at 512 MB with an md5 cutoff. Train peak stayed above the 400 MB alert
2026-11-12 | Session E2b | Parity MLflow run logged commit ea97c34, not 10f1507 | answered | tracking reads HEAD at log time. themes.py is equal in both. Card says so
2026-11-12 | Session E2b | All 100 hand-check rows are blunders of one player in fast games | carried: later | Blunders-first fills the sheet. A wider check needs more users or mistakes too
2026-11-12 | Session E2b | On user positions LightGBM ties the rules (0.57 vs 0.58). Fewer false alarms on quiet rows, 2 of 4 hanging pieces missed | closed | Cowork: which method E8 serves, or both with rules as fallback
2026-11-12 | Session E2b | pin model used all 500 rounds | carried: later | More rounds or the full train split may raise pin above 0.71
2026-11-12 | Session E2b | Claude Code drafts wrong on rows 81 (trappedPiece) and 99 (discoveredAttack) | answered | Shrish set both to none. 2 changes is under the 30 limit
2026-11-12 | Session E2b | hand_check macro F1 over 7 themes counted themes with no positive row as 0 | fixed | Added macro F1 over themes with support, and micro F1
2026-11-12 | Session E2b | Older Vale warnings remain in the theme card (lines 35 to 40) and the phase doc (61, 103, 105) | closed | Sentence length and one semicolon. Not from this session
2026-11-12 | Session E5 | The dump has no second-best line, so the E5 baseline needed a new line search | answered | Plan runs the product line search on 275,000 sampled positions (decision 1)
2026-11-12 | Session E5 | Critical positions get a smaller budget share (0.33) than normal ones (0.40) | carried: Phase D | Cowork: should the time score drop the class and use the model alone
2026-11-12 | Session E5 | LightGBM does not beat the heuristic on middlegame median seconds (4.9 vs 4.8) | carried: later | L1 on log scale. A seconds-scale objective may help if the product scores in seconds
2026-11-12 | Session E5 | PR #58 (989 lines with the plan) and #59 (724) pass the 400 guide | closed | Tests and docs are about half
2026-11-12 | Session E5 | Model card first draft had unchecked phase row counts and a wrong calibration claim | fixed | Corrected from the test report JSON before commit
2026-11-12 | Session E5 | The think-time MLflow run logged HEAD e684853, before the model code commit 7f622eb | closed | Code unchanged after. The card states it
2026-11-12 | Session E5 | Older Vale warnings remain in phase-e-decisions.md (lines 61, 105, 107) | closed | Not from this session
2026-11-12 | Session E6 | Plan base rate 3.0% was wrong. The SQL compared mover with white, dump stores w and b | fixed | The job reads the side from the FEN. Real rate 6.0%
2026-11-12 | Session E6 | best_win tops gain. Win-chance bands show the curve explains only 0.02 AUC | answered | Within-band AUC 0.81 vs 0.83. Card table added
2026-11-12 | Session E6 | No bootstrap interval between lightgbm and lightgbm_noclock (gap 0.0002) | carried: later | Only gaps to rating_clock were planned
2026-11-12 | Session E6 | No-clock model under-predicts under 30 s (4.9% vs 7.1%) | carried: later | Matters only if clock-free risk scores real fast moves
2026-11-12 | Session E6 | The blunder-risk MLflow run logged HEAD d0ffcb3, before the model code commit 8c5d47d | closed | Code unchanged after. The card states it
2026-11-12 | Session E6 | CI mypy checks ml/tests. Local `mypy ml/src` missed a non-exported import | fixed | Run mypy ml/src ml/tests locally
2026-11-12 | Session E6 | PR #60 (814 lines with plan) and #61 (about 670) pass the 400 guide | closed | Tests and docs are about half
2026-11-12 | Session E8 | onnxmltools rejects in-memory L1 boosters (objective `l1`) | fixed | Round-trip through model text gives `regression_l1`
2026-11-12 | Session E8 | onnxmltools 1.16 converts LightGBM to opset 15 at most | carried: later | Fine for onnxruntime 1.31. Recorded in ADR 0014
2026-11-12 | Session E8 | Served theme mix was chosen on the same 100 hand-check rows | carried: later | Card marks it optimistic. A 300-row check confirms
2026-11-12 | Session E8 | Plan said 9 ONNX files. hangingPiece is served by rules, so 8 | answered | Docs state 8
2026-11-12 | Session E8 | rss_bytes returned 0 on Windows without ctypes argtypes | fixed | K32GetProcessMemoryInfo with HANDLE types
2026-11-12 | Session E8 | Diff about 700 lines with uv.lock. Split into #62 code and #63 docs | answered | #63 bases on #62
2026-11-12 | Session E8 | versions.md lists pinned tools only. ONNX libraries are not pinned | answered | Left unchanged
2026-11-12 | Session E8 | Worker cost assumes 2,000 candidates per user per night | carried: Phase F | Laptop timings. Measure on the Oracle VM
2026-11-13 | Session E7 | ACT-Eval repo (hebbarashwin/act_eval) returns 404. chess_annotation repo has no license | answered | Decision 1: method on our CC0 pairs
2026-11-13 | Session E7 | Gemini free tier: 20 requests per model per day (429 body) | answered | Switched to Groq (Shrish)
2026-11-13 | Session E7 | Groq answers 403 to the default urllib user agent | fixed | Client sends premove-coach-eval/1
2026-11-13 | Session E7 | Groq allows 200,000 tokens per model per day. Judge uses about 3,800 per pair | workaround | Test runs in 3 daily chunks with --max-tokens
2026-11-13 | Session E7 | Groq docs table may show Developer plan limits. Headers confirm 1,000 RPD and 8,000 TPM only | carried: Phase F | Budget assumes 200,000 TPD
2026-11-13 | Session E7 | Raw answers wrote SAN as ...Rxd5 or **Rxh6#**, judged false | fixed | clean_san before parsing
2026-11-13 | Session E7 | Judge read win chance changes as eval states and costs as win chances | fixed | Facts reworded, win_chance and cost fields. Prompts revised 3 times on validation
2026-11-13 | Session E7 | Shallow facts engine (10k nodes) and 10x verifier disagree on some best moves and lines | carried: Phase D | Real limit of shallow facts. Card reports it
2026-11-13 | Session E7 | run rewrites the results file with finished pairs only. A failed rerun empties it | carried: Phase D | Cache keeps answers. A full rerun rebuilds it
2026-11-13 | Session E7 | Validation had 9 pairs: dump half rounded down | fixed | SIZES validation is 6 puzzle plus 4 dump
2026-11-22 | Session E7 | Noise test failed 3 of 5 rules: template 9.5%, audit agreement 72%, 13 missed claims | answered | Shrish skipped the $5 run. Card states the failure
2026-11-22 | Session E7 | 57 of 59 template errors are engine-depth types (best_move, move_quality, eval, line) | carried: Phase D | Facts engine depth for the D-phase coach
2026-11-22 | Session E7 | Hand audit marked sentence reasoning, the judge scores extracted claims. 6 of 8 disagreements | carried: Phase D | Claim types for reasoning. Card gives both agreement rates
2026-11-22 | Session E7 | Claim check kept all 350 grounded sentences, so grounded_pre equals grounded_post | answered | Check is lexical. Card explains it
2026-11-22 | Session E7 | Judge missed 12 claims in 5 raw answers, 1 in 5 grounded | carried: later | Gap reported as a lower bound
2026-11-22 | Session E7 | Claude Code told Shrish the noise test had 4 rules. It has 5 (Cowork added missed claims) | fixed | Card says 3 of 5
2026-11-22 | Session E7 | Auto mode denied a combined ls, head and help command on ml/data/coach-eval | workaround | Separate commands and small Python summaries
2026-11-22 | Session E wrap-up | Exit test 2 not run. Free RAM 0.9 GB, under the 3 GB review bar | fixed | Cowork dropped the RAM bar. Exit test 2 passed on Nov 22
2026-11-22 | Session E wrap-up | System32 msvcp140.dll is 14.13 (2019), other runtime files 14.52. LightGBM and onnxruntime crash | fixed | Shrish repaired the Redistributable. msvcp140.dll 14.52. Laptop pytest 320 passed
2026-11-22 | Session E wrap-up | pytest cannot write .pytest_cache (WinError 5, access denied) | open | Warning only. Check folder permissions
2026-11-22 | Session E wrap-up | theme_lgbm score logs no MLflow run | open | The theme card cites the test report file instead
2026-11-22 | Session E wrap-up | phase-e-decisions.md Folder section still names ml/notebooks and run.py per experiment | open | Left as history. ml/README.md layout states the final state
2026-11-22 | Session E wrap-up | Issues log format line gained closed and carried statuses | open | Cowork: confirm the new status values
2026-11-22 | Session E wrap-up 2 | Exit test 2 still not run. Free RAM 1.1 GB, under the 3 GB review bar | fixed | Cowork dropped the RAM bar. Exit test 2 passed on Nov 22
2026-11-22 | Session E wrap-up 2 | pytest cannot write its default temp folder (WinError 5 on pytest-of-Shrish) | open | Workaround: --basetemp in the job tmp dir and -p no:cacheprovider
2026-11-22 | Session E wrap-up 3 | theme_eval --limit in the main checkout overwrote the full validation report | fixed | Restored from a copy. README now says to copy the report first
2026-11-22 | Session E wrap-up 3 | Fresh download is the November snapshot (6,193,530 rows). Cards cite October | open | Expected. README Data snapshot note covers it. F1 matched to two decimals
2026-11-23 | Session D2 part 1 | LimitedBodyRoute refused GET with 411, since a GET has no Content-Length | fixed | It now lets GET and HEAD through. Profile routes were POST only, so no earlier effect
2026-11-23 | Session D2 part 1 | zoneinfo.available_timezones() lists "localtime" on Linux, so CI passed it as a timezone | fixed | Validation reads the tzdata zone list instead, minus Factory
2026-11-23 | Session D2 part 2 | Change is 460 lines without the plan, over the 380 estimate and the 400 rule | open | Cowork: accept or ask for a split. 17 Vitest cases are most of the overrun
2026-11-23 | Session D2 part 2 | Prettier flags ARCHITECTURE.md and phase-d-decisions.md on main too. Vale warns on long sentences there | open | Not from this change. Root docs are not in the web format check
2026-11-23 | Session D3 part 1 | Alembic autogenerate wrote the pgn_key rename as drop plus add, which loses rows | fixed | Hand-written op.alter_column rename. Round trip and test_migrations pass
2026-11-23 | Session D3 part 1 | pre-commit run --all-files skipped new untracked files. Ruff docstring errors showed only at commit | fixed | Added docstrings. Stage new files before the all-files run
2026-11-23 | Session D3 part 1 | Change is 416 lines without the plan, over the 330 estimate and the 400 rule | open | Cowork: accept or ask for a split. About 190 lines are tests
2026-11-23 | Session D3 part 2 | Change is 811 lines without the plan, over the 450 cap. Tests are 423 lines | open | Cowork: accept or ask for a split. sync.py is 293 lines, mostly docstrings
2026-11-23 | Session D3 part 2 | Step 8 live check skipped. The request named a placeholder Lichess username | open | Shrish chose to skip. Second-run test covers new_games == 0. Run live before deploy
2026-11-23 | Session D3 part 2 | Claude desktop app ran with about 970 MB free RAM at the Docker step | fixed | Shrish quit the app. 1.6 GB free, Postgres and Valkey ran, then stopped
2026-11-23 | Session D3 part 2 | LabelScheduleSource.get_schedules() returned [] in the test | fixed | Call startup() first. The scheduler does this itself
2026-11-23 | Session D3 part 2 | uv run pre-commit not found | fixed | Use uvx pre-commit, as getting-started says
2026-11-23 | Session D3 part 3a | chess-core parse.ts and premove_chess.parse_game keep aborted games, so the report counts them | open | Sync now skips them. Fix both ports in a later chess-core session
2026-11-23 | Session D3 part 3a | Alembic autogenerate left out the two new CHECK constraints | fixed | Added op.create_check_constraint by hand. Round trip and model match pass
2026-11-23 | Session D3 part 3a | A savepoint test caught IntegrityError inside begin_nested, so the transaction stayed aborted | fixed | Parametrized the test instead of looping inside one transaction
2026-11-23 | Session D3 part 3a | D3 part 2 live check ran: 100 new games, then 0. No failures. 0 aborted games in 100 | fixed | Closes the part 2 skipped check. The skip rule stays as a guard
2026-11-23 | Session D3 part 3b | A Bash heredoc with nested quotes failed to write the tests | fixed | Wrote the test block to the job tmp dir, as the lesson says
2026-11-23 | Session D3 part 3b | mypy rejects a constant inside Literal for the engine hash | fixed | Kept Literal for the client enum, with one type ignore and a comment
2026-11-23 | Session D3 part 3b | Body models moved to games/schemas.py, with ENGINE_SHA256 | fixed | router.py would pass 250 lines. The plan allowed this split
2026-11-23 | Session D3 part 3b | PR is 655 lines without the generated client, over the 400 guide | open | Tests are 300 of them. Cowork decides at diff review
2026-11-23 | Session D3 part 4 | D3 part 4 re-analyzes games the report already analyzed. Reuse the IndexedDB results later | open | Cowork review change 2. Not fixed in this part
2026-11-23 | Session D3 part 4 | An empty upload made SQLAlchemy insert one row of defaults and fail on game_id | fixed | The route skips the insert when there are no rows. The new route test caught it
2026-11-23 | Session D3 part 4 | test_schema_games.py holds DB schema tests, not Pydantic ones | fixed | The empty-body schema test went into test_games.py instead
2026-11-23 | Session D3 part 4 | Step 12 live check not run. It needs Shrish's interactive Lichess sign-in | open | Steps in HANDOFF.md. Run before merge
2026-11-23 | Session D3 part 4 | PR is 877 lines without the generated client, 478 of them tests. Plan said split step 9 past 550 | open | Step 9 is 55 lines, a split would not help. Cowork decides
2026-11-23 | Session D3 part 4 | API tests failed from api/: settings read .env from the repo root | fixed | Run uv run pytest from the repo root
2026-11-23 | Session D3 part 4 | Live check: most uploads got 422. facts.drop was slightly negative when the played move beat the shallow best line | fixed | UploadFacts.drop accepts -100 to 100. The API does not store drop
2026-11-23 | Session D3 part 4 | A game the API refuses every time stays at the top of GET /games/pending and blocks older games | open | Fix later with a failure count or by skipping refused games
2026-11-23 | Chore Next.js 16.4.6 | Plan step 5 grep for changed "node_modules/" keys printed nothing. Only version, resolved and integrity lines change | workaround | Counted changed version lines instead: 10, all Next packages
2026-11-23 | Chore Next.js 16.4.6 | npm warns unrs-resolver@1.12.2 has a postinstall script not covered by allowScripts | open | Not caused by this change. Cowork decides whether to approve or ignore it
2026-11-23 | Chore Next.js 16.4.6 | Stopping the background dev server task left node listening on port 3000 | workaround | Found the PID with netstat and ran Stop-Process
2026-11-23 | Chore Next.js 16.4.6 | next dev warns of a slow filesystem for web/.next/dev on drive E: | open | Benchmark took about 1.1 s. Dev server still starts in 0.5 s
2026-11-23 | D4 part 1 | Part 1 grew to about 620 changed lines without the plan file, above the 330 estimate and the 400 guide | open | Tests and fixture are about 220. Cowork decides whether to split
2026-11-23 | D4 part 1 | pre-commit is not on PATH in the job shell | workaround | Vale ran through the git commit hook instead
2026-11-23 | D4 part 1 | Vale reported 4 warnings, 0 errors on the four edited docs | open | Not read in detail. Cowork may check them
2026-11-23 | D4 part 1 | Local Playwright not run. Only CI proves the setup e2e fix | open | Check the e2e job on #76
2026-11-23 | D4 part 2 | Diff is about 1,250 lines of code plus tests, against the 450 stop in plan step 7 | resolved | Shrish chose one PR in four commits
2026-11-23 | D4 part 2 | Conversion miss also requires an inaccuracy or worse. Not in the plan text | open | Cowork confirms. Stops a tiny drop across the 65 line from counting
2026-11-23 | D4 part 2 | Alternate formats tries every order of at most 4 items, not a greedy pass | open | Cowork confirms. Finds a valid order whenever one exists
2026-11-23 | D4 part 2 | New test helper api/tests/session_builders.py, not listed in the plan | open | Shared by the three session test files
2026-11-23 | D4 part 2 | Golden fixture is synthetic random playouts, not real games | open | Legality test guards it. Part 3 may add a real-user fixture
2026-11-24 | D4 part 3a-1 | `_game_values` does not write `rating` yet, though plan step 4 says so. The column comes in 3a-2 | open | Writing it before the migration breaks inserts. 3a-2 adds the write
2026-11-24 | D4 part 3a-1 | A rating outside 0 to 4000 reads as None. Not in the plan text | open | Matches the planned `games.rating` check, so a bad export never fails a sync
2026-11-24 | D4 part 3a-1 | When puzzles run out, the focus source fills the core before the others. Not in the plan text | open | Cowork confirms. Test `test_without_puzzles_the_focus_fills_the_core_first`
2026-11-24 | D4 part 3a-1 | Cowork required changes 1 and 2 touch the store, so they move to 3a-2 | carried: D4 part 3a-2 | Eval point of view test and `user_id` filters on shared rows
2026-11-24 | D4 part 3a-2 | PR is about 1,525 lines (620 code, 920 tests), over the 400-line guide and the 600 estimate | open | Cowork reviews commit by commit: schema, store, docs
2026-11-24 | D4 part 3a-1 | `_game_values` does not write `rating` yet | closed: D4 part 3a-2 | Written now. `test_sync_stores_the_owner_rating`
2026-11-24 | D4 part 3a-1 | Cowork required changes 1 and 2 | closed: D4 part 3a-2 | Tests `test_black_owner_evals_stay_in_white_view`, `test_another_users_history_on_a_shared_item_does_not_count`
2026-11-24 | D4 part 3a-2 | Item check tests sit in test_schema_games.py, not test_schema_training.py as planned | open | Own-game items need a game. The games file has the helpers
2026-11-24 | D4 part 3a-2 | `save_session` raises ValueError on an empty item list. Not in the plan text | open | `compose` can return [] with no moves and no puzzles. 3b must handle it
2026-11-24 | D4 part 3a-2 | Store skips moves whose first line eval is malformed, and owner plies by side to move | open | Upload validation makes both rare. Cowork confirms
2026-11-24 | D4 part 3a-2 | Solved items query has no row limit | open | Grows with history. Revisit if the close-item query slows
2026-11-24 | D4 part 3a-2 | `save_session` raises ValueError on an empty item list | closed: D4 part 3b-1 | `today_session` returns status `empty` and saves nothing
2026-11-24 | D4 part 3b-1 | PR is about 800 hand-written lines (383 tests) plus 259 generated client lines, over the 520 estimate | open | Review by commit: chore, store, route, docs
2026-11-24 | D4 part 3b-1 | A stale rebuild that finds nothing to train keeps the old row. Not in the plan text | open | Savepoint rollback restores it. Cowork confirms
2026-11-24 | D4 part 3b-1 | `today_session` retries a lost race up to 3 times, then raises RuntimeError. Not in the plan text | open | A lost race reads the winner's row. Three tries bound a loop
2026-11-24 | D4 part 3b-1 | Stale compares `analyzed_at` and `created_at`, both transaction start times. An upload whose transaction began before the build can be missed | open | Rare. The next analysis or day fixes it. D5 may revisit
2026-11-24 | D4 part 3b-1 | pre-commit is not on PATH. Ran it with the hook's Python from .git/hooks/pre-commit | open | Workaround only
2026-11-24 | D4 part 3b-2 | PR is 453 lines in api/ and uv.lock (about half tests), over the 330 estimate and the 400 split rule | open | Review by commit: index, cache, docs
2026-11-24 | D4 part 3b-2 | Cache `put` also runs as a background task, after the commit. The plan named only the drops | open | Stops the cache holding a row whose commit failed. Cowork confirms
2026-11-24 | D4 part 3b-2 | `today_session` now returns `TodayEntry` (session plus timezone). Response body unchanged | open | The route needs the timezone to check a hit's day
2026-11-24 | D4 part 3b-2 | `test_a_started_session_stays` drops the cache entry by hand after setting `started` | open | D5 must drop the key when a session starts. Noted in phase-d-decisions
2026-11-24 | D4 part 3b-2 | Background job cannot write .pytest_cache. Ran pytest with -p no:cacheprovider from the repo root | open | Workaround only
2026-11-24 | D5 part 1 | PR is about 1,470 lines: 489 generated client, 155 plan file, about 400 tests. Over the 550 estimate | open | Review by commit: plan and tests, API, docs
2026-11-24 | D5 part 1 | The API rejects `correct` with `hints_used > 0`. So a hint on a later puzzle move also makes it not correct | open | Matches Lichess. Cowork confirms the stricter reading of review change 1
2026-11-24 | D5 part 1 | Two store tests put several attempts on one item in one session. The unique key rejects that, so they were reworked | resolved | Spread attempts over items or sessions
2026-11-24 | D5 part 1 | `ix_attempts_session_id` is now redundant with the unique `(session_id, item_id)` key | open | Drop it in a later migration if Cowork agrees
2026-11-24 | D5 part 2 | `_rated_attempts` reads every rated attempt of the user to find first attempts. Its cost grows with account age | open | Fix: a `first_try` flag set at insert
2026-11-24 | D5 part 2 | Diff reached about 1,100 lines with why and choices. Split at why.ts as the plan says: 2a (rules up to hints), 2b (why, choices, focus) | open | Shrish chose the split
2026-11-24 | D5 part 2 | Promotion counts as material in `lineFacts`. A promoting line answers "wins material", never "promotes" | fixed | Cowork: check promotes before material in `FACTS`
2026-11-24 | D5 part 2 | `blunderChoices` for a close item with no other engine line returns 1 choice. It cannot drop | fixed | Part 3b: the item plays as "find the better move" with the browser's best move (rule 7)
2026-11-24 | D5 part 2 | PR #86 is stacked on #85. Merge #85 first, then retarget #86 to main if GitHub does not | fixed | Merged main into the branch after #85. No rebase
2026-11-25 | D5 part 3a | 3a code, tests and docs reached about 560 lines, over the 430 estimate. Tests are about half | open | Cowork: accept or ask for a split
2026-11-25 | D5 part 3b | 3b reached about 640 lines, over the 490 estimate. Tests are about 330 of them | open | Cowork: accept or ask for a split
2026-11-26 | D5 part 3c | 3c reached 893 added lines, over the 590 estimate. Tests 305, lab page 238 | open | Cowork: accept or ask for a split
2026-11-26 | D5 part 3c | Laptop Chrome policy blocks chrome://inspect. Samsung USB debugging would not authorise | workaround | Phone check over home Wi-Fi with dev-only allowedDevOrigins and a port 3000 firewall rule
2026-11-26 | D5 part 3c | Claude Code killed background dev servers twice on low memory | workaround | Shrish runs the dev server in his own terminal for phone checks
2026-11-26 | D5 part 3c | Lab fixture 2 (Ra8 mate) shows no why check: fewer than 2 false facts | open | Cowork: pick a lab fixture that shows the why check in part 4
2026-11-26 | D5 part 4a | A started session replays from item 1. The today answer does not list attempted items | open | Fix: add the attempted item ids to the today answer. Revisit when reopen events show up
2026-11-26 | D5 part 4a | PR is 668 lines, over the 600 rule. The plan file is 163 of them. Code, tests and docs about 500 | open | Cowork: accept. Review by commit
2026-11-26 | D5 part 4b | PR is 703 changed lines, over the 600 rule. Unit tests 203 and the e2e spec 198 of them. Code about 270 | open | Cowork: accept. Review by commit
2026-11-26 | D5 part 4b | First CI e2e failed: the spec held the item 2 retry until item 3 showed, but play had passed it | fixed | Hold the first failed save until item 3 or a later screen shows (commit 1b27eb3)
2026-11-26 | D5 part 4b | Cowork asked for --repeat-each=3. Shrish chose 3 CI runs (push plus 2 gh run rerun --job) instead | workaround | Results in the PR #92 body
2026-11-27 | D5 guest part 1 | PR is about 940 lines, over the 600 rule. The plan is 149 and the fixture 92. Code about 330, tests about 330 | open | Cowork: accept. Review by commit
2026-11-27 | D5 guest part 1 | guestMoves drops the planned color argument. Jobs hold only user moves and evals are White's view | open | Cowork: confirm
2026-11-27 | D5 guest part 2 | PR is about 1,000 added lines, over the 600 estimate. About 190 move unchanged into session-run.tsx, about 450 are tests | open | Cowork: accept. Review by commit
2026-11-27 | D5 guest part 2 | withAttempt(record, body) looks up the item in the record. The plan passed the item as a third argument | open | Cowork: confirm
2026-11-27 | D5 guest part 2 | Guest items and attempts also hold game_id and ply for the part 3 upload. The plan named only TodayItem fields | open | Cowork: confirm
2026-11-27 | D5 guest part 2 | Client id uses crypto.getRandomValues. randomUUID needs a secure origin, and Wi-Fi phone checks have none | workaround | newClientId in guest-store.ts
2026-11-27 | D5 guest part 3 | API pytest not run locally. The Claude desktop app was open with about 1 GB free RAM | workaround | Model rules checked without DB. CI runs pytest
2026-11-27 | D5 guest part 3 | GuestUpload shows an error line too. The plan named only done and refused lines | open | Cowork: confirm
2026-11-27 | D5 guest part 3 | PR is about 610 lines, over the 420 estimate. About 60 are generated, about 300 are tests | open | Cowork: accept
2026-11-29 | D6 part 1 | Allowlist uses *.push.apple.com from Apple's docs, wider than the review's web.push.apple.com | open | Cowork: confirm
2026-11-29 | D6 part 1 | Microsoft WNS docs page returned 404. *.notify.windows.com is unchecked against vendor docs | open | Cowork: verify host
2026-11-29 | D6 part 1 | Manual desktop Chrome check not run. Dev servers die in background jobs on low RAM | open | Shrish: run dev server and check
2026-11-29 | D6 part 1 | PR is about 1,600 lines: 585 source, 525 tests, 256 generated, 232 plan | open | Cowork: accept
2026-11-29 | D6 part 2a | A cue in the spring-forward gap, such as 02:30 in Berlin on 2026-03-29, never matches. No reminder that day | resolved | Fall-back overlap matches twice. The claim stops a double send. Part 2b builds the cue from the local date and `cue_time`. Postgres maps a gap time to one instant, so it sends. A test covers it
2026-11-30 | D6 part 2b | Full API pytest not run locally. The Claude desktop app was open with about 1 GB free RAM | workaround | Worker and sender tests need no DB. CI was blocked too, so the 25 DB cue tests never ran
2026-11-30 | D6 part 2b | postgres:18 (Debian 13) lacks tzdata-legacy. It cannot read 113 alias zones the API accepts, such as Asia/Calcutta. Those users get no reminder | fixed | PR #99: the API and a migration store the canonical zone. The zone test passes without xfail
2026-11-30 | D6 part 2b | Spring-gap cue test passed on Postgres 18.7. 02:30 Berlin maps to one instant | resolved | Matches Postgres docs, Appendix B.1
2026-11-30 | D6 part 2b | GitHub Actions jobs did not start: account payment failed or spending limit reached. Main fails the same way | closed | Fixed by the 2026-12-01 billing reset. CI on #134 ran green
2026-11-29 | D6 part 2a | Full API pytest not run locally. The Claude desktop app was open with about 1.4 GB free RAM | workaround | Sender tests need no DB. CI ran the full suite green
2026-11-29 | D6 part 2a | PR is about 500 lines without uv.lock and the plan, over the 350 estimate. 286 are tests | open | Cowork: accept
2026-11-29 | D6 part 2a | urllib3 DEBUG logs print the endpoint host and path. The sender logs none | fixed | F5 PR #124: the API image runs uvicorn with `--log-level info`. The worker already runs at INFO
2026-12-01 | Timezone aliases | Europe/Oslo links to Europe/Berlin, so an Oslo user sees Berlin in the setup zone list | open | Cosmetic. Clock rules match since 1970, so cue times are right
2026-12-01 | Timezone aliases | After saving Asia/Calcutta, the setup dropdown may list both Asia/Calcutta and Asia/Kolkata | open | Cosmetic. timezoneOptions adds the stored value. A later web change can hide aliases
2026-12-01 | Timezone aliases | CST6CDT, EST5EDT, MST7MDT and PST8PDT are zones in the tzdata package, but Postgres 18 lacks them | answered | Not in the plan. Mapped to America/Chicago, New_York, Denver, Los_Angeles, as upstream tzdata 2024b does. Cowork accepted it
2026-12-01 | Skill tree docs | Vale flags "lesson" 5 times in skill-tree-design.md. The glossary says training session. The proposal uses lesson as a new concept | open | Cowork: add a glossary entry if the proposal is accepted, or rename
2026-12-01 | D3 follow-up PR 1 | DB tests not run locally. The Claude desktop app was open with about 0.9 GB free RAM, so Docker stayed off | workaround | CI python job ran them: 550 passed
2026-12-01 | D3 follow-up PR 1 | `max_for` now caps later server syncs at 200 games. Before, later syncs had no cap | open | Cowork: accept. The plan's one shared rule implies it. The nightly sync goes in PR 3
2026-12-01 | D3 follow-up PR 1 | Not in the plan: a game id repeated in one upload keeps its first line and counts as skipped. 429 carries Retry-After in seconds | open | Cowork: accept
2026-12-01 | D3 follow-up PR 1 | The 64 KiB line limit counts characters, not bytes. The 8 MiB body cap still bounds the request | open | Cowork: accept
2026-12-01 | D3 follow-up PR 2 | Not in the plan: `SessionRun` quits its engine before the end screen, so the analysis pool never runs beside it | open | Cowork: accept
2026-12-01 | D3 follow-up PR 2 | An import still running when the end screen shows: the analysis covers only games pending then | open | Cowork: accept. The next open picks up the rest
2026-12-01 | D3 follow-up PR 2 | Not in the plan: `AnalyzeOnOpen` gains an `importFirst` prop, and a new e2e helper `web/e2e/lichess-export.ts` | open | Cowork: accept
2026-12-01 | D3 follow-up PR 2 | The /session import shows no status. A 401 there stays quiet, the end screen shows the sign-in text | open | Cowork: accept
2026-12-01 | D3 follow-up PR 3 | `Connect` stays in `importer/sync.py`, not moved to `db/engine.py`. Option A drops that move | open | Cowork: accept
2026-12-01 | D3 follow-up PR 3 | Not in the brief: `importer/lichess.py` docstring edited to drop "nightly" | open | Cowork: accept
2026-12-01 | D3 follow-up PR 3 | The check grep matches stale `__pycache__` and `.mypy_cache` files locally. Source files have no match | open | Cowork: accept
2026-12-01 | D3 follow-up PR 4 | merge-pr.ps1 for #103 checked out main mid-session. The commit landed on local main. Moved it to the feature branch, reset main to origin/main. Nothing pushed to main | resolved | Cowork: note
2026-12-01 | D3 follow-up PR 4 | Plan silent on attempt time. Guest attempts take the upload's created_at, as the session's completed_at does | open | Cowork: accept
2026-12-01 | D3 follow-up PR 4 | Item epd and solution come from the guest JSONB, not checked against move_analysis. Harm stays with the user's own game items | open | Cowork: accept or ask for a check
2026-12-01 | D3 follow-up PR 4 | Not in the plan's file list: schema-v1.md, glossary.md and ARCHITECTURE.md updated. The guest-upload route docstring kept, so openapi.json does not change | open | Cowork: accept
2026-12-01 | Coach gateway PR 1 | Ruff import sort rewrote moved files, breaking 100 % renames. Commit 1 used SKIP=ruff-check. gitleaks ran | resolved | Cowork: accept
2026-12-01 | Coach gateway PR 1 | CI ml filter does not match packages/chess-core-py/. A themes.py-only change skips ml tests | open | Cowork: add the pattern in PR 2?
2026-12-01 | Coach gateway PR 1 | ml/model-cards/theme-classifier.md still names premove_ml.themes. Kept as the code that ran | open | Cowork: accept
2026-12-01 | Coach gateway PR 1 | CI ml filter now matches packages/chess-core-py/. Added in PR 2 | resolved | none
2026-12-01 | Coach gateway PR 2 | The ml filter lives in .github/scripts/ci-changes.sh, not ci.yml. Changed the script | resolved | Cowork: accept
2026-12-01 | Coach gateway PR 2 | PR 1 merged mid-session. merge-pr.ps1 switched to main, two commits landed there. Moved by cherry-pick, nothing pushed | resolved | none
2026-12-01 | Coach gateway PR 2 | Code and docs about 395 changed lines plus 260 test lines. Plan said about 350 | open | Cowork: accept
2026-12-01 | Coach gateway PR 2 | The reason word "which" also drops plain relative clauses. Fallback may rise | open | Cowork: check in PR 3 validation
2026-12-01 | Coach gateway PR 2 | Raw prompt unchanged, so v2 raw answers reuse v1 cache. Done-means run wrote v2 validation files and MLflow run 9bc8efb2 | open | Cowork: accept
2026-12-01 | Coach gateway PR 3 | Validation: "which" dropped 6 plain relative clauses holding 12 correct claims. Removed from the reason words | resolved | Cowork: accept
2026-12-01 | Coach gateway PR 3 | Validation: no sentence dropped on a rounded number. Facts state whole numbers, the writer copies them | answered | none
2026-12-01 | Coach gateway PR 3 | Judge uses about 4,400 tokens per pair on prompts v2, E7 used 3,800. Both test runs need about 4.5 days | open | Cowork: accept or drop the v1 comparison
2026-12-01 | Coach gateway PR 3a | Freeze rule: a coach_check bug found while building PR 4 waits for the 3b card, or restarts the test runs | open | Cowork: accept
2026-12-01 | Coach gateway PR 4 | Gateway sends max_tokens 400, the eval sent none. Long answers could truncate, and the check then drops the cut sentence | open | Cowork: accept or remove
2026-12-01 | Coach gateway PR 4 | MODEL_PARAMS duplicated in api coach/provider.py from premove_ml.coach_llm. Two copies can drift | open | Cowork: move to premove_chess after the 3b card
2026-12-01 | Coach gateway PR 4 | PR is 891 added lines (400 tests), over the 350 estimate. Budget read and charge are two calls, so parallel requests can overshoot slightly | open | Cowork: accept
2026-12-01 | Coach gateway PR 5 | Coach EngineLine collided with games EngineLine in OpenAPI. Renamed to CoachEngineLine, so the client diff is additions only | fixed | none
2026-12-01 | Coach gateway PR 5 | Hand-written diff about 400 lines (230 tests), over the 300 estimate | open | Cowork: accept
2026-12-01 | Coach gateway PR 5 | mypy over ml/tests and api/tests together fails on two conftest modules. Each run alone is clean | open | Cowork: accept, CI runs them apart
2026-12-01 | Concept cards PR 1 | First CI run failed typecheck: required TodayItem.concepts broke 5 web item builders. Added concepts: [] | fixed | none
2026-12-01 | Concept cards PR 1 | About 290 hand-written lines plus a 241-line migration (mostly card text), over the 330 estimate | open | Cowork: accept
2026-12-01 | Concept cards PR 2 | Collection logic sits in app/collection/collection-client.tsx, not page.tsx. A Next page file may only export the page | open | Cowork: accept
2026-12-01 | Concept cards PR 2 | A skipped item shows no card and is not listed as met, to match the API unlock rule | open | Cowork: accept
2026-12-01 | Concept cards PR 2 | The collection read is async. If it lands after an item, that item shows no card | open | Cowork: accept
2026-12-01 | Concept cards PR 2 | About 650 changed lines with tests, near 330 without. Plan estimate was 280 | open | Cowork: accept
2026-12-01 | Focus check-in PR 1 | 425 source lines incl. 60-line migration, over the 400 split rule. Store and today kept in PR 1 per task scope | open | Cowork: accept or split
2026-12-01 | Focus check-in PR 1 | Test agreed_at must use the wall clock. sessions.created_at is now(), later than the fixed NOW | open | Cowork: accept
2026-12-01 | Focus check-in PR 2 | 427 added lines in api/src, over the 400 guide. Plan estimate was 250. Routes need store and schemas | open | Cowork: accept or split
2026-12-01 | Focus check-in PR 2 | Check-in state literal is named State in OpenAPI. Vague but unique. Renaming needs checkin.py | open | Cowork: accept or rename in PR 3
2026-12-01 | Focus check-in PR 3 | About 420 source lines without tests, 289 without comments. Over the 400 split rule. Home link kept in this PR | open | Cowork: accept or split
2026-12-01 | Focus check-in PR 3 | Laptop had under 1 GB free RAM. API DB tests ran in CI only, not locally | open | Cowork: accept
2026-12-01 | Focus check-in PR 3 | Home loading line sits under "Today's session". A due answer then moves that link down one line | open | Cowork: accept
2026-12-01 | Focus check-in PR 3 | gh pr create returned a GraphQL error once. A retry opened the PR | closed | none
2026-12-02 | Docs licenses | Committed the untracked D7 plan file because phase-f Decision 8 cites its Cowork review | open | Cowork: accept or drop from the PR
2026-12-02 | F5 PR 1 | PR #124 adds about 530 lines (source 199, tests 320, docs 12) against the 385 estimate | open | Tests make up the gap. Cowork: accept
2026-12-02 | F5 PR 1 | Local Postgres was down. Docker not started, since the desktop app may run. DB tests ran in CI only | open | 279 non-DB tests passed locally. CI python job green
2026-12-02 | F5 PR 1 | Not in the plan's file list: `api/tests/test_config_check.py`, ARCHITECTURE.md and glossary cookie names | open | The plan named the config check test, not its file. Docs keep one cookie name per mode. Cowork: accept
2026-12-02 | F5 PR 2 | Phase F decision "Rate limits reviewed per endpoint" | fixed | PR #125: per-user limit 120/min with a 30 s breaker. docs/reference/rate-limits.md lists 24 routes
2026-12-02 | F5 PR 2 | PR #125 adds about 610 lines (tests 290) against the 410 estimate | open | Tests make up the gap. Cowork: accept
2026-12-02 | F5 PR 2 | `git add docs` committed untracked `docs/design/chess-set/` files. A later commit untracked them, files kept on disk | fixed | Stage named paths, never a whole folder with untracked files
2026-12-02 | F5 PR 2 | Not in the plan's file list: `api/tests/test_jobs.py` | open | It builds its own app, so it overrides `rate_limit`. Cowork: accept
2026-12-02 | F5 PR 2 | Docker not started. DB tests ran in CI only | open | 294 non-DB tests passed locally. CI python job green
2026-12-03 | F6 PR 1 | The push to feat/privacy started no CI run. Dispatched CI by hand. The delayed push run was then cancelled by the concurrency group | fixed | Reran the push run. Both runs green on fa13b58
2026-12-03 | F6 PR 1 | Plan step 9 implied a controlled checkbox. A tick before hydration would leave the button disabled | fixed | `SignIn` uses an uncontrolled box and reads it on mount. Cowork: accept
2026-12-03 | F6 PR 1 | Plan expected no API client diff. The start route gained a query parameter, so openapi.json and schema.d.ts changed | fixed | Regenerated and committed both
2026-12-03 | F6 PR 1 | `web/app/page.test.tsx` not changed. It covers only the loading fallback of a server component | open | E2E checks the 18+ line and the `signin-age` notice. Cowork: accept
2026-12-03 | F6 PR 2 | Tests differ from the plan list: added a seed coverage test and a trailing-slash APP_URL test. The two Origin 403 tests are one parametrized test | fixed | 17 tests in test_privacy.py. Cowork: accept
2026-12-03 | F6 PR 2 | Plan file list missed rate-limits.md and docs/README.md. Both list routes or reference docs, so both got a line | fixed | Two route rows and one index entry
2026-12-03 | F6 PR 2 | Generated packages/api-client files fail Prettier, on main too. CI does not check them | fixed | fixed: root .prettierignore (F6 PR 3)
2026-12-03 | F6 PR 3 | users.email and auth_tokens exist but no code writes them. The privacy page does not mention email | open | Add a privacy line when email sign-in ships
2026-12-03 | F6 PR 3 | Root Prettier still warns on hand-written packages/api-client/README.md and src/index.ts, on main too | open | Not changed. CI does not check packages/ with Prettier
2026-12-03 | F6 PR 3 | data-deletion.md said users can revoke Lichess access. Premove keeps no token | fixed | Replaced the line with "Premove keeps no Lichess token"
2026-12-03 | F7 | `POST /jobs/ping` lets any signed-in user queue a worker job. It is a dev check route | fixed | feat/hide-dev-routes: `LOCAL_ONLY_ROUTERS` in main.py. Production leaves it out, like the docs routes
2026-12-03 | F7 | The deny-by-default test checked no routes. FastAPI 0.163 nests included routers, so `app.routes` held no APIRoute | fixed | Walk with iter_route_contexts. Asserts `/me` and the public paths are in the walk
2026-12-03 | F7 | Not in the plan's file list: `api/tests/user_seed.py` and `api/tests/test_privacy.py` | fixed | Decision 1 B: the seed helpers moved out of test_privacy.py
2026-12-03 | F7 | Comment in main.py create_app says include_router copies routes. False on FastAPI 0.163: a route added later still gets the router dependencies | fixed | feat/hide-dev-routes: comment rewritten. A scratch check on 0.163.1 confirmed it
2026-12-03 | hide-dev-routes | Docker not started. The DB authz cases ran in CI only | open | 16 non-DB tests passed locally. CI python job green. Cowork: accept
2026-12-05 | google-signin | Not in the plan's file list: `packages/api-client/openapi.json` and `src/schema.d.ts`. The new public routes change the API schema | fixed | Regenerated in PR 1a. CI client check green
2026-12-05 | google-signin | The provider check changed the cookie format, so `test_oauth.py` changed. The plan said it stays unchanged | fixed | Three cookie-split lines updated, one cross-provider test added. Lichess behaviour unchanged
2026-12-05 | google-signin | Plan does not say what `display_name` a Google user gets | fixed | Cowork confirmed NULL. PR 1b shows the email when no username
2026-12-05 | google-signin-web | Not in the plan's file list: `test_rate_limit.py`, `account-view.tsx`, `web/e2e/sign-in.spec.ts` | fixed | SessionUser gained email. Account page shows the email too. E2E covers the unavailable notice
2026-12-05 | google-signin-web | Plan step 4 (seed bob's email) was already done in F6 as `bob@example.test` | fixed | No seed change. Marker check stays lowercase with a comment
2026-12-05 | google-signin-web | A fresh Google user gets 404 or 409 "Setup not done" on focus, sessions and settings routes | open | Same as a new Lichess user. Audit runs after setup. Cowork: accept
2026-12-05 | google-signin-web | Username and email both NULL (email held by another user) | fixed | signedInText shows "Signed in"
2026-12-05 | chesscom-parse | Fixture coverage walker counts every `name` key, so player names in chesscom/expected.json failed it | fixed | Separate coverage test reads only top-level case names
2026-12-05 | chesscom-parse | Daily PGN may carry %clk comments, which would fill clock_ms with no clock setting | fixed | Parsers drop %clk when time_control has no clock
2026-12-05 | chesscom-parse | Chess.com may add the increment on each side's first move. timeSpentCs assumes the Lichess rule | fixed | Cowork checked real 3+1 games. Chess.com adds it on every move. Clock code reads Game provider
2026-12-05 | chesscom-link-api | gh pr list showed #133 OPEN at session start. gh pr view later showed it merged before then | workaround | Built on 2a locally, rebased onto main before push. Check gh pr view before basing work
2026-12-05 | chesscom-link-api | Test that a 429 Chess.com plan makes no Chess.com request needs the browser fetcher | fixed | feat/chesscom-import-web: `browserImport` test in run-import.test.ts
2026-12-05 | chesscom-link-api | The privacy page names Chess.com with a literal not-affiliated line. copy.ts arrives in 2c | fixed | feat/chesscom-import-web: the page uses NOT_AFFILIATED. copy.test.ts scans app/
2026-12-05 | chesscom-link-api | Migration downgrade fails while Chess.com rows exist (old Lichess-only check) | accepted | Docstring says to delete Chess.com rows first. CI round trip runs on empty tables
2026-12-05 | chesscom-import-web | Plan 2c step 8 stop: the e2e seed signs in only through fake Lichess, and Google URLs in auth/google.py are constants. No chesscom-import.spec.ts | fixed | feat/google-e2e: option (a). Google URLs are settings, fake-google.mjs, chesscom-import.spec.ts
2026-12-05 | chesscom-import-web | Added web/lib/auth/linked.ts (getLinkedAccounts, linkChesscom). Not in the plan's file list | answered | Keeps API calls out of components, like lib/auth/me.ts
2026-12-05 | chesscom-import-web | A failed Chess.com archive fails the whole read, with no partial upload | answered | A partial upload would move last_synced_at past the missing older games
2026-12-05 | chesscom-import-web | Every signed-in open now makes two plan calls, one per site. session.spec.ts expects both | answered | Plan design: the other site's 404 skips quietly
2026-12-05 | chesscom-import-web | The home prompt runs in an async server component, so only e2e could cover it. No test yet | fixed | feat/google-e2e: chesscom-import.spec.ts and sign-in.spec.ts
2026-12-05 | google-e2e | The spec expected 200 from the Chess.com upload. The route answers 201 | fixed | feat/google-e2e second commit
2026-12-05 | google-e2e | DB tests not run locally. Docker stayed off on the laptop | workaround | CI python job ran them green
2026-12-05 | google-e2e | Plan built in the same session on Shrish's instruction, before a Cowork review | open | Cowork: review plans/google-e2e.md with the diff
2026-12-05 | chesscom-guest-report | The Chess.com fixture games are too short to analyze. Tests build long games from Lichess fixture moves | workaround | run-report.test.ts and chesscom-guest.spec.ts
2026-12-05 | chesscom-guest-report | chesscom-import.spec.ts failed in CI: the link fill ran before hydration and was lost | fixed | linkOnAccountPage retries fill and click with toPass
2026-12-05 | chesscom-guest-report | The e2e spec skips the guest items in IndexedDB instead of playing them. Engine-dependent play would flake | open | Cowork: confirm guest-session.spec.ts coverage is enough
2026-12-05 | chesscom-guest-report | Analyze on a saved full Chess.com report shows it again with no fetch. A player cannot refresh a Chess.com report on the device | open | Cowork: decide if a refresh control is needed later
2026-12-05 | design-landing-report | CI build failed: a Bash heredoc wrote the page ellipsis as one Windows-1252 byte | fixed | Python edit scripts now replace that byte. Lesson added
2026-12-05 | design-landing-report | Error colour, focus ring and disabled state are not on the v1 token card | fixed | globals.css holds them from the v1 States section (feat/design-motion check)
2026-12-05 | design-landing-report | The v1 horizon uses faint white squares, not Slate. The plan said Slate | closed | Cowork: v1 is the source. horizon.tsx draws faint white squares, so no change
2026-12-06 | design-report | Cancel stays visible and disabled when no analysis runs. Kept to avoid a behaviour change | fixed | feat/design-motion: Cancel shows only while a report runs. Focus moves to Analyze after it
2026-12-06 | design-report | Cards leave out slow flexible moves and play frequency. The plan listed neither | open | Cowork: confirm or add them in a later card pass
2026-12-06 | design-report | The report-kind tag shows the raw words full or partial, since e2e checks them | fixed | feat/design-motion: "Full report" or "Partial report". e2e reads data-kind
2026-12-06 | design-report | The report status line has no live region for screen readers | fixed | feat/design-motion: a hidden status line with phase words only
2026-12-06 | design-session | The diff adds about 580 lines, over the 420 estimate. Tests, board CSS and the moved seed helper make most of it | open | Cowork: accept or ask for a split
2026-12-06 | design-session | Square focus uses an inset ring, not the planned outer shadow with z-index. Edge squares would clip an outer ring | open | Cowork: confirm in session-focus PNGs
2026-12-06 | design-session | A selected square that is also the last move shows the frame, not the hatch. Focus replaces the frame shadow | closed | Focus half fixed on feat/design-motion. Hatch half accepted: a user picks only their own piece, so the overlap almost never shows
2026-12-06 | design-session | Board coordinates use a fixed 10 px font, not 22% of the square as in v1 | fixed | feat/design-motion: clamp(8px, 2.75cqi, 12px)
2026-12-06 | design-session | Item status lines ("Checking your move") have no live region. Left out to keep behaviour unchanged | fixed | feat/design-motion: role="status" on the item status lines and the engine loading line
2026-12-06 | design-session-end | Board squares share one box-shadow for focus and the selection frame. Split them into separate layers | fixed | feat/design-motion: the focus ring sits on ::before. The frame moves inward under focus
2026-12-06 | design-session-end | The push prompt card has no muted line. A new line would change copy, which waits for the copy pass | open | Copy pass
2026-12-06 | design-session-end | The diff is about 443 lines, over the 400 split line. Setup stayed in the last commits (e1a57dd, 30cf0b5) | open | Cowork: accept, or drop both commits and plan F3c
2026-12-06 | design-session-end | Playwright check() timed out on sr-only setup radios. Setup pills lay a clear radio over the pill instead. The report site picker still uses sr-only | fixed | feat/design-motion: the report picker uses the clear overlay radio
2026-12-06 | design-session-end | The report site picker uses sr-only radios. Move it to the clear overlay radio used in setup | fixed | feat/design-motion
2026-12-06 | design-motion | Page transitions (roadmap line) stay out of F4. React ViewTransition in Next needs an experimental flag | open | Later pass
2026-12-06 | design-motion | The engine loading line sits in an always-mounted status paragraph, hidden while empty, so its change is announced | fixed | session-run.tsx
2026-12-06 | design-motion | chesscom-guest.spec.ts flaked in CI (also on F3b): a lost pre-hydration Analyze click, and a reload before the guest session saved | fixed | `ReportClient` keeps Analyze disabled until hydration. The spec waits for it, then for the session link before the reload
2026-12-06 | dev-scripts | GitHub refused every CI job on #144: recent account payments failed or the spending limit is reached | fixed | Repo made public, so Actions minutes are free. CI green on a41c32b
2026-12-06 | dev-scripts | The plan named six GOOGLE_* fake values. playwright.config.ts sets five. dev-up uses those five | fixed | tools/dev-up.ps1
2026-12-06 | dev-scripts | Check 5 could not run end to end: the RAM gate stopped dev-up at 1673 MB. The port block ran alone against a held port | fixed | tools/dev-up.ps1 now checks ports before RAM. Rerun refused port 3000 and exited 1
2026-12-06 | dev-scripts | dev-down left worker and scheduler running: PowerShell 5.1 ConvertFrom-Json emits the PID array as one object | fixed | tools/dev-down.ps1
2026-12-09 | G0 | Coach eval v2 misses the 3% gate: grounded_post 5.4%, template 4.1%. Depth types cause most errors | fixed | G1b: two-depth facts, template arm 2.6% on the E7 pairs
2026-12-09 | G0 | hanging_pieces ignores pins and the side to move. The judge checks with the same function, so it misses these errors | fixed | G1a: relations.hanging (SEE) and a capture-line judge check
2026-12-09 | G0 | Completeness audit (10 answers) skipped. It does not feed the gate | answered | Card v2 says so. Shrish found raw answers wrong for reasons the claim types cannot express
2026-12-09 | G1b | 4 of 37 hanging claims fail the 1,000,000-node capture line. SEE and the engine disagree there | carried: G2e | G2a2: hanging 80% and saves 98.0% agreement, both held. Retry with threat reasons
