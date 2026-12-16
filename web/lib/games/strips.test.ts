import { expect, test, vi } from "vitest";

import {
  type GameStrip,
  getStrips,
  nextTile,
  olderBefore,
  openGame,
  ownerSide,
  PAGE_GAMES,
  type Seam,
  type StripsAnswer,
  tileLabel,
} from "@/lib/games/strips";

const SEAM: Seam = {
  id: "s1",
  piece: "knight",
  missed: {
    game_id: "g-old",
    played_at: "2026-11-02T18:00:00Z",
    speed: "blitz",
    ply: 27,
    move_number: 14,
    move_uci: "f3g5",
    fen: "4k3/8/7p/6N1/8/8/8/4K3 b - - 1 1",
    text: "Move 14. After Ng5, your knight on g5 was loose.",
  },
  held: {
    game_id: "g-new",
    played_at: "2026-12-09T18:00:00Z",
    speed: "blitz",
    ply: 27,
    move_number: 14,
    move_uci: "f3d4",
    fen: "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
    text: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose.",
  },
};

function game(id: string, played_at: string): GameStrip {
  return { id, played_at, speed: "blitz", color: "white", result: "loss", tiles: [] };
}

const ANSWER: StripsAnswer = {
  shown: true,
  games: [game("g-old", SEAM.missed.played_at)],
  seams: [SEAM],
};

test("getStrips returns the page, signed-out for 401, error otherwise", async () => {
  const ok = vi.fn(async (input: RequestInfo | URL) => {
    const request = input as Request;
    expect(new URL(request.url).searchParams.get("before")).toBe("2026-12-01T00:00:00Z");
    return Response.json(ANSWER);
  });
  expect(await getStrips("2026-12-01T00:00:00Z", ok, "http://api.test")).toEqual({
    ok: true,
    answer: ANSWER,
  });
  const out = vi.fn(async () => Response.json({ detail: "Not signed in" }, { status: 401 }));
  expect(await getStrips(undefined, out, "http://api.test")).toBe("signed-out");
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getStrips(undefined, down, "http://api.test")).toBe("error");
});

test("openGame posts the open and never throws", async () => {
  const ok = vi.fn(async (input: RequestInfo | URL) => {
    const request = input as Request;
    expect(request.method).toBe("POST");
    expect(new URL(request.url).pathname).toBe("/games/g-old/open");
    return new Response(null, { status: 204 });
  });
  expect(await openGame("g-old", ok, "http://api.test")).toBe(true);
  const gone = vi.fn(async () => Response.json({ detail: "Game not found" }, { status: 404 }));
  expect(await openGame("g-old", gone, "http://api.test")).toBe(false);
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await openGame("g-old", down, "http://api.test")).toBe(false);
});

test("a tile reads its move, and a mended tile names the game that mended it", () => {
  const tile = { ply: 27, move_number: 14, san: "Ng5", seam: null };
  expect(tileLabel(tile)).toBe("Move 14, Ng5");
  expect(tileLabel({ ...tile, seam: "s1" }, SEAM)).toBe("Move 14, Ng5, mended in your Dec 9 game");
});

test("the owner's side is the side that just moved", () => {
  expect(ownerSide(SEAM.held.fen)).toBe("white");
  expect(ownerSide("4k3/8/8/8/8/8/8/4K3 w - - 0 2")).toBe("black");
});

test("older games page from the last game only on a full page", () => {
  const full = Array.from({ length: PAGE_GAMES }, (_, i) =>
    game(`g${i}`, `2026-12-${String(20 - i).padStart(2, "0")}T10:00:00Z`),
  );
  expect(olderBefore(full)).toBe("2026-12-01T10:00:00Z");
  expect(olderBefore(full.slice(0, 3))).toBeNull();
  expect(olderBefore([])).toBeNull();
});

test("arrow keys move along a strip and stop at its ends", () => {
  expect(nextTile(0, "ArrowRight", 3)).toBe(1);
  expect(nextTile(2, "ArrowRight", 3)).toBe(2);
  expect(nextTile(1, "ArrowLeft", 3)).toBe(0);
  expect(nextTile(0, "ArrowLeft", 3)).toBe(0);
  expect(nextTile(1, "Home", 3)).toBe(0);
  expect(nextTile(1, "End", 3)).toBe(2);
  expect(nextTile(1, "Enter", 3)).toBeNull();
});
