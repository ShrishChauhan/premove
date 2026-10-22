# Phase C Decisions: Instant Report and Documentation

Research run on Oct 21, 2026. Scope: Phase C only. Phase C builds the instant report and the project documentation system. Each choice favors free tiers, zero server cost per report and answers Shrish can defend in interviews.

## What Phase C delivers
- A visitor types a Lichess username on the landing page. No signup.
- The browser downloads the last 50 games from Lichess and analyzes them with Stockfish.
- Code tags each move: game phase, error size, clock use, position type, simple motifs.
- Five report cards show the results: style, clock, "you think vs your data", biggest leak with a position to solve, share card.
- A documentation system lets a new team understand and extend the code without help from Shrish.
- Exit test 1: a stranger's username gives a correct report in about 60 seconds.
- Exit test 2: a new developer adds a small feature from the docs alone.

## Product and technical decisions

### Import: the browser calls Lichess directly (decided Oct 21)
- Endpoint: `GET https://lichess.org/api/games/user/{username}` with `Accept: application/x-ndjson`.
- Parameters: `max=50`, `clocks=true`, `evals=true`, `opening=true`, `division=true`, `accuracy=true`, `finished=true`.
- `division` gives the middlegame and endgame start plies. The phase tag needs no code of our own.
- `evals` gives Lichess engine evals for games the player already analyzed. The report skips those positions.
- `clocks` gives the clock after each move. The clock card needs it.
- Anonymous rate: about 25 games per second, so 50 games take about 2 seconds.
- Why the browser: each visitor uses their own IP rate limit, and our server does no work per report.
- Lichess's own browser demo app calls the API directly. Session C2 confirmed CORS for the games export (ADR 0011).
- C2 measured 2.8 to 10.1 s for 50 games. Games with Lichess evals make the export larger.
- Phase D sign-in and nightly sync still import on the server, as `docs/product/architecture-stack-and-costs.md` says.

### Engine: change the package (decided Oct 21, confirmed by C2)
`docs/product/architecture-stack-and-costs.md` names `@lichess-org/stockfish-web`. Two facts argue for a change:
- npm lists `@lichess-org/stockfish-web` 0.5.0 as AGPL-3.0-or-later, not GPL-3.0. Its README says it "is not straight-forward to load and use".
- `stockfish` 19.0.1 on npm (GPL-3.0, Stockfish 19) ships single-threaded "lite" builds. They need no SharedArrayBuffer and no cross-origin isolation headers.

Plan:
- Run 2 to 4 single-threaded engine workers in parallel. This gives parallel analysis without COOP and COEP headers, which break third-party embeds.
- Analyze only the user's moves after the opening. Skip positions that have a Lichess eval.
- Use a fixed search budget per position (depth or node limit). Session C2 measures the speed and picks the limit.
- Budget: 50 games give about 1,300 to 2,000 user positions. At 4 workers and about 100 ms each, analysis takes 30 to 50 seconds.
- C2 result (ADR 0011): the lite single-threaded build, 50,000 nodes, MultiPV 2. A mid-range phone does about 13 positions per second at 4 workers. A full report takes about 100 to 150 s, so partial results after 20 games are required.
- C4 result (ADR 0011, follow-up): 51 % of engine moves need a second search after the move, with MultiPV 1. A 50-game report needs about 1.5 searches per user move. Phone, 4 workers, `german11` (699 engine moves): partial report at 43 s, all games at 88 s, about 8 moves per second. For about 1,450 moves that gives about 90 s and 180 s, over budget. C4b (two-pass) runs before C5.
- C4b result (ADR 0011, follow-up): shallow pass at 10,000 nodes, threshold 2 win-chance points, flags about 31 % of moves. Recall against 50,000 nodes: blunders 98 %, mistakes 97 %, inaccuracies 92 %. Busy laptop, `thibault`, 1,402 moves: projected 68 s partial, 138 s total, from 118 s and 253 s. Phone, same user: the reference took 62 s and 148 s. 10,000 nodes at threshold 1 gives recall 99 / 97 / 94 % and projects 47 s and 107 s. Cowork recommends it. Adoption is a later session.
- C4c result (ADR 0012): two-pass in the pool, 10,000 nodes, threshold 1. Phone, `thibault`, Lichess evals ignored, 1,408 engine moves: partial report at 43.7 s, all games at 108.3 s, 38 % of moves flagged. Inside the 60 s and 150 s budget.
- C5 result (ADR 0012, follow-up C5): criticality from shallow lines misses the 90 % bar on unflagged moves. Critical precision 88.6 %, recall 84.2 %, from 139 reference critical moves. C6 picks a fix before a report card uses criticality.
- C7a result (ADR 0012, follow-up C7a): Lichess-eval moves get a line search (10,000 nodes, MultiPV 2) after all engine moves. They keep their Lichess evals and gain a criticality. The partial report does not wait for line searches. `runReport` in `web/lib/report/` runs the flow.
- GPL: ship the engine as separate files in `web/public/engine/`, with its license and a source link. Our code talks to it only through UCI messages.

