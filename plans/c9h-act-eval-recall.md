# Plan: the ACT-Eval recall check (research cycle 9)

- Status: built 2026-12-18. Self-reviewed, build loop on account B.
- Source: `plans/research-c9-act-eval-recall.md` (approved 2026-12-17). Its gate and decision rules apply unchanged.
- Branch: `feat/act-eval-recall`. One PR.

## Task
- Measure how many expert reasons our facts cover. Name the next detector target.
- Offline only. No change to the coach, the API or the web app.

## Build
1. Data: the three JSONL files of ACT-Eval at commit `4ffa8b3`, in `ml/data/act-eval-v1` (gitignored).
2. `ml/src/premove_ml/act_eval_recall.py`:
   - `dump`: our full output per move with the product engine. Facts use 100,000 and 300,000 nodes, as in the coach eval. The cloud eval and tablebase caches are reused code.
   - Certified facts are what the coach may state. Held facts, concept findings and structures are listed apart.
   - Concept findings come from the board after the move. The sheet flags the new ones and lists those that went.
   - `sheet`: each position with our output and its atoms.
   - `score`: the gate, the decision rules and the fixed 20-atom sample for Shrish.
3. Claude marks each atom in `marks.jsonl`: certified, uncertified, contradicted or missing. Missing atoms get one class.

## Marking rules (fixed before the marks)
- Covered means the board meaning matches. The same piece, square or threat must appear in our output.
- A partial match counts as covered only when the covered part is the reason itself.
- An atom that only judges the move ("a strong move") is covered by the grade fact.
- Uncertified: only a held fact, a concept finding or a structure says it.
- Contradicted: a certified fact says the opposite about the same thing.

## Left out
- Step 7 of the research plan, the quality labels on Critical 200. It is optional and changes no decision.

## Checks
- `uv run pytest ml/tests/test_act_eval_recall.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check`, `uv run ruff check` and `uv run mypy` on both files: clean.
- CI green.

## New dependencies, services or top-level folders
- None

## Result (2026-12-18)
Gate fail on both rules. All 252 atoms are marked by Claude. Shrish's 20-mark check is pending.

| Set | Atoms | Certified recall | With uncertified |
|---|---|---|---|
| Textbook 75 | 169 | 19.5% (33) | 31.4% |
| Candidates 50 | 83 | 18.1% (15) | 22.9% |
| Both, for the gate only | 252 | 19.0% (48), bar 40% | 28.6% |

- Missing: 176 atoms. Threat or defence 49, plan or strategy 35, piece activity 29, tactic 27, king safety 18, pawn structure 13, opening 3, endgame technique 2.
- Without the plan class, certified recall is 22.1% (48 of 217). The plan class does not explain the miss.
- Next detector target: threat or defence, 19.4% of all atoms (bar 15%). Typical atoms: a piece guards a pawn, adds an attacker, or stops a move.
- Pawn structure plus piece activity hold 16.7% (bar 10%). Positional work does not wait behind slow slides on this evidence.
- Uncertified findings cover 9.5% (bar 15%). No priority for concept certification.

### Contradictions: 4, bar 0
- All four set our `quiet` fact ("No tactic stands out") against an expert's immediate threat.
- Marking note, added while marking: an atom counts as contradicted when the move makes a threat to win material and `quiet` is certified.
- A free-move probe at 1,000,000 nodes tested each. The gain is what the mover wins if the opponent passes.

| Atom | Threat | Gain in win chance | Reading |
|---|---|---|---|
| textbook75-062#1 | Rd7 | 34 points | Fact bug |
| textbook75-036#3 | Nxe5 | 12 points | Fact bug |
| textbook75-037#0 | h5 | 9 points | Threat is real, just under `THREAT_MIN` (10) |
| candidates50-006#0 | g4 | 3 points | Our fact holds, the engine sees no win |

- Cause: `quiet` is stated whenever no threat fact is. The probe drops non-capturing threats such as Rd7, and threats the two depths do not share. The `quiet` fact then denies them.
- Fix row: state `quiet` only when a free move gains under `THREAT_MIN` at both depths. That covers the first two, not h5. It needs its own plan, since it changes the coach facts.

### Limits
- One reader made all marks. The contradiction note came after seeing the atoms.
- The marks file and the sheet stay in `ml/data/act-eval-v1` (gitignored).
