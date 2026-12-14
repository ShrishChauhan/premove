# Research queue

Approved research plans waiting for the build loop. The research loop appends. The build loop marks a row taken when it starts the plan and adds the gate result when it ends.

| Plan | Goal | Slot | State |
|---|---|---|---|
| (needs a plan) Safe reach | Reach counts a route even when the piece is traded off at a loss on arrival. Shrish (2026-12-14): this makes bad trades look good. Find a better "can use the square" test, for example exchange value (SEE) on arrival, or the engine eval after the route | Top of the next research cycle | queued, needs research |
| research-c1-label-rounds.md | Claude labels rounds, Shrish audits a 20% sample | Folded into G5e | built: G5d set kappa 1.0, gate pass (no disagreements to test) |
| research-c1-concept-reach.md | Reach test for squares and files, knight routes | G5f, after G5e | built in part: label check fails (5 meaningful drop), reach kept as a function. STS3 with routes 50.0%, lift 27.4, pass. Levers kept: STS1 lift 21 |
| research-c1-concept-relevance.md | Remove-the-concept relevance probe, offline AUC gate | After G5f | built: G5g offline gate fail, AUC 0.441 (51 meaningful, 29 not), 90% threshold removes 1 of 29. Reach kept alone |
| research-c1-feed-forward.md | One next-time check per mistake answer | Next coach eval gate after G2f | queued |
| research-c1-contrasting-cases.md | Concept lessons as contrasting pairs | After the relevance probe | built: G5h offline picker, gate fail, 24 of 30 clear (80%) by Claude's board reading, Shrish's 18-pair sample pending. Unclear pairs hold a bigger tactic on board A |
| g5h2-quiet-pairs.md | Quiet-position filter for contrasting pairs (build loop follow-up) | After G5h | built: G5h round 2, gate fail, 24 of 30 clear (80%). Filter keeps 459 of 2891. Board A tactics fell from 6 to 3, reach gaps on board B |
| research-c3-pair-differential.md | One-story check, castling and blocker reach, timeout rubric for pairs | Next G5 row, after G5h round 2 | queued |
| research-c3-concept-use.md | Engine-line use test for concepts and levers, AUC gate | After the pair differential plan | queued |
| research-c3-king-activity.md | King entry routes, STS11 gate | After concept use, or stream B in parallel | queued |
