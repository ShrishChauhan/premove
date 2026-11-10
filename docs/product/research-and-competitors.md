# Research: Competitors and User Problems

## Competitor map (as researched Oct 2026)
| Product | What it does | Gap we exploit |
|---|---|---|
| Chess.com Game Review / Insights | Move labels, coach explanations (Diamond), stats | Explanations stop short; no real-game transfer check |
| Aimchess (now part of Chess.com via Play Magnus Group) | Weakness analysis across openings, tactics, endgames, time | Not habit-first; no transfer proof |
| Chessiro (Coach, Smart Shuffle, Replay Mistakes) | Explains mistakes, Q&A, puzzles from your own mistakes, skill profile | Competes on explanations; no style-based opening advice found |
| D4 Chess Club (launched 2026) | Stockfish analysis, threat overlay, Socratic AI coach (premium) | Socratic coaching already exists; we differentiate on habit + transfer |
| Noctie | Human-like AI opponent at your level. Imports your Lichess games, turns your mistakes into flash cards, lets you play out any position (repertoire, endgames, your own errors) | Closest overlap: training from your own games. Not habit-first, no real-game transfer proof. Found Oct 27 in coach videos it sponsors |
| Sensei Chess | Chat with a coach about your games, coaching cycles, audio summaries | Not habit-first |
| Lichess Insights | Free stats | No coaching |
| Stockfish MCP servers, chessagine-mcp | Engine access for LLMs | MCP alone is not a differentiator |

**Positioning conclusion:** the industry competes on better analysis and explanations. We compete on habit, low effort, time management and proof that training shows up in real games.

## User problems found in forums
1. **"It says blunder but not why."** Beginners get engine lines they call "alphabet soup"; the reason often appears several moves later.
2. **Explanations stop too soon; can't explore "why not my move".** Paying Chess.com members complain Review hides alternatives and doesn't let them test ideas.
3. **LLM explanations invent tactics.** One wrong claim destroys trust (Lichess blog). ACT-Eval: GPT-5.4 alone wrong 22% of the time, smaller models over 40%; engine tools help substantially.
4. **Quiet/strategic moves are hardest to explain.**
5. **Puzzles don't transfer to games.** Puzzle ratings often run hundreds of points above game ratings; puzzles always contain a tactic, games don't; they don't teach when to calculate vs play simply.
6. **Memorized openings fail** when opponents deviate (Chessable experiences).

## What actually helped improvers (Marcus Buffett, +600 points)
- Helped: timed puzzle drills (Puzzle Storm), "which move is the blunder" drills, puzzle streaks, memorizing master games he understood, a short opening repertoire.
- Helped less: long untimed puzzles, Woodpecker repetition (turned into memorization), passive reading, endgame study at 1200-1800.

## Evidence on chess skill
- Burgoyne et al. 2019 (reanalysis of Charness et al. 2005): serious study + tournament play strongest predictor of peak rating (beta .62); instruction smaller (.19); together ~63% of variance.
- Chase and Simon / Gobet and Simon: masters hold ~50,000+ chunks and templates with plan slots.

## Sources
- Chess.com forum (blunder but why): https://chess.com/forum/view/for-beginners/analysis-tells-me-a-move-is-excellent-good-inaccurate-or-a-blunder-but-why
- Chess.com forum (what am I paying for): https://www.chess.com/forum/view/general/what-am-i-paying-for-1
- Lichess blog (coach inventing positions): https://lichess.org/@/baskervile/blog/why-a-chess-coach-shouldnt-be-allowed-to-invent-the-position/MUo90GyJ
- ACT-Eval: https://www.alphaxiv.org/abs/2608.04240
- Chessiro: https://www.chess.com/blog/TastyWinter/we-built-an-ai-that-explains-chess-positions and https://chessiro.com/blog/best-ai-chess-coach
- D4 Chess Club: https://www.producthunt.com/products/d4-chess-club
- Sensei Chess: https://www.senseichess.com/features
- Aimchess: https://www.stork.ai/en/aimchess
- Noctie: https://noctie.ai and https://chessiverse.com/compare/chessiverse-vs-noctie
- Stockfish MCP: https://glama.ai/mcp/servers/byg87wymjm
- Lichess puzzle vs game rating thread: https://lichess.org/forum/general-chess-discussion/low-correlation-between-puzzle-proficiency--rating-implications-for-chess-improvement
- Marcus Buffett: https://buttondown.com/mbuffett/archive/thoughts-on-chess-improvement-after-gaining-600/
- Chessable pitfalls: https://juntaikeda.substack.com/p/3-lifetime-repertoires-the-10-pitfalls
- Burgoyne et al. 2019: https://hhs.purdue.edu/skill-learning-and-performance-lab/wp-content/uploads/sites/43/2024/08/Burgoyne-ImpactDomainSpecificExperience-2019.pdf
