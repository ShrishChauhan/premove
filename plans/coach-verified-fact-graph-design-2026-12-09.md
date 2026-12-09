# Coach design: the verified fact graph (v3, 2026-12-09)

Status: accepted by Shrish on 2026-12-09 (section 11). Settled decisions hold. The engine is the source of every fact, and the LLM only rephrases.
Companions: `claim-judge-research-2026-12-09.md` (chess research, audit check) and `coach-inference-cross-field-2026-12-09.md` (other fields).
v2 added research grounding per part, every stage of the coach loop, and open-ended questions. v3 adds vague questions (section 5.4), the test plan (section 9) and the G session placement (section 10).

## 1. Goal and the main change

Goal: the coach states only certified facts, states the facts that matter most for this player, answers free-text questions about a position, and says when it is not sure.

Targets:
- Under 3% incorrect claims, with the 95% upper bound under 3%.
- At least 90% recall of the key facts.
- Open questions: at least 95% correct question type, or a clarifying question instead.

Today (G0): the LLM gets a flat fact list and picks what to say. A regex reads its citations. The judge shares code with the facts. Questions are limited to "explain this move".

**The main change: code decides what to say, the LLM only decides how to say it.** A question becomes a small typed query. Code runs the query as engine probes and code checks, builds a graph of certified facts, and writes an answer plan. The LLM turns the plan into sentences. Each step has its own check. Every failure falls back to a template or a clarifying question.

This is the pattern of program-aided language models (PAL) and execution-guided text-to-SQL. The model writes the query, an interpreter computes the answer, and a failed execution is caught before the user sees it.

## 2. One core, used by every stage

```
            question or move
                   |
   [1] Query: type + slots (LLM parse, code validation, clarify if unsure)
                   |
   [2] Evidence (browser): search at two depths, tablebase, relation map,
       probes chosen by the query type, Maia-2
                   |
   [3] Fact graph (API, code): two-key certification, mirror check,
       conformal filter
                   |
   [4] Answer plan (API, code): rank by impact x surprise,
       minimal explaining set, certified reasons, contrast
                   |
   [5] Verbalize (LLM): JSON sentences citing plan items
                   |
   [6] Sentence check (code): coverage, entities, polarity, reasons
                   |
          answer, or template, or "unclear"
Offline: judge v3, mirror suite, calibration, question set, hand audit
```

The browser runs the engine and Maia. The API runs code only. One LLM call parses a free-text question and one phrases the answer. A move explanation needs only the phrasing call. Hosting stays as it is.

## 3. The core layers: research and implementation

Each layer names its source. Details of each source are in the companion docs.

### 3.1 Query layer
- Research: PAL (arXiv 2211.10435) and execution-guided decoding (arXiv 1807.03100). The model writes a program, an interpreter checks it. Selective QA (arXiv 2006.09462) abstains when a calibrated score is low. Conformal prediction sets, as in conformal factuality (arXiv 2402.10978), apply to intent too.
- Implementation:
  - The LLM returns JSON: question type and slots (move, square, piece, side, referent). The schema is enforced.
  - Code validates the slots. The move must be legal, and the square must hold the named piece.
  - The LLM also scores each type. A conformal threshold, calibrated on a labeled question set, gives a set of possible types. One type: run it. Two or more: ask a clarifying question with buttons. None: out of scope.
  - Ambiguous slots ("Nf3" when two knights can go there) give a clarifying question with the two choices.
  - A move explanation in a session skips this layer. The type is known.

### 3.2 Evidence layer (browser)
- Research: two-depth agreement (G0 finding), Lichess tablebase (exact for 7 pieces or fewer), counterfactual attribution (SHAP per piece, arXiv 2510.25775), Go interaction effects (arXiv 2310.09838), the null move as a threat test, the but-for test from causal inference.
- Implementation:
  - Search: before and after positions at the item depth (100,000 nodes) and a deeper pass (G1 sets it, 300,000 assumed). MultiPV 3 gives the margin to the second-best move.
  - Tablebase for 7 pieces or fewer, cached per FEN.
  - Relation map in chess-core TS, ported to Python: SEE `hanging`, `pin`, `xray`, `discovered`, `battery`, `fork`, `sole_defender`, `overloaded`, `blocks`. Legal moves and the side to move only.
  - Probes, chosen by the question type (section 5): key piece (remove one), pair (remove two of the top 5), null move, but-for (undo a candidate reason), forbid (search without one candidate move), relocate (move a piece to its best nearby square).
  - Maia-2 at the user's rating: their likely move and the odds they find the best move.

