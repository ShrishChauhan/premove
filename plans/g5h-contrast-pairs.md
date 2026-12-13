# Plan: G5h contrasting pairs, offline picker

- Status: built 2026-12-14. Gate fail. Self-reviewed, build thread, no Cowork step.
- Source plan: `plans/research-c1-contrasting-cases.md` (approved). Branch `feat/contrast-pairs`.
- Scope: the offline pair picker and its labelled check only. No session item type and no UI. Those wait. Phase F screens are on hold.

## Change from the source plan
- The source plan splits A from B with the G5g relevance threshold. That gate failed (AUC 0.441, see "Relevance (G5g)" in `ml/model-cards/concepts.md`).
- This build splits them with the label-round meaning pass (`label_rounds.meaning`, pass 2) plus concept reach from G5f (`premove_chess.concepts.square_reach` and `file_reach`).
- Risk: G5f found that a reach filter dropped squares Shrish marked meaningful. So B needs a wide gap: out of reach within 3 moves, not just past 2.

## Positions
- Source: the Lichess dump sample `ml/data/dumps/positions-v2/<month>/*.parquet`, as `sts_agreement._sheet_fens` reads it. Queried with DuckDB, 2 threads, 1 GB memory.
- Filter: rapid games, ply 16 or later, one game in 50 by hash, md5 order, 3000 rows, one position per game.
- Each position keeps its rating band: the mean of both ratings, in 400-point bands.
- The worktree has no data folder. `--dump` points at the main checkout's dump folder. Read only.

## Pair rule
- Kinds: hole, outpost, half-open file, open file, isolated pawn, backward pawn. Five pairs per kind, 30 in all. A kind short of pairs gives its places to the next kind in order.
- Candidates come from `premove_chess.concepts`: `holes`, `outposts`, `open_files` (each side), `half_open_files`, `isolated_pawns`, `backward_pawns`. The raw lists, not the usable-file lists, so an unreached file can be a B.
- Reach per kind:
  - Hole of a side: `square_reach` of the other side to the square. That side uses the hole.
  - Outpost of a side: `square_reach` of that side to the square.
  - Open or half-open file of a side: `file_reach` of that side.
  - Isolated or backward pawn: the enemy's reach to the pawn. The lower of `square_reach` to its square and `file_reach` to its file. The file counts only when no enemy pawn stands on it.
- Grade A: pass 2 says meaningful and not borderline, and reach is 2 or less.
- Grade B: pass 2 says not meaningful, or reach is None (no piece gets there within 3 moves).
- Neither: reach 3, or a borderline meaningful call. These never enter a pair.
- A B position may hold no A or neither finding of the same kind. One board, one story.
- Material: the sum of piece values on the board (pawn 1, knight 3, bishop 3, rook 5, queen 9), both sides, kings out. A and B differ by 3 points or less. Queens are on in both or off in both.
- Rating band: A and B share the band.
- Each position enters one pair at most. Fixed seed 1. A and B lists shuffle by kind, then each A takes the first free B that matches.

## Output
- Folder `ml/data/contrast-pairs-v1/` (gitignored), an `audit_ui` folder with one item per pair.
- The two boards appear as position 1 and position 2. The seed decides which one is A, so the order hides the answer.
- Sentence: both findings, such as "Position 1: White hole e5. Position 2: Black hole d4."
- Question: "In which position does the hole matter?" Answers: 1, 2 or unclear.
- Explanation per position, engine-free, from the finding text and the reason. Shown only after an answer, through the hidden file. Example: "White hole e5 matters. Black can bring a knight or bishop there in 1 move."
- `pairs.csv` holds every pair, its grades, reach, material and Claude's label.

## Audit page change
- `audit_ui` shows a second board when a claim row has `analysis_url_b`.
- `audit-labels.json` may list `verdicts`. The page then shows those buttons and the server accepts only those values. Without it, correct and incorrect stay.
- Existing audit folders keep working. Tests cover both.

## Labelled check (label-round method)
- Pass 1: python-chess only, from `label_rounds.rule_findings`. It confirms the finding on both boards. File kinds need only the pawn count on the file, because pass 1's file rule includes reach.
- Pass 2: the meaning call on both boards is not borderline.
- Clear needs both passes. Unclear gives a written reason.
- Then Claude reads every pair as boards and writes a note. A disagreement with the code label is written as a note marked [Claude], and the code rule gets fixed when the note shows a rule gap.
- Gate, from the source plan: 85% of pairs (26 of 30) judged clear by Claude.
- Shrish's audit: `label_rounds.sample` picks the share per kind plus every unsure pair. Claude's label stays hidden until he answers. His answer agrees when he picks the A position.
- Reported as Claude's result pending Shrish's sample.

## Files
- `ml/src/premove_ml/contrast_pairs.py`: dump query, candidates, grades, material, pairing, labels, folders, score, CLI.
- `ml/tests/test_contrast_pairs.py`: tests first. Material sum and match. Grades A, B and neither. Pair rule: same kind, material, band, one use per position, B with no A finding of its kind. Labels. Folder layout.
- `ml/src/premove_ml/audit_ui.py`, `audit_ui.html`, `ml/tests/test_audit_ui.py`: second board and custom verdicts.
- Docs: `ml/model-cards/concepts.md` (Contrasting pairs (G5h)), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -m premove_ml.contrast_pairs --dump <main checkout dump folder> --build`: 30 pairs or a stated shortfall.
- `... --sample-audit`: the audit folder for Shrish.
- `uv run ruff format --check`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`.
- `uv run --package premove-ml pytest ml/tests -q --tb=short -p no:cacheprovider --basetemp <worktree tmp>`.

## Size
About 300 lines of code, 150 of tests, 40 for the page. One PR.

## Self-review (docs/process/review-checklist.md)
1. Scope: the picker and its check only. No item type, no web code. Pass.
2. Fixed decisions: offline Python, no engine. Pass.
3. Dependencies: none. DuckDB and python-chess exist already.
4. License: no copied code. Pass.
5. Security: the page listens on 127.0.0.1 only, as before. No secret. Pass.
6. Tests: named above, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: the page change serves this audit only. Pass.
10. Plain language: decisions below. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build. The relevance swap is fixed by the G5g result.
- After his sample: under 90% agreement, he labels all 30 (the evaluation-round rule).

## Result (2026-12-14)
- 2891 positions, 30 pairs: 7 hole, 7 outpost, 3 half-open file, 1 open file, 6 isolated, 6 backward.
- Claude's board reading found rule gaps twice. The rules changed (see the card table), then the reading ran again.
- Round 3: 24 of 30 clear (80%). Gate fail. Each unclear pair has a bigger tactic on board A.
- Shrish's sample: 18 pairs in `ml/data/contrast-pairs-v1/audit`. Pending.
- Build changes after the plan: a balance check (no board more than 2 points up), any enemy piece for pawn reach, empty B squares, no king, rook or queen on a B file. A `review.json` holds Claude's board reading and overrides the code label.
- Size: about 460 lines of code, 210 of tests, 30 for the page. Over the 400-line guide by the review and balance rules. One module, so one PR.
