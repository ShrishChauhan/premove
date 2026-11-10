# Plan: Session E4, dump extraction job on Kaggle

- Status: in progress (step 17 done, full run launched)
- Session: E4
- Task: Streaming filter of one Lichess monthly dump into a sharded Parquet of positions. Slice run on the laptop, then launch the full month on Kaggle with the E2a runner.
- Branch: `feat/dump-extract` (part 1), `feat/dump-extract-kaggle` (part 2), `feat/dump-extract-run` (part 3, launch record)
- Date: 2026-11-10

## Context (from HANDOFF.md)
- E2a is done. The theme feature run finished on Kaggle. PR #51 records it and waits for Cowork review.
- The Kaggle runner (`ml/src/premove_ml/kaggle_run.py`, `ml/kaggle/kernel.py`) knows one job only: theme features. E4 makes it run a second job.
- No failing tests. Last run: `uv run pytest ml/tests -q`, 99 passed.
- Next step per HANDOFF: E4, reusing `kaggle_run` and the shard, progress and manifest rules.
- Facts checked today: the October 2026 dump `lichess_db_standard_rated_2026-10.pgn.zst` is 30,982,323,881 bytes. `sha256sums.txt` lists it. `zstandard` is not installed. The laptop runs Python 3.13.16, so the 3.14 stdlib `compression.zstd` is not available.

## Goal
- `premove_ml.dump_extract` streams one monthly dump over HTTP, never stores it, and writes Parquet shards of positions.
- Filters: rapid and classical, both players rated 1600 or more, no BOT players, every move has `%clk` and `%eval`.
- Each row is one position before a move, with clock, eval, ratings and phase.
- It follows the long-job rules: numbered shards, rerun skips finished shards, `progress.json`, `manifest.json`, `--limit-games` sample mode.
- `kaggle_run` runs it on Kaggle CPU next to the theme job.

## Design (plain language)

### Streaming and shards
- One process (the reader) downloads the `.zst` with urllib and the browser user agent from `puzzles.py`. It decompresses with `zstandard` in 16 MB chunks.
- The reader splits the text into games at each `[Event ` header that follows a blank line. A game cut by a chunk edge carries over to the next chunk.
- Shard rule v1: shard k holds raw games k*G to (k+1)*G-1 of the dump, in file order. G is 1,000,000 by default (`--shard-games`). October has about 100 shards.
- The reader checks only the header lines of each game (cheap byte search). Kept games of one shard go to a worker pool as one task. The worker parses them with python-chess and writes `shard-0000.parquet.part`, then renames it.
- At most `workers + 1` shards are in flight, so memory stays flat.
- Resume: a rerun reads `progress.json`. It still decompresses the stream from the start, but for finished shards it only counts game headers. It parses nothing there.
- Network drop: the reader reopens the URL with an HTTP `Range` header at the byte it reached and feeds the same decompressor. Up to 5 retries.
- sha256: the reader hashes the compressed bytes while it streams. A full run compares the hash with Lichess `sha256sums.txt`. A mismatch stops the job with no manifest.
- Time budget: `--stop-after-s` stops reading new shards after that many seconds. In-flight shards finish, `progress.json` is written, exit code 0, no manifest. Kaggle then saves the output before its 12 h limit. The Kaggle job passes 39,600 s (11 h).
- Progress: compressed bytes read against `Content-Length` gives the share done and time left. No rows in the file.
- Same file on resume (review change 2): `progress.json` records the source `Content-Length` and `Last-Modified` at the start. A resume that sees other values exits 1 with a clear message.
- Early stop is visible (review change 3): a `--stop-after-s` stop writes `stopped_early: true` and the shards reached into `progress.json`. `kaggle_run status` and `fetch --job dump` print "stopped early, N of M shards".

### Filters (header pass, then move pass)
- Rated standard games only (the dump holds only these).
- Speed by the Lichess rule: estimated seconds = base + 40 × increment. Rapid is 480 to 1499 s. Classical is 1500 s or more. Correspondence (`TimeControl "-"`) is out.
- `WhiteElo` and `BlackElo` both 1600 or more. A `?` rating is out.
- `WhiteTitle` or `BlackTitle` of `BOT` is out.
- Movetext contains `%eval` and `%clk`.
- Selection bias count (review change 1): games that pass speed, rating and BOT filters but lack `%eval` are counted as `no_eval`. The count goes into `progress.json`, the manifest and the data card. The data card Limits section names the bias: analysed games lean toward games players wanted to review.
- Move pass: every move needs `%clk`. Every move needs `%eval`, except the last move of a game that ends in mate (Lichess gives no eval there). A game that fails is skipped and counted by reason. Illegal SAN is skipped and counted.