### 3.3 Fact graph and certification (API)
- Research: proof checkers accept or reject each step (Lean). Metamorphic tests on engines (arXiv 2306.09983). Conformal factuality guarantees an error bound after calibration.
- Implementation:
  - Nodes: pieces, squares, moves and lines. Edges: relations, probe results and engine facts. Each fact keeps its evidence.
  - Two-key rule: each fact kind has a second check that shares no code with the builder. Engine facts use the second depth. Material facts replay the line. Endgames use the tablebase. Relations use the mirror test.
  - Stability score per fact: depth agreement, mirror agreement, MultiPV margin and probe effect size.
  - Conformal filter: per fact kind, a threshold calibrated offline so kept facts have at most 2% error with 95% confidence. The 1,000,000-node verifier and the tablebase label the calibration facts, so no hand labels are needed.

### 3.4 Answer plan (API)
- Research: VAEP and expected threat in football value actions by their effect on outcomes. Minimum description length gives a stop rule. Contrastive explanation (Miller, 2019): people ask "why this, not that". AlphaZero concept transfer (PNAS 2025) keeps only teachable concepts.
- Implementation:
  - Score each certified fact by impact (effect on win chance) times surprise (low Maia odds mean high value).
  - Minimal explaining set: add facts in score order until they explain 80% of the win-chance change. Use at most 4.
  - A "because" edge enters only if its but-for probe passed.
  - The plan must include at least one fact about the question's slot. A "why not Nf3" plan must cite a fact about Nf3.
  - When too few facts pass the filter, the plan is "unclear": state the eval and the best line only.

### 3.5 Verbalize (LLM)
- Research: the clinical verbatim-quote study (arXiv 2609.15964). A frontier model quoted 98% of claims but fully supported only 37%. Citations need their own support check.
- Implementation: the input is the plan, not the whole fact list. The output is JSON, one sentence per plan item, with fact ids. The prompt forbids any square, piece, move, number or quality word outside the cited facts.

### 3.6 Sentence check (API)
- Coverage: each plan item has a sentence. A missing item gets its template sentence, so plan recall is 100%.
- Entities: each square, piece, move, number and quality word must match the cited facts.
- Polarity and tense: "before", "after", "can", "cannot", "wins", "loses" must match fact fields.
- Reasons: "because" and "so that" are allowed only on certified reason edges.
- Failure replaces that sentence with its template, not the whole answer.

## 4. Each stage of the coach loop

The loop (diagram 03): real games, game analysis, player model, planner, session, transfer check, visible progress. The core in section 3 serves each stage.

| Stage | Today | Research | Change |
|---|---|---|---|
| Game analysis | Two-pass engine, motif tags, eval swings | Fragility graph (arXiv 2410.02333) finds turning points. Relation map gives exact motifs | Tag mistakes with relations: "missed pin", "removed sole defender". Mark critical moments by fragility plus win-chance swing. Feeds the theme classifier with sharper labels |
| Player model | Blunder-risk, think-time models, H0 implicit attempts | Bayesian knowledge tracing, item response theory. Maia-2 for what a rating band sees | Mastery per relation kind and theme, from both drills and real-game opportunities. Maia odds give the expected chance to spot each idea |
| Planner | Items ranked by points lost | FSRS spaced repetition (open source). AlphaZero teachability filter | Item value = points lost x (1 - mastery) x teachability. FSRS sets the review spacing. Teachability comes from transfer data (Phase I) |
| Session: move explanation | Flat facts, LLM picks | Sections 3.1 to 3.6 | Fact graph, plan and sentence check. Type is known, so no parse call |
| Session: position chat | Planned, 5 question types | Section 5 | Typed queries over probes, clarifying questions, abstention |
| Concept cards and sandbox | Cards written once, verified line by line | Proof-checker pattern. Mirror tests | Link each card to relation and structure tags, so a chat answer can point to a card. Run the mirror suite on card lines in CI |
| Transfer check | Did the idea appear in real games, used or missed | Causal inference: matched before and after comparisons | The relation map finds each real-game opportunity exactly ("a pin was available"). Compare use rates on matched opportunities before and after training |
| Visible progress | Progress moments, Monday recap | None needed | Show only transfer results that pass a minimum count of opportunities |

The biggest gain outside the coach text is the transfer check. The same relation map that certifies a claim also detects an opportunity in a real game, so "progress proven in real games" gets exact counts.

## 5. Open-ended questions

### 5.1 Question types and their programs