### Chess libraries
| Need | Choice | License | Reason |
|---|---|---|---|
| Rules, PGN, SAN | chess.js 1.4.0 | BSD-2-Clause | Permissive. `chessops` is GPL and would make the web bundle GPL |
| Board | react-chessboard 5.12.1 | MIT | Named in the stack. Peer dependency React 19 |

### Where the chess logic lives
- New workspace package `packages/chess-core/` (TypeScript, no React). It holds parsing, tags and report math as pure functions.
- Tests first, with Vitest and JSON fixtures in `packages/chess-core/fixtures/`.
- Phase D runs tags on the server in Python. The Python port must pass the same fixtures, so the two versions cannot drift.

### Move classification and tags (v1)
- Error size: convert evals to win chance (logistic curve on centipawns), then grade the drop as inaccuracy, mistake or blunder. Lichess uses the same method. We write our own code from the formula and copy no lila code.
- Phase: from Lichess `division`.
- Clock: time spent per move from `clocks`. Buckets for time left: under 30 s, 30 to 120 s, over 120 s.
- Critical vs flexible: the gap between the best and second-best move (MultiPV 2). Big gap means one good move (critical). Small gap means several good moves (flexible). C5b splits easy critical moves off as obvious.
- Time vs criticality: flag fast moves on critical positions and slow moves on flexible positions.
- Position type: open or closed center from the pawns on the d and e files.
- Motifs v1: hanging piece and missed capture only. More motifs wait for Phase E (ML).
- C5b result: board tags in `packages/chess-core/src/board-tags.ts`. Center is open, closed or mixed. Obvious moves: a check evasion with at most 2 legal moves, a recapture, or the only legal capture. `criticality()` stays gap-only, so ADR 0012 numbers keep their meaning. Motifs are board facts. C6 counts them only on inaccuracies or worse.
- Minimum sample: a card states a claim only when it rests on at least a set number of positions. Otherwise it says "not enough data". The number goes in `packages/chess-core` as one named constant.
- C6 result: `moveFacts` in `packages/chess-core/src/report-facts.ts` collects every tag of a move. `MIN_SAMPLE = 20` positions per rate. A missed mate (mate before, none after) grades at least mistake, so no card shows it as a small error. Motifs count only on inaccuracies or worse. Lichess-eval moves have no criticality and leave its denominators. Noise floor (ADR 0012, follow-up C6): two full runs disagree on about 1 move label in 5. All six card rates pass the bar, so the report keeps two-pass lines.
- C6a result: `buildReport` in `packages/chess-core/src/report.ts` builds the five cards from move facts. Each claim is a `Rate` or a count with its games. The biggest leak costs the most win-chance points and carries a position to solve, critical positions first. Leaks can share moves. Self-rating: strongest area, weakest area, how often you play.

### Report storage: the browser only (decided Oct 21)
- The report lives in memory and in IndexedDB on the visitor's device. No database write in Phase C.
- Phase D sign-in uploads the report into the schema v1 tables.
- Product events (analytics) wait for Phase D, when `events` rows have a user.

### Share card: made in the browser (decided Oct 21)
- Draw the card as a PNG with the Canvas API. Share it with the Web Share API, or download it.
- No server image route, so no risk to the 3 MiB Cloudflare Worker limit.
- A public share link with a preview image needs a server. It waits for Phase D.

### No deploy in Phase C (decided Oct 21)
- The first public deploy waits for Phase F and a better designed demo.
- Phase C needs no API in production, because the report runs in the browser. Phase F can use this.

