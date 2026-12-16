# Plan: G6f public annotations, human main-reason labels from Lichess studies

- Status: built 2026-12-16, gate fail on the count (532 of 3,000 rows). Read pass, 76 of 100. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/research-c7-public-annotations.md`, row 3 of `plans/research-cycle-07-index.md`.
- Branch `feat/public-annotations`.
- Unblocked: the MATE licence gate no longer applies. G6a dropped MATE as a label source.
- Licence: Shrish's decision of 2026-12-14 in `docs/product/architecture-stack-and-costs.md`.

## Scope
One offline module that fetches public study PGNs, tags comments with phrase rules and keeps rows our detectors confirm. One run on the laptop. One read of 100 rows. No product change.

## Handling rules (fixed)
- Official Lichess API only. One request at a time, 1 second apart. After a 429, wait a full minute. Browser user agent. No token.
- Keep only derived rows: study id, FEN, move, tag, first-named flag and phase. Never the comment text.
- The read keeps the text of a 25% hash pool (5% in the first run, too few at 532 rows) in `read-pool.jsonl`. `--score` deletes it after the read.
- All files stay in `ml/data/public-annotations-v1`, which git ignores. Checked on 2026-12-16 with `git check-ignore`.
- Docs, PRs and reports never quote the text. A paraphrase of a few words at most.

## Collection
- Seed list: about 50 accounts in `ml/data/public-annotations-v1/seeds.txt`, not committed. Claude picks titled players, coaches and teaching accounts by hand. An account whose export holds no chapter drops.
- Widening (once, if the count falls short): titled players from `GET /api/player/top/200/{perf}` for classical, rapid and blitz. `GET /api/study/by/{username}` probes each one. Accounts with 3 or more public studies join the list.
- Change from the research plan: `GET /api/study/by/{username}/export.pgn` exports all public studies of an account in one request. This sends far fewer requests than one per study. Both are official endpoints.
- At most 400 chapters per account, so one account cannot fill the set.
- Resume: `done.txt` lists finished accounts. A rerun skips them.
- Standard chess only. Every commented node counts, variations too. Lichess commands such as arrows and clocks are stripped from the comment.
- Chapters with PGN errors and null moves are skipped. One such chapter stopped the first run.
- Rows are unique by position, move and tag, so copied chapters count once.

## Tags and board checks (fixed before the run)
The tagger matches whole words, case-insensitive. A tag counts only when its board check passes on the move. "Touches" follows the research plan: lands on it, uses the file, or hits the pawn.

| Tag | Phrases | Board check (mover's side unless said) |
|---|---|---|
| outpost | outpost, strong square | the move lands on an own outpost (`outposts` after the move) |
| hole | hole, weak square | the move lands on an enemy hole, or a hole appears that was not there |
| open_file | open file, open c-file and the like | a rook or queen lands on an open file, or the move opens a file |
| half_open_file | half-open, semi-open | a rook or queen lands on an own half-open file, or the move makes one |
| isolated_pawn | isolated, isolani | the move takes or attacks an isolated pawn, or creates one |
| backward_pawn | backward | the same with backward pawns |
| doubled_pawn | doubled | the same with doubled pawns |
| passed_pawn | passed pawn, passer | the moved pawn is passed, or the move creates a passed pawn |
| lever | pawn break, break, lever | the move is a lever (`levers` before the move) |
| rook_on_seventh | seventh rank, 7th rank, second rank, 2nd rank | a rook lands on the seventh (`rooks_on_seventh` after) |
| threat_stopped | prevent, stops, the threat, defends against, parries | `saved` finds a mover's piece safe after the move that was threatened before |
| king_safety | attack on the king, king attack, kingside attack, mating attack, king safety, exposed king | the moved piece gives check or attacks a square next to the enemy king |

- First named: among a comment's confirmed tags, the one whose phrase starts earliest. It feeds the count of which tag people name first, per phase.
- Phase: `dump_extract.phase_of`, the phase rule v1.

## Build
1. Tests first, in `ml/tests/test_public_annotations.py`:
   - comment cleaning strips Lichess commands.
   - commented nodes come from the mainline and variations, with the board before the move.
   - the tagger finds each tag, matches whole words and orders tags by position.
   - one board check per tag family on a hand-made FEN: a pass and a fail.
   - the client waits a minute after a 429 and retries once.
   - rows carry no text field.
2. `ml/src/premove_ml/public_annotations.py`: client, parser, tagger, board checks, run with resume, summary.
3. Run on the laptop in the background. Summary in `summary.json`.
4. Read: 100 rows from the pool, drawn with seed 7. Claude marks each `main` or `not main` in `read.csv`. The pool file is then deleted.

## Gate (from the research plan, fixed before any run)
- At least 3,000 board-checked rows from the seed list. Fewer: report it, and widen the seed list once.
- Claude's read: the tag is the comment's main point in 75 or more of 100 rows.
- Combiner gain: 5 points top-1 over the move model without the rows. The move model does not exist. G5m failed, so combiner PR 2 never started. This part cannot run and counts as not met. The plan's fallback then holds: the counts serve the G12 order only.
- Fail on the read: fix the phrase rules once, then stop.

## Files
- `ml/src/premove_ml/public_annotations.py`, `ml/tests/test_public_annotations.py`.
- Docs: `ml/model-cards/concepts.md` (new section), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- `uv run pytest ml/tests/test_public_annotations.py -q -p no:cacheprovider --basetemp <worktree tmp>`: all pass.
- The run writes `rows.jsonl`, `summary.json` and `read.csv`. No text in rows or summary.

## Size
About 220 lines of code and 120 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: one module, one run, one read. No product change. Pass.
2. Fixed decisions: offline Python, detectors from `premove_chess`. No LLM. Pass.
3. Dependencies: none. python-chess and urllib only. Pass.
4. License: no Lichess code read or copied. The text licence risk is Shrish's documented decision. Text is deleted. Pass.
5. Security: no token, no secret, no endpoint. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. The gate has numbers. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: no move-model hook. Pass.
10. Plain language: one table of rules. Pass.
11. Docs: named above. Pass.
- Risk: "break" and "the threat" are broad. The board check keeps precision, and the read measures it.
- Risk: the seed list is Claude's pick. It favours teaching accounts, so openings may dominate. The summary reports the phase mix.

## Decisions for Shrish
- None before the build. The research plan was approved on 2026-12-14.

## Result (2026-12-16)
- 85 seed accounts after one widening, 52 with public chapters. 1,535 studies, 8,276 chapters and 54,509 comments read.
- 3,046 comments name a tag phrase. 523 pass a board check. 532 rows from 111 studies.
- Count: 532 of 3,000. Fail.
- Read: 76 of 100 rows have the tag as the comment's main point. Pass. Threat stopped is weakest, 5 of 15.
- Combiner gain: not run. No move model exists. Not met.
- Gate: fail. The counts stay as evidence for the G12 order only. Details in `ml/model-cards/concepts.md`, section "Public annotations (G6f)".
- The comment text is deleted. Only derived rows, counts and the read marks remain in `ml/data/public-annotations-v1`.
