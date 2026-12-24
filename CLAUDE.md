# Premove (working name)

Habit-first chess trainer: 10-minute daily sessions built from the user's Lichess games; progress proven in real games.

## Where things are (read only what the task needs)
- Docs index: docs/README.md. Code map: ARCHITECTURE.md.
- Build order: docs/product/roadmap.md
- Architecture, stack, hosting, licenses, costs: docs/product/architecture-stack-and-costs.md
- Phase B tooling, schema v1, Compose, CI: docs/product/phase-b-decisions.md
- Coaching, sessions, curriculum: docs/product/coaching-and-curriculum.md
- ML components and compute plan: docs/product/ml-plan.md
- Metrics, retention, monetization, waitlist: docs/product/growth-retention-and-monetization.md
- Quality and risk controls: docs/product/engineering-quality-and-risks.md
- Token rules: docs/process/token-efficiency.md
- Task guides (add a module, migration, API client, CI rule): docs/how-to/
- Project terms: docs/reference/glossary.md
- Diagrams: diagrams/previews/*.png

## Fixed decisions
- Lichess and Chess.com before the soft launch (docs/product/chesscom-design.md). Web (Next.js PWA) first.
- Stack: TypeScript + Next.js, Python 3 + FastAPI, PostgreSQL, Valkey, Docker.
- Workers: Taskiq on Valkey. Animation: CSS, React ViewTransition, Motion. Respect reduced motion.
- Local dev: Docker runs Postgres and Valkey only. api, worker and web run natively.
- Stockfish WASM and Maia-2 run in the browser. The engine is the source of truth; the LLM only verbalizes engine facts.
- Near-zero hosting: Cloudflare, R2, one Oracle free VM.
- No client-side database access. Every endpoint checks auth.
- GPL: keep Stockfish WASM as a separate worker file. Do not copy Lichess lila or chessground code.

## Session handoff (always)
- Start: plan mode (Shift+Tab), then /pickup. Plans save to plans/ (.claude/settings.json).
- The other account reviews each plan with docs/process/review-checklist.md. The loop rules are in docs/process/loops.md (local file).
- /pickup only plans. Build starts after the review.
- Before merging to main, the other account reviews the branch diff. Open flaws in talk/loop.py block the merge.
- End: run /handoff yourself right after the PR opens, before merge review. Never wait for the merge. Then /clear.
- Hand off at task end or when context passes about half full. Do not drag long sessions.
- Coding, tests, git, planning and research run in both accounts, by the lanes in docs/process/cowork.md (local file).
- Name PRs by branch in commands. Read numbers from gh output or HANDOFF.md, never predict them.
- Never stack PRs. A split PR branches from main after the previous one merges.
- Claude merges green PRs with tools/merge-pr.ps1, without asking (Shrish, Dec 21). It refuses unless CI passes.

## Guardrails (no drift, no bloat)
- No new dependency, service, framework or top-level folder unless the approved plan lists it with a reason.
- Build only this session's task. No code for later needs. Split work over about 400 changed lines.

## Git and secrets
- Every task runs on a feature branch `feat/<task>`. Main only receives work with passing tests.
- A mid-task handoff commits to the feature branch and lists failing tests in HANDOFF.md.
- Secrets live only in `.env`. `.gitignore` lists `.env` from the first commit.
- `.env.example` holds placeholders only. Every new variable goes there, with a safe local placeholder, in the same commit that needs it.
- Never ask Shrish to edit `.env` mid-build. He re-copies `.env.example` to `.env`. Real values go into `.env` once, before production.
- gitleaks runs as a pre-commit hook. Never skip it with `--no-verify`.
- Commits and PRs carry Shrish's name only. No Co-Authored-By trailers, no "Generated with Claude Code" lines.
- Push `feat/` branches and open PRs yourself. Never push to main or force-push. Merge green PRs only through tools/merge-pr.ps1. Permissions live in .claude/settings.json (source: setup/claude-settings.json).

## Working rules
- Plan before code for anything non-trivial.
- One task per session. When done: tests pass, merge to main, add a lesson below if any.
- Never read data files: data/, *.parquet, *.pgn, *.zst, *.csv over 1 MB, model weights, node_modules, lockfiles, build output. Query data with DuckDB and print small summaries.
- Use quiet commands: `git log --oneline -n 15`, `pytest -q --tb=short`, `npm ci --silent`.
- Tests first for chess logic.
- Shrish must be able to explain every merged change; explain non-obvious code briefly.

## Dev machine limits (Oct 28)
The laptop has 8 GB RAM and a faulty system SSD that stalls. Crashes come from memory pressure.
- Docker gets at most 3 GB. Every compose service has a memory limit. Stop containers when done.
- Never run Docker together with the Claude desktop app. Shrish quits the app during Claude Code sessions that use Docker.
- Run unit tests and the checks the change touches. Leave full `next build` and Playwright runs to CI unless the change needs them.
- Long jobs (hours) run on Kaggle, not the laptop. Laptop runs use `--limit` samples and at most 2 workers.
- A freeze or reboot is most likely the hardware. Check free RAM before debugging code.

## Writing rules (docs, PRs, commits, error messages)
- One name per thing. Active voice. Verbs for actions.
- Max ~20 words per instruction, ~25 per sentence. No semicolons. No em dashes.
- No marketing adjectives, hedging stacks or phrasal verbs.
- The repo is public. Keep personal, payment and hardware details out of tracked files. Describe them generically.

## Compact instructions
When compacting, keep: current task, decisions made, files changed, failing tests, next step.

## Lessons learned (one line each, under 15 words; prune when stale)
- gitleaks flags quoted secret-like phrases in docs. Describe them, never quote.
- FastAPI 0.163 nests included routers. Walk routes with iter_route_contexts.
- Python write_text on Windows writes CRLF. Pass a LF newline argument or use sed.
- Postgres 18 images keep data in /var/lib/postgresql, not .../data.
- asyncpg to localhost on Windows is slow. Use 127.0.0.1 locally.
- Alembic autogenerate writes CRLF and unformatted code. Strip CR, then ruff format.
- shadcn init adds a button component and extra packages. Check package.json afterward.
- npm workspaces nest some packages in web/node_modules. Docker must install there.
- CI cache keys: next typegen writes web/next-env.d.ts. Exclude it from hashFiles.
- Put git mv renames in their own commit. Reviewers then see 100% renames.
- Prettier checks Markdown in web/. Run format:check after editing web docs.
- Lichess API returns 404 to curl's default user agent. Send a browser user agent.
- DevTools CPU throttle barely slows Web Workers. Measure engine speed on a real phone.
- Lichess single-game PGN export redirects anonymous calls. Use POST /api/games/export/_ids.
- Lichess returns 404 to the HeadlessChrome user agent. Playwright specs set a Chrome one.
- Bash tool heredocs with nested quotes can fail. Write scripts to the job tmp dir.
- Lichess clocks: no increment on first moves. Initial clock stored a few cs over.
- chess.js rejects FENs without both kings. Synthetic test FENs need kings.
- Two equal engine runs disagree on 1 label in 5. Judge tags on rates.
- Stockfish npm in Node exits on stdin EOF. Keep stdin open while it loads.
- Cache Components: read searchParams inside Suspense, or next build fails.
- Next adds a role=alert route announcer. Find error text by test id.
- DuckDB CSV writer quotes lines with #. Pass COMMENT '' for raw fixtures.
- DuckDB guesses file type from suffix. Use read_parquet for .part files.
- Python list[-1] wraps around. Guard ply >= 1 when porting TypeScript index reads.
- FastAPI reads the body before dependencies. Check Content-Length in a route class.
- API DB tests use httpx ASGITransport, not TestClient, to share the rollback connection.
- Windows os.kill(pid, 0) ends the process. Probe a PID with OpenProcess instead.
- kaggle CLI 2.2.5 lacks six. Install with uv tool install --with six.
- http.client read(n) returns empty bytes on early close. Compare with Content-Length.
- Lichess dump downloads cap near 1.2 MB/s per connection. Plan hours, not minutes.
- Vale misses sentence ends after decimals. Do not end sentences on numbers.
- DuckDB 2 has no fetch_arrow_table. Use con.sql(q, params=...).to_arrow_table().
- CI mypy checks test folders. Run mypy ml/src ml/tests packages/chess-core-py.
- onnxmltools refuses in-memory L1 boosters. Reload from model text first.
- Groq returns 403 to the urllib user agent. Send a client one.
- Gemini free tier allows 20 requests per model per day. Too few for evals.
- Hand audits must score the same unit as the judge: claims, not sentences.
- An old System32 msvcp140.dll crashes LightGBM and onnxruntime. Repair VC++ runtime.
- Background jobs cannot write pytest temp dirs. Pass --basetemp under the job tmp dir.
- available_timezones() differs by OS. Validate against the tzdata zones file.
- Browser-only values (Intl timezone): useSyncExternalStore with an empty server snapshot.
- Alembic autogenerate writes a column rename as drop plus add. Use alter_column.
- pre-commit --all-files skips untracked files. Stage new files first.
- Taskiq LabelScheduleSource reads labels in startup(). Call it before get_schedules().
- Catching IntegrityError inside begin_nested leaves the transaction aborted. Parametrize instead.
- mypy rejects a constant inside Literal. Pydantic accepts it. Keep one type ignore.
- SQLAlchemy insert with an empty row list inserts one default row. Guard it.
- Stopping a background npm run dev leaves node on the port. Kill the PID.
- asyncpg COPY inside a SQLAlchemy transaction: use get_raw_connection().driver_connection.
- Vale is not on PATH. The pre-commit hook runs it on commit.
- pre-commit is not on PATH. Run it with the Python in .git/hooks/pre-commit.
- Postgres checks constraints by name order. Break one field per check test.
- SQLAlchemy 2.1 Select is typed per column. Annotate Select[str, int, ...].
- Background jobs cannot write .pytest_cache. Pass -p no:cacheprovider.
- New routes and route docstrings feed openapi.json. Regenerate the API client.
- SQLAlchemy 2.1 deprecates distinct(expr). Use postgresql distinct_on via .ext().
- Web tsc checks indexed access. Guard array reads, tests included, before typecheck.
- Deleting a merged PR's branch closes PRs stacked on it. Do not stack PRs.
- Low RAM kills background dev servers. Shrish runs them in his terminal.
- Samsung USB debugging would not authorise. Phone checks use Wi-Fi and allowedDevOrigins.
- E2E route holds: wait for a screen or any later one. Play may pass it.
- Bash heredocs collapse double backslashes. Write files with escapes via Write.
- pywebpush writes aud into vapid_claims. Pass a new dict per send.
- CI jobs failing in seconds with no steps: read check-run annotations for billing.
- pywebpush raises a bare ValueError for an off-curve p256dh key.
- API DB tests read .env from the working directory. Run pytest from the repo root.
- merge-pr.ps1 checks out main. Check the branch before committing in a parallel session.
- Ruff sorts imports in moved files. Renames-only commits need SKIP=ruff-check.
- Base unmerged PR work locally. Cherry-pick onto main after merge, then push.
- Same-named Pydantic models get module-path OpenAPI names. Keep schema names unique.
- Core conn.execute(select(Model)) yields columns, not entities. Select columns explicitly.
- A new defaulted response field is required in TS. Update web item fixtures.
- git add docs sweeps in untracked files. Stage named paths only.
- No CI run after push: dispatch CI, then rerun the cancelled push run.
- Job tmp keeps old scripts across sessions. Give each script a unique name.
- gh pr list can lag a merge. Confirm a base PR with gh pr view.
- Import upload routes answer 201, not 200. Check status codes before e2e asserts.
- A Playwright fill before hydration can be lost. Disable submit until hydrated, wait for enabled.
- Bash heredocs on Windows write non-ASCII as cp1252. Use Write for such text.
- Playwright check() times out on sr-only radios. Overlay a clear radio instead.
- Passive effects can run after waitFor sees the DOM. Assert focus inside waitFor.
- pre-commit check-yaml rejects Compose !reset. Exclude the file, CI runs compose config.
- Bare Google Fonts hosts answer 404. Probe egress without curl -f.
- ON CONFLICT index_where needs text(). A bind parameter fails from the sixth run.