## Documentation decisions

### Goal and limits
- A team of developers can clone the repo, run it, understand each module and extend it, with no explanation from Shrish.
- No comment on every line or variable. Comments explain why, not what. Names and types explain what.

### Writing standard: STE-lite plus a style guide
- Prose follows the STE-lite rules in `CLAUDE.md` and `docs/process/token-efficiency.md`, from ASD-STE100 Issue 9.
- The key STE rules:
  - Rule 5.1: 20 words maximum in a procedure sentence. Rule 6.3: 25 in a description sentence.
  - Rule 5.2: one instruction per sentence. Rule 5.3: steps use the imperative.
  - Rule 6.5: one topic per paragraph. Rule 6.6: six sentences maximum per paragraph.
  - Rule 9.3: no phrasal verbs. Rule 9.4: consistent terms.
- STE says it "is intended to be used with" other style guides. Formatting follows the Google developer documentation style guide: sentence-case headings, code font for code, numbered steps, descriptive link text.
- One name per thing becomes enforceable: `docs/reference/glossary.md` lists the project terms (report, session, item, leak, tag). STE calls these "technical nouns".

### Structure: Diátaxis (decided Oct 21)
Diátaxis splits docs by what the reader needs. Canonical uses it across its product docs.
| Folder | Type | Examples |
|---|---|---|
| `docs/tutorials/` | Learn by doing | Getting started (moves out of README), first change end to end |
| `docs/how-to/` | Do one task | Add an endpoint, add a migration, regenerate the API client, add a CI path rule, add a tag |
| `docs/reference/` | Look up facts | Schema, environment variables, API (from `openapi.json`), glossary, commands |
| `docs/explanation/` | Understand why | Architecture, decisions (ADRs), engine pipeline, report math |
| `docs/product/` | Product plans | Roadmap, research, coaching, growth, journey, ML plan, phase decisions, design notes |
| `docs/process/` | How we work | Review checklist, token rules, issues log, session log |

- Plain Markdown on GitHub. GitHub renders Markdown and Mermaid diagrams, so a docs site adds a tool and hosting for no gain now.
- Material for MkDocs is in maintenance mode since early 2026. If we add a site later, look at its successor, Zensical, or Astro Starlight.

### Files every handover-ready repo has
- `README.md`: what it is, quick start, links. Short.
- `ARCHITECTURE.md`: a map of the code. Main parts, how data flows, where to find things, invariants. One page.
- `CONTRIBUTING.md`: branch, test, commit and PR rules. Taken from CLAUDE.md, written for humans.
- `docs/explanation/decisions/`: ADRs in the MADR format (MIT or CC0), files `0001-title.md`. One ADR per lasting decision: context, options, decision, consequences.
- A `README.md` in each code folder (`api/`, `workers/`, `web/`, `packages/*`): purpose, entry points, how to test.
- `CHANGELOG.md` waits for the first deploy (Phase F, Keep a Changelog format).

### Code documentation rules
- Python: a docstring on every module and every public function, class and method. Google style. ruff checks it with the `D` rules and `convention = "google"`. Ruff is already in the repo, so no new tool.
- TypeScript: a TSDoc comment on every exported function, type and component. `eslint-plugin-jsdoc` 65.4.0 (BSD-3-Clause) checks exported items only.
- API: every FastAPI route gets a summary, a description and response models. `openapi.json` is then the API reference.
- Comments inside functions only for non-obvious reasons: a chess rule, a Lichess quirk, a workaround with its issue link.
- Tests read as examples: test names state the behavior.

### Prose linting: Vale (decided Oct 21)
- Vale 3.22 (MIT) checks Markdown against rules in YAML files. It runs with `uvx vale`, so no new npm or uv dependency.
- A project style in `.vale/styles/Premove/` encodes STE-lite: sentence length, banned words (seamless, robust, leverage), phrasal verbs, no em dashes, no semicolons, glossary terms.
- Start as warnings in CI. Switch to errors after the existing docs pass.

### Documentation is part of done
- From Session C1, every plan has a "Docs" step. The review checklist checks it.
- A session can add a public function, endpoint, env variable, command or decision. Then the same PR updates the matching docstring, reference page, how-to or ADR.
- The last session runs a handover test (see the session plan).

