# Research plan: explanation combiner (cycle 5)

- Status: approved (cycle 5, extra run on 2026-12-14). Research loop, under the 2026-12-13 autonomy grant. Idea from Shrish (2026-12-14).
- Slot: after label round 2 lands (its labels are the training set). Before feed-forward.
- Owner of code: the build loop. This file is a plan only.

## Problem
- Five signals each missed a gate on its own today:
  - SEE on arrival agrees with the engine on 80.5% (G5i).
  - Concept use has AUC 0.725 (G5j). No engine line used a not-meaningful finding, but only 23 of 51 meaningful ones get used.
  - Plain reach passes STS3 but fails the label check (G5f).
  - King reach has STS11 lift 20.6 but a best rate of 15.7% (G5k).
  - Piece count alone has AUC 0.770.
- The signals fail in different places. Use is precise but misses late payoffs. Piece count is broad but blind to the board. A combination may pass where each part fails.
- Shrish's idea: score the possible explanations for why a move is good, and output a distribution over them.
- Today the answer plan ranks reasons by win-chance impact. Concept and purpose facts get a flat impact of 2, so they never compete on evidence.

## Two questions, two models
1. Finding model: is this concept finding meaningful on this board? Output p(meaningful). Labels exist.
2. Move model: given a move and its certified candidate facts, which one is the main reason? Output a distribution over the candidates. Labels do not exist yet.
- The move model uses the finding model's p as one feature. Build 1 first, and stop there if its gate fails.

## How strong players pick the explanation (added 2026-12-14, Shrish's ask)
Sources: coaching books, GM interviews, expert-protocol research and one commentary paper. Practitioner rules, not measured laws. Each becomes a feature, a label rule or a baseline.

| # | Practitioner rule | Source | Becomes |
|---|---|---|---|
| G1 | Forcing facts first. If the line wins material or mates, that is the reason | de Groot's proof phase, Kotov's candidate moves | label rule 1. Already the impact order |
| G2 | Explain what the move changes, not what is on the board | CCC paper: concepts the move changes most. Engine-reading guides | feature: concept state before and after the move. Candidates must change |
| G3 | Contrast with the second-best move. A reason true after both moves explains nothing | Miller's contrastive explanation. MultiPV reading advice | feature: present after the best line, absent after the second. Label rule 5 |
| G4 | When the top lines are close, there is no single reason | Engine-reading guides: lines within about 0.2 pawns are two good moves | label "two good moves" when the win-chance gap is under 3 points. The coach then says the eval only |
| G5 | Ask what the opponent wants. Stopping their plan is a reason | Dvoretsky and Karpov (prophylaxis). Aagaard's third question | new candidate: threat stopped. The opponent's null-move threat in win chance, before and after the move |
| G6 | Dynamic edges come first: they vanish if unused. Static edges can wait | Steinitz, static versus dynamic advantage writing | feature: urgency class per kind. Development, initiative and king safety are dynamic. Structure, holes and files are static |
| G7 | One weakness is rarely enough. Pressure needs a second target | Dvoretsky, principle of two weaknesses | feature: count of other enemy weaknesses the same pieces can reach |
| G8 | A concept matters when it is an imbalance, not shared by both sides | Silman's imbalances | feature: asymmetry. A file both sides use, or holes on both sides, scores low |
| G9 | Improve the worst piece | Aagaard's second question | candidate: the moved piece was the side's least active one (fewest safe squares) |
| G10 | Distrust deep engine payoffs. Check the line yourself | Caruana on overtrusting engines. Carlsen limits engine use | feature: ply of the first payoff in the line. Past 10 plies, label "engine only" |
| G11 | The reason fits in one sentence | Engine-reading guides | label rule: one main reason. A second reason only when it is a separate sentence |
| G12 | Rough order of weight: king safety, material, piece activity, structure, space | Practitioner reading of Silman. Silman gives no fixed order | baseline only: a fixed rule order, no learning |