| Type | Example | Probes and facts | Certified answer |
|---|---|---|---|
| `why_move` | "Why is Rc1 good?" | Standard plan (section 3) | Minimal explaining set for the move |
| `why_not` | "Why not Nf3?" | Search after Nf3 (refutation line), key-piece and pair probes on the refutation, relation diff between best move and Nf3 | The refutation, the material or threat it wins, and the relation Nf3 breaks (for example "removes the only defender of e5") |
| `what_if` | "What if I play h4 then g5?" | Play the line, search, relation map at the end | Eval change and the reply that punishes it, or "this also works" |
| `threat` | "What is he threatening?" | Null-move probe, relation map for the opponent | The threat move, what it wins, and which piece stops it |
| `plan` | "What's the plan here?" | Long best line (12 plies), piece routes in it, pawn breaks in it, structure tags, forbid probes on each candidate plan move | Plan moves whose forbid probe drops the eval past a threshold, with a link to the structure's concept card. Else "no single plan, the position is level" |
| `piece` | "What does my bishop do?" | Key-piece probe for that piece, relocate probe, relations touching it | Its role (defends, blocks, pins) and whether a better square exists |
| `eval` | "Am I winning?" | Search or tablebase | Win, draw or loss for 7 pieces or fewer. Else win chance in words ("clearly better") with the best line |
| `concept` | "What is an outpost?" | No position facts | The verified concept card, linked to an example in this position when a tag matches |
| `out_of_scope` | "Who is the best player ever?" | None | "I can answer about this position" and the type buttons |

The `plan` type is the hardest. Plans are strategic, and section 8 lists strategy as a gap. The forbid probe makes a plan claim checkable. "The plan is the d5 break" is certified only if forbidding d5 in the best line costs the eval. Otherwise the coach does not state a plan.

### 5.2 Multi-turn chat
- Dialogue state: the position, the last move discussed and the last piece and square named.
- Referents such as "that knight" or "then what?" go in the slots as references. Code resolves them from the state. The LLM never resolves them alone.
- The existing state machine (propose, ask, hint, confirm, explain) stays. Each turn fills its template from the plan.

### 5.3 How chat answers are verified
- At runtime: slot validation, the conformal type set, the plan's slot rule (the answer cites the asked move or piece), and the sentence check.
- Offline: the question sets in section 9.4. Metrics: type accuracy, clarify rate, abstain rate, incorrect claims (judge v3), and slot coverage.
- Gate before chat opens (design section 4.1): under 3% incorrect claims and at least 95% type accuracy on answered questions.

### 5.4 Vague questions

Users will ask questions with no move or square in them. Each one maps to a program over the same layers. No new fact source is needed.

| Type | Example | Program | Certified answer |
|---|---|---|---|
| `position_why` | "Why is this position bad for Black?" | Explain the eval, not a move. Key-piece and pair probes for both sides, null move for both sides, relation map, structure tags (G5) | The minimal set of facts that explains the eval gap from level: material, the key attacked or tied pieces, the threats, the structure tag |
| `my_move_failed` | "Why does my move not work out here?" | `why_not` with the user's last move as the slot, plus `why_move` for the best move | The refutation of the user's move, and what the best move does instead |
| `why_best` | "Why is this the best move?" | Same as `why_move` with the engine's best move as the slot | Minimal explaining set for the best move |
| `game_review` | "What should I have done differently in this game?" | Game analysis already holds every move's eval. Pick the 1 to 3 critical moments by win-chance swing and fragility. Run `my_move_failed` on each. Count relation tags across the game | One short block per moment, then one pattern line from counts ("you missed a pin twice"). Counts are facts, so code checks them |

Rules for vague questions:
- Clarify at most twice. Typical questions: which game, which side, which moment. Each uses buttons.
- After two turns, answer the most likely reading, and open with "You asked about ...". The user always gets an answer.
- The minimum answer, when facts are thin, is the eval in words, the best line on the board and the one top fact. Never an empty reply.
- False premises get corrected, not answered. "Why is my queen hanging?" when it is not: the answer says it is safe and names what does attack it, if anything.
- `game_review` reuses the loss review in G13 for its screen.

## 6. Expected gains (estimates, not measured)

From G0 `grounded_post`: 28 incorrect of about 520 claims (5.4%). 20 are depth types, 1 is hanging, the rest are wording and reasons.

| Error source | G0 | Fix | Estimate after |
|---|---|---|---|
| Depth facts | 20 | Two depths, MultiPV margin, conformal filter, tablebase | 3 to 6 |
| Hanging and relations | 1 counted, more hidden | SEE, legal relations, independent verifier | 0 to 2 |
| Wording and false reasons | 7 | Plan-driven text, entity and polarity checks, but-for reasons | 1 to 3 |
| Total | 5.4% | | about 1% to 2% |

