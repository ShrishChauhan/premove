import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FADE_COPY, PushPrompt } from "@/app/session/push-prompt";
import * as push from "@/lib/push/push";
import * as reminder from "@/lib/push/reminder";

const BUTTON = "Remind me at my cue time";

let enable: ReturnType<typeof vi.spyOn>;
let refresh: ReturnType<typeof vi.spyOn>;
let available: ReturnType<typeof vi.spyOn>;
let getReminder: ReturnType<typeof vi.spyOn>;
let setReminder: ReturnType<typeof vi.spyOn>;

const ON = { on: true, ask_to_stop: false };
const OFF = { on: false, ask_to_stop: false };
const ASK = { on: true, ask_to_stop: true };

beforeEach(() => {
  vi.spyOn(push, "pushSupport").mockReturnValue("default");
  available = vi.spyOn(push, "pushAvailable").mockResolvedValue(true);
  enable = vi.spyOn(push, "enablePush").mockResolvedValue("on");
  refresh = vi.spyOn(push, "refreshPush").mockResolvedValue("on");
  getReminder = vi.spyOn(reminder, "getReminder").mockResolvedValue(ON);
  setReminder = vi.spyOn(reminder, "setReminder").mockResolvedValue(OFF);
});

function granted() {
  vi.spyOn(push, "pushSupport").mockReturnValue("granted");
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("shows the button to a signed-in user who has not chosen yet", async () => {
  render(<PushPrompt signedIn />);

  expect(await screen.findByRole("button", { name: BUTTON })).toBeTruthy();
  expect(enable).not.toHaveBeenCalled();
});

test("a tap turns reminders on", async () => {
  render(<PushPrompt signedIn />);

  fireEvent.click(await screen.findByRole("button", { name: BUTTON }));

  expect(await screen.findByText("Reminders are on")).toBeTruthy();
  expect(enable).toHaveBeenCalledTimes(1);
});

test("a failed tap keeps the button and says so", async () => {
  enable.mockResolvedValue("error");
  render(<PushPrompt signedIn />);

  fireEvent.click(await screen.findByRole("button", { name: BUTTON }));

  expect(await screen.findByText("Could not turn on reminders.")).toBeTruthy();
  expect(screen.getByRole("button", { name: BUTTON })).toBeTruthy();
});

test("a denied tap hides the prompt", async () => {
  enable.mockResolvedValue("denied");
  const { container } = render(<PushPrompt signedIn />);

  fireEvent.click(await screen.findByRole("button", { name: BUTTON }));

  await waitFor(() => expect(container.textContent).toBe(""));
});

test("renders nothing for a guest and asks nothing", async () => {
  const { container } = render(<PushPrompt signedIn={false} />);

  await Promise.resolve();
  expect(container.textContent).toBe("");
  expect(available).not.toHaveBeenCalled();
  expect(refresh).not.toHaveBeenCalled();
});

test.each(["unsupported", "denied"] as const)("renders nothing when %s", async (state) => {
  vi.spyOn(push, "pushSupport").mockReturnValue(state);
  const { container } = render(<PushPrompt signedIn />);

  await Promise.resolve();
  expect(container.textContent).toBe("");
  expect(available).not.toHaveBeenCalled();
});

test("renders nothing while the server has push off", async () => {
  available.mockResolvedValue(false);
  const { container } = render(<PushPrompt signedIn />);

  await waitFor(() => expect(available).toHaveBeenCalled());
  expect(container.textContent).toBe("");
});

test("granted permission refreshes the subscription once", async () => {
  granted();
  const { rerender } = render(<PushPrompt signedIn />);

  expect(await screen.findByText("Reminders are on")).toBeTruthy();
  rerender(<PushPrompt signedIn />);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(getReminder).toHaveBeenCalledTimes(1);
});

test("the control turns the reminder off and back on", async () => {
  granted();
  render(<PushPrompt signedIn />);

  fireEvent.click(await screen.findByRole("button", { name: "Turn off" }));

  expect(await screen.findByText("Reminders are off")).toBeTruthy();
  expect(setReminder).toHaveBeenCalledWith({ choice: "off", source: "control" });

  setReminder.mockResolvedValue(ON);
  fireEvent.click(screen.getByRole("button", { name: "Turn back on" }));

  expect(await screen.findByText("Reminders are on")).toBeTruthy();
  expect(setReminder).toHaveBeenLastCalledWith({ choice: "on", source: "control" });
});

test("a failed read still says reminders are on, without a control", async () => {
  granted();
  getReminder.mockResolvedValue(null);
  render(<PushPrompt signedIn />);

  expect(await screen.findByText("Reminders are on")).toBeTruthy();
  await waitFor(() => expect(getReminder).toHaveBeenCalled());
  expect(screen.queryByRole("button")).toBeNull();
});

test("after five early days it offers to stop the reminder", async () => {
  granted();
  getReminder.mockResolvedValue(ASK);
  render(<PushPrompt signedIn />);

  expect(await screen.findByText(FADE_COPY.title)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: FADE_COPY.stop }));

  expect(await screen.findByText(FADE_COPY.stopped)).toBeTruthy();
  expect(screen.getByText("Reminders are off")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Turn back on" })).toBeTruthy();
  expect(setReminder).toHaveBeenCalledWith({ choice: "off", source: "fade" });
});

test("keep it leaves the reminder on", async () => {
  granted();
  getReminder.mockResolvedValue(ASK);
  setReminder.mockResolvedValue(ON);
  render(<PushPrompt signedIn />);

  fireEvent.click(await screen.findByRole("button", { name: FADE_COPY.keep }));

  expect(await screen.findByText("Reminders are on")).toBeTruthy();
  expect(screen.queryByText(FADE_COPY.stopped)).toBeNull();
  expect(setReminder).toHaveBeenCalledWith({ choice: "keep", source: "fade" });
});

test("a failed save keeps the ask and says so", async () => {
  granted();
  getReminder.mockResolvedValue(ASK);
  setReminder.mockResolvedValue(null);
  render(<PushPrompt signedIn />);

  fireEvent.click(await screen.findByRole("button", { name: FADE_COPY.stop }));

  expect(await screen.findByText("Could not save. Try again.")).toBeTruthy();
  expect(screen.getByText(FADE_COPY.title)).toBeTruthy();
});

test("the fade copy offers and names no lack", () => {
  const copy = Object.values(FADE_COPY).join(" ").toLowerCase();
  for (const word of ["miss", "lose", "lost", "fail", "behind", "streak", "only", "should"]) {
    expect(copy).not.toContain(word);
  }
  expect(FADE_COPY.body).toContain("Want to stop the reminder?");
});