- No source gives a fixed priority order that holds in every position. Silman lists imbalances without ranking them. The recurring idea is "tactics, then what is urgent, then what lasts". G1, G6 and G12 encode that.
- The commentary paper (Kim et al. 2025) uses the concepts the move changes most, from Stockfish 8 terms. G2 is the same rule.

### Label guide for move labels (PR 2)
Claude and Shrish answer in this order and stop at the first that applies:
1. Does the best line win material or mate within 10 plies? Label the tactic (G1).
2. Is the gap to the second move under 3 win-chance points? Label "two good moves" (G4).
3. Does the move stop the opponent's best threat? Label "threat stopped" (G5).
4. Does it gain a dynamic edge: a king attack, development or the initiative? Label it (G6).
5. Otherwise, label the static concept the move changes that the second-best move does not (G2, G3).
6. Does the payoff come after ply 10 only? Add "engine only" (G10).
- Write the reason in one sentence (G11). The rubric fixes the order, so Shrish's audit tests the order too.

## Field and sources
- Medicine, clinical prediction models. Few predictors, a fixed sample size rule, calibration checked before use (Riley et al., BMJ 2020).
- Medicine, differential diagnosis. Each sign shifts the odds of each diagnosis. The output is a ranked list with probabilities, not one answer. This is the shape Shrish asked for.
- Economics, discrete choice (McFadden's conditional logit). Pick one item from a set, with features per item. A softmax over the candidate facts of one move is exactly this model.
- ML: weak supervision (Snorkel data programming). It combines noisy rules without labels. Calibration: Platt scaling suits small data, isotonic needs more (Niculescu-Mizil and Caruana 2005). Conformal prediction sets give a coverage guarantee (Angelopoulos and Bates).

## Options ranked

| # | Option | Rel | Imp | Fit | Eff | Score | Fate |
|---|---|---|---|---|---|---|---|
| 1 | Logistic stacking, 6 to 8 features, Platt calibration, grouped cross-validation | 5 | 4 | 5 | 2 | 12 | this plan, finding model |
| 2 | Conditional logit over a move's certified candidate facts | 5 | 5 | 5 | 3 | 12 | this plan, move model |
| 3 | Plan by probability mass: add facts until 80% of the mass, the same rule as today's impact share | 5 | 4 | 5 | 1 | 13 | this plan, plug-in |
| 4 | LightGBM over the same features | 4 | 4 | 5 | 2 | 11 | challenger only. Wins only if grouped AUC beats option 1 by 0.03 |
| 5 | Conformal set per move: the smallest set of reasons with 90% coverage | 4 | 3 | 5 | 2 | 10 | deferred: needs 200 or more move labels for calibration |
| 6 | Snorkel label model over the signals, no hand labels | 3 | 3 | 4 | 3 | 7 | rejected: 5 correlated signals, and label round 2 gives real labels |
| 7 | LLM orchestrator picks among explanations at run time | 3 | 3 | 1 | 2 | 5 | rejected: breaks "code picks what to say, the LLM only phrases it" |
| 8 | Shapley values of fact removal, by engine | 3 | 3 | 3 | 4 | 5 | rejected: the G5g pawn edit already failed (AUC 0.441) |

- Score = rel + imp + fit - eff. Effort is 1 to 5, higher is more work.

## The LLM's role
- No LLM at run time. Choosing the reason is deciding what to say. The fact graph design gives that to code, and the settled rule keeps it there.
- The LLM fits in two offline roles that the project already uses:
  - Labeller. Claude labels findings and moves in label rounds, and Shrish audits a sample.
  - Judge. The coach eval compares answers.
- So the "orchestrator" is a small trained model. The LLM still only phrases the top facts.

## Design
### PR 1: finding model (offline)
1. Feature table per finding, one row each:
   - use score, and whether it is above 0
   - SEE on arrival for the nearest piece
   - plain reach and safe reach
   - king reach, for king routes only
   - pieces on the board, and phase
   - finding kind as a one-hot
   - centre file
2. Labels: G5d (80 claims: 51 meaningful, 29 not) plus label round 2 (171 not meaningful by reading so far).
3. Logistic regression with L2, at most 8 features before the kind one-hot. Platt calibration. Cross-validation groups by position, 5 folds. Numpy only, so no new dependency. LightGBM is already a dependency, and runs as the challenger with the same folds.
4. Leakage guard. The label round 2 reading could see engine lines (`lines.json`). Report the AUC two ways: on all labels, and on Shrish's audited sample only. If the gap is 0.05 or more, the use score is leaking into the labels, and the gate is scored on the audited sample.

### PR 2: move labels and move model
1. Move set: 200 moves. 100 best moves from the 50 label round 2 positions and 100 played moves from user-style dump games, half good and half mistakes.
2. Candidates per move: the certified facts the answer plan sees today, plus concept findings the move changes (G2). The move lands on the square, opens the file, plays the lever, or lowers reach by 1. Add "threat stopped" (G5) and "worst piece improved" (G9).
3. Claude labels with the label guide above: the main reason, a second reason when there is one, "two good moves" or "engine only". Shrish audits 40 moves (20%), blind to Claude's label, in the existing audit portal.
4. Conditional logit. Features per candidate:
   - the finding model's p
   - win-chance impact
   - SEE on arrival
   - whether the move itself does the action
   - the change in reach
   - whether the engine's line uses it
   - contrast: present after the best line, absent after the second (G3)
   - urgency class, dynamic or static (G6)
   - other enemy weaknesses in reach (G7)
   - asymmetry (G8)
   - ply of the first payoff (G10)
   - the fact kind
   - At most 12 features. Drop the weakest by grouped cross-validation, not by hand.
5. Output: a probability per candidate, summing to 1 per move.
6. Rule baseline (G12): rank candidates by the fixed order tactic, king safety, threat stopped, material, activity, structure, space. Ties go to the larger impact. No learning.

### PR 3: plug into the answer plan
- `answer_plan` takes an optional score per fact. With scores, it adds reasons by probability until they hold 80% of the mass, at most 4. This mirrors the current impact rule. Without scores, nothing changes.
- Only certified facts are candidates. The combiner ranks them and never makes a fact. The two-key rule and the sentence check stay as they are.
- The coach eval runs both arms on its fixed set. The live coach switches only if the eval passes.
- No user-facing change. Wording that shows the distribution, like "mainly" and "also", is a design loop question.

## Gate (fixed before any run)
- PR 1 (finding model):
  - Grouped AUC 0.80 or more.
  - At least 0.05 above piece count alone.
  - Calibration slope between 0.8 and 1.2.
  - Brier score below the base-rate Brier.
  - At 90% recall of meaningful findings, it removes 40% or more of the not-meaningful ones.
  - Fail: report each feature's weight, keep concepts ungated, and skip PR 2.
- PR 2 (move model):
  - Shrish matches Claude's main-reason label on 32 of 40 (80%) or more. Below that, stop: the labels are not stable enough to train on.
  - Top-1 accuracy 60% or more, and 10 points above ranking by impact alone.
  - At least 5 points above the rule baseline. If the rule baseline alone passes 60% and the model does not beat it by 5, ship the rule order instead. It is simpler and easier to explain.
  - The top 2 cover the main reason on 80% or more. Expected calibration error 0.10 or less.
- PR 3: the existing coach eval gate, plus no drop in claim accuracy against the impact plan.

## Labels needed
- Finding model: about 10 events per parameter (Riley et al. treat this as a floor, not a target). With 8 features and the kind one-hot, aim for 120 or more not-meaningful labels. G5d plus label round 2 gives about 200, so the stock is enough.
- Move model: up to 12 features. 200 moves give about 16 moves per feature, enough for a conditional logit with L2. Claude labels in about 90 minutes. Shrish checks 40 moves, about 30 minutes.
- Conformal sets (option 5) later need 200 more moves for calibration.

## Size
- PR 1: about 250 lines (feature table, fit, folds, report, card).
- PR 2 splits in two. PR 2a: about 250 lines (move set, candidates, threat stopped, contrast features, label sheet, rule baseline). PR 2b: about 200 lines (conditional logit, report, card).
- PR 3: about 120 lines (plan scores, eval arm).
- Engine: the use score exists for label round 2. PR 2 needs depth 12, MultiPV 2 lines for 200 moves, plus 2 null-move searches each for threat stopped. Minutes with 2 workers.

## Risks
- The labels are mostly Claude's reading. If that reading looked at the engine lines, the use score looks better than it is. The leakage guard covers this.
- Piece count may dominate, so the model learns "few pieces means not meaningful". The kind one-hot and the 0.05 margin over piece count test this.
- Move labels may not agree. "Why is this move good" often has two right answers. The second-reason field and the top-2 gate allow for that.
- Devil's advocate: the signals may share one failure, like late payoffs that depth 12 misses. Then stacking adds little. Proof: PR 1 AUC within 0.03 of the best single signal. Then the next step is deeper lines on Kaggle, not a combiner.

## Sources
- Riley et al. 2020, sample size for prediction models (BMJ 368:m441): https://ora.ox.ac.uk/objects/uuid:f9e50af0-9290-42b1-97f3-fe430a911ac0
- Ratner et al. 2016, data programming: https://www.arxiv.org/pdf/1605.07723
- Ratner et al. 2017, Snorkel: https://arxiv.org/abs/1711.10160v1
- Probability calibration, Platt and isotonic (scikit-learn guide, citing Niculescu-Mizil and Caruana 2005): https://scikit-learn.org/0.23/modules/calibration.html
- Angelopoulos and Bates, conformal prediction: https://arxiv.org/abs/2107.07511
- Fact graph and answer plan: `plans/coach-verified-fact-graph-design-2026-12-09.md` sections 3.3 and 3.4. `premove_chess/coach_plan.py`.
- Signal results: `ml/model-cards/concepts.md`, sections G5f, G5i, G5j, G5k.
- Aagaard's three questions: https://www.chess.com/blog/snits/jacob-aagaards-3-questions and https://blog.qualitychess.co.uk/?p=2646
- Prophylaxis, Dvoretsky and Karpov: https://www.chess.com/article/view/prophylaxis-in-chess and https://en.chessbase.com/newsroom/post/understanding-before-moving-65-prophylaxis?page=0
- Principle of two weaknesses (Dvoretsky, chapter 2): https://download.e-bookshelf.de/download/0008/0148/78/L-X-0008014878-0015266396.XHTML/index.xhtml
- Silman's imbalances, no fixed order: https://www.chess.com/article/view/how-to-evaluate-a-position and https://www.chess.com/forum/view/general/prioritising-chess-imbalances
- Static versus dynamic advantages: https://litandchess.substack.com/p/dynamic-and-static-advantages and https://en.chessbase.com/post/britannica-the-development-of-chess-theory-2
- Caruana on engine lines: https://www.chess.com/article/view/exclusive-classroom-lesson-caruana and https://en.chessbase.com/post/caruana-candidates-recap-podcast
- Nakamura on understanding engine evaluation: https://new.uschess.org/news/i-do-feel-big-responsibility
- de Groot, Thought and Choice in Chess: https://dn721804.ca.archive.org/0/items/adriaan_d._de_groot_-_thought_and_choice_in_chess_2nd_ed._1978/adriaan_d._de_groot_-_thought_and_choice_in_chess_%282nd_ed._1978%29_text.pdf
- Kim et al. 2025, concept-guided chess commentary (NAACL): https://arxiv.org/abs/2410.20811
- Reading MultiPV lines: https://chessmind.ai/guide/improvement/how-to-find-the-best-move