### Who writes what (decided Oct 21)
- Cowork drafts prose docs: style guide, ARCHITECTURE.md, ADR backfill, explanations.
- Claude Code moves files, fixes links, adds linters and docstrings, and commits. Shrish reviews and merges, as now.

## Session plan (Phase C)
One task per Claude Code session, on branch `feat/<task>`. Each session ends with /handoff. About 400 hand-written lines per session.
| # | Branch | Task | Done means |
|---|---|---|---|
| C0 | feat/docs-structure | Move docs into the Diátaxis folders (move map below). Commit the Cowork drafts. Move README run steps into `docs/tutorials/getting-started.md`. Fix every link, CLAUDE.md path and `.claude/commands` path | A link check finds no broken links. CLAUDE.md and command paths resolve. `uvx pre-commit run --all-files` passes |
| C1 | feat/docs-lint | ruff `D` rules, `eslint-plugin-jsdoc` on exports, Vale project style, all in pre-commit and CI. Docstrings and TSDoc for all existing code. Folder READMEs. Plan template and review checklist gain a Docs step | Lint passes with the new rules on. Vale runs in CI as warnings |
| C2 | feat/engine-spike | Lab page: fetch one user's games from the browser, run each candidate engine build in workers, log positions per second, memory and load time. Write the engine ADR | CORS confirmed or rejected. Speed numbers in the ADR. Engine package and search limit chosen |
| C3 | feat/chess-core | `packages/chess-core`: ndjson parsing into typed games (moves, clocks, evals, division), with chess.js. Fixtures from real exports | Vitest passes. A fixture of 50 games parses with clocks and division |
| C4 | feat/engine-pool | Engine worker pool, UCI wrapper, analysis queue with progress and cancel, Lichess eval reuse | Tests pass with a fake engine. Lab page analyzes 50 games inside the time budget |
| C4b | feat/engine-two-pass | Two-pass experiment in `/lab`: shallow passes at 5,000 and 10,000 nodes against the 50,000 node reference. Projected time, share flagged and error recall. Measure only | Phone and laptop tables in ADR 0011. Adoption is decided after |
| C4c | feat/two-pass-pool | Two-pass in `pool.ts`: 10,000 node shallow pass, 50,000 nodes on moves with a shallow drop of 1 point or more. One end-to-end phone run. ADR 0012 | Pool tests pass with a fake engine. Phone time in ADR 0012 |
| C5 | feat/move-tags | Error class, phase, clock buckets, critical vs flexible, time vs criticality. Check shallow lines for criticality (ADR 0012). api-client typecheck. Tests first | Each tag has fixture tests. Values match hand-checked positions. Criticality check in ADR 0012 |
| C5b | feat/board-tags | Open or closed center, hanging piece, missed capture. Split `critical` into `obvious` (easy to see: a recapture, a check evasion) and true `critical`. `docs/how-to/add-a-tag.md`. Tests first | Each tag has fixture tests. Values match hand-checked positions |
| C6 | feat/report-model | Move facts, minimum sample rule, criticality rates. Noise floor run that judges two-pass lines on card rates. Tests first | Fact fixtures pass. ADR 0012 records the noise floor and a verdict |
| C6a | feat/report-cards | Report math: five card data objects from move facts, biggest-leak position choice. Tests first | Golden report for a fixture user matches the expected JSON |
| C6b | none (Cowork and Shrish) | Paused Oct 22 after Stitch round 1 (Shrish rejected all three: colors and type). Resumes later. Design session. Cowork writes the brief, references and a draft DESIGN.md. Shrish generates 2 or 3 directions in Claude Design or Stitch and picks one. The design system and mobile screens follow: landing, analyzing, five report cards. Cowork reviews with the anti-slop checklist in `docs/product/design-approach.md` | Shrish has picked a direction. The design system and key screens exist and pass the checklist |
| C7a | feat/report-flow | The report flow without visual design: fetch, analyze (pool, two-pass), partial report after 20 games, full report, cancel, browser storage (IndexedDB), error states. Shallow search on Lichess-eval moves for criticality lines (issues log). Plain unstyled screens. Built while C6b is paused | Playwright with a mocked Lichess response reaches a full report object and each error state. A reload keeps the report |
| C7 | feat/landing-analyze | Landing page built to the C6b design, username input, analyzing screen with progress and the 3 self-rating taps, error states (unknown user, no games, rate limit, offline) | Playwright with a mocked Lichess response passes each state |
| C8 | feat/report-cards | Five report cards built to the C6b design, the solve-this-position board (react-chessboard), share card PNG, reduced motion | Playwright: landing to report to solved position passes. Axe finds no serious accessibility issue |
| C9 | feat/docs-handover | Handover test: a fresh agent with no project context reads only the repo docs and adds a small tag. Fix each gap it hits. Vale switches to errors | The agent ships the tag with tests from the docs alone. Vale passes as errors |

