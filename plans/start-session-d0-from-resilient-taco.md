# Plan: Session D0, Python port of chess-core

- Status: done (review changes 1 to 5 applied, decisions 1 to 3 as recommended, PRs #35, #36, #37)
- Session: D0 (docs/product/phase-d-decisions.md, session plan table)
- Task: `packages/chess-core-py/` with parsing, win chance, tags and move facts in Python. It reads the same fixtures as the TypeScript package. CI runs both ports. Tests first
- Branch: `feat/py-chess-core` (part 1), `feat/py-chess-core-tags` stacked on part 1 (part 2), `feat/py-chess-core-facts` stacked on part 2 (part 3). See Decision 1
- Date: 2026-10-22

## Context
- E1 is merged (#33, #34 on main at 1d0be7b). `chess` (python-chess 1.11.2, GPL-3.0) is already in `uv.lock` through `ml/`. Phase E decision 2 accepts it for the D0 port.
- The server needs the same tags as the browser for the D4 planner, the D7 transfer check and the recap. Two ports can drift. The shared fixtures in `packages/chess-core/fixtures/` are the guard.
- The fixture README already names four files the Python port must pass: `lichess-50.summary.json`, `move-tags.json`, `report-facts.json`, `board-tags.json`.
- chess.js 1.4.0 prints the en passant square only when an en passant capture is legal (`node_modules/chess.js/dist/cjs/chess.js` line 1931). python-chess `board.fen()` does the same by default (`en_passant="legal"`). So FENs match.

## Scope: which TypeScript modules get ported
| TypeScript file | Python module | Part |
|---|---|---|
| `src/types.ts` | `premove_chess/types.py` | 1 |
| `src/parse.ts` | `premove_chess/parse.py` | 1 |
| `src/players.ts` | `premove_chess/players.py` | 1 |
| `src/win-chance.ts` | `premove_chess/win_chance.py` | 2 |
| `src/clock.ts` | `premove_chess/clock.py` | 2 |
| `src/analysis-jobs.ts` | `premove_chess/analysis_jobs.py` | 2 |
| `src/move-tags.ts` | `premove_chess/move_tags.py` | 2 |
| `src/board-tags.ts` | `premove_chess/board_tags.py` | 3 |
| `src/report-facts.ts` | `premove_chess/report_facts.py` | 3 |

- Out of scope: `report-rates.ts`, `report-cards.ts`, `report-leak.ts`, `report.ts`. The report is built in the browser. D7 ports `rate` and `MIN_SAMPLE` when the transfer check needs them.
- Module names mirror the TypeScript files one to one. A reviewer can then diff a rule side by side.

## Goal
- `from premove_chess import parse_games, analysis_jobs, move_facts` works in any workspace member that adds `premove-chess`.
- Every case in `move-tags.json`, `board-tags.json` and `report-facts.json` passes in Python. `parse_games` matches `lichess-50.summary.json`, the 5 PGN files and every edge case.
- A CI job runs the Python port on any change to the package, the fixtures or the Python lock. The web job already runs the TypeScript port on any `packages/` change. So a fixture change runs both.

## Port rules (plain language)
- Same names in snake_case: `fenBefore` becomes `fen_before`. Tag values stay the same strings (`"rushed-critical"`, `"30-120s"`). D3 and D4 store them in Postgres, so both ports must write the same text.
- Types are frozen dataclasses with `slots=True`. `undefined` becomes `None`. Tag value sets are `Literal` types.
- `Eval` is `Cp | Mate`: two frozen dataclasses, `Cp(cp: int)` and `Mate(mate: int)`. This matches `{ kind: "cp", cp }` and `{ kind: "mate", mate }`.
- `Game.division` is a `Division(middle: int | None, end: int | None)`. `Game.clock` is `GameClock(initial_cs, increment_cs) | None`.
- Python lists accept negative indexes. TypeScript `moves[ply - 1]` gives undefined at ply 0, Python gives the last move. Every such read gets an explicit `ply >= 1` check (`analysis_jobs`, `report_facts`). Every `moves[ply + 1]` read gets a length check.
- python-chess calls: `board.parse_san` and `board.push` for SAN, `move.uci()` for UCI (castling stays `e1g1`), `board.attackers(color, square)` for attackers (pinned pieces still count, as in chess.js), `board.is_check()`, `board.legal_moves`, `board.is_capture(move)` (includes en passant, as chess.js `captured`).
- An illegal SAN raises `ValueError` in python-chess (its move errors subclass it). The parser catches `ValueError` only.
- JavaScript number traps (review change 1). Python `round()` rounds halves to even, JavaScript `Math.round` rounds halves up. Python `%` and `//` follow the divisor's sign, JavaScript `%` follows the dividend's. The ported files use none of these on negatives. A later port of any of them needs a helper with a test. The one `.sort()` sorts square names, and Python `sorted` orders them the same way.
- `AnalyzedMove.pass` is left out. `pass` is a Python keyword and no ported function reads it. D3 adds it if the upload needs it.

## Steps (in order, with file paths)

### Part 1: `feat/py-chess-core` (package, CI, parser)
1. Create `feat/py-chess-core` from main.
2. Create `packages/chess-core-py/pyproject.toml`: name `premove-chess`, `requires-python = ">=3.13"`, dependency `chess>=1.11.2`, `uv_build` backend, `module-name = "premove_chess"`. Same shape as `ml/pyproject.toml`.
3. Root `pyproject.toml`: add `packages/chess-core-py` to `[tool.uv.workspace] members`, `premove-chess = { workspace = true }` to `[tool.uv.sources]`, `packages/chess-core-py/src` to ruff `src`. Run `uv lock` and `uv sync`.
4. `api/Dockerfile` and `workers/Dockerfile`: copy `packages/chess-core-py/pyproject.toml` next to the `ml/pyproject.toml` line. uv checks the lock against every member. The images do not install the package yet.
5. `.github/scripts/ci-changes.sh`: add group `chess_py` with pattern `^(packages/chess-core-py/|packages/chess-core/fixtures/|pyproject\.toml$|uv\.lock$|\.python-version$)`. `ci.yml` sets it true on main. A change to `packages/chess-core-py/pyproject.toml` also sets docker true (the images copy it).
6. `.github/workflows/ci.yml`: add output `chess_py` to `changes`, and job `chess-core-py` modeled on the `ml` job: checkout, setup-uv, `uv sync --locked`, `uv run mypy packages/chess-core-py/src packages/chess-core-py/tests`, `uv run pytest packages/chess-core-py/tests -q --tb=short`.
7. Tests first: `packages/chess-core-py/tests/conftest.py` (fixture path, `read_fixture`, `eval_from_json`) and `tests/test_parse.py`, a port of `parse.test.ts`: 50 games parse with no skips, one move per SAN token, clocks on plies 0 and 1, division passes through, `fen_before` chains through python-chess, summary matches `lichess-50.summary.json`, the PGN comparison for 5 games (regex port of `pgnMoves`), every edge case (skip reasons, 13 lines, castling, promotion and en passant UCIs). Add `tests/test_players.py` (port of `players.test.ts`). Run them and watch them fail.
8. Write `src/premove_chess/types.py`, `parse.py`, `players.py`, `__init__.py` (exports, like `src/index.ts`). Google docstrings on every public function, as ruff rule D requires.
9. Run the checks (see Done means). Commit. Push. Open PR "Session D0 part 1". Confirm CI is green.

### Part 2: `feat/py-chess-core-tags` (win chance, clock, jobs, move tags)
10. Create `feat/py-chess-core-tags` from `feat/py-chess-core`.
11. Tests first, ports of the TypeScript tests: `tests/test_win_chance.py` (the inline cases of `win-chance.test.ts`), `tests/test_clock.py` (`clockReal`, `clockSynthetic`, `moveBudget` from `move-tags.json`), `tests/test_analysis_jobs.py` (all 8 cases of `analysis-jobs.test.ts`; the last-move case plays the move with python-chess), `tests/test_move_tags.py` (`errorClass`, `phase`, `criticality`, `timeUse` from `move-tags.json`). Add `fixture_game` to `conftest.py`, a port of `fixtureGame` in `test-fixtures.ts`. Watch them fail.
12. Write `win_chance.py`, `clock.py`, `analysis_jobs.py`, `move_tags.py`. Keep every threshold a named module constant with the TypeScript name in upper snake case (`INACCURACY_DROP`, `CLOCK_BUCKET_LIMITS_S`).
13. Run the checks. Commit. Push. Open PR "Session D0 part 2" with base `feat/py-chess-core`. Confirm CI is green.

### Part 3: `feat/py-chess-core-facts` (board tags, move facts, docs)
14. Create `feat/py-chess-core-facts` from `feat/py-chess-core-tags`.
15. Tests first: `tests/test_board_tags.py` (`center`, `hangingPieces`, `hangsPiece`, `missedCapture`, `splitObvious` from `board-tags.json`), `tests/test_report_facts.py` (every case of `report-facts.json`; drop within 0.001 as `toBeCloseTo(x, 3)` does, every other field exact). A small key map in the test turns fixture camelCase keys into dataclass fields. Watch them fail.
16. Write `board_tags.py` and `report_facts.py`. Add `tests/test_fixture_coverage.py` (review change 2): for each of the four fixture files, the Python tests must touch every case name in the file. Names come from the JSON, never a hard-coded count.
16a. `ml/src/premove_ml/themes.py`: change only the comment on line 76 to "E2 replaces this with `premove_chess.board_tags`, with a rules version bump" (review change 3). No code change in `ml/`.
17. Docs step (see Docs).
18. Run the checks. Commit. Push. Open PR "Session D0 part 3" with base `feat/py-chess-core-tags`. Confirm CI is green.
19. Run /handoff on `feat/py-chess-core-facts`, before merge review. HANDOFF lists the three-level merge order (review change 4): merge #1 with `--squash` (no `--delete-branch`), retarget #2 to main, merge main into part 2, green CI, merge #2 (no `--delete-branch`), retarget #3, merge main into part 3, green CI, merge #3 with `--delete-branch`, then delete the two remote part branches.

## Files to create or change
- New: `packages/chess-core-py/pyproject.toml`, `README.md`, `src/premove_chess/{__init__,types,parse,players,win_chance,clock,analysis_jobs,move_tags,board_tags,report_facts}.py`, `tests/{conftest,test_parse,test_players,test_win_chance,test_clock,test_analysis_jobs,test_move_tags,test_board_tags,test_report_facts}.py`.
- Changed: root `pyproject.toml`, `uv.lock`, `api/Dockerfile`, `workers/Dockerfile`, `.github/scripts/ci-changes.sh`, `.github/workflows/ci.yml`, docs listed below, `HANDOFF.md`.
- Not changed: anything in `packages/chess-core/` except two README files. The fixtures stay as they are.
- Size estimate: part 1 about 450 lines, part 2 about 450, part 3 about 400.

## Tests (written first for chess logic)
- Every test reads `packages/chess-core/fixtures/` through `conftest.py`. No fixture is copied into the Python package.
- Parametrize fixture cases with `pytest.mark.parametrize(..., ids=[c["name"] ...])`, the Python form of `it.each(...)("$name")`.
- Cases whose `expected` key is missing expect `None`, as TypeScript expects undefined.
- Ported inline tests: all of `win-chance.test.ts`, `clock.test.ts`, `players.test.ts`, `parse.test.ts`, `analysis-jobs.test.ts`, plus the two inline cases in `move-tags.test.ts` and `clock.test.ts` (no lines, no clock).
- Extra Python-only tests for the index trap: `analysis_jobs` on a game where the user is White and ply 0 is in range (middle 0) gives no `lichess` evals for ply 0. `move_facts` at ply 0 treats `previous` as missing.

## Done means (each check has a command and its expected result)
- `uv sync --locked`: exits 0.
- `uv run pytest packages/chess-core-py/tests -q --tb=short`: all pass, 0 skipped.
- `uv run mypy packages/chess-core-py/src packages/chess-core-py/tests`: "Success: no issues found".
- `uvx pre-commit run --all-files`: ruff, ruff-format and the other hooks pass.
- `npm test -w @premove/chess-core`: still passes (fixtures unchanged).
- `printf 'packages/chess-core/fixtures/move-tags.json\n' | bash .github/scripts/ci-changes.sh`: prints `python=false ml=false web=true docker=true chess_py=true`.
- `printf 'packages/chess-core-py/src/premove_chess/parse.py\n' | bash .github/scripts/ci-changes.sh`: `chess_py=true`.
- `printf 'packages/chess-core-py/pyproject.toml\n' | bash .github/scripts/ci-changes.sh`: `docker=true` and `chess_py=true` (review change 5).
- On each PR: the `chess-core-py` job and the `web` job are green. The docker job builds both images with the new member.

## Docs (what this change updates)
- New `packages/chess-core-py/README.md`: what it is, entry points, port rules (snake case, same tag strings, the index trap), how to test, where to read more. Same headings as `packages/chess-core/README.md`.
- `packages/chess-core/README.md`: one line under "What it is" naming the Python port. Rule: a tag change edits both ports in the same PR.
- `packages/chess-core/fixtures/README.md`: replace "The Phase D Python port must" lines with "`packages/chess-core-py` reads this file".
- `docs/how-to/add-a-tag.md`: new step after step 10. Port the tag to `packages/chess-core-py`, run `uv run pytest packages/chess-core-py/tests -q`. Update the last rule to present tense.
- `docs/how-to/add-a-ci-path-rule.md` "Rules that already apply" and `README.md` CI section: the `chess-core-py` job and what triggers it.
- `ARCHITECTURE.md`: a row for `packages/chess-core-py/` with entry point `src/premove_chess/__init__.py`.
- `docs/reference/glossary.md`: one entry, "Python port": `packages/chess-core-py`, import name `premove_chess`.
- `docs/product/phase-d-decisions.md`: a result line "D0 done on <date>" under the session plan table.
- Docstrings: Google style on every public function and constant, carrying the TSDoc text over.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **How to split the work.** Option A: three stacked PRs as above, each about 400 to 450 lines. Option B: two PRs (parser and clock, then tags and facts), each about 650 lines. Recommendation: A. The guardrail says split over about 400 lines, and the E1 PR at 674 lines was logged as an issue.
2. **CI shape.** Option A: a new `chess-core-py` job for the Python port. The web job keeps running the TypeScript port, and both trigger on a fixture change. Option B: one new job that runs both ports, which installs Node and Python. Option C: fold the Python tests into the existing `python` job. Recommendation: A. It follows the `ml` job pattern, adds no duplicate TypeScript run, and needs no Postgres service. C risks test file name clashes with `api/tests`.
3. **Who depends on the package now.** Option A: nobody yet. D3 and D4 add `premove-chess` to `workers` or `api` when they first import it. Option B: add it to `api` and `workers` now. Recommendation: A. The guardrail says no code for later needs.

## Risks and things out of scope
- python-chess accepts a few non-standard SAN forms that chess.js may reject. Lichess sends standard SAN, and the illegal-move edge case covers the reject path. A drift would show as a different skip count on a real export.
- Float math: `math.exp` and `Math.exp` can differ in the last bit. Every threshold comparison in the fixtures has margin, and the drop check uses 0.001 tolerance as TypeScript does.
- Out of scope: report cards, rates, leaks and `buildReport` in Python. Database storage of move facts. Any API or worker code.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- New uv workspace member `packages/chess-core-py/` (named in phase D decision 7). Not a top-level folder: `packages/` exists.
- `chess` (python-chess) 1.11.2, GPL-3.0, for `premove-chess`. Already locked in `uv.lock` for `ml/` and accepted in Phase E decision 2. Server side only, never shipped to the browser.
- New CI job `chess-core-py` (Decision 2). No new service.

## Review (Cowork, 2026-10-22)

Verdict: approved with changes. The port mirrors the TypeScript files one to one, reads the shared fixtures in place and names the index trap. That is what keeps two ports from drifting. Scope is right: the report stays in the browser.

### Required changes
1. JavaScript number traps, as port rules in the README and the plan. Cowork checked the ported files today: they use no `Math.round`, `Math.trunc` or `%` on negatives, and the one `.sort()` (`board-tags.ts` line 78) sorts square names, which Python `sorted` orders the same way. Write the rules down anyway, so later ports stay safe: Python `round()` rounds halves to even, JavaScript `Math.round` rounds halves up. Python `%` and `//` follow the divisor's sign, JavaScript `%` follows the dividend's. A port of any of these needs a helper with a test.
2. One cross-port drift test. Add `tests/test_fixture_coverage.py`: for each of the four fixture files, the Python tests must touch every case name in the file. A new TypeScript fixture case then fails the Python job until someone ports it. Read the names from the JSON. Do not hard-code a count.
3. E1 duplicate. `ml/src/premove_ml/themes.py` says "D0 builds the Python port and replaces this". Do not touch `ml/` in D0. Changing it would move the E1 scores without a rules version bump. Change only that comment to "E2 replaces this with `premove_chess.board_tags`, with a rules version bump", in part 3.
4. Stacked merge order in HANDOFF. Three levels this time. /handoff writes the exact commands: merge #1 with `--squash` (no `--delete-branch`), retarget #2 to main, merge main into part 2, green CI, merge #2 (no `--delete-branch`), retarget #3, merge main into part 3, green CI, merge #3 with `--delete-branch`, then delete the two remote part branches.
5. Done means for docker. The `printf` check for `packages/chess-core-py/pyproject.toml` must print `docker=true`, like the `ml/pyproject.toml` rule. Add it to the list.

### Decisions (all accepted as recommended)
1. Three stacked PRs.
2. A separate `chess-core-py` CI job.
3. No package depends on `premove-chess` yet. D3 and D4 add it when they first import it.

### Notes, no action
- Leaving out `AnalyzedMove.pass` is fine. If D3 needs it, name the field `pass_` and map it in the upload schema.
