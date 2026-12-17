import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import type { Report } from "@premove/chess-core";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { ReportCards } from "@/app/report/report-cards";

const GOLDEN: Report = JSON.parse(
  readFileSync(
    resolve(process.cwd(), "../packages/chess-core/fixtures/golden-report.json"),
    "utf8",
  ),
);

afterEach(cleanup);

test("the summary shows games, moves analyzed and leak moves", () => {
  render(<ReportCards report={GOLDEN} />);
  const summary = screen.getByTestId("report-summary");
  expect(summary.textContent).toContain("46");
  expect(summary.textContent).toContain("1,402");
  expect(summary.textContent).toContain("27");
  expect(within(summary).getByText("games")).toBeTruthy();
  expect(within(summary).getByText("moves analyzed")).toBeTruthy();
  expect(within(summary).getByText("leak moves")).toBeTruthy();
});

test("the leak card states the count with its games and total, and shows the board", () => {
  render(<ReportCards report={GOLDEN} />);
  const leak = screen.getByTestId("report-leak");
  expect(within(leak).getByText("27")).toBeTruthy();
  expect(within(leak).getByText("pieces left hanging in 21 of 46 games")).toBeTruthy();
  expect(within(leak).getByText("Black to move. Find the move you missed.")).toBeTruthy();
  expect(within(leak).getByRole("img").getAttribute("aria-label")).toBe(
    "Position, Black to move. Your biggest leak: pieces left hanging",
  );
});

test.each([
  ["missed-capture", "free captures left on the board in 21 of 46 games"],
  ["missed-mate", "mates left on the board in 21 of 46 games"],
] as const)("the %s leak names the chance, not the failure", (id, text) => {
  const leak = GOLDEN.leak.leak;
  if (!leak) throw new Error("The golden report has a leak.");
  render(<ReportCards report={{ ...GOLDEN, leak: { ...GOLDEN.leak, leak: { ...leak, id } } }} />);
  expect(within(screen.getByTestId("report-leak")).getByText(text)).toBeTruthy();
});

test("the leak card shows no slide line without the slide leak", () => {
  render(<ReportCards report={GOLDEN} />);
  expect(screen.queryByTestId("report-slide")).toBeNull();
});

test("the leak card adds the slide fact when the report has it", () => {
  const slide = { games: 4, total: 46, phases: { opening: 0, middlegame: 3, endgame: 1 } };
  render(<ReportCards report={{ ...GOLDEN, leak: { ...GOLDEN.leak, slide } }} />);
  expect(within(screen.getByTestId("report-leak")).getByTestId("report-slide").textContent).toBe(
    "In 4 of your last 46 games your position slipped over several moves with no single big " +
      "mistake, mostly in the middlegame.",
  );
});

test("each rate shows its percent and its count with total", () => {
  render(<ReportCards report={GOLDEN} />);
  const open = screen.getByTestId("rate-open");
  expect(within(open).getByText("19%")).toBeTruthy();
  expect(within(open).getByText("186 of 990")).toBeTruthy();
  const withTime = within(screen.getByTestId("report-clock")).getByTestId(
    "rate-blunders-with-time",
  );
  expect(within(withTime).getByText("8%")).toBeTruthy();
  expect(within(withTime).getByText("97 of 1,263")).toBeTruthy();
});

test("a thin sample shows the fallback, not a percent", () => {
  render(<ReportCards report={GOLDEN} />);
  // Rushed critical moves rest on 10 positions in the golden report.
  const row = screen.getByTestId("rate-rushed-critical");
  expect(within(row).getByText("Not enough data yet")).toBeTruthy();
  expect(row.textContent).not.toContain("%");
  const sharp = screen.getByTestId("rate-sharp");
  expect(within(sharp).getByText("Not enough data yet")).toBeTruthy();
});

test("the areas card names the measured strongest and weakest areas", () => {
  render(<ReportCards report={GOLDEN} />);
  const areas = screen.getByTestId("report-areas");
  expect(areas.textContent).toContain("Strongest: Time pressure");
  expect(areas.textContent).toContain("Weakest: Middlegame");
});

test("no leak shows the fallback line and no board", () => {
  const report: Report = { ...GOLDEN, leak: { candidates: [] } };
  render(<ReportCards report={report} />);
  const leak = screen.getByTestId("report-leak");
  expect(
    within(leak).getByText("No habit repeats often enough to call it a leak yet."),
  ).toBeTruthy();
  expect(within(leak).queryByRole("img")).toBeNull();
  expect(within(screen.getByTestId("report-summary")).getByText("0")).toBeTruthy();
});