Sessions C0 and C1 come first, so all Phase C code follows the standard from its first line.

C6b comes before C7, so the UI sessions build to a chosen design, not to text alone. Shrish and Cowork talk through the approach again before C6b starts.

Before C9 ends, Cowork writes `docs/product/phase-d-decisions.md` and `docs/product/phase-e-decisions.md` (session plans), so the next phases are planned when Phase C closes.

### C0 inputs (Cowork drafts, Oct 21, uncommitted on main)
- `ARCHITECTURE.md`, `CONTRIBUTING.md`
- `docs/README.md` (index)
- `docs/reference/glossary.md`, `docs/reference/environment.md`, `docs/reference/documentation-style.md`
- `docs/explanation/decisions/`: template, index and records 0001 to 0010
- `docs/how-to/`: add an API module, add a migration, regenerate the API client, add a CI path rule

### C0 move map
| From `docs/` | To |
|---|---|
| roadmap, research-and-competitors, coaching-and-curriculum, growth-retention-and-monetization, user-journey-walkthrough, ml-plan, branding-deferred, architecture-stack-and-costs, design-notes, phase-b-decisions, phase-c-decisions, kickoff-prompt, engineering-quality-and-risks | `docs/product/` |
| schema-v1 | `docs/reference/` |
| review-checklist, token-efficiency, issues-log, session-log | `docs/process/` |

Use `git mv` so history follows each file. `diagrams/`, `setup/`, `plans/` and `tools/` stay where they are.

## Decisions (Shrish, Oct 21)
1. Import: the browser calls Lichess directly.
2. Engine: switch to the `stockfish` npm package if C2 confirms it fits. Otherwise keep `stockfish-web`.
3. Report storage: browser only until Phase D sign-in. Cowork chose this, because it needs no anonymous rows and no new endpoint.
4. Share card: PNG made in the browser.
5. Deploy: none in Phase C. The first deploy is in Phase F.
6. Docs format: plain Markdown on GitHub, Diátaxis folders.
7. Vale: on, warnings first, then errors in C9.
8. Writing split: Cowork writes the prose docs. Claude Code moves files, adds linters and docstrings, and commits.

## Risks
- Lichess could block or limit browser calls. Fallback: import through our API with the shared rate limiter. C2 tests this first.
- Weak phones analyze slowly. Show partial results after 20 games, and let the user keep the tab open.
- Engine files are several MB. Serve them with long cache headers and load them during the import.
- Tag accuracy: a wrong claim on a report card loses trust. The minimum sample rule and hand-checked fixtures guard against it.
- Docs drift: docs go stale when code changes. The Docs step in every plan and the C9 handover test guard against it.

## Sources
- Lichess games export API: https://mintlify.wiki/lichess-org/lila/api/users/games
- stockfish-web README: https://github.com/lichess-org/stockfish-web/blob/main/README.md
- stockfish npm package: https://npmjs.com/package/stockfish
- react-chessboard: https://github.com/Clariity/react-chessboard
- OpenNext Cloudflare: https://opennext.js.org/cloudflare
- ASD-STE100 Issue 9 (project file, rules 5.1 to 9.4)
- Google developer documentation style guide: https://developers.google.com/style
- Diátaxis at Canonical: https://ubuntu.com/blog/diataxis-a-new-foundation-for-canonical-documentation
- MADR: https://github.com/adr/madr
- Vale: https://passo.uno/posts/first-steps-with-the-vale-prose-linter/
- Material for MkDocs status: https://pydevtools.com/handbook/reference/mkdocs-material/
- eslint-plugin-jsdoc: https://github.com/gajus/eslint-plugin-jsdoc
