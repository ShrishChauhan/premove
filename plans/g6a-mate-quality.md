# Plan: G6a MATE quality sample and tag map

- Status: built 2026-12-14, gate fail. Self-reviewed. Build thread, no Cowork step.
- Source: steps 1 to 3 of `plans/research-c6-external-labels.md`. Step 4 (prior for combiner PR 2b) is out of scope.
- Branch `feat/mate-quality`.
- Problem: the combiner's move model needs main-reason labels. MATE holds about 490k strategy items in five groups. Before any use, we need to know three things. Is the licence usable? Does the text hold on the board? Is it written per position or filled from a rule template?

## Licence record (step 1, no code)
- Facts checked 2026-12-14. The Hugging Face card carries an "mit" tag. The repo has no LICENSE file.
- The paper (arXiv 2411.06655) and the project site state no dataset licence. The site licence (CC BY-SA 4.0) covers the website only.
- Positions come from Lichess games and puzzles. Stockfish scores the moves. Expert players wrote the strategy text from about 20 phrasings per category.
- The plan's gate asks for a licence file. None exists, so step 1 does not pass as written.
- Shrish allowed the download for offline research only. The data stays out of anything shipped until the authors confirm the licence.
- Record: a MATE line under licences in `docs/product/architecture-stack-and-costs.md`. Queue row: "taken: licence gap accepted for offline research".

## Gate (fixed before reading any item)
- From the research plan: 70 or more of 100 sampled items name a reason that holds on the board.
- From the research plan: the text is not one template per group. It must vary per position.
- Template test: mask squares, piece names and move text in each item. Count distinct masked phrasings per group. One template per group means fewer than 3 distinct phrasings in a group with 10 or more items.
- Both must pass for MATE to stay a prior candidate. Fail on either: drop MATE.

## Sample design (fixed before the run)
1. Source: `<main checkout>/ml/data/mate/v1/strategy.zip`, read-only. Stream it with `zipfile`. No extraction. Skip `__MACOSX` entries.
2. First run prints the keys and one short record, so the reader learns the format.
3. Count lines per `strategy/*.jsonl` file. Draw 100 global line numbers with `random.Random(6).sample`. Collect them in a second pass.
4. For each item, set up the board with python-chess. Check that each move in the item is legal.
5. Claude reads each item against the board. Two judgements:
   - holds: the text names a reason that is true on this board (yes, partly, no).
   - per position: the text refers to this board's pieces, squares or plans, or it is a generic group sentence.
6. Output in the worktree: `ml/data/mate/quality-v1/sample.jsonl` (items and boards) and `judgements.csv`. Both stay gitignored.
7. Docs get counts and 3 or 4 short paraphrased examples. No verbatim text over 15 words.

## Tag map (step 3)
| MATE group | Our fact kinds |
|---|---|
| Material | material balance, captures, SEE |
| Piece activity | outposts, open and half-open files, diagonals, knight routes, reach |
| Pawn structure | isolated, backward, doubled pawns, levers, passed pawns |
| King safety | king reach, king entry, checks and attacks near the king |
| Space | none. Logged as a gap |
- Count items per group in the sample.

## Build
1. Test first: `ml/tests/test_mate_sample.py`. A tiny zip built in the test holds two jsonl files and a `__MACOSX` entry. The reader skips the junk, counts lines and draws a fixed sample for a seed.
2. New module `premove_ml.mate_sample`: stream the zip, count, sample, write `sample.jsonl` with the FEN and a legal-move check. It counts distinct phrasings over the whole set.
   - Added during the build: `text_group` reads the group from the words, and `rule_group` tests a move-type rule against it. The first phrasing count showed the need.
3. The judgements are Claude's reading, written to `judgements.csv` by hand. No code judges the text.

## Files
- `ml/src/premove_ml/mate_sample.py`, `ml/tests/test_mate_sample.py`.
- Docs: `docs/product/architecture-stack-and-costs.md`, `ml/model-cards/concepts.md` ("MATE quality (G6a)"), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -I -m premove_ml.mate_sample --zip <main>/ml/data/mate/v1/strategy.zip --out ml/data/mate/quality-v1`: writes the sample. Target: under 5 minutes.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `ml/tests` with `-p no:cacheprovider` and `--basetemp` inside the worktree: all pass.

## Size
About 120 changed lines of code and 50 of tests. Built: 184 of code and 74 of tests. The group check added 60.

## Self-review (docs/process/review-checklist.md)
1. Scope: steps 1 to 3 only. No prior fit, no combiner change. Pass.
2. Fixed decisions: offline Python. Nothing reaches the product. Pass.
3. Dependencies: none. `zipfile`, `json`, `random` and python-chess exist already. Pass.
4. License: no GPL code copied. MATE data stays out of the repo and the product. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 200 lines. Pass.
9. No speculative code: the reader serves this sample only. Pass.
10. Plain language: each step is one or two sentences. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build. Shrish already allowed the offline download.

## Result (2026-12-14)
- Licence: no LICENSE file and no stated licence. Recorded as a gap. Offline research only, as Shrish allowed.
- Data: 1,365,488 items, 2,730,976 explanations, 200 distinct sentences.
- Hold rate (better move's explanation): 46 yes, 28 partly, 26 no. Fail, also with partly counted (74 is above 70, but the template check fails).
- Template: fail. 20 sentences per group, drawn at a near equal rate. Space adds slots for side and wing.
- A five-branch move-type rule matches MATE's group on 200 of 200 sample explanations. No explanation names this board's squares or pieces.
- The mask test fixed above was too weak. 8 to 19 distinct sentences per group show in the sample, so its letter passes. The per-position rule it served fails, so the gate fails.
- Groups (better moves): activity 67, space 14, king safety 8, material 6, structure 5. Space has no fact kind. Logged as a gap.
- Decision: MATE drops. Step 4 does not run. Combiner PR 2b, if it starts, trains on our labels only.
- Details: `ml/model-cards/concepts.md`, "MATE quality (G6a)".

## Decisions for Shrish (after the build)
- None. The gate failed. Delete the download at will. Nothing reads it now.
