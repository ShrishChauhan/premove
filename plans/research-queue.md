# Research queue

Approved research plans waiting for the build loop. The research loop appends. The build loop marks a row taken when it starts the plan and adds the gate result when it ends.

| Plan | Goal | Slot | State |
|---|---|---|---|
| research-c4-safe-reach.md | Safe reach: SEE on arrival and on route stops, engine route check as calibration. Fixes Shrish's pair 27 finding (2026-12-14) | Top: before the pair differential plan, same reach code | built: G5i gate fail. Pair 27 stays A (knight route), clear pairs kept 3 of 5, engine agreement 80.5%, 4 G5d label drops. STS3 pass (45.3%, lift 32.8). Safe reach stays an offline option, no TS port |
| research-c1-label-rounds.md | Claude labels rounds, Shrish audits a 20% sample | Folded into G5e | built: G5d set kappa 1.0, gate pass (no disagreements to test) |
| research-c1-concept-reach.md | Reach test for squares and files, knight routes | G5f, after G5e | built in part: label check fails (5 meaningful drop), reach kept as a function. STS3 with routes 50.0%, lift 27.4, pass. Levers kept: STS1 lift 21 |
| research-c1-concept-relevance.md | Remove-the-concept relevance probe, offline AUC gate | After G5f | built: G5g offline gate fail, AUC 0.441 (51 meaningful, 29 not), 90% threshold removes 1 of 29. Reach kept alone |
| research-c1-feed-forward.md | One next-time check per mistake answer | Next coach eval gate after G2f | queued |
| research-c1-contrasting-cases.md | Concept lessons as contrasting pairs | After the relevance probe | built: G5h offline picker, gate fail, 24 of 30 clear (80%) by Claude's board reading, Shrish's 18-pair sample pending. Unclear pairs hold a bigger tactic on board A |
| g5h2-quiet-pairs.md | Quiet-position filter for contrasting pairs (build loop follow-up) | After G5h | built: G5h round 2, gate fail, 24 of 30 clear (80%). Filter keeps 459 of 2891. Board A tactics fell from 6 to 3, reach gaps on board B |
| research-c3-pair-differential.md | One-story check, castling and blocker reach, timeout rubric for pairs | After safe reach | built: G5h round 3, gate fail, 11 of 30 clear by the timeout reading. One-story check drops 44, pool 411, 4 kinds. B boards fixed. 13 of 19 unclear pairs reach by a losing trade on board A. Pairs stop offline, no audit |
| research-c3-concept-use.md | Engine-line use test for concepts and levers, AUC gate | After the pair differential plan | built: G5j gate fail. Use AUC 0.725, piece count 0.770, 90% threshold removes 0 of 29. No line uses a not-meaningful finding, but only 23 of 51 meaningful get used. Matched control AUC 0.443. 53 of 63 levers unused. Concepts stay ungated |
| research-c3-king-activity.md | King entry routes, STS11 gate | After concept use, or stream B in parallel | built: G5k gate fail. STS11 best 15.7% (11 of 70), lift 20.6. Queens off 26.8% of 41. Position 50 has queens on, king already on e4. King reach stays a stated fact, no TS port |
| g5l-label-round-2.md | Label round 2 on new positions, weighted to unused findings (G5j option A) | After concept use | built: G5l. 50 positions, 901 findings, 335 square and file findings. Claude's reading marks 171 not meaningful (target 30). Use AUC 0.73 on the reading. Shrish's 40-item sample pending |
| research-c5-explanation-combiner.md | Combine reach, SEE, concept use, king reach and piece count into p(meaningful), then a distribution over a move's certified reasons for the answer plan. Shrish's idea (2026-12-14) | After label round 2 lands. PR 2 and 3 only if PR 1 passes | taken: G5m PR 1, branch feat/explanation-combiner |
| research-c6-external-labels.md | MATE strategy labels as a prior for the combiner's move model. Licence gate first | Parallel with combiner PR 1. Feeds PR 2b | queued |
| research-c6-teaching-value.md | Teaching value: does the reason raise Maia-2's odds of the best move at the user's rating | After combiner PR 2a, on Kaggle | queued |
