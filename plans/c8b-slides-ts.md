# Plan: slow slides in TypeScript and a slide leak behind a flag (c8 PR 2)

- Status: self-approved (build loop, 2026-12-17). Source: `plans/research-c8-slow-slides.md`, "On pass", PR 2.
- Branch: `feat/slides-ts`.

## Task
- Port `find_slides` from `premove_chess.slides` to `packages/chess-core/src/slides.ts`.
- The name gate failed (6 of 30). So the detector diff stays in Python only. The port finds slides only.
- Add a slow slide leak to `report-leak.ts`: the share of games with a slide, by phase. A flag keeps it off.
- The leak names no concept. It states the fact only.

## The rule (unchanged from the research plan)
- A slide is a run of 3 to 8 own moves. No move drops 10 points or more.
- The run starts with the mover between 20 and 80.
- The net loss to the own move after the run is 10 points or more.
- Material is the same at both ends. Two own moves later the mover is still 8 points or more below the start.
- Overlapping runs merge. Each group keeps its biggest-net window, the shorter one on a tie.

## Steps
1. Tests first. New shared fixture `packages/chess-core/fixtures/slides.json`. It holds the 8 slide cases from `test_slides.py`, with expected plies, net loss and worst move.
2. Python reads the fixture too: one parametrized test in `test_slides.py`. `test_fixture_coverage.py` lists the file.
3. `packages/chess-core/src/slides.test.ts` runs every fixture case. Then write `slides.ts`: `findSlides`, `material`, `OwnMove`, `Slide`.
4. `report-leak.test.ts`: slide leak cases first. Then `slideLeak(moves)` in `report-leak.ts`.
   - `LeakMove` gains an optional `winBefore`: the mover's win chance before the move.
   - Each game's moves split into runs of consecutive own plies. A gap in the analyses ends a run.
   - Output: games with a slide, games in the sample, and games with a slide per phase. The phase is the slide's first move, by the existing `phase` rule.
   - Fewer than `MIN_LEAK_GAMES` games with a slide: no leak.
5. `leakCard(moves, { slides })` and `buildReport({ ..., slides })`. Both default to off. Off leaves the report unchanged.
6. Web: `run-report.ts` reads `NEXT_PUBLIC_SLIDES_ENABLED`. Only `true` turns it on. `.env.example` gets the line, set to false.
7. Web: the leak card shows one more line when the slide leak exists. `slideText` in `web/lib/report/format.ts` builds it.
   - Copy: "In 4 of your last 20 games your position slipped over several moves with no single big mistake, mostly in the middlegame."
   - "mostly in the ..." appears only when one phase has the most slide games. A tie drops it.

## Files
- New: `packages/chess-core/fixtures/slides.json`, `packages/chess-core/src/slides.ts`, `packages/chess-core/src/slides.test.ts`, this plan.
- Changed: `packages/chess-core/src/report-leak.ts`, `report-leak.test.ts`, `report.ts`, `index.ts`, `packages/chess-core/fixtures/README.md`.
- Changed: `packages/chess-core-py/tests/test_slides.py`, `test_fixture_coverage.py`.
- Changed: `web/lib/report/run-report.ts`, `format.ts`, `format.test.ts`, `web/app/report/report-cards.tsx`, `report-cards.test.tsx`, `.env.example`.
- Docs: `docs/product/design-notes.md`, `docs/process/session-log.md`. One dated line each.

## Done means
- `npm run typecheck`, `lint`, `format:check` in `packages/chess-core` and `web`: clean.
- `npx vitest run --pool=threads --maxWorkers=1 src/slides.test.ts src/report-leak.test.ts src/report.test.ts src/report-golden.test.ts` in the package: pass.
- `npx vitest run --pool=threads --maxWorkers=1 lib/report app/report` in `web`: pass.
- `uv run pytest packages/chess-core-py/tests/test_slides.py packages/chess-core-py/tests/test_fixture_coverage.py -q -p no:cacheprovider`: pass.
- CI green on the PR.

## Size
About 90 lines of rule code, 60 of leak and wiring, 40 of web, 200 of tests and fixture.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR 2 of the c8 plan only. No coach fact, session item or cash-in link. Pass.
2. Fixed decisions: engine evals only, no LLM. Runs in the browser with the report. Pass.
3. Dependencies: none. One new build flag. Pass.
4. License: own code, ported from our Python. Pass.
5. Security: no endpoint, no secret. The flag is public by design. Pass.
6. Tests: the shared fixture and leak tests come before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 changed code lines. Pass.
9. No speculative code: no detector diff in TypeScript, since the name gate failed. Pass.
10. Plain language: the copy states a count and a phase. Pass.
11. Docs: design notes and session log, named above. Pass.

## Decisions for Shrish
- The instant report analyzes moves from the middlegame on (`analysisJobs`). So it never sees an opening slide. 10 of 30 audit slides started before move 10.
  - Option A: keep the report as is. The opening count stays 0 until a later PR analyzes opening moves.
  - Option B: a later plan adds opening moves to the report analysis. It costs engine time on phones.
  - Recommendation: A now. Decide B with the coach fact (PR 3).
- When to turn the flag on. Recommendation: after Shrish reads the line on his own report.

## Risks
- Partial analyses leave gaps. A gap ends a run, so no slide spans it.
- Lichess evals vary in depth. The hold check limits noise, as in the audit.

## New dependencies, services or top-level folders
- None
