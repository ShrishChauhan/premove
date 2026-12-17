# Glossary

Each term below has one meaning in this project. Use the term as written, in code, docs, tests and the UI. Do not use a synonym. Add a term here in the same pull request that introduces it.

Code names are in code font. A term marked "Phase C" or later is planned and not in the code yet.

## Product terms

| Term | Meaning | Code name |
|---|---|---|
| Visitor | A person who uses the site without signing in | |
| User | A person with an account. A row in `users` | `User` |
| Linked account | A user's account on a chess site, for example Lichess | `LinkedAccount`, `linked_accounts` |
| Age gate | The "I am 18 or older" box on the sign-in form. Sign-in stays disabled until the user ticks it | `SignIn`, `age_confirmed` |
| Age confirmed at | When the user first ticked the age gate and signed in. Later sign-ins keep it | `age_confirmed_at` |
| Provider | The chess site that holds the games. Only `lichess` in phase 1 | `provider` |
| Instant report | The analysis of a visitor's last 50 games, shown as report cards. Phase C | `Report`, `buildReport` |
| Report card | One screen of the instant report: style, clock, you think vs your data, biggest leak, share card | `StyleCard`, `ClockCard`, `PerceptionCard`, `LeakCard`, `ShareCard` |
| Leak | A habit that loses points again and again, found from tags on error moves. It needs at least 3 moves in at least 2 games. v1 leaks: hangs piece, missed capture, rushed critical, time trouble, missed mate | `Leak`, `LeakId`, `MIN_LEAK_MOVES`, `MIN_LEAK_GAMES` |
| Leak cost | The win-chance points lost on a leak's moves. A missed mate counts at least 10. One move can belong to two leaks, so never add leak costs together | `Leak.cost` |
| Biggest leak | The leak that costs the most points. Its report card has a position to solve | `LeakCard.leak` |
| Leak position | A real position from the user's games to solve on the biggest-leak card. Critical positions first, then the largest drop | `LeakPosition`, `leakPosition` |
| Self-rating | The 3 answers a visitor gives while the games analyze: strongest area, weakest area, how often they play | `SelfRating` |
| Area | A part of play the self-rating names and the report measures by error rate: middlegame, endgame, sharp (critical positions), time pressure (under 30 s) | `Area` |
| Play frequency | Distinct play days per week from the game dates. It needs games over at least 14 days | `PlayFrequency`, `MIN_FREQUENCY_DAYS` |
| Share card | A PNG image of the report that a visitor can share. Made in the browser | |
| Training session | One daily practice of about 10 minutes. Not a login session | `TrainingSession`, `sessions` |
| Auth session | A signed-in browser. A random token in the `premove_session` cookie (`__Host-premove_session` in production), its hash in the database. Lasts 30 days from last use | `AuthSession`, `auth_sessions` |
| Guest upload | The report and first-session attempts a visitor made before sign-in. Sent once after sign-in. The report names its site. It waits until the user links that site | `GuestUpload`, `guest_uploads` |
| Guest session | The first session a visitor plays before sign-in. The browser plans it from the report and keeps it. Once its games are stored, it becomes a completed `sessions` row with `guest_upload_id` | `planGuest`, `withGuestClose`, `convert_guest_uploads` |
| Client id | A UUID the browser makes for a guest upload. A repeat with the same id stores nothing | `client_id` |
| Item | One position to solve in a training session | `Item`, `items` |
| Concept card | One verified chess idea, such as a fork or an open center. The user collects it by playing an item that shows it. A skip unlocks nothing | `Concept`, `concepts`, `concepts_for` |
| Collection | The user's concept cards: unlocked over available per category. Available counts only verified cards | `ConceptCollection`, `GET /concepts` |
| Concept category | One of four card groups: tactics, middlegame, endgame, practical | `ConceptCategory` |
| Warm-up item | The first item: a moment from the user's newest game. A forcing best move first, so the session starts with a likely win | `last_game_moment` |
| Stretch item | One puzzle at about 50 % success in 10-minute sessions. Core index 2, never last | `"stretch"` |
| Stale session | Today's saved training session when a game was analyzed after it was built, and the user has not started it. The next open rebuilds it | `today_session` |
| Close item | The last item: an item the user solved before, the oldest solve first. Sessions end on a win | `"close"` |
| Attempt | One try at one item, with the result and the time used | `Attempt`, `attempts` |
| Hint ladder | Three hint steps on an item: a coach question from engine facts, marked squares, then the move. The move unlocks after one wrong try. `hints_used` stores the step reached | `hintsUsed`, `moveLocked`, `hints_used` |
| Return item | An item solved at hint step 3. It comes back as a core item 3 or more days later, one per session | `due_returns`, `returning` |
| Punishment | The opponent's best reply to a wrong move: the first move of the engine line after it. In the D3 predict arm the user plays it before the refutation shows | `punish_arm`, `punishments_found`, `punish_first` |
| Ghost move | The move the user played in the game at an own-game item. In the D11 ghost arm it shows as a faint piece after a correct answer, with the game's date | `ghost`, `ghost_arm`, `ghost_move` |
| Card rule | The user's own one-line rule for a practised card, in their words. Never graded. The D17 prompt arm asks for it once per card. Collection shows it, and the session quotes it back after the card's items | `rule_text`, `rule_arm`, `rule_prompt`, `rule_retest` |
| Skill | A chess ability that training can improve, for example "spot hanging pieces" | `skill_key` |
| Skill mastery | A user's score for one skill | `SkillMastery`, `skill_mastery` |
| Plan | The hidden weekly plan that picks the focus skills | `Plan`, `plans` |
| Training settings | The user's setup choices: cue time, session length and weekly target | `TrainingSettings`, `training_settings` |
| Focus cue | One short if-then plan for the user's next real game, shown at the session end. Hanging pieces for now | `FOCUS_CUE` |
| Game receipt | The move where the focus cue came up in a real game, and whether it held. The card says Held or Not yet. Under Not yet, the cue is the next step. The sample shows beside it. Only games after the first completed session count | `build_receipt`, `GameReceipt`, `GET /focus/receipt` |
| Active user | A user with a `started` or `completed` session in the last 14 local days. Only active users get reminders and prewarms | `ACTIVE_DAYS` |
| Focus | The training focus the user agreed to for 7 local days. One of the four own-game kinds. It steers the core items | `Focus`, `PlannerInput.focus`, `user_focus` |
| Focus proposal | The focus kind that cost the user the most win chance in their newest 20 analyzed games. It needs at least 2 misses | `KindEvidence`, `rank` |
| Check-in | The short exchange where the coach proposes a focus with evidence and the user agrees or picks another. Every line comes from a template | `check_in`, `CheckIn` |

