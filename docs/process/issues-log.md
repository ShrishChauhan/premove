# Issues Log
Claude Code appends issues raised in a session at /handoff. Cowork reviews them and sets the status.
Format: `date | session | issue | status (open, answered, fixed, wontfix) | note`
## Open
2026-10-22 | Session C6a | Source and unit tests are about 780 lines, over the 550 line limit of decision 5 A | open | Split by 5 A: PR #27 (cards, leak, buildReport) and stacked PR #28 (golden). Much of the size is TSDoc and Prettier wrapping
2026-10-22 | Session C6a | Golden user `thibault` has 1,222 Lichess-eval moves and 180 engine moves. Only engine moves get a criticality | open | Sharp area (10) and rushed critical (10) say "not enough data" in the golden. Real reports with Lichess evals will often lack these rates. Cowork: decide if C7 should ignore Lichess evals for criticality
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
2026-10-20 | Session 4 | Local Postgres uses the placeholder user and password from .env.example | open | Reminder for Shrish: before production, write real values for every .env.example variable into .env in one run. Unique Postgres credentials, a Valkey password (Phase F). Add a startup check that rejects placeholder values in production (Phase F)
2026-10-20 | Session 2 | /docs, /redoc, /openapi.json are public | open | Hide or protect in Phase F deploy hardening (moved from Session 7, Oct 21). Web `/status` joins this list (Session 6b). `/healthz` also opens a new Postgres connection per request, so a flood can use up connections. Phase F: cache the Postgres check for a few seconds or rate-limit the route (Cowork scaling review, Oct 21)
2026-10-20 | Session 2 | Starlette warns TestClient wants httpx2 instead of httpx | open | Keep httpx. Revisit when Starlette drops httpx support
2026-10-20 | Session 5b | `eval_cache` rows with source `stockfish` will come from browsers, and a client could send a false eval | open | The session that writes to `eval_cache` must validate or limit browser evals. The schema cannot
2026-10-21 | Session 7 | `npm ci` reports 9 high severity audit findings | open | Not fixed here. Dependabot security updates should open PRs once alerts are on. Review `npm audit` if they do not
2026-10-21 | Session 7 | npm skips the `unrs-resolver` postinstall script (not in allowScripts) | open | Lint, build and tests pass without it. Decide whether to allow it with `npm approve-scripts`
2026-10-21 | Session 7 | `npm ci` took 7 minutes in a fresh clone under the Windows Temp folder on C: | answered | Likely antivirus scanning Temp. Not a README problem. The fresh-clone test still passed
2026-10-21 | Session 7 | Fresh-clone test ran in Git Bash. Claude Code blocked PowerShell `cp` outside the repo | open | README claims both shells work. Shrish to run the README steps once in PowerShell
2026-10-21 | Cowork (scaling review) | No rule against queries that scan a whole table | open | Phase D, first session with real queries: add to docs/process/review-checklist.md. Every query on a large table uses an index. No `ORDER BY random()`, no `COUNT(*)` on large tables, keyset paging instead of `OFFSET`. Check new queries with `EXPLAIN`
2026-10-21 | Cowork (scaling review) | Game import will write about 4,000 `move_analysis` rows per user | open | Phase D importer: insert in bulk (one multi-row insert or COPY per game batch), not one row per statement
2026-10-21 | Cowork (scaling review) | No database connection pool size is set | open | Phase D, first session that adds a SQLAlchemy engine: set pool size and max overflow on purpose. API processes plus worker processes, times pool size, must stay under Postgres `max_connections` (100 default). Write the budget in docs/reference/
2026-10-21 | Cowork (scaling review) | The API container runs one uvicorn process, so it uses one CPU core | open | Phase F: run one process per core on the Oracle VM and measure. Recheck the connection budget after the change
2026-10-21 | Cowork (scaling review) | No load test or performance baseline | open | Phase F, before launch: one load test from a separate machine against the deployed API. Record p95 latency and requests per second, and which resource fills first (CPU, network, database)
2026-10-21 | Session C1 | Vale reports 449 warnings in existing docs (277 semicolons, 116 sentence length, 22 contractions, 18 terms, 12 banned words, 4 phrasal verbs) | answered | C9 fixes them and switches Vale rules to errors. Cowork confirmed the list: "set up" stays flagged. Use "install" or "configure"
2026-10-21 | Session C1 | `packages/api-client` has TSDoc, but no ESLint checks it. ESLint runs only in `web/` | fixed | C3: `packages/eslint.config.mjs` checks both packages in pre-commit and CI
2026-10-21 | Session C1 | First CI run failed: Prettier checks Markdown in `web/`, and `web/README.md` was unformatted | fixed | Ran Prettier on it. The pre-commit hooks do not run Prettier
2026-10-21 | Session C1 | The `eslint-web` pre-commit hook needs `node_modules`. A clone without `npm ci` fails the hook on web commits | closed | Cowork: the `npm ci` note in getting-started is enough
2026-10-21 | Session C1 | ESLint PR #14 (ESLint 10) stays open | open | Shrish closes it after this PR merges. Command in HANDOFF.md
2026-10-21 | Session C3 | Lichess redirects anonymous single-game PGN exports (`/game/export/{id}`) to signup after one request | answered | Use `POST /api/games/export/_ids` for several games at once. The fixtures README has the command
2026-10-21 | Session C3 | Diff is about 590 hand-written lines (230 source, 206 tests), over the 400 guideline. Tests and fixture checks make up the extra | open | Cowork: accept or ask for a split

## Closed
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
