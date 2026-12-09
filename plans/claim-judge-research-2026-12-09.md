# Claim judge: research survey and proposal (2026-12-09)

Status: proposal. No decision changed. Inputs for G1 and later G sessions.

## 1. The question

Shrish asked two things. Is there a better way to check coach claims? And how do we know the coach said everything that matters, including pieces that look unrelated but change the position?

These are two problems. Keep them apart.

- Soundness: is each stated claim true? The G0 judge measures this.
- Completeness: did the coach state the facts that matter most? Nothing measures this today.

No method gives certainty on completeness. A method can give a measured recall against a reference set that the engine defines. That is the realistic target.

## 2. What the current judge does (G0)

- The coach gets code-built facts (`premove_chess.coach_facts`). The claim check keeps a sentence only when its citations support it.
- The eval judge: an LLM rewrites each sentence as typed claims. Code checks each claim with python-chess and Stockfish at 1,000,000 nodes (`premove_ml.coach_claims`).
- Gaps found in G0:
  1. Pairwise, static relations only. `attacks`, `hanging` and `defends` look at one attacker and one target. Pins, x-rays, discovered attacks, overloading and blockers have no fact kind and no claim type.
  2. `hanging_pieces` counts pseudo-legal attackers and ignores pins and the side to move. The judge uses the same function, so its errors are invisible (claim 5).
  3. Depth disagreement drives most errors (20 of 28 in `grounded_post`).
  4. A true side fact can carry a false reason (claims 11, 25, 27).
  5. No completeness measure. The 10-answer audit was skipped.

## 3. Survey

| Approach | Source | What it does | Fit for Premove |
|---|---|---|---|
| Tool-augmented atomic judge | ACT-Eval, arXiv 2608.04240 | Atomic claims, 15+ board and engine tools, Stockfish depth 18. Also atomic recall against gold atoms | Our judge already copies the precision half. Adopt the recall half (section 4.3) |
| Search-tree grounding | arXiv 2611.36459 | Lc0 tree (50k nodes) plus Maia-3 human moves. Facts from best line and plausible alternatives. Claim precision 0.853 to 0.903 | Adopt the idea, not the stack: facts for the refutation of Maia's likely move. Maia-2 already runs in the browser |
| Concept probes on engine nets | CCC, arXiv 2410.20811 (NAACL 2025). Also arXiv 2510.26025, AlphaZero concepts 2111.09259 | Linear probes on Lc0 activations for concepts (material, king safety, threats). Concept change before and after a move ranks what to say | Reject for runtime. Probes are about 91% accurate, worse than our 3% gate. They cover positional concepts, not pins or x-rays. Needs Lc0 nets in the browser. Keep the ranking idea: rank by change across the move |
| Counterfactual piece attribution | SHAP per piece, arXiv 2510.25775. SARFA, arXiv 1912.12191 | Remove pieces, re-evaluate, attribute eval to pieces | Adopt a cheap form: leave one out, not full SHAP. Full SHAP took about 5 minutes per position |
| Attack and defence graph | Fragility, arXiv 2410.02333 | Pieces as nodes, attack and defence edges, betweenness centrality of attacked pieces | Adopt as a ranking feature. Add x-ray edges, which the paper omits |
| LLM-written motif detectors | BinProp, arXiv 2610.23166 | LLM proposes Python motif functions, kept only if they hold on nearby negative positions | Offline research (H track) only. Good portfolio piece, not runtime |
| Faithfulness tests | arXiv 2609.22245 | Shift a king or pawn, see if the explanation changes | Use as an eval test for the judge, not runtime |
| Lichess puzzle tagger themes | lichess-puzzler (AGPL) | Rule detectors for pin, x-ray, discovered attack, overloading, deflection | Use the theme list as a spec. Write our own code. Do not copy AGPL code |

Main finding: research systems check precision well. None captures indirect influence with a static rule set alone. The ones that catch it use the engine itself: search trees or counterfactual re-evaluation. Our "engine is the source of truth" rule already points there.

## 4. Proposal

Three layers. Each runs in the browser or in plain code, so hosting stays near zero. The LLM still only verbalizes facts.

### 4.1 Relation layer (code, deterministic)

A legal relation map in chess-core (TS, with the Python port for the judge). Each relation is a typed fact the coach can cite and the judge can check.

- `hanging`: legal captures only, scored with static exchange evaluation (SEE) for the side that can capture. Fixes claim 5.
- `pin`: absolute (to the king) and relative (to a more valuable piece).
- `xray`: a slider attacks a square through exactly one piece.
- `discovered`: the moved piece opens a line, and a slider behind it now attacks or checks.
- `battery`: two sliders on one line.
- `sole_defender`: piece D is the only defender of target T.
- `overloaded`: one `sole_defender` guards two or more attacked targets.
- `blocks`: a piece stands on a line between an attacker and a target. This is how "unrelated" pieces enter the facts.

Verifier independence: the judge checks `hanging`, `overloaded` and `discovered` with an engine test, not with the same code. Example: play the capture, search briefly, check that the material stays won.

### 4.2 Key-piece probe (engine, counterfactual)

This is the direct answer to "pieces that look unrelated".

1. For each non-king piece, remove it. Re-evaluate at low nodes in the browser.
2. A piece is key when removal moves the mover's win chance by more than a threshold (start at 10 points, tune on validation).
3. Join each key piece to the relation map. A key piece with a relation becomes a fact: "the knight on f6 is the only defender of h7". A key piece with no relation becomes a fact the coach states plainly ("the e5 pawn matters here") or the item is not used.
4. Skip removals that leave an illegal position (side not to move in check).

