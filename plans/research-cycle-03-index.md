# Research cycle 3: ranked index (2026-12-14)

- Status: approved by the research loop (cycle 3), under the 2026-12-13 autonomy grant. No plan changes a settled choice, spends money or adds a dependency.
- Build order: (1) pair differential, (2) concept use, (3) king activity. Feed-forward from cycle 1 still waits for the coach eval gate after G2f2.
- Distant fields drawn: medicine (differential diagnosis), music pedagogy (etudes, recitals), economics (nudges, commitment devices). Extra fields used: epidemiology (matched case-control), robotics (reachability).
- Deduped against: plans/ (cycle 1 plans, `claim-judge-research-2026-12-09.md`, `coach-inference-cross-field-2026-12-09.md`, G5 plans). The knowledge/claude library is not in this checkout, so the loop could not check it.

## Failures harvested
- G5f reach label check: fail. Reach 2 drops 5 of 11 meaningful holes and outposts. Pawn fire on stops, shut-in bishops, 3-move knights.
- G5f: bishop-only outposts b4 and b5 still pass. Reach does not tell them apart.
- G5g relevance: fail, AUC 0.441. Not-meaningful findings sit on emptier boards (median 12 pieces against 19).
- G5h round 1: fail, 24 of 30 clear. All 6 unclear pairs hold a bigger story on board A.
- G5h round 2: fail, 24 of 30 clear. Reach ignores castling and moving blockers. One pawn-ending pair.
- G5h: the code label said 30 of 30 each round. It shares rules with the picker.
- G5h round 2: the quiet filter keeps 459 of 2891 (16%). Open file pairs vanished.
- Levers average about 2 per position. Nothing tests whether a coach would name them.
- Label rounds kappa 1.0 is weak evidence: no disagreements. Meaning agreement kappa is 0.63.
- G5e gap still open: endgame king entry squares.

## Scoring
- Relevance, impact and fit: 1 to 5, higher is better. Effort: 1 to 5, higher is more work. Score = rel + imp + fit - eff.

| # | Idea | Field | Channel | Rel | Imp | Fit | Eff | Score | Fate |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Engine-line use test for concepts and levers | Search-tree explanation, epidemiology | Failure mining, inversion | 5 | 5 | 5 | 2 | 13 | plan `research-c3-concept-use.md` |
| 2 | One-story check, reach fixes, timeout rubric for pairs | Medicine (differential diagnosis) | Failure mining, distant field | 5 | 4 | 5 | 2 | 12 | plan `research-c3-pair-differential.md` |
| 3 | Implementation intention at onboarding ("after X, I train") | Economics, psychology (nudges) | Distant field | 4 | 4 | 5 | 1 | 12 | design loop |
| 4 | Emergency reserve: a few rest days a week inside the streak | Economics (goal design) | Distant field | 4 | 4 | 5 | 1 | 12 | design loop |
| 5 | King entry routes, STS11 gate | Robotics (reachability) | Failure mining | 4 | 4 | 5 | 3 | 10 | plan `research-c3-king-activity.md` |
| 6 | Matched control rank for G5g relevance | Epidemiology (case-control) | Failure mining | 4 | 3 | 5 | 2 | 10 | folded into plan 1 |
| 7 | Fresh-start prompts for lapsed users (Monday, new month) | Economics (temporal landmarks) | Distant field | 3 | 4 | 5 | 1 | 11 | design loop |
| 8 | Streak copy that forgives one missed day | Health psychology (habit formation) | Practitioner | 3 | 3 | 5 | 1 | 10 | design loop |
| 9 | Diagnostic timeout in the board reading rubric | Medicine (premature closure) | Distant field | 4 | 3 | 5 | 1 | 11 | folded into plan 2 |
| 10 | Lever salience: a coach never names an ignorable lever | Chess theory | Inversion | 4 | 3 | 5 | 2 | 10 | folded into plan 1 |
| 11 | Worst-placed piece finding (Aagaard's three questions) | Chess coaching | Practitioner | 4 | 4 | 4 | 3 | 9 | deferred: after plan 1 |
| 12 | Usefulness test: a solver plays better with the coach text | NLG evaluation (arXiv 2607.11486) | Practitioner, adjacent | 4 | 4 | 3 | 3 | 8 | deferred: Groq quota is busy with G2f2 |
| 13 | Etude week: one concept in varied positions over 5 days | Music pedagogy | Distant field | 3 | 3 | 4 | 3 | 7 | rejected: curriculum already blocks then mixes |
| 14 | Recital: weekly proof game for one trained concept | Music pedagogy | Distant field | 3 | 3 | 4 | 3 | 7 | rejected: duplicates "progress proven in real games" |
| 15 | Template-only coach answers as a no-LLM baseline | Constraint flip | Constraint flip | 3 | 3 | 5 | 3 | 8 | deferred: after G2f2 |
| 16 | Bishop-only outposts need knight reach 3 | Chess theory | Failure mining | 3 | 2 | 5 | 1 | 9 | rejected: guide marks "no knight" unsure already |
| 17 | Mistake triage: teach the most teachable mistake | Medicine (triage) | Distant field | 4 | 3 | 5 | 2 | 10 | rejected: duplicate of teachability filter (cross-field 3.10) |

## Devil's advocate on the top 5
- Concept use: depth 12 lines may miss late payoffs, and central squares may get used anyway. Proof wrong: AUC under 0.75, or within 0.05 of piece count.
- Pair differential: the reader may be too strict. Proof wrong: unclear pairs with no board A story and no reach gap. Then wait for Shrish's audit.
- Implementation intention: effects shrink in narrow domains (g = 0.31 for exercise). Proof wrong: no D7 gain in a soft launch A/B. Needs users, so it goes to the design loop.
- Emergency reserve: one replication found no effect. Too much slack teaches skipping. Proof wrong: lower D14 with reserves.
- King activity: tempo and opposition may matter more than reach. Proof wrong: STS11 lift under 3.

## Sources
- AHRQ PSNet, premature closure: https://psnet.ahrq.gov/node/42588/psn-pdf
- AAFP 2023, diagnostic overshadowing: https://www.aafp.org/pubs/afp/issues/2023/0900/lown-right-care-diagnostic-overshadowing.pdf
- Schut et al., AlphaZero concept transfer: https://arxiv.org/abs/2310.16410
- McGrath et al., chess knowledge in AlphaZero: https://arxiv.org/abs/2111.09259
- Communicating Chess Strategies in Natural Language: https://arxiv.org/abs/2607.11486
- STS v11 announcement: https://www.talkchess.com/forum/viewtopic.php?p=361780
- Gollwitzer and Sheeran 2006, implementation intentions: https://kops.uni-konstanz.de/entities/publication/2e749bfb-8533-437c-8203-7e788c910c5f
- Sharif and Shu 2021, emergency reserves: https://chibe.upenn.edu/publications/nudging-persistence-after-failure-through-emergency-reserves/
- Dai, Milkman and Riis 2014, fresh start effect: https://faculty.wharton.upenn.edu/wp-content/uploads/2014/06/Dai_Fresh_Start_2014_Mgmt_Sci.pdf
- Lally et al. 2010, habit formation: https://api.crossref.org/works/10.1002/ejsp.674
