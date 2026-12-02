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
    card("fork", { unlocked: true, example_san: ["Nc7+", "Kd8", "Nxa8"] }),
    card("pin"),
    card("open-center", { category: "middlegame" }),
  ],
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

test("a category with no cards says so", async () => {
  vi.mocked(getCollection).mockResolvedValue({ ok: true, collection: COLLECTION });
  render(<CollectionClient />);
  const endgame = await screen.findByRole("region", { name: "Endgame" });
  expect(within(endgame).getByText("0 / 0")).toBeTruthy();
  expect(within(endgame).getByText("No cards yet")).toBeTruthy();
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
