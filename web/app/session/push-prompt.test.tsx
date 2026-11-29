import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { PushPrompt } from "@/app/session/push-prompt";
import * as push from "@/lib/push/push";

const BUTTON = "Remind me at my cue time";

let enable: ReturnType<typeof vi.spyOn>;
let refresh: ReturnType<typeof vi.spyOn>;
let available: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  vi.spyOn(push, "pushSupport").mockReturnValue("default");
  available = vi.spyOn(push, "pushAvailable").mockResolvedValue(true);
  enable = vi.spyOn(push, "enablePush").mockResolvedValue("on");
  refresh = vi.spyOn(push, "refreshPush").mockResolvedValue("on");
});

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
  vi.spyOn(push, "pushSupport").mockReturnValue("granted");
  const { rerender } = render(<PushPrompt signedIn />);

  expect(await screen.findByText("Reminders are on")).toBeTruthy();
  rerender(<PushPrompt signedIn />);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("button")).toBeNull();
});
