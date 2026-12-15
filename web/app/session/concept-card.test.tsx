import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ConceptCard, ConceptsMet, newCards } from "@/app/session/concept-card";
import type { Card } from "@/lib/concepts/api";

afterEach(cleanup);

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

const LIBRARY = new Map([
  ["fork", card("fork")],
  ["pin", card("pin")],
  ["open-center", card("open-center", { category: "middlegame" })],
]);

test("newCards keeps library cards the player has not met, in item order", () => {
  const known = new Set(["pin"]);
  expect(newCards(["open-center", "pin", "fork", "unknown-key"], LIBRARY, known)).toEqual([
    LIBRARY.get("open-center"),
    LIBRARY.get("fork"),
  ]);
});

test("newCards gives nothing when every concept is known", () => {
  expect(newCards(["fork"], LIBRARY, new Set(["fork"]))).toEqual([]);
});

test("the card shows each new concept with its label, category and summary", () => {
  const onContinue = vi.fn();
  render(
    <ConceptCard
      cards={[LIBRARY.get("fork")!, LIBRARY.get("open-center")!]}
      onContinue={onContinue}
    />,
  );
  expect(screen.getAllByText("New card")).toHaveLength(2);
  expect(screen.getByRole("heading", { name: "Title fork" })).toBeTruthy();
  expect(screen.getByText("Tactics")).toBeTruthy();
  expect(screen.getByText("Middlegame")).toBeTruthy();
  expect(screen.getByText("Summary open-center.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(onContinue).toHaveBeenCalledTimes(1);
});

test("the met line names each card once", () => {
  render(<ConceptsMet cards={[LIBRARY.get("fork")!, LIBRARY.get("pin")!]} />);
  expect(screen.getByTestId("concepts-met").textContent).toBe(
    "Concepts met: Title fork, Title pin",
  );
});

test("the met line shows nothing with no cards", () => {
  const { container } = render(<ConceptsMet cards={[]} />);
  expect(container.textContent).toBe("");
});