- The measured rate may rise first. Judge v3 counts errors G0 could not see.
- The filter trades coverage for accuracy. Expect 10% to 25% of engine facts dropped. Report it with the error rate.
- Chat has no baseline yet. The `plan` type will abstain most. That is the intended behavior.

## 7. Runtime and cost on a mid phone

Speed reference: ADR 0012 measured about 70 million nodes in 148 s with 4 workers on the reference phone, about 470,000 nodes per second in total.

| Request | Nodes | Time |
|---|---|---|
| Move explanation (two depths, 36 probes) | about 1.2 million | about 2.6 s, prewarmed before the session |
| `why_not` (search after the move, 10 probes at 5,000) | about 0.4 million | about 0.9 s |
| `threat` | about 0.1 million | under 0.3 s |
| `plan` (12-ply line, up to 4 forbid probes) | about 0.6 million | about 1.3 s |
| Code layers on the API | none | under 50 ms |
| Maia-2 | 1 inference | under 100 ms (to measure) |

- Chat shows the best line at once and adds facts when probes finish.
- Budget phones are slower. F12 is on hold, so these numbers need a real-phone check. DevTools throttling does not slow Web Workers (CLAUDE.md lesson).
- Money: 0. The API does code-only work. Chat uses two LLM calls per new question (parse and phrase), within the daily question budget. Answers are cached by position, type and slots. The tablebase API is free and cached.

## 8. What it still cannot catch

1. Shared engine blind spots. Both depths and the verifier are Stockfish. Only the tablebase is exact.
2. Probe artifacts. A position with a piece removed may never occur. A pair effect can show that two pieces matter without naming why. Then the coach says only that.
3. Subtle wording. Scope words ("always", "only") and comparatives can pass the checks.
4. Strategy. The forbid probe certifies plan moves, not plan ideas. Long-term ideas without a concrete move stay out.
5. Question parsing. A confident wrong parse answers a question the user did not ask. The slot rule and the "you asked about" line in the answer reduce this but cannot remove it.
6. Distribution shift. New rating bands or question styles break the calibration. Recalibrate on each eval run.
7. Teaching value. True facts can be the wrong advice for this player. Only the transfer check proves value.
8. The judge's own recall. The LLM extractor can miss claims, so measured error is a lower bound.
9. Client trust. The browser sends evals. A user can forge them, but only for their own answers.

## 9. Test plan

Shrish asked for rigorous tests. Every layer gets its own test, and each gate is fixed before its run.

### 9.1 Code tests (every session, CI)
1. Tests first for every relation and probe rule, on hand-built fixtures: pins through one piece, x-rays, discovered checks, overloads, SEE exchanges, en passant and promotion edge cases.
2. TS and Python parity on shared fixtures, as chess-core does today.
3. Metamorphic suite on every fixture and eval pair:
   - Color mirror: facts and verdicts mirror.
   - Forced move: the eval does not change.
   - Irrelevant change: adding a far pawn that leaves the eval unchanged must not change the top facts.
   - Transposition: the same position by two move orders gives the same facts.
4. Random legal positions (property tests): a `pin` must restrict the pinned piece's legal moves. A SEE `hanging` must win material when the engine plays the capture line. A property-test library is a new dependency, so its plan must list it with a reason.
5. Golden cases: the 30 audited G0 claims. Claim 5 must flip to incorrect. Claims 22 and 30 must settle by the tablebase.

### 9.2 Verifier tests (offline, each fact session)
- Agreement rate between each fact kind and its independent check, reported per kind.
- Any kind under 98% agreement does not ship to the coach.

### 9.3 Coach eval v3 (G2f gate)
- Fresh 200 pairs, frozen and hashed before the run. Prompts frozen on validation.
- Judge v3 with tablebase and relation claim types. Bootstrap 95% intervals over pairs.
- Gate: incorrect claims under 3% with the upper bound under 3%, plan recall at least 90%, no uncertified reason.
- Conformal check: the threshold is set on validation, and the test split must show error at or under alpha.
- Ablations: each layer off in turn (relations, probes, filter, plan, sentence check). This shows what each layer buys and is the portfolio result.
- Hand audit: 30 claims, 10 completeness answers and 10 chat answers, scored on the judge's unit.