### Row schema (positions v1, one row per ply)
- `game_id` (from `Site`), `split` (rule v1 on `game_id`, reusing `premove_ml.split.split_of`), `ply` (1 based), `speed`, `base_s`, `inc_s`.
- `fen_before`, `uci`, `mover` (`w` or `b`), `mover_elo`, `opp_elo`.
- `clock_before_s`, `clock_after_s`, `opp_clock_s`, `think_s`. Think time = clock before minus clock after plus increment. Each side's first move gets no increment (Lichess rule, CLAUDE.md lesson). Negative values clamp to 0 and are counted.
- `eval_before_cp`, `eval_before_mate`, `eval_after_cp`, `eval_after_mate`. White's view, as Lichess writes it. Ply 1 has no eval before (null).
- `pieces` (non-pawn, non-king pieces on the board) and `phase`.
- Phase rule v1: endgame when `pieces` is 6 or fewer. Middlegame when ply is 20 or more, or `pieces` is 10 or fewer. Else opening. Ply 20 matches the product default in `packages/chess-core/src/move-tags.ts`. The piece thresholds follow the Lichess game divider's described rule. We write our own code, nothing is copied. `pieces` stays in the row so E5 can change the rule.
- Review change 4: the product takes phase from Lichess `division`. Dumps have no division, so phase v1 is our own approximation. The data card says so, and says E5 compares calibration by phase with this caveat.
- `result`, `termination`.
- No think-time or blunder features here. E5 and E6 compute those from `fen_before`.

