import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { CollectionClient } from "@/app/collection/collection-client";
import { type Card, type Collection, getCollection } from "@/lib/concepts/api";

vi.mock("@/lib/concepts/api", async (actual) => ({
  ...(await actual<typeof import("@/lib/concepts/api")>()),
  getCollection: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

function card(key: string, fields: Partial<Card> = {}): Card {
  return {
    key,
    category: "tactics",
    title: `Title ${key}`,
    summary: `Summary ${key}.`,
    example_san: null,
    unlocked: false,
    first_met_at: null,
    step: null,
    reached: [],
    solves: 0,
    solve_days: 0,
    game_step: false,
    moments: [],
    ...fields,
  };
}

const COLLECTION: Collection = {
  categories: [
    { category: "tactics", unlocked: 1, available: 2 },
    { category: "middlegame", unlocked: 0, available: 1 },
    { category: "endgame", unlocked: 0, available: 0 },
    { category: "practical", unlocked: 0, available: 0 },
  ],
  cards: [
    card("fork", {
      unlocked: true,
      example_san: ["Nc7+", "Kd8", "Nxa8"],
      step: "met",
      reached: ["met"],
    }),
    card("pin"),
    card("open-center", { category: "middlegame" }),
  ],
  lead: null,
};

test("shows unlocked over available per category and each card", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: COLLECTION });
  render(<CollectionClient />);

  const tactics = await screen.findByRole("region", { name: "Tactics" });
  expect(within(tactics).getByText("1 / 2")).toBeTruthy();
  const fork = within(tactics).getByRole("article", { name: "Title fork" });
  expect(within(fork).getByText("Summary fork.")).toBeTruthy();
  expect(within(fork).getByText("Nc7+ Kd8 Nxa8")).toBeTruthy();
  expect(within(fork).queryByText("Locked")).toBeNull();
  const pin = within(tactics).getByRole("article", { name: "Title pin" });
  expect(within(pin).getByText("Locked")).toBeTruthy();

  const middlegame = screen.getByRole("region", { name: "Middlegame" });
  expect(within(middlegame).getByText("0 / 1")).toBeTruthy();
  expect(within(middlegame).getByRole("article", { name: "Title open-center" })).toBeTruthy();
});

test("only a met card offers its card session", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: COLLECTION });
  render(<CollectionClient />);

  const fork = await screen.findByRole("article", { name: "Title fork" });
  const train = within(fork).getByRole("link", { name: "Train this, 3 minutes" });
  expect(train.getAttribute("href")).toBe("/train?card=fork");
  const pin = screen.getByRole("article", { name: "Title pin" });
  expect(within(pin).queryByRole("link")).toBeNull();
});

test("a category with no cards is hidden", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: COLLECTION });
  render(<CollectionClient />);
  await screen.findByRole("region", { name: "Tactics" });
  expect(screen.queryByRole("region", { name: "Endgame" })).toBeNull();
  expect(screen.queryByText("No cards yet")).toBeNull();
});

const MOMENT = {
  played_at: "2026-12-10T18:00:00Z",
  speed: "blitz",
  text: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose.",
};

const LADDER: Collection = {
  lead: null,
  categories: [{ category: "tactics", unlocked: 3, available: 3 }],
  cards: [
    card("fork", { unlocked: true, step: "met", reached: ["met"], solves: 1, solve_days: 1 }),
    card("pin", {
      unlocked: true,
      step: "practised",
      reached: ["met", "practised"],
      solves: 4,
      solve_days: 2,
    }),
    card("hanging-piece", {
      unlocked: true,
      step: "seen",
      reached: ["met", "seen"],
      game_step: true,
      moments: [MOMENT],
    }),
  ],
};

test("each met card leads with what it proves", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: LADDER });
  render(<CollectionClient />);
  const fork = await screen.findByRole("article", { name: "Title fork" });
  expect(within(fork).getByText("Met in a session.")).toBeTruthy();
  const pin = screen.getByRole("article", { name: "Title pin" });
  expect(within(pin).getByText("Practised: solved 4 times on 2 days.")).toBeTruthy();
  const hanging = screen.getByRole("article", { name: "Title hanging-piece" });
  expect(within(hanging).getByText("Seen in your games: held once in a rated game.")).toBeTruthy();
  expect(screen.queryByText(/today/)).toBeNull();
});