### 9.4 Chat eval (G3 gates)
- Question set: 300 specific questions and 100 vague ones (section 5.4), over the eval positions and 20 eval games. Shrish labels types, with LLM drafts.
- Adversarial set: 50 questions with false premises, off-topic text and illegal moves.
- Gate: type accuracy at least 95% on answered questions, at most 2 clarifying turns, 100% of questions end with an answer, incorrect claims under 3%, every false premise corrected.

### 9.5 Device tests
- Probe time on a real phone before G2c merges. DevTools throttling does not count.
- Answer time for each chat type on the same phone.

## 10. Placement in Phase G

Shrish delegated the placement on 2026-12-09. Rule: G1 first, then these sessions as the next G sessions. One H session runs after every two G sessions, as before. App-structure sessions slot in once those decisions are made. They do not block this work.

The design replaces the old G2 (coverage) and widens the old G3 (position chat). Other G rows stay.

| # | Branch | Task | Done means | Needs |
|---|---|---|---|---|
| G1 | `feat/coach-depth-facts` | As planned: two-depth facts, Lichess eval DB. Plus the G0 audit inputs: SEE `hanging`, independent hanging verifier, `pin`, `discovered`, mirror test harness. Split into G1a and G1b if over 400 lines | Template-arm rerun below 9.5% on the frozen E7 pairs. Claim 5 golden case passes. Mirror suite green | G0 |
| G2a | `feat/coach-relations` | Rest of the relation map (`xray`, `battery`, `fork`, `sole_defender`, `overloaded`, `blocks`) in TS and Python. Judge claim types | Fixture parity, mirror suite, verifier agreement at least 98% per kind | G1 |
| G2b | `feat/coach-tablebase` | Tablebase facts and judge for 7 pieces or fewer. "Drawn" wording | Endgame golden cases settle exactly | G1 |
| G2c | `feat/coach-probes` | Key-piece, pair and null-move probes in the browser engine pool. Results sent with the coach request | Probe time measured on a real phone. Unit tests on probe selection | G2a |
| G2d | `feat/coach-answer-plan` | Fact graph, conformal filter (light calibration), ranking by impact, minimal explaining set, plan-driven prompt, sentence check v2. Absorbs the old G2 coverage rule | Plan recall 100%. Fallback rate reported. Template-arm rerun not worse | G2c |
| G2e | `feat/coach-reasons` | But-for probes. Threat, refutation and prevention reasons (old G2). Certified reason edges only | No uncertified reason in any sentence on validation | G2d |
| G2f | `feat/coach-eval-v3` | Judge v3, 200 fresh pairs, full calibration, ablations, hand audit (section 9.3) | Gate result on the model card | G2e |
| G3a | `feat/chat-query` | Query layer: types, slots, validation, conformal type sets, clarifying questions | Type accuracy on the question set | G2f |
| G3b | `feat/chat-programs` | Programs for `why_move`, `why_best`, `why_not`, `my_move_failed`, `what_if`, `threat`, `piece`, `eval`, `position_why`, `concept` | Chat gate on these types (section 9.4) | G3a |
| G3c | `feat/chat-plan` | `plan` type with forbid probes and concept card links | Plan answers certified or answered as "no single plan" | G3b, G6 |
| G3d | `feat/chat-game-review` | `game_review` over critical moments, sharing the G13 screen | Golden review for a fixture game | G3b, G13 |

Surprise ranking with Maia-2 joins the plan once H3 lands. Until then, ranking uses impact only.

Order from here: G1, G2a, G2b, H, G2c, G2d, H, G2e, G2f, H, then the existing order (G4, G5, G7, G6, G8, G9, G10), then G3a, G3b, G3c, G11, G12, G13, G3d.
G1 to G2f change no screen, so they run before the soft launch. The G3 rows wait for the launch cut line, as the old G3 did.

## 11. Decisions (2026-12-09)

1. Accepted: facts come from the engine, and the LLM only rephrases them.
2. Accepted: vague questions are in scope. Clarifying questions are fine if the user always gets a final answer (section 5.4).
3. Accepted: rigorous tests (section 9), including the 200-pair coach set and the chat question sets.
4. Accepted: the question types, with `plan` and `game_review` last.
5. Placement delegated to Claude: section 10.

## Sources (new in v2)

- PAL, program-aided language models: https://arxiv.org/abs/2211.10435
- Execution-guided text-to-SQL: https://arxiv.org/pdf/1807.03100
- Selective question answering: https://aclanthology.org/2020.acl-main.503
- FSRS spaced repetition: https://github.com/open-spaced-repetition
- Fragility graph: https://arxiv.org/html/2410.02333v3
- Other sources: see the two companion docs. Speed reference: `docs/explanation/decisions/0012-two-pass-engine-analysis.md`.