### Kaggle runner (part 2)
- `kaggle_run.py` gets a job table: `theme` (today's behavior, the default) and `dump`. Each job names its kernel slug, module, attached datasets, input files, output folder and manifest logger.
- New flag `--job theme|dump`. Today's commands keep working unchanged.
- `dump` kernel `shrishchauhan/premove-dump-extract`: private CPU script, internet on, only the code dataset attached.
- `job.json` gains `module`, `inputs` (file names the kernel finds under `/kaggle/input`) and `out`. `kernel.py` builds the command from `job.json` instead of hard-coding the theme job.
- `fetch --job dump` places new shards under `ml/data/dumps/` and logs one MLflow run in the `dump-extract` experiment.
- Workers on Kaggle: 3. The reader needs the fourth core.

## Steps (in order, with file paths)

Part 1, branch `feat/dump-extract` from main:
1. `git checkout -b feat/dump-extract main`.
2. Add `zstandard` to `ml/pyproject.toml` with `uv add --package premove-ml zstandard`. Check that only `zstandard` changed in `ml/pyproject.toml` and `uv.lock`.
3. Write `ml/tests/test_dump_extract.py` first (list below). Fixture games are short hand-written PGN strings inside the test file, compressed with `zstandard` into `tmp_path`. No real dump data enters the repo.
4. Write `ml/src/premove_ml/dump_extract.py`. Reuse `_take_lock`, `_read_json`, `_write_json` and `_code_state` from `premove_ml.theme_features`, as `kaggle_run.py` already does. Reuse `USER_AGENT` from `premove_ml.puzzles` and `split_of` from `premove_ml.split`.
5. `uv run pytest ml/tests -q --tb=short`, `uv run ruff check ml`, `uv run ruff format --check ml`, plus the type check CI runs on `ml/`.
6. Laptop slice run, 2 workers, about 60 MB downloaded:
   `uv run --package premove-ml python -m premove_ml.dump_extract --month 2026-10 --limit-games 200000 --shard-games 50000 --workers 2`
   Writes `ml/data/dumps/positions-v1/2026-10-sample/`. Check free RAM first.
7. Summarize the slice with DuckDB, counts only: rows, games kept, skip reasons, rows per split, phase and speed counts, null rates of the eval and clock columns, run time. No row is printed.
8. Extrapolate the full run from the slice: kept-game rate, rows, output size, hours on Kaggle. If the estimate passes 8 h, stop and re-plan with Cowork before part 2.
9. `ml/README.md`: a "Dump extraction" section with the slice command, filters, schema and rule versions. `ARCHITECTURE.md`: add `dump_extract.py` to the code map.
10. Commit, push `feat/dump-extract`, open PR (part 1), check CI.

Part 2, branch `feat/dump-extract-kaggle` from `feat/dump-extract` (PR base is part 1's branch until it merges):
11. Update `ml/tests/test_kaggle_run.py` first: the theme tests stay green unchanged, plus new dump tests (list below).
12. Change `ml/src/premove_ml/kaggle_run.py` (job table, `--job`) and `ml/kaggle/kernel.py` (command from `job.json`).
13. Tests and lint as in step 5.
14. Commit, then a Kaggle sample with the same `--limit-games 200000` and `--shard-games 50000` as the laptop slice (review change 5): `uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --user shrishchauhan --limit 200000 --shard-games 50000`. Watch `status`, then `fetch --job dump`. Compare its counts with the laptop slice. They must match exactly per shard (same games, same code).
15. Push the branch, open PR (part 2), check CI.

Part 3, branch `feat/dump-extract-run` from `feat/dump-extract-kaggle`:
16. Full launch from the part 2 commit: `uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --user shrishchauhan`. Confirm `status` shows running.
17. Docs: E4 launch line in `docs/product/phase-e-decisions.md`, the session log, plan status. Data card skeleton `ml/model-cards/dump-positions.md` with filters, schema, rule versions, slice numbers and "full counts pending".
18. Push, open PR (part 3), confirm CI is green, run /handoff. /handoff comes before merge review. HANDOFF names the next step: when the job ends, `fetch --job dump`, fill the data card with the manifest counts.

## Files to create or change
- Create `ml/src/premove_ml/dump_extract.py` (about 330 lines).
- Create `ml/tests/test_dump_extract.py` (about 250 lines).
- Change `ml/pyproject.toml`, `uv.lock` (`zstandard`).
- Change `ml/src/premove_ml/kaggle_run.py`, `ml/kaggle/kernel.py`, `ml/tests/test_kaggle_run.py` (part 2, about 150 lines).
- Change `ml/README.md`, `ARCHITECTURE.md`, `docs/product/phase-e-decisions.md`, session log, this plan's status.
- Create `ml/model-cards/dump-positions.md` (part 3).
- Part 1 lands near 600 lines with tests. Code alone is about 330. If the reviewer wants the 400 rule on code plus tests, split the stream reader (steps 3 to 4, streaming, shards, resume) from the game parser into two PRs.

## Tests (written first for chess logic)
`ml/tests/test_dump_extract.py`:
- Header filter: keeps rapid (600+0) and classical (1800+0). Drops blitz (180+2), the 479 s edge, correspondence `-`, a 1599 rating, a `?` rating, a BOT title, a game without `%eval`, a game without `%clk`.
- Speed edges: 480 s is rapid, 1500 s is classical, 300+5 (500 s) is rapid.
- Rows of a 6-ply game: 6 rows, ply 1 `fen_before` is the start FEN, `uci` values match, `mover` alternates.
- Evals: ply 1 eval before is null. Ply n eval before equals ply n-1 eval after. `#-3` parses to mate -3 with cp null.
- Clocks: first move clock before equals base. Think time adds the increment except on each side's first move. A clock gain past the increment clamps to 0 and is counted.
- Phase v1 edges: 11 pieces at ply 19 is opening, ply 20 is middlegame, 10 pieces is middlegame, 6 pieces is endgame. Test FENs keep both kings (CLAUDE.md lesson).
- Split: `split` equals `split_of(game_id)`.
- Skips: a missing eval on a middle move, a missing clock, an illegal SAN. Each counts under its reason. Last move of a mated game without eval is kept.
- Splitter: a game cut across two chunks comes out whole. The raw game count is exact.
- Job on a fixture `.zst` with 3 shards: shard files, `progress.json` with no row data, manifest counts. Rerun skips done shards and does not parse them. `--limit-games` caps raw games. `--stop-after-s 0` leaves no manifest and exits 0, the rerun finishes.
- sha256 mismatch against `--expect-sha256` stops with exit 1 and no manifest.
- Range resume: a fake opener fails mid-stream, the reader reopens at the right byte, output equals the clean run.
- Lock: a second run refuses while a live process holds the lock (reused helper).
- `no_eval` counts games that pass speed, rating and BOT filters but lack `%eval`. It appears in progress and manifest.
- Resume with another `Content-Length` or `Last-Modified` (fake opener) exits 1 with a clear message.
- `--stop-after-s 0` writes `stopped_early: true` and the shard count reached.

`ml/tests/test_kaggle_run.py` additions:
- Dump kernel metadata: private CPU script, internet on, only the code dataset.
- `push --job dump` writes `job.json` with module `premove_ml.dump_extract`, the month, `--stop-after-s 39600`, 3 workers, and no puzzle sha256.
- `fetch --job dump` places new shards under `dumps/` and keeps existing ones.
- `status --job dump` and `fetch --job dump` print "stopped early, N of M shards" when the progress file says so.
- Theme tests pass unchanged.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q --tb=short`: all pass, 99 old plus the new ones.
- `uv run ruff check ml` and `uv run ruff format --check ml`: no findings.
- Slice run: exit 0, manifest present in `ml/data/dumps/positions-v1/2026-10-sample/`, DuckDB row count equals the manifest rows.
- Kaggle sample: `kaggle_run status --job dump` shows complete. Fetched counts equal the laptop slice counts.
- Full launch: `kaggle_run status --job dump` shows running. Version number recorded in the PR.
- CI green on all three PRs.
- After the job ends (next session): data card filled with manifest counts and filters.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Module and function docstrings in `dump_extract.py` and the changed runner.
- `ml/README.md`: dump extraction section and the `--job` flag.
- `ARCHITECTURE.md` code map.
- `docs/product/phase-e-decisions.md`: E4 launch line.
- `ml/model-cards/dump-positions.md`: data card skeleton.
- Glossary: add "shard rule" only if it is missing.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Which month. A: October 2026, the newest, 31 GB (recommended). It matches today's rating pool and Lichess has published its checksum. B: an older, smaller month, faster but older data.
2. Filters. Recommended: the list under "Filters", with all terminations kept and stored as a column. E5 and E6 can then drop time forfeits or abandoned games themselves. Option: drop abandoned games now.
3. The 12 h Kaggle limit. Recommended: stop cleanly at 11 h, and re-plan before launch if the slice predicts more than 8 h. Expected run is 1 to 3 h. A two-kernel resume is out of scope until it is needed.
4. Phase rule v1 as described. Recommended, because it matches the product's ply-20 default and keeps the piece count for later changes.
5. All plies per game (recommended), or skip the first 10 opening plies to save space. The slice gives the size. E5 can filter later.

## Risks and things out of scope
- Out of scope: think-time and blunder features, models, the full data card numbers (next session after the job ends), a second month.
- The header pass is pure Python over about 100 million games. The slice measures its speed. If it is the bottleneck, the 8 h check catches it.
- Kaggle output limit is 20 GB. The slice estimate checks the output size. Expected under 3 GB.
- Kaggle may lose output when it kills a kernel at 12 h. The 11 h stop prevents that.
- E5 and E6 train on the laptop with 8 GB RAM. They must use DuckDB or Polars lazy scans on these shards, never pandas on the whole set.
- The Lichess download can throttle on the laptop. The slice reads only the first 60 MB.
- `split` here uses game ids. It is a separate frozen split from the puzzle split.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `zstandard` (Python, BSD-3-Clause). Reason: stream-decompress the `.pgn.zst` dump. Python 3.13 has no zstd in the stdlib (it arrives in 3.14). DuckDB reads zstd CSV but cannot parse PGN. The `zstd` CLI is not on the Windows laptop and is not certain on Kaggle.
- New Kaggle kernel `shrishchauhan/premove-dump-extract`, private. Same account and code dataset as E2a.
- No new top-level folder. Output goes to the gitignored `ml/data/dumps/`.

## Review (Cowork, 2026-11-10)

Verdict: approved with changes. The design is sound: one streaming reader, header filter before any parsing, bounded shards in flight, Range resume, the sha256 check, and a clean stop before Kaggle's limit. My rough estimate agrees with yours: about 100 million games, of which a few hundred thousand pass all filters, so the parse is small and the run is bound by download and decompression. The slice will tell.

### Required changes
1. Measure the selection bias. Only games someone asked Lichess to analyze carry `%eval`, so the kept set leans toward games players wanted to review (often losses and sharp games). This matters for the blunder-risk model's calibration in E6. Count games that pass the speed, rating and BOT filters but lack `%eval`, and put that count in `progress.json`, the manifest and the data card. The data card's Limits section names the bias.
2. Same file on resume. Shards are defined by raw game order in the file, so a resume must read the same file. Record `Content-Length` and `Last-Modified` in `progress.json` at the start. A resume with different values exits 1 with a clear message. Test it with the fake opener.
3. Make an early stop visible. When `--stop-after-s` ends the run, `progress.json` gets `stopped_early: true` and the shard count reached. `kaggle_run status` and `fetch --job dump` print "stopped early, N of M shards" so a partial run never reads as complete. Test it.
4. Phase rule note. The product takes phase from Lichess `division`. Dumps have no division, so phase v1 here is our own approximation. Say so in the data card, and say that E5 compares calibration by phase with this caveat.
5. Laptop slice and Kaggle sample must use the same `--shard-games` and `--limit-games`, so the comparison in step 14 can check per-shard counts, not only totals.

### Decisions (all accepted as recommended)
1. October 2026.
2. The listed filters, all terminations kept as a column.
3. Stop cleanly at 11 h. Re-plan with Cowork if the slice predicts more than 8 h.
4. Phase rule v1 as described, with the note from required change 4.
5. All plies per game.

### Size
Part 1 at about 600 lines with tests is accepted as one PR. It is one piece (reader, splitter, parser, job), and the CI cost of stacking is real. Do not split it further.

### Notes, no action
- No Docker this session. The laptop slice downloads about 60 MB and runs 2 workers. Check free RAM first, as planned.
- Players can appear in both train and test, because the split is by game. That is fine for E5 and E6. A per-player model later needs a player split.
