import { describe, expect, it } from "vitest";

import { ghostLine, ghostPiece } from "@/lib/session/ghost";

const NOW = new Date("2026-12-16T12:00:00Z");

describe("ghostLine", () => {
  it("names the game's day and today", () => {
    expect(ghostLine("2026-12-02T18:30:00Z", NOW, "UTC")).toBe("Dec 2, you. Today, you.");
  });

  it("adds the year for a game from another year", () => {
    expect(ghostLine("2025-12-02T18:30:00Z", NOW, "UTC")).toBe("Dec 2, 2025, you. Today, you.");
  });

  it("reads a game from the same day as earlier today", () => {
    expect(ghostLine("2026-12-16T08:00:00Z", NOW, "UTC")).toBe("Earlier today, you. Now, you.");
  });

  it("reads the day in the given timezone", () => {
    // 18:30 UTC on Dec 2 is already Dec 3 in Tokyo.
    expect(ghostLine("2026-12-02T18:30:00Z", NOW, "Asia/Tokyo")).toBe("Dec 3, you. Today, you.");
  });
});

describe("ghostPiece", () => {
  const FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

  it("takes the moved piece from the start position and puts it on the target", () => {
    expect(ghostPiece(FEN, "g1f3")).toEqual({
      square: "f3",
      side: "w",
      letter: "N",
      label: "ghost white knight, your game move",
    });
  });

  it("gives nothing for an empty start square", () => {
    expect(ghostPiece(FEN, "e4e5")).toBeUndefined();
  });
});