## Chess and analysis terms

| Term | Meaning | Code name |
|---|---|---|
| Ply | One move by one side. A full move is two plies | `ply` |
| UCI move | A move as start and end squares, for example `e2e4`. Also the protocol to talk to an engine | `move_uci` |
| SAN | Standard Algebraic Notation, for example `Nf3` | |
| EPD | A position as FEN without the move counters. The key of the eval cache | `epd` |
| Eval | The engine's score of a position, from White's view. In centipawns, or as mate in N | `eval_cp`, `mate` |
| Centipawn | One hundredth of a pawn. The unit of `eval_cp` | `cp` |
| Win chance | An eval converted to the chance to win, from 0 to 100. The Lichess formula | `winChance`, `moverDrop` |
| Error class | The size of an error: good, inaccuracy, mistake or blunder, from the drop in win chance. Drops of 5, 10 and 15 points, as Lichess. Older plans say "move classification" | `errorClass` |
| Tag | A fact about a move or position, for example phase, clock bucket or motif | `tags` |
| Phase | Opening, middlegame or endgame. Phase C takes it from Lichess `division`. Without a middlegame ply, the middlegame starts at ply 20 | `phase` |
| Division | The Lichess field that gives the plies where the middlegame and endgame start | `division` |
| Criticality | How many moves keep the eval: critical, obvious, normal, flexible or forced. From the gap between the two best engine lines | `criticality` |
| Critical position | Only one good move. The second-best move loses 10 points of win chance or more | `"critical"` |
| Flexible position | Several good moves. The second-best move loses under 2 points | `"flexible"` |
| Forced position | One legal move | `"forced"` |
| Obvious move | A critical move that is easy to see: a check evasion with at most 2 legal moves, a recapture, or the only legal capture. `splitObvious` marks it | `"obvious"` |
| Implicit attempt | A tactic chance in a real game, labelled found or missed. The opponent just made a mistake, one move wins, and the best line is a fork, pin or hanging piece. Learner data from games, not training sessions | `implicit_attempts` |
| Clock bucket | Time left before the move: under 30 s, 30 to 120 s, over 120 s | `clockBucket` |
| Time spent | The clock time a move took. Lichess adds no increment on each side's first move. Chess.com adds it on every move | `timeSpentCs` |
| Move budget | The time for an average move: initial time plus 40 increments, over 40 moves | `moveBudgetCs` |
| Time use | Time spent that does not fit the position: rushed critical or slow flexible | `timeUse` |
| Rushed critical | A move under half the move budget on a critical position, with 30 s or more left | `"rushed-critical"` |
| Slow flexible | A move over twice the move budget on a flexible position | `"slow-flexible"` |
| Motif | A tactical pattern, for example a hanging piece | `motif` |
| Center type | The pawns on the d and e files. Closed: a white and a black pawn block each other. Open: no block and at most 2 pawns. Mixed: the rest | `center` |
| Hanging piece | A knight, bishop, rook or queen that is attacked, and undefended or attacked by a cheaper piece. Pawns and kings never hang. Pins are ignored in v1 | `hangingPieces`, `hangsPiece` |
| Coach hanging fact | A knight, bishop, rook or queen of the side not to move that the side to move wins by legal captures, by SEE. Pinned attackers do not count (G1a) | `relations.hanging` |
| SEE | Static exchange evaluation. Both sides take on one square with their cheapest legal piece, or stop, and the material is counted | `relations.see` |
| Certified reason | A fact that may back "because" in a coach answer: an engine outcome, a threat or prevention probe, or a relation the probe runs through | `Fact.because` |
| Answer plan | The facts the coach must say, in order: the move, its grade, then reasons by win chance at stake. The LLM only phrases it | `coach_plan.answer_plan` |
| Probe | A search of a changed position: one piece removed (key piece), two removed (pair) or the move passed (null move). The win-chance drop is the piece's real worth there | `probes.keyProbes` |
| Relation | A fact about two or more pieces from legal moves: hanging, pin, discovered attack, fork, skewer, battery, sole defender, overloaded piece or block. The coach facts read them | `premove_chess.relations` |
| Skewer | A slider attacks a valuable piece, and a cheaper piece of the same side stands behind it on the line. A pin has the cheaper piece in front | `relations.skewers` |
| Battery | Two sliders of one side on one line with nothing between, both able to move along it | `relations.batteries` |
| Overloaded piece | A piece that is the only legal defender of two or more attacked pieces | `relations.overloaded` |
| Concept detector | A board-only check for a positional concept. Pawn weaknesses, passed pawns, open files, holes, outposts, the bishop pair and active rooks. Definitions follow the Chessprogramming wiki | `premove_chess.concepts` |
| CUPED | Variance reduction for an experiment: subtract the outcome part a pre-period covariate predicts. H2 found it does not help miss rates | `transfer_noise.cuped` |
| Tablebase outcome | The exact result (win, draw or loss) for the side to move with best play, for 7 pieces or fewer. Cursed wins count as draws | `tablebase.Outcome` |
| Horizon | The tilted board behind the landing hero, with the knight route in purple. It fades out before the text | `Horizon`, `ROUTE` |
| Missed capture | The engine's best move takes a hanging piece, and the played move does not | `missedCapture` |
| Conversion miss | A move that threw away a result in the mover's win chance. Winning (70 or more) to 65 or less, or a draw (35 to 65) to 25 or less. Inaccuracies or worse only | `conversion_misses` |
| Forcing move | A capture, a check or a promotion | `is_forcing` |
| Missed mate | The mover had a forced mate before the move and none after it. The move grades at least mistake | `missedMate` |
| Analyzed move | One user move with its evals and engine lines, from the engine or from Lichess | `AnalyzedMove` |
| Move facts | Every tag of one analyzed move that the report cards count. Motifs only on inaccuracies or worse | `MoveFacts`, `moveFacts` |
| Rate | A share of positions with a trait, with its sample size | `Rate`, `rate` |
| Minimum sample | A card states a rate only when it rests on at least 20 positions. Otherwise it says "not enough data" | `MIN_SAMPLE` |
| Noise floor | How much two runs with the same search limit disagree. Only the engine hash state differs between them | |
| Transfer chance | An owner move in a rated game right after the opponent's mistake. The position is critical, and the best line holds a fork, a pin or a free piece. Found when the move is graded good. The H2 attempt rules | `Chance`, `chance_families` |
| Reasoning fact | A coach fact that says why a move helps: it saves a hanging piece, attacks a piece, develops, allows castling or connects the rooks. Code computes it from the board, with no engine call | `REASON_KINDS` |
| Reasoning claim | A judge claim that gives a reason: a `defends`, `threat`, `prevents` or `purpose` claim, or any claim with `reason: true`. The coach eval scores them in their own column | `REASON_TYPES`, `is_reason` |
| Claim check | The product check on an LLM answer. It keeps a sentence only when its cited facts hold every square, move, number, quality word and reason it states | `claim_check` |
| Coach gateway | The API code that answers a coach question. It builds facts from the browser's engine output, asks the LLM, runs the claim check and falls back to the template text | `explain`, `ExplainAnswer` |

