import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FocusClient } from "@/app/focus/focus-client";
import { type CheckInAnswer, type FocusSaved, getCheckIn, saveFocus } from "@/lib/focus/api";

vi.mock("@/lib/focus/api", async (actual) => ({
  ...(await actual<typeof import("@/lib/focus/api")>()),
  getCheckIn: vi.fn(),
  saveFocus: vi.fn(),
}));

afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const PROPOSE: CheckInAnswer = {
  state: "propose",
  propose_text: ["You missed 3 wins in your last 20 games.", "Work on converting this week?"],
  ask_text: ["What should we work on this week?"],
  proposals: [
    {
      kind: "conversion",
      label: "Convert winning positions",
      misses: 3,
      evidence: "3 winning positions slipped.",
    },
    { kind: "which_blunder", label: "Spot the blunder", misses: 2, evidence: "2 blunders." },
  ],
  choices: [
    { kind: "conversion", label: "Convert winning positions" },
    { kind: "better_move", label: "Find the better move" },
    { kind: "which_blunder", label: "Spot the blunder" },
    { kind: "anything_here", label: "Anything here?" },
  ],
  due: true,
  active: null,
  games: 20,
};

const SAVED: FocusSaved = {
  kind: "conversion",
  label: "Convert winning positions",
  source: "proposed",
  starts_on: "2026-12-01",
  ends_on: "2026-12-07",
  confirm: "Focus set: Convert winning positions, until Mon Dec 7.",
};

function loaded(answer: CheckInAnswer = PROPOSE) {
  vi.mocked(getCheckIn).mockResolvedValue({ ok: true, answer });
}

test("shows the loading line first", () => {
  vi.mocked(getCheckIn).mockReturnValue(new Promise(() => {}));
  render(<FocusClient />);
  expect(screen.getByTestId("focus-loading").textContent).toBe("Loading your check-in");
});

test("a signed-out visitor gets the sign-in form", async () => {
  vi.mocked(getCheckIn).mockResolvedValue("signed-out");
  render(<FocusClient />);
  const screenEl = await screen.findByTestId("focus-signed-out");
  expect(within(screenEl).getByRole("button", { name: "Sign in with Lichess" })).toBeTruthy();
  expect(within(screenEl).getByRole("checkbox", { name: "I am 18 or older" })).toBeTruthy();
});

test("a user without setup gets a setup link", async () => {
  vi.mocked(getCheckIn).mockResolvedValue("setup");
  render(<FocusClient />);
  const screenEl = await screen.findByTestId("focus-setup");
  expect(within(screenEl).getByRole("link").getAttribute("href")).toBe("/setup");
});

test("a failed load offers a retry", async () => {
  vi.mocked(getCheckIn).mockResolvedValueOnce("error");
  vi.mocked(getCheckIn).mockResolvedValueOnce({ ok: true, answer: PROPOSE });
  render(<FocusClient />);
  expect(await screen.findByTestId("focus-error")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByTestId("focus-propose")).toBeTruthy();
});

test("propose shows the server lines, and Yes saves the top kind", async () => {
  loaded();
  vi.mocked(saveFocus).mockResolvedValue({ ok: true, saved: SAVED });
  render(<FocusClient />);

  const turn = await screen.findByTestId("focus-propose");
  expect(within(turn).getByRole("heading", { name: "Weekly check-in" })).toBeTruthy();
  for (const line of PROPOSE.propose_text) expect(within(turn).getByText(line)).toBeTruthy();
  fireEvent.click(within(turn).getByRole("button", { name: "Yes" }));

  const confirmed = await screen.findByTestId("focus-confirmed");
  expect(saveFocus).toHaveBeenCalledOnce();
  expect(saveFocus).toHaveBeenCalledWith("conversion");
  expect(within(confirmed).getByText(SAVED.confirm)).toBeTruthy();
  const session = within(confirmed).getByRole("link", { name: "Today's session" });
  expect(session.getAttribute("href")).toBe("/session");
  expect(within(confirmed).getByRole("link", { name: "Home" }).getAttribute("href")).toBe("/");
});

test("a double tap on Yes sends one save", async () => {
  loaded();
  vi.mocked(saveFocus).mockReturnValue(new Promise(() => {}));
  render(<FocusClient />);
  const yes = await screen.findByRole("button", { name: "Yes" });
  fireEvent.click(yes);
  fireEvent.click(yes);
  expect(saveFocus).toHaveBeenCalledOnce();
  expect((yes as HTMLButtonElement).disabled).toBe(true);
});

test("other options lists proposals with evidence, then the rest, with no repeat", async () => {
  loaded();
  render(<FocusClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Other options" }));

  const turn = screen.getByTestId("focus-ask");
  expect(within(turn).getByText(PROPOSE.ask_text[0]!)).toBeTruthy();
  const labels = within(turn)
    .getAllByRole("button")
    .map((button) => button.textContent);
  expect(labels).toEqual([
    "Convert winning positions",
    "Spot the blunder",
    "Find the better move",
    "Anything here?",
  ]);
  expect(within(turn).getByText("3 winning positions slipped.")).toBeTruthy();
  expect(within(turn).getByText("2 blunders.")).toBeTruthy();
});

test("an ask answer picks a choice and shows a repeat confirm", async () => {
  loaded({ ...PROPOSE, state: "ask", propose_text: [], proposals: [] });
  // A 200 repeat carries the same body as a new save.
  const repeat = { ...SAVED, kind: "anything_here", confirm: "Focus set: Anything here?." };
  vi.mocked(saveFocus).mockResolvedValue({ ok: true, saved: repeat as FocusSaved });
  render(<FocusClient />);

  fireEvent.click(await screen.findByRole("button", { name: "Anything here?" }));
  const confirmed = await screen.findByTestId("focus-confirmed");
  expect(saveFocus).toHaveBeenCalledWith("anything_here");
  expect(within(confirmed).getByText(repeat.confirm)).toBeTruthy();
});

test("a failed save says so and keeps the buttons", async () => {
  loaded();
  vi.mocked(saveFocus).mockResolvedValue("error");
  render(<FocusClient />);
  fireEvent.click(await screen.findByRole("button", { name: "Yes" }));

  expect(await screen.findByTestId("focus-save-error")).toBeTruthy();
  const yes = screen.getByRole("button", { name: "Yes" }) as HTMLButtonElement;
  expect(yes.disabled).toBe(false);
});

test("an active focus shows its label and last day above the turn", async () => {
  loaded({
    ...PROPOSE,
    due: false,
    active: { kind: "which_blunder", label: "Spot the blunder", ends_on: "2026-12-08" },
  });
  render(<FocusClient />);
  const active = await screen.findByTestId("focus-active");
  expect(active.textContent).toBe("Current focus: Spot the blunder, until Tue Dec 8");
  expect(screen.getByTestId("focus-propose")).toBeTruthy();
});
