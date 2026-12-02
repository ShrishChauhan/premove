# Skill Tree, Lessons and Player Types

- Status: proposal v3, not decided. v1 tied the whole type to measured axes. v2 dropped the axes. v3 uses the axes for the starting type and lessons for evolution.
- Date: 2026-12-01
- Builds on: `coach-and-scale-design.md` (concept cards, Collection tab, sandbox) and `design-brief.md` section 8 (names).

## 1. The model
- The first report places the player on four two-sided axes, in the style of Myers-Briggs. The combination gives one of 16 starting personalities.
- The lessons the player chooses in the skill tree evolve that personality into higher forms. Example: an Intuitive type can grow into a Middlegame Maestro or an Endgame Machine.
- The chain: daily sessions unlock concept cards. Cards unlock lessons. Passed lessons earn branch points. Points drive evolution.
- The daily session stays the habit unit. Everything else is optional.

## 2. The four axes
Each axis compares the player's recent games with players of the same rating band and time control. The reference comes from the Lichess open database, as in the ML track.

| Axis | Side A | Side B | Measured from |
|---|---|---|---|
| Decision | Intuitive (I) | Calculating (C) | How often the player leaves the natural human move, and how much thinking time they spend first. Section 2.1 |
| Terrain | Sharp (S) | Steady (T) | How often positions turn tactical: eval swings, checks and captures, material imbalance |
| Momentum | Pressing (P) | Holding (H) | Conversion of better positions, against saves of worse positions |
| Phase | Middlegame (M) | Endgame (E) | Where the player gains most against the band |

Rules:
- Every player gets four letters, as in Myers-Briggs. Each letter shows a bar with its strength, so a slight lean reads as slight.
- Each axis shows its number and sample. Example: "Your fast moves are as accurate as your slow ones, in 50 games."
- Before the first evolution, the starting type is measured again each month and can change. At the first evolution it locks as the origin.
- The axes are a hypothesis. The spike in section 9 checks that each one is stable. An unstable axis is replaced before launch.
- We never use the names MBTI, Myers-Briggs or Myers-Briggs Type Indicator. They are trademarks. Our letters and codes are our own.

### 2.1 How the Decision axis works
Top players describe intuition the same way. Intuition proposes a move first, and calculation then checks it. Anand calls it the first move you see. Carlsen calls his choice mostly a feel thing. Kasparov and Kramnik say much the same. So the two sides are not opposites. Every player uses both, in different amounts.

The axis measures that balance with "how human does this move look".
- Maia gives the chance that a player at the user's rating plays each move. The most likely move is the natural move.
- Intuitive: the player mostly plays the natural move, and plays it quickly.
- Calculating: the player leaves the natural move more often than peers, usually after a longer think, to find a less obvious move.
- The axis describes style, not skill. Accuracy shows separately. A natural move can be good or bad, and so can an unusual one.
- Moves left out: opening book moves, forced moves, recaptures, and moves with one legal reply.
- A related report stat: "hidden finds", meaning strong moves that Maia rates as unlikely for the user's rating. This follows a Lichess blog idea that pairs a large engine gap with a low Maia probability.

Dependency: this axis needs Maia in the analysis. The Maia-2 license is confirmed (section 14). Until Maia-2 runs in the analysis, the spike can test a fallback that uses only time and accuracy. The fallback: fast moves are as accurate as slow ones (Intuitive), or accuracy rises with thinking time (Calculating).

## 3. The 16 starting personalities (draft names)

| Code | Name | Code | Name |
|---|---|---|---|
| I S P M | Raider | C S P M | Tactician |
| I S P E | Hunter | C S P E | Sharpshooter |
| I S H M | Swindler | C S H M | Firefighter |
| I S H E | Escape Artist | C S H E | Rescuer |
| I T P M | Playmaker | C T P M | Architect |
| I T P E | Closer | C T P E | Grinder |
| I T H M | Counterpuncher | C T H M | Wall |
| I T H E | Survivor | C T H E | Fortress |

- Plain words with a chess flavor. No fantasy titles.
- No real players, and no names from games, anime or other products.
- A naming pass with target players confirms each name with a five-second test.

