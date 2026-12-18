# Research plan: ACT-Eval gold atoms as an outside recall check (cycle 9)

- Status: approved (cycle 9, 2026-12-17). Research loop, under the 2026-12-13 autonomy grant.
- Slot: parallel with slow slides step 1. No Kaggle. No LLM at run time.
- Owner of code: the build loop. This file is a plan only.

## Problem
- Every coach and concept gate so far uses Claude labels and Shrish samples. No gate compares our facts with what human experts say about the same move.
- We measure precision well (G2f1: 0 errors in 273 kept facts). We never measured recall: which reasons experts give that we cannot certify.
- Four G6 rounds failed on positional concepts. We do not know how often experts name such concepts at all, against tactics and threats.

## Field and sources
- ACT-Eval, Hebbar, Sheng, Oh and Viswanath, arXiv 2608.04240 (v2, 2026-12-01). Atomic claims, tool-checked precision, and atomic recall against expert gold atoms.
- Repo github.com/hebbarashwin/act_eval, checked 2026-12-17: code MIT, benchmark annotations CC BY 4.0, Critical positions CC0. Gold atoms ship in `extracted.reasoning`. Original annotation prose is not shipped.
- Sets with gold atoms: Textbook 75 (75 positions, 169 atoms) and Candidates 50 (50 positions, 83 atoms). Critical 200 has no atoms.
- Design notes (Nov 13) said ACT-Eval data was not public. That is no longer true. A dated line records the change.

## Design
1. Download the three JSONL files at a pinned commit into `ml/data/act-eval-v1` (gitignored). Record the commit hash and the CC BY 4.0 credit in the model card. Never run `restore_annotations.py`: it rebuilds copyrighted book text.
2. For each position and move, build our full fact set with today's code: `coach_facts`, `relations`, `coach_why` probes, `concepts` findings, `structures`. Product engine in Node, product depth, 2 engines. Store certified and uncertified findings apart.
3. Render a match sheet: each gold atom next to our fact list and the board.
4. Claude reads each atom and marks one of: covered by a certified fact, covered only by an uncertified concept finding, contradicted by a certified fact, or missing.
5. Each missing atom gets one class: tactic, threat or defence, king safety, pawn structure, piece activity, plan or strategy, endgame technique, opening, evaluation only, other.
6. Shrish spot-checks 20 marks, as in every evaluation round.
7. Optional sanity check: our `MISTAKE_DROP` labels against ACT-Eval `quality` on Critical 200. Report agreement only.

## Gate (fixed before any run)
- Contradictions: 0 certified facts contradict a gold atom. Each contradiction becomes a fact bug with its own fix plan.
- Certified recall: 40% or more of all 252 atoms are covered by a certified fact. For scale, the best LLM with tools in the paper reaches 58.3% recall.
- Decision rules, whatever the recall:
  - The missing class with the most atoms becomes the next detector target, if it holds 15% or more of all atoms.
  - If pawn structure plus piece activity hold under 10% of atoms, positional detector work stays behind the slow slides gate.
  - If uncertified concept findings cover 15% or more of atoms, those concepts get priority in the next certification plan.
- Spot-check: Shrish agrees with 17 or more of the 20 marks. Fewer: Claude re-reads all marks with Shrish's corrections as examples.

## Size
- About 200 lines: loader, fact dump per position, match sheet renderer, scorer, tests for loader and scorer. No new dependency (JSONL with the standard library).
- Docs: model card `ml/model-cards/coach-eval.md` section, this plan's Result section, design notes line.

## Risks
- The atoms were extracted by an LLM, then checked by people. Some atoms may paraphrase loosely. Mark "covered" only when the board meaning matches.
- Textbook 75 comes from master games and Candidates 50 from elite games. Their reasons may skew strategic. Report each set apart and do not merge rates.
- Claude marks and Claude labels share taste. The 20-mark spot-check is the guard.
- Devil's advocate: our coach says less by design, so recall may be low for good reasons. Proof that recall misleads: most missing atoms are "evaluation only" or "plan" lines no engine fact can certify. Then report recall without those classes as well.

## Sources
- https://arxiv.org/abs/2608.04240
- https://github.com/hebbarashwin/act_eval (MIT code, CC BY 4.0 annotations)
