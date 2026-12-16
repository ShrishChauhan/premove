import type { components } from "@premove/api-client";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { SessionRunProps } from "@/app/session/session-run";
import { EMPTY, TrainClient } from "@/app/train/train-client";
import { type Collection, getCollection } from "@/lib/concepts/api";
import { startCardSession } from "@/lib/session/api";

type TodaySession = components["schemas"]["TodaySession"];

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("card=fork"),
}));

// The session player stands in as its heading and item count.
vi.mock("@/app/session/session-run", () => ({
  Home: () => <span>Home</span>,
  SessionRun: ({ heading, items, started }: SessionRunProps) => (
    <h1>
      {heading} ({items.length}, {started ? "started" : "new"})
    </h1>
  ),
}));

vi.mock("@/app/sign-in", () => ({ SignIn: () => <button type="button">Sign in</button> }));

vi.mock("@/lib/concepts/api", async (actual) => ({
  ...(await actual<typeof import("@/lib/concepts/api")>()),
  getCollection: vi.fn(),
}));

vi.mock("@/lib/session/api", () => ({
  startCardSession: vi.fn(),
  startSession: vi.fn(),
  saveAttempt: vi.fn(),
  completeSession: vi.fn(),
}));

afterEach(cleanup);

const FORK = {
  key: "fork",
  category: "tactics",
  title: "Fork",
  summary: "One piece attacks two.",
  example_san: null,
  unlocked: true,
  first_met_at: "2026-12-01T10:00:00Z",
  step: "met",
  reached: ["met"],
  solves: 0,
  solve_days: 0,
  game_step: false,
  moments: [],
} satisfies Collection["cards"][number];

function session(status: TodaySession["status"], count = 4): TodaySession {
  const items = Array.from({ length: count }, (_, i) => ({
    item_id: `item-${i}`,
    role: "core" as const,
    kind: "better_move" as const,
    source: "user_game" as const,
    epd: "4k3/8/8/3n4/8/8/3Q4/4K3 w - -",
    solution_uci: ["d2d5"],
    themes: [],
    rating: null,
    concepts: ["fork"],
  }));
  return {
    day: "2026-12-16",
    session_id: status === "empty" ? null : "card-session",
    status,
    items,
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(getCollection).mockResolvedValue({
    ok: true,
    collection: { categories: [], cards: [FORK], lead: null },
  });
});

test("posts the card from the address and plays its session under the card's name", async () => {
  vi.mocked(startCardSession).mockResolvedValue({ ok: true, session: session("scheduled") });
  render(<TrainClient />);

  expect(await screen.findByText("Train: Fork, 4 positions (4, new)")).toBeTruthy();
  expect(vi.mocked(startCardSession)).toHaveBeenCalledWith("fork");
});

test("a started card session continues", async () => {
  vi.mocked(startCardSession).mockResolvedValue({ ok: true, session: session("started") });
  render(<TrainClient />);

  expect(await screen.findByText("Train: Fork, 4 positions (4, started)")).toBeTruthy();
});

test("says so plainly when fewer than 4 positions exist", async () => {
  vi.mocked(startCardSession).mockResolvedValue({ ok: true, session: session("empty", 0) });
  render(<TrainClient />);

  expect(await screen.findByRole("heading", { name: EMPTY })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Collection" })).toBeTruthy();
});

test("a card trained today says to come back tomorrow", async () => {
  vi.mocked(startCardSession).mockResolvedValue({ ok: true, session: session("completed") });
  render(<TrainClient />);

  expect(
    await screen.findByRole("heading", {
      name: "You trained this card today. Come back tomorrow.",
    }),
  ).toBeTruthy();
});

test("a signed-out visitor gets the sign-in button", async () => {
  vi.mocked(startCardSession).mockResolvedValue("signed-out");
  render(<TrainClient />);

  expect(await screen.findByRole("button", { name: "Sign in" })).toBeTruthy();
});