## 4. Branches, cards and the Collection

| Branch | Concept examples |
|---|---|
| Tactics | Patterns, mating nets, long calculation |
| Middlegame | Outposts, pawn islands, weak squares, piece imbalances, plans |
| Endgame | King activity, rook endgames, essential positions |
| Practical | Clock use, choices under pressure, puzzle rush |

- Opening ideas sit inside Middlegame for now. A fifth branch can come later.
- A card unlocks when it appears in a daily session ("concept met") or when the coach introduces it.
- The Collection shows each branch as unlocked over available, for example "Middlegame 5 / 100". Available counts only verified cards that exist.
- Each starting personality has a natural branch, shown as a suggestion. Example: Escape Artist suggests Endgame. The player chooses.

## 5. Lessons and the difficulty ladder
Each card has five lesson levels. Passing a level unlocks the next.

| Level | Name | Task | Pass mark (draft) |
|---|---|---|---|
| 1 | Spot | See the idea in a position. Multiple choice | 4 of 5 |
| 2 | Use | Find the move that uses the idea | 4 of 5, no hints |
| 3 | Calculate | Play the full line on a ghost board before the real move. The engine checks it against the best defense | 3 of 4 |
| 4 | Combine | Positions that need this card and one other unlocked card | 3 of 4 |
| 5 | Play | Play the position out against Maia, or guess the moves of a master game that shows the idea | Hold the engine evaluation, or match most key moves |

- Positions inside a level match the player's rating.
- A spaced re-test of level 3, a few days later, marks the card as mastered.
- Combine lessons appear only when both cards are at level 3 or above.
- The Practical branch uses its own tasks: timed sets, puzzle rush rounds, and fast choices in positions with one good move.
- Content sources: the Lichess puzzle database for tactical themes. Engine-tagged positions from master games and the player's games for middlegame and endgame cards. A curated set for essential endgames.
- Every explanation comes from engine facts, per the fixed decision in CLAUDE.md.

## 6. Daily session, long session, sandbox
1. Core session, 10 to 15 minutes. It stays driven by the player's leaks and ends on a win. Unchanged.
2. Offer after the win: "Got 10 more minutes?"
   - Go deeper: today's themes at the next level.
   - Learn something new: the coach introduces one new card with its idea and three positions.
   - Done for today: shown with equal weight, with no guilt line.
3. The long session block runs 10 minutes with a clear end.
4. Then the skill tree sandbox opens. The player picks any lesson from unlocked cards, or leaves.

Rules:
- The coach introduces a new card in two cases. Every unlocked card is at level 2 or above, or a leak needs a new concept.
- The weekly target counts core sessions only. Extra time is a bonus, never a requirement.

## 7. How a personality evolves
- Each level passed earns 1 point in that card's branch.
- Evolution 1 comes at 10 points. Evolution 2 comes at 30 points.
- At each evolution, the mix of all points decides the form:
  - One branch holds 60 % or more: that branch's form.
  - Two branches each hold 30 % or more: the hybrid of those two.
  - Otherwise: the All-rounder form.
- Any starting personality can reach any form. The origin stays on the profile as a subtitle, for example "Middlegame Maestro, from Raider".
- An earned evolution never drops. The form is recalculated only at the next evolution point.
- Real-game proof: when the transfer check finds a branch skill in real games, the profile gets a "proven in games" mark for that branch. Proof does not gate evolution.

Evolution 1 forms (draft names):

| Mix | Form |
|---|---|
| Tactics | Combination Crafter |
| Middlegame | Middlegame Maestro |
| Endgame | Endgame Machine |
| Practical | Clock Commander |
| Tactics and Middlegame | Initiative Engine |
| Tactics and Endgame | Clinical Finisher |
| Tactics and Practical | Blitz Brawler |
| Middlegame and Endgame | Long-Game Strategist |
| Middlegame and Practical | Practical Planner |
| Endgame and Practical | Time-Trouble Survivor |
| Balanced | All-rounder |

Evolution 2 deepens the same rule: a dominant branch earns its master form, for example Endgame Machine to Endgame Virtuoso. The naming pass sets these names.