test("only a card seen in your games gets the accent edge", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: LADDER });
  render(<CollectionClient />);
  const hanging = await screen.findByRole("article", { name: "Title hanging-piece" });
  expect(hanging.className).toBe("card-seen");
  for (const name of ["Title fork", "Title pin"]) {
    expect(screen.getByRole("article", { name }).className).toBe("");
  }
});

test("the ladder marks each reached step and offers the top step only with a game rule", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: LADDER });
  render(<CollectionClient />);
  const hanging = await screen.findByRole("article", { name: "Title hanging-piece" });
  const steps = within(within(hanging).getByRole("list", { name: "Ladder" })).getAllByRole(
    "listitem",
  );
  expect(steps.map((step) => step.textContent)).toEqual([
    "Met, done",
    "Practised",
    "Seen in your games, done",
  ]);
  const pin = screen.getByRole("article", { name: "Title pin" });
  const pinSteps = within(within(pin).getByRole("list", { name: "Ladder" })).getAllByRole(
    "listitem",
  );
  expect(pinSteps.map((step) => step.textContent)).toEqual(["Met, done", "Practised, done"]);
});

test("a card seen in your games lists its game moments", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: LADDER });
  render(<CollectionClient />);
  const hanging = await screen.findByRole("article", { name: "Title hanging-piece" });
  expect(within(hanging).getByRole("heading", { name: "In your games" })).toBeTruthy();
  expect(within(hanging).getByText(`Blitz · Dec 10. ${MOMENT.text}`)).toBeTruthy();
  const fork = screen.getByRole("article", { name: "Title fork" });
  expect(within(fork).queryByRole("heading", { name: "In your games" })).toBeNull();
});

test("a card with a saved rule shows it as the player's own words", async () => {
  const rule = { text: "<b>Two</b> targets, one move.", saved_at: "2026-12-02T12:00:00Z" };
  const cards = COLLECTION.cards.map((c) => (c.key === "fork" ? { ...c, rule } : c));
  vi.mocked(getCollection).mockResolvedValue({
    ok: true,
    collection: { ...COLLECTION, cards },
  });
  render(<CollectionClient />);

  const fork = await screen.findByRole("article", { name: "Title fork" });
  const line = within(fork).getByTestId("card-rule");
  expect(line.textContent).toMatch(/^Your rule, Dec 2(, \d{4})?: <b>Two<\/b> targets, one move\.$/);
  expect(line.querySelector("b")).toBeNull();
  const pin = screen.getByRole("article", { name: "Title pin" });
  expect(within(pin).queryByTestId("card-rule")).toBeNull();
});

test("a signed-out visitor gets the sign-in form", async () => {
  vi.mocked(getCollection).mockResolvedValue("signed-out");
  render(<CollectionClient />);
  expect(await screen.findByRole("button", { name: "Sign in with Lichess" })).toBeTruthy();
  expect(screen.getByRole("checkbox", { name: "I am 18 or older" })).toBeTruthy();
});

test("a failed load offers a retry", async () => {
  vi.mocked(getCollection).mockResolvedValueOnce("error");
  vi.mocked(getCollection).mockResolvedValueOnce({ ok: true, collection: COLLECTION });
  render(<CollectionClient />);
  expect(await screen.findByText("Could not load your collection.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("region", { name: "Tactics" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Home" }).getAttribute("href")).toBe("/");
});

test("under 5 games the start moment's card comes first, met in your games", async () => {
  const hanging = card("hanging-piece", {
    unlocked: true,
    step: "met",
    reached: ["met"],
    game_step: true,
  });
  const collection = { ...COLLECTION, cards: [...COLLECTION.cards, hanging], lead: hanging.key };
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection });
  render(<CollectionClient />);

  const lead = await screen.findByRole("region", { name: "From your games" });
  const first = screen.getAllByRole("article")[0];
  expect(first?.getAttribute("aria-labelledby")).toBe("card-hanging-piece");
  expect(within(lead).getByText("Met in your games.")).toBeTruthy();
  const tactics = screen.getByRole("region", { name: "Tactics" });
  expect(within(tactics).queryByRole("article", { name: "Title hanging-piece" })).toBeNull();
  expect(document.body.textContent).not.toMatch(/enough/i);
});