## Engineering terms

| Term | Meaning | Code name |
|---|---|---|
| Module | One folder in `api/src/premove/` with one job and its own router | |
| Module router | The FastAPI router of a module. It goes in `MODULE_ROUTERS` | `MODULE_ROUTERS` |
| Pending game | A stored game with no analysis yet. `games.analyzed_at` is NULL | `list_pending`, `ix_games_pending` |
| Job | A unit of slow work that the worker runs from the queue | |
| Connection budget | The most Postgres connections all processes can open at once. `docs/reference/connection-budget.md` sums it | `engine_options` |
| User table | A table that holds a user's rows. Deletion removes them. `docs/reference/data-deletion.md` lists each | `USER_TABLES` |
| Shared table | A table with no personal data, such as puzzles. Deletion keeps it | `SHARED_TABLES` |
| Per-user rate limit | Requests one user may send per fixed minute on signed-in routes. Above it the API answers 429 | `rate_limit`, `ValkeyRateLimiter` |
| Canonical zone | An IANA zone on a `Z` line of `tzdata.zi`, except four System V names such as PST8PDT. The only form stored in `users.timezone`. The API maps each alias to one | `zone_links`, `check_timezone`, `SYSTEM_V_LINKS` |
| Task name | The string that names a job. The API sends jobs by task name | `premove.jobs.names` |
| Cue tick | The worker job every 15 minutes, at `floor(now, 15 min)` UTC. It sends a reminder for each cue in `(tick - 30 min, tick]` that is not claimed yet. One lost tick sends at most 30 minutes late | `cue_tick`, `tick_of`, `due_reminders` |
| Prewarm | Building and caching today's session 30 to 45 minutes before the cue, so the first open is fast. The row stays `scheduled` | `prewarm`, `due_prewarms` |
| ONNX | A file format for trained models. The worker runs the served LightGBM models as ONNX files with ONNX Runtime (ADR 0014) | `premove_ml.onnx_export` |
| Theme source | The method that names one theme in the product: LightGBM or the rules | `THEME_SOURCES` |
| Broker | The Taskiq object that puts jobs on Valkey and takes them off | `broker` |
| Engine worker | A Web Worker in the browser that runs one Stockfish instance | `startEngine` |
| Engine pool | The set of engine workers that share the analysis. 1 to 4 workers, one per core | `analyzeGames`, `poolSize` |
| Analysis job | One user move that needs evals before and after it. Not a worker queue job | `AnalysisJob` |
| Partial report | The report from the first 20 analyzed games, shown while the rest runs | `partialReady`, `PARTIAL_REPORT_GAMES` |
| Line search | A 10,000 node MultiPV 2 search before a Lichess-eval move. The move keeps its Lichess evals and gains lines for its criticality | `lichessLines` |
| Report flow | Fetch, analysis and report building for one username, from the first request to the full report or an error | `runReport`, `ReportState` |
| Two-pass analysis | A shallow search on every move, then the full search only on flagged moves. Measured in C4b, adopted in C4c. ADR 0012 | `TWO_PASS`, `analyzeGames` |
| Flagged move | An engine move whose shallow drop in win chance reaches the two-pass threshold. It gets the full search | `MoveAnalysis.pass` |
| Reference pass | The one-pass 50,000 node run that C4b compared two-pass against. ADR 0011 | |
| Search limit | How far the engine searches one position: a node count or a depth. ADR 0011 | `SearchLimit` |
| Eval cache | The `eval_cache` table. Evals stored by EPD and depth | `eval_cache` |
| Generated client | The TypeScript API client built from `openapi.json` | `@premove/api-client` |
| Fixture | A committed test input file. The chess-core fixtures are real Lichess exports | `packages/chess-core/fixtures/` |
| Python port | `packages/chess-core-py`, the Python copy of chess-core for the server. It passes the same fixtures | `premove_chess` |
| Drift | A difference between a generated file and its source. CI fails on drift | |
| Decision record | A file in `docs/explanation/decisions/` that records one lasting choice. Also called ADR | |
| Build session | One Claude Code work session for one task. Not a training session | |
| Frozen split | The fixed train, validation and test split of a data set. Rule v1 uses md5 of the id. ADR 0013 | `split_of`, `SPLIT_SQL` |
| Data version | The sha256, size and Last-Modified of a source file, kept in its `manifest.json` | `Download` |
| Model card | One page per model: data, baseline, metric, test result, limits | `ml/model-cards/` |
| Theme tagger | Rules that name the tactic themes of a line, for example fork or pin. The baseline for the theme classifier | `tag_line`, `tag_puzzle` |
| Solver | The side to move after the first puzzle move. The rest of the line is the solution | `by_solver` |
| Puzzle table | All Lichess puzzles with rating, popularity, themes and opening tags. The session generator picks puzzles from it | `puzzle_table.parquet` |
| Feature shard | One Parquet file of features for part of one split. A rerun skips shards that exist | `shard-0007.parquet`, `shard_of` |
| Progress file | `progress.json` of a long job: counts, times and time left. Never a data row | `progress.json` |
| Shard rule | How a long job cuts its input into shards. The dump job uses raw game order: shard k holds games k*G to (k+1)*G-1 | `SHARD_RULE` |
| Expected think time | The seconds a player rated 1600 or more spends on a position, given the clock. The E5 model predicts it. A move's time score compares the actual time with it | `think_time` |
| Blunder risk | The chance that a player rated 1600 or more blunders in a position. The E6 model predicts it. The session generator uses the no-clock variant to pick positions | `blunder_risk` |
| Positions shard | One Parquet file of dump positions with clock, eval, ratings and phase, from one shard of raw games | `positions-v1/<month>/shard-0007.parquet` |
| Rating map | A Chess.com rating moved to the Lichess scale per time class, from a published table. Only the planner reads it. Players never see it | `lichess_scale` |