## 8. The skill tree view
- Four branches. Nodes are unlocked cards, each with a ring for levels 1 to 5.
- Locked cards appear as outlines with the branch count, to show what is left.
- The coach marks one recommended node: "Your games point here." The player chooses.
- A radar chart shows points per branch, with a marker for the next evolution. Next to it: where your time went in the last 30 days.
- Phones show a vertical list per branch. Desktop shows the tree layout.

## 9. Build order
1. Spike, ML-track style, on Kaggle: compute the four axes, with Maia for the Decision axis, for Lichess open-database players by rating band. Measure split-half agreement per axis. Replace weak axes. Target: the same letter in both halves for at least 80 % of players, on each axis.
2. Concept cards and the Collection with branch counts. Already a planned row.
3. Lesson levels 1 and 2 for tagged concepts, served inside sessions.
4. The long session offer: go deeper or learn something new.
5. The starting personality and its axis bars on the report (Phase F).
6. Levels 3 and 4: ghost-board calculation and combine lessons.
7. The skill tree view, sandbox choice and evolution, after the coach eval follow-ups.
8. Level 5 with Maia-2 (license confirmed, section 14), plus master games.

## 10. Data (draft)
- `user_type`: axis scores, letters, strengths and `measured_at`. The origin locks at the first evolution.
- `concepts` gains `branch`.
- `lessons`: card ids, level, kind, source.
- `user_concepts` gains the level reached and `mastered_at`.
- Lesson attempts reuse the `attempts` table with a lesson id.
- `personality_events`: the starting type, monthly changes before the lock, and each evolution with its point mix.
- No new service.

## 11. Measures and stop criteria
- Starting type: share of players who share the type card, and survey answers to "does this sound like you".
- Long session: the share of players who take it, and next-day return after one. Stop or shorten it if core-session return drops.
- Tree: return in weeks 2 to 4 for players who open it, with no drop in core sessions.

## 12. Risks
- Unstable letters. Four forced splits from 50 games will flip for players near the middle. The strength bars, the monthly re-measure before the lock and the spike guard against it.
- The evolved form reflects study, not play. The "proven in games" marks keep it honest.
- Content volume. Five levels per card needs many positions. Start with about 10 cards per branch.
- The long session drains attention. Time-box it, end on a win, keep "Done" equal.
- Grinding for points. Pass marks and the spaced re-test guard against it.
- Naming: 16 starting names, 11 evolution forms and later master forms. The naming pass covers them.

## 13. Decisions for Shrish
1. The four axes: Decision, Terrain, Momentum, Phase. Keep or change one.
2. Lock the starting type at the first evolution (recommended), or re-measure it forever.
3. Real-game proof as a mark (recommended) or as a gate for evolution.
4. Thresholds: 10 and 30 points, and the 60 % and 30 % mix rule.
5. Long session: a fixed 10 minutes (recommended) or the player picks the length.
6. Test the draft names, or run a naming pass first.

## 14. Maia licensing (checked 2026-11-30, weights confirmed 2026-12-01)
- Maia-1 (`CSSLab/maia-chess`): GPL-3.0. Weights ship in the repo and run under lc0.
- Maia-2 (`CSSLab/maia2`): MIT, "Copyright (c) 2024 CSSLab". The license text does not mention the model weights. The weights download separately.
- Maia-2 weights (confirmed Dec 1, 2026): author Joseph Tang confirmed by email that the released blitz and rapid checkpoints are MIT, like the code.
  - Commercial use, ONNX conversion and self-hosting are allowed.
  - The only requirement: keep the copyright notice and the LICENSE text.
  - A citation is welcome but not required.
- Maia-3 (`CSSLab/maia3`): AGPL-3.0, checkpoints included. The weights download from Hugging Face. The README recommends Maia-3 for new projects.
- Decision: Premove uses Maia-2 only. Maia-3 stays out because of AGPL-3.0.

## 15. Doc updates (applied 2026-12-01)
- `design-notes.md`: a dated line for this proposal.
- `architecture-stack-and-costs.md`: replace the Maia-2 license line with section 14.
- `docs/README.md`: an index entry for this file.
- `coach-and-scale-design.md`: add the long session to section 4.
