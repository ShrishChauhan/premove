# Session Log

One line per session, appended by /handoff. Format: `date | task | outcome | next step`.

2026-10-18 | Design and planning (InternPrep chat) | All plans, diagrams and docs shipped to this folder | Kickoff in docs/product/kickoff-prompt.md
2026-10-19 | Phase B planning (Cowork) | Decisions in docs/product/phase-b-decisions.md, 8-session plan | Session 0 setup, then feat/repo-skeleton
2026-10-19 | Session 0 setup (part 1) | uv, Python 3.13, gh installed, commands copied | WSL2, Docker, gh login, repo
2026-10-20 | Session 0 setup (part 2) | Docker, WSL2, gh verified, gitleaks installed, private remote created | feat/repo-skeleton
2026-10-20 | Session 1 (feat/repo-skeleton) | Skeleton built, trailers stripped, CI green, PR #1 open | Cowork reviews PR #1, then session 2
2026-10-20 | Session 2 (feat/api-skeleton) | API skeleton built, Cowork changes applied, CI green, PR #2 open | Cowork reviews PR #2, then session 3
2026-10-20 | Session 3 (feat/worker-skeleton) | Worker skeleton built, Cowork changes applied, CI green, PR #3 open | Cowork reviews PR #3, then session 4
2026-10-20 | Session 4 (feat/compose) | Compose, Dockerfiles, arm64 CI build done, Cowork changes applied, CI green, PR #4 open | Cowork reviews PR #4, then session 5
2026-10-20 | Session 5a (feat/schema-v1-accounts) | Alembic, CI Postgres, 3 account tables, Cowork changes applied, CI green, PR #5 open | Cowork reviews PR #5, then session 5b
2026-10-20 | Session 5b (feat/schema-v1-games) | 4 game tables, 28 constraint tests, Cowork change applied, CI green, PR #6 open | Cowork reviews PR #6, then session 5c
2026-10-20 | Session 5c (feat/schema-v1-training) | 5 training tables, 23 constraint tests, both Cowork changes applied, CI green, PR #7 open | Cowork reviews PR #7, then session 6
2026-10-20 | Session 6a (feat/web-skeleton) | Next.js shell, shadcn trimmed, Vitest, CI web job green, PR #8 open | Cowork reviews PR #8, then session 6b
2026-10-21 | Session 6b (feat/web-api-client) | OpenAPI export, typed client, /status, Playwright e2e, web image in full profile, CI green, PR #9 open | Cowork reviews PR #9, then session 7
2026-10-21 | Session 7 (feat/phase-b-exit) | CI path filters, SHA pins, Next.js cache, Dependabot, README run steps, fresh-clone test passed, Phase B done, PR #10 open | Cowork reviews PR #10, then plan Phase C
2026-10-21 | Session C0 (feat/docs-structure) | Cowork drafts committed, 18 docs moved to Diátaxis folders, getting-started tutorial, paths fixed, link check 0 broken, CI green, PR #16 open | Cowork reviews PR #16, then plan C1 (feat/docs-lint)
2026-10-21 | Session C1 (feat/docs-lint) | ruff D, eslint-plugin-jsdoc, Vale (warnings) in pre-commit and CI, docstrings and TSDoc for all code, folder READMEs, Docs step, Dependabot pins, CI green, PR #17 open | Cowork reviews PR #17, Shrish closes #14, then plan C2 (feat/engine-spike)
2026-10-21 | Session C2 (feat/engine-spike) | /lab page and Playwright bench, CORS confirmed, ADR 0011: stockfish lite single at 50k nodes, phone 13.2 pos/s, partial results needed, Vale CI race fixed, CI green, PR #19 open | Cowork reviews PR #19, then plan C3 (feat/chess-core)
2026-10-21 | Session C3 (feat/chess-core) | packages/chess-core parser with typed games, 50-game fixture, PGN cross-check, ESLint for packages/, CI green, PR #20 open | Cowork reviews PR #20, then plan C4 (feat/engine-pool)
2026-10-21 | Session C4 (feat/engine-pool) | chess-core analysisJobs, web/lib/engine pool with progress, partial after 20 games, cancel, retry, second search MultiPV 1 (51 % of moves), /lab Analyze run, Dockerfile copies chess-core, CI green, PR #21 open. Two-pass moved to C4b by size rule | Shrish phone run on PR #21, Cowork review, then plan C4b (feat/engine-two-pass)
2026-10-22 | Session C4b (feat/engine-two-pass) | lab two-pass experiment, winChance and simulateTwoPass with recall and low confidence, laptop thibault 1,402 moves: 10k nodes threshold 2 flags 31 %, recall 92/97/98 %, projected 68 s and 138 s. CI green, PR #22 open | Shrish phone run from PR #22, phone table in ADR 0011, Cowork review
2026-10-22 | Session C4c (feat/two-pass-pool) | winChance and moverDrop in chess-core, two-pass in analyzeGames (TWO_PASS 10k nodes, threshold 1), /lab Two-pass box, C4b experiment removed, ADR 0012. Phone thibault 1,408 moves: 43.7 s partial, 108.3 s total, 38 % flagged. CI green, PR #23 open | Cowork review of PR #23, then plan C5 (feat/move-tags)
2026-10-22 | Session C5 (feat/move-tags) | chess-core errorClass, phase, clock tags, criticality (critical, normal, flexible, forced), timeUse, 57 fixture cases. Shallow-lines check fails the 90 % bar: precision 88.6 %, recall 84.2 % (139 critical). api-client typecheck. CI green, PR #24 open | Cowork review of PR #24, then plan C5b (feat/board-tags)
2026-10-22 | Session C5b (feat/board-tags) | chess-core board-tags.ts: center (open, closed, mixed), hangingPieces, hangsPiece, missedCapture, splitObvious. Criticality gains obvious. 28 board fixture cases, add-a-tag how-to, Cowork C5 answers logged. 133 chess-core tests pass. CI green, PR #25 open | Cowork review of PR #25, then plan C6
2026-10-22 | Session C6 (feat/report-model) | chess-core moveFacts, rate, MIN_SAMPLE 20, criticalityRates, 20 new tests. Lab noise mode. Noise floor about 1 label in 5, all six card rates pass, two-pass lines kept. PR #26, CI green | Cowork reviews PR #26, then plan C6a (feat/report-cards)
2026-10-22 | Session C6a (feat/report-cards, feat/report-golden) | chess-core buildReport, five cards, leaks with a position to solve, play frequency (14 days), golden report for thibault. Split by size: PR #27 and stacked PR #28, CI green on both | Cowork reviews #27 then #28, then C6b design session
