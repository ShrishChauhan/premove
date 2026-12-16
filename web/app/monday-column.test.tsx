import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { MondayColumn } from "@/app/monday-column";
import { getColumn, type MondayColumn as Column } from "@/lib/focus/column";

vi.mock("@/lib/focus/column", () => ({ getColumn: vi.fn() }));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const COLUMN: Column = {
  kind: "headline",
  title: "Your move of the week",
  played_at: "2026-12-10T18:00:00Z",
  speed: "blitz",
  color: "white",
  move_number: 14,
  move_uci: "f3d4",
  fen: "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
  paragraph:
    "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose." +
    " Across 2 rated games last week, a piece of yours was under attack or left loose 2 times." +
    " You held 1 of them.",
  watch: "One idea to watch: your knights. Last week's one loose piece was a knight.",
};

test("the column shows its title, paragraph and idea to watch, in order", async () => {
  vi.mocked(getColumn).mockResolvedValue(COLUMN);
  render(<MondayColumn />);

  const section = await screen.findByRole("region", { name: COLUMN.title });
  const text = section.textContent ?? "";
  expect(text).toContain("Monday column");
  expect(text).toContain("Blitz · Dec 10");
  expect(text.indexOf(COLUMN.paragraph)).toBeGreaterThan(-1);
  expect(text.indexOf(COLUMN.paragraph)).toBeLessThan(text.indexOf(COLUMN.watch));
  expect(screen.getByTestId("column-watch").textContent).toBe(COLUMN.watch);
});

test("no column shows nothing", async () => {
  vi.mocked(getColumn).mockResolvedValue(null);
  const { container } = render(<MondayColumn />);

  await vi.waitFor(() => expect(getColumn).toHaveBeenCalled());
  expect(container.innerHTML).toBe("");
});
