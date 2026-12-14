# Research and plan loop: method (2026-12-13)

- Status: active. Runs beside the build loop and the design loop. Writes plans only.
- Scope (Shrish, 2026-12-14): ML and detector research only. Product, UI/UX and engagement research runs in the design loop. A product idea found here gets one line in `plans/research-for-design.md`, with no research.
- Autonomy (Shrish, 2026-12-13): the loop approves plans that serve the AI chess coach vision and keep the settled choices. It escalates settled-choice changes, spend, user-facing scope or vision changes, unclear licences and anything irreversible.
- Handoff files: approved plans go to `plans/research-queue.md`. Each cycle's digest goes to `plans/research-digest.md`. Engagement findings for the design loop go to `plans/research-for-design.md`.

## Tools
- Claude Code on the laptop, in this project thread. Plan mode for writing plans.
- Web search, plus a page-fetch agent for papers and docs. arXiv, ACL Anthology, Semantic Scholar, chessprogramming.org, Google Patents.
- Repo reads: model cards, HANDOFF.md, design notes, plans. The project library: knowledge/claude/research-01 to 08.
- DuckDB summaries on existing data when an idea needs a quick number. No raw data reads.
- Subagents only for a wide literature sweep, and only with Shrish's OK. Default is inline work.
- No Docker, no engine runs, no code. Measurements belong to the build loop.

## Cycle steps
1. Harvest failures: read new model cards and labels since the last cycle. List each miss as a one-line problem. Example: "30 of 154 findings true but meaningless."
2. Generate ideas with the five channels below. Aim for 15 to 25 raw ideas.
3. Dedupe against the library and plans.
4. Score: relevance + impact + fit - effort, 1 to 5 each. Fit covers browser engines, near-zero hosting, LLM phrases engine facts only, Kaggle for long jobs, licences.
5. Devil's-advocate pass on the top 5: why would this fail, what would prove it wrong. Each plan states a gate before any run.
6. Write the top 3 to 5 as plans and a ranked index. Bring the shortlist to Shrish.
7. Frontier step (Shrish, 2026-12-14). Scan new papers and adjacent fields for big-leap ideas: explainable AI, education and tutoring, commentary generation, human-move models, concept discovery. Sources: arXiv cs.AI, cs.CL and cs.LG, ACL Anthology, NeurIPS, ICML and EDM. Write 3 to 5 leap ideas into the index. Each gets an estimated payoff (which metric, by how much), a cheap first test under a day, and a kill rule. The best one may become a plan even when the queue is full.
8. Log each idea's source field and channel in `plans/research-ledger.md`, with its fate: rejected, proposed, approved, merged, gate passed.

## Channels for unexpected ideas
1. Rotating distant fields. Each cycle draws 3 fields from a list, not the usual neighbours. List: ecology (niche, predator-prey), immunology (self versus non-self), epidemiology (contact tracing), linguistics (pragmatics, Grice), music pedagogy (deliberate practice, etudes), aviation (checklists, crew resource management), medicine (differential diagnosis, triage), law (precedent, burden of proof), cartography (generalization), typography and information design, game design (flow, juiciness), magic and misdirection, military planning (OODA, red teams), insurance (risk pricing), compilers (static analysis, type systems), databases (query planning), signal processing (denoising), robotics (affordances, motion planning), economics (mechanism design, nudges), sports science (periodization, tapering). For each problem, ask "how does field X solve the same structure?"
2. Problem inversion. Ask the opposite question. "How would we make the coach maximally useless?" "Which finding would a strong player never say?" Each answer is a check to add.
3. Failure mining. Every wrong label, judge miss and failed gate becomes a search query. The G5d misses gave this cycle's top plan.
4. Practitioner sources. Coaches' books and courses, chess trainer forums, Lichess and chess.com feature notes, app store reviews of chess trainers. Patents for mechanisms, not for copying.
5. Constraint flips. Remove one fixed constraint in thought only ("what if the phone had a GPU", "what if there were no LLM") and see what survives back under the real constraint.

## Learning which channels work
- The ledger counts proposed, approved and gate-passed plans per channel and per field.
- After 4 cycles, drop fields with nothing approved and add new ones. Keep at least one wild-card field per cycle.

## Cadence
- Scheduled task `premove-research-cycle` on the laptop: Monday and Thursday at 10 AM IST. It runs while the desktop app is open.
- A cycle with 4 or more unbuilt plans in the queue writes no new plans. It updates the ledger and the digest only.
