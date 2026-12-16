import { describe, expect, it } from "vitest";

import { workedSteps } from "@/lib/concepts/worked";

const IDEA = "One of your pieces hit two targets at once, and you won one of them.";
// Nc7+ forks the king on e8 and the rook on a8.
const FORK = "r3k3/8/8/3N4/8/8/8/4K3 w - -";

describe("workedSteps", () => {
  it("plays a one-move mate, then says the idea", () => {
    const steps = workedSteps("6k1/5ppp/8/8/8/8/8/R5K1 w - -", ["a1a8"], "Mate.");
    expect(steps.map((s) => s.text)).toEqual(["Rook from a1 to a8, checkmate.", "Mate."]);
    expect(steps[0]?.lastMove).toBe("a1a8");
    expect(steps[1]?.fen).toBe(steps[0]?.fen);
  });

  it("pairs each user move with the reply, check and capture included", () => {
    const steps = workedSteps(FORK, ["d5c7", "e8d7", "c7a8"], IDEA);
    expect(steps.map((s) => s.text)).toEqual([
      "Knight from d5 to c7, with check. Black answers: king from e8 to d7.",
      "Knight from c7 to a8, taking the rook.",
      IDEA,
    ]);
    expect(steps[1]?.lastMove).toBe("c7a8");
  });

  it("puts the rest of a long line in the second step, so there are never more than 3", () => {
    const steps = workedSteps(FORK, ["d5c7", "e8d7", "c7a8", "d7c8", "e1e2"], IDEA);
    expect(steps).toHaveLength(3);
    expect(steps[1]?.text).toBe(
      "Knight from c7 to a8, taking the rook. Black answers: king from d7 to c8. King from e1 to e2.",
    );
  });

  it("says a promotion", () => {
    const [first] = workedSteps("8/P6k/8/8/8/8/8/K7 w - -", ["a7a8q"], IDEA);
    expect(first?.text).toBe("Pawn from a7 to a8, becoming a queen.");
  });

  it("names White when White answers", () => {
    const [first] = workedSteps("4k3/8/8/8/8/8/3q4/4K3 b - -", ["d2d1", "e1d1"], IDEA);
    expect(first?.text).toBe(
      "Queen from d2 to d1, with check. White answers: king from e1 to d1, taking the queen.",
    );
  });

  it("gives no steps when the first move is illegal", () => {
    expect(workedSteps(FORK, ["a1a2"], IDEA)).toEqual([]);
  });
});
