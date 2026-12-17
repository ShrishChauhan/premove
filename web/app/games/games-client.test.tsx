import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { GamesClient } from "@/app/games/games-client";
import {
  type GameStrip,
  getStrips,
  openGame,
  PAGE_GAMES,
  type Seam,
  type StripsAnswer,
} from "@/lib/games/strips";

vi.mock("@/lib/games/strips", async (original) => ({
  ...(await original<typeof import("@/lib/games/strips")>()),
  getStrips: vi.fn(),
  openGame: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(openGame).mockResolvedValue(true);
});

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

const NEW: GameStrip = {
  id: "g-new",
  played_at: "2026-12-09T18:00:00Z",
  speed: "blitz",
  color: "white",
  result: "win",
  tiles: [
    { ply: 25, move_number: 13, san: "Be2", seam: null },
    { ply: 27, move_number: 14, san: "Nd4", seam: null },
  ],
};

const OLD: GameStrip = {
  id: "g-old",
  played_at: "2026-11-02T18:00:00Z",
  speed: "rapid",
  color: "white",
  result: "loss",
  tiles: [
    { ply: 25, move_number: 13, san: "h3", seam: null },
    { ply: 27, move_number: 14, san: "Ng5", seam: "s1" },
  ],
};

const ANSWER: StripsAnswer = { shown: true, games: [NEW, OLD], seams: [SEAM] };

function strip(name: RegExp): HTMLElement {
  return screen.getByRole("list", { name });
}

test("each game shows its strip of move tiles", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  const old = await screen.findByRole("list", { name: /^Moves, rapid, Nov 2/ });
  const tiles = within(old).getAllByRole("button");
  expect(tiles.map((tile) => tile.getAttribute("aria-label"))).toEqual([
    "Move 13, h3",
    "Move 14, Ng5, mended in your Dec 9 game",
  ]);
  expect(within(strip(/^Moves, blitz, Dec 9/)).getAllByRole("button")).toHaveLength(2);
});

test("only a mended tile gets the seam, and no tile is marked red", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  await screen.findByRole("list", { name: /^Moves, rapid/ });
  const seamed = document.querySelectorAll(".tile-seam");
  expect([...seamed].map((tile) => tile.getAttribute("aria-label"))).toEqual([
    "Move 14, Ng5, mended in your Dec 9 game",
  ]);
  expect(document.querySelector("[class*='red'], [class*='destructive']")).toBeNull();
});

test("a tap on a mended tile shows both moments and logs one open", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  const tile = await screen.findByRole("button", { name: /Ng5, mended/ });
  fireEvent.click(tile);
  const panel = screen.getByRole("dialog", { name: "Move 14, Ng5" });
  expect(panel.textContent).toContain("Then");
  expect(panel.textContent).toContain(SEAM.missed.text);
  expect(panel.textContent).toContain("Later");
  expect(panel.textContent).toContain(SEAM.held.text);
  fireEvent.click(screen.getByRole("button", { name: "Move 13, h3" }));
  expect(openGame).toHaveBeenCalledTimes(1);
  expect(openGame).toHaveBeenCalledWith("g-old");
});

test("a plain tile shows its move only", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Move 13, Be2" }));
  const panel = screen.getByRole("dialog", { name: "Move 13, Be2" });
  expect(panel.textContent).not.toContain("Then");
});

test("Escape closes the panel and returns focus to the tile", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  const tile = await screen.findByRole("button", { name: /Ng5, mended/ });
  fireEvent.click(tile);
  fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  await waitFor(() => expect(document.activeElement).toBe(tile));
});

test("arrow keys move focus along a strip", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  const first = await screen.findByRole("button", { name: "Move 13, h3" });
  first.focus();
  fireEvent.keyDown(first, { key: "ArrowRight" });
  expect(document.activeElement?.getAttribute("aria-label")).toMatch(/Ng5/);
});

test("the plain arm shows plain tiles", async () => {
  const plain: StripsAnswer = {
    shown: false,
    games: [NEW, { ...OLD, tiles: OLD.tiles.map((tile) => ({ ...tile, seam: null })) }],
    seams: [],
  };
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: plain });
  render(<GamesClient />);
  await screen.findByRole("list", { name: /^Moves, rapid/ });
  expect(document.querySelector(".tile-seam")).toBeNull();
  expect(screen.queryByRole("button", { name: /mended/ })).toBeNull();
});

test("older games load after a full page", async () => {
  const full = Array.from({ length: PAGE_GAMES }, (_, i) => ({
    ...NEW,
    id: `g${i}`,
    played_at: `2026-12-${String(30 - i).padStart(2, "0")}T10:00:00Z`,
  }));
  vi.mocked(getStrips)
    .mockResolvedValueOnce({ ok: true, answer: { shown: true, games: full, seams: [] } })
    .mockResolvedValueOnce({ ok: true, answer: ANSWER });
  render(<GamesClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Older games" }));
  await screen.findByRole("list", { name: /^Moves, rapid/ });
  expect(getStrips).toHaveBeenLastCalledWith("2026-12-11T10:00:00Z");
  expect(screen.queryByRole("button", { name: "Older games" })).toBeNull();
});

test("no analyzed games says so, and a 401 asks to sign in", async () => {
  vi.mocked(getStrips).mockResolvedValue({
    ok: true,
    answer: { shown: true, games: [], seams: [] },
  });
  render(<GamesClient />);
  expect(await screen.findByText(/No analyzed games yet/)).toBeTruthy();
  cleanup();
  vi.mocked(getStrips).mockResolvedValue("signed-out");
  render(<GamesClient />);
  expect(await screen.findByText("Sign in to see your games.")).toBeTruthy();
});

test("an offered loss review links to its review", async () => {
  const answer = { ...ANSWER, games: [OLD], review: { game_id: "g-old" } };
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer });
  render(<GamesClient />);

  const link = await screen.findByRole("link", { name: "Review the critical moment, 2 minutes" });
  expect(link.getAttribute("href")).toBe("/train?review=g-old");
});

test("no review link without an offer", async () => {
  vi.mocked(getStrips).mockResolvedValue({ ok: true, answer: { ...ANSWER, review: null } });
  render(<GamesClient />);

  await screen.findByRole("heading", { name: "Your games" });
  expect(screen.queryByRole("link", { name: /Review the critical moment/ })).toBeNull();
});
