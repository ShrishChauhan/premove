import { describe, expect, it } from "vitest";

import type { AnalysisJob } from "./analysis-jobs";
import { moveFacts } from "./report-facts";
import { factCases, fixtureGame } from "./test-fixtures";

// Every case is ply 2. The game holds the previous move for the recapture rule.
describe("moveFacts", () => {
  it.each(factCases)("$name", (c) => {
    const game = fixtureGame(c);
    game.moves[1] = { ...game.moves[1]!, ...c.previous };
    game.moves[2] = { ...game.moves[2]!, fenBefore: c.fenBefore, uci: c.uci };
    const job: AnalysisJob = {
      gameId: game.id,
      ply: 2,
      uci: c.uci,
      fenBefore: c.fenBefore,
      fenAfter: c.fenAfter,
    };
    const { drop, ...facts } = moveFacts(game, job, { gameId: game.id, ply: 2, ...c.analysis });
    const { drop: expectedDrop, ...expected } = c.expected;
    expect(drop).toBeCloseTo(expectedDrop, 3);
    expect(facts).toEqual({ gameId: game.id, ply: 2, ...expected });
  });
});