Cost estimate, not measured: about 20 pieces times 10,000 nodes is 200,000 nodes. That is about one second at 200,000 nodes per second on a mid phone. F12 timing data should confirm this before it ships. Items are prewarmed, so the probe can run before the session opens.

The engine eval already includes every interaction. So removal catches influence that no rule names, such as a pawn that blocks a mating line.

Limits: removal creates positions that cannot occur in a game. Removing a pawn can open lines that change the eval for a different reason. Report the piece as key, not the reason, unless the relation map supplies one.

### 4.3 Completeness metric (eval only, no LLM judge)

The grounded coach cites fact ids. So recall needs no LLM.

- Reference set: the top k facts by rank. Rank uses key-piece impact, relation facts on the best line's squares, and the refutation of Maia-2's likely move.
- Recall at k: share of the top k facts the answer cites with support. Report next to the incorrect-claim rate.
- Product rule to test: give the writer a ranked, capped fact list and require the top 2. The claim check falls back to the template when they are missing.
- For the raw arm, recall needs the LLM extractor, as in ACT-Eval. Treat it as a lower bound.

### 4.4 Already planned, keep

- Two-depth agreement for engine facts (G1). It addresses 20 of 28 `grounded_post` errors.
- Reason claims as their own unit (G1 or G3). With 4.1, reasons like "because the pawn is pinned" become checkable.

## 5. Suggested order

1. G1 as planned: legal SEE `hanging`, independent verifier, two-depth facts. Add `pin` and `discovered` here, because the `hanging` fix needs pin logic anyway.
2. New G session: rest of the relation layer (`xray`, `sole_defender`, `overloaded`, `blocks`, `battery`) with claim types and tests first.
3. New G session: key-piece probe in the browser, after F12 timing data. Then recall at k in coach eval v3.
4. H track, optional: BinProp-style motif discovery as an ML portfolio study.

Each step adds facts. The gate run for each step must show the incorrect rate does not rise.

## 6. Shrish's audit notes against his verdicts

Method: each note read against the claim and the verdict. Board facts checked with python-chess. No engine run, so engine-only points stay unconfirmed.

Clear mismatches (note supports the claim, verdict says incorrect):

| Claim | Claim checked | Note | Verdict | Why it does not match |
|---|---|---|---|---|
| 16 | Bxh3 is good, costs 1 point | It is the engine's best move | incorrect | The note supports "good". If the objection is the 1-point cost, the note should say so. Then incorrect holds, as a depth artifact |
| 11 | Bishop on f4 after exf6 | Advantage comes from exf6 winning a knight, not the bishop | incorrect | The note disputes the reason, not the bishop on f4. By the audit rule (score claims) it is correct |
| 25 | Bishop on d1 after Bd1 | g4 pawn is defended by Ne5, Bd1 throws the win | incorrect | Same. The bishop is on d1. The note attacks the reason and the quality word |
| 27 | dxc4 is a mistake | White does not recapture, Ne4 hits the bishop | incorrect | The note agrees the move is bad and only disputes the reason. By the audit rule it is correct |

Claims 11, 25 and 27 are defensible as sentence-level verdicts. They are mismatches only under the claim-level audit rule. The model card already counts them that way.

Weak support (verdict holds, note does not fully back it):

- 28: the note's own numbers (+0.8 to +0.2) give about 5.5 points on the Lichess win-chance curve, not 7. "Inaccuracy" still holds. The cost is within `COST_SLACK` (5).
- 21: verdict correct for the 26% eval. The note says Stockfish prefers Ngf6, so the same sentence's "best move was Qb6" may be false. That part was not the audited claim.
- 8: marked correct with doubt. The doubt is about "9 pawns", which is not in the checked claim (the line Qd3 Bxd3#). Correct holds.

Small factual slips in notes (verdict not affected):

- 11: "Black cannot do Bxf8". After exf6, Bxf6 is legal. Black's bishop on d3 is also attacked twice (Rd1, c2).
- 25: "pawn on g3" should be g4. Ne5 does defend g4.

Consistent (26): every claim except 11, 16, 25 and 27. That includes 8, 21 and 28 above. Notes on 1 (discovered attack on c2), 5 (pin), 6 and 7 (fork) and 18 (double check) are checked true on the board.

Pattern: 1, 5, 6 and 18 turn on indirect relations: a discovered attack, a pin, a fork and a double check. None has a fact kind today. Section 4.1 adds pins and discovered attacks. Forks could follow as a relation of two `attacks` facts from one piece.

Audit file status: claims 11, 26 and 28 are now marked. `plans/g1-inputs-from-g0-audit.md` still lists them as open.

## Sources

- ACT-Eval: https://arxiv.org/html/2608.04240v1
- Search-tree-grounded explanations: https://arxiv.org/html/2611.36459
- Concept-guided commentary (CCC, GCC-Eval): https://arxiv.org/html/2410.20811v2
- Human-AI concept alignment: https://arxiv.org/html/2510.26025v1
- SHAP per piece: https://arxiv.org/pdf/2510.25775
- SARFA saliency: https://arxiv.org/pdf/1912.12191
- Fragility graph: https://arxiv.org/html/2410.02333v3
- BinProp motifs: https://arxiv.org/html/2610.23166v1
- Explanation faithfulness: https://arxiv.org/pdf/2609.22245
- Comprehensiveness metrics (general NLP): https://arxiv.org/html/2510.07926v1
- Lichess puzzle themes: https://lichess.org/training/themes
