import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { NameCard } from "@/app/session/name-card";

afterEach(cleanup);

const step = {
  quiz: { answer: "fork", choices: ["pin", "fork", "skewer"], tell: "One piece hit two." },
  chips: [
    { key: "pin", title: "Pin" },
    { key: "fork", title: "Fork" },
    { key: "skewer", title: "Skewer" },
  ],
};

function card() {
  const onDone = vi.fn();
  render(<NameCard step={step} onDone={onDone} />);
  return onDone;
}

test("three chips sit in a group named by the question", () => {
  card();

  const group = screen.getByRole("group", { name: "Which idea was it?" });
  expect(group.querySelectorAll("button")).toHaveLength(3);
});

test("a pick shows the coach line, presses the chip and moves focus to Continue", async () => {
  const onDone = card();

  fireEvent.click(screen.getByRole("button", { name: "Pin" }));

  expect(screen.getByTestId("name-line").textContent).toBe("It was Fork. One piece hit two.");
  expect(screen.getByRole("button", { name: "Pin" }).getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByRole("button", { name: "Fork" })).toHaveProperty("disabled", true);
  const next = screen.getByRole("button", { name: "Continue" });
  await waitFor(() => expect(document.activeElement).toBe(next));
  fireEvent.click(next);
  expect(onDone).toHaveBeenCalledWith("pin");
});

test("a right pick says Right", () => {
  card();

  fireEvent.click(screen.getByRole("button", { name: "Fork" }));

  expect(screen.getByTestId("name-line").textContent).toBe("Right: Fork. One piece hit two.");
});

test("Skip moves on with no pick", () => {
  const onDone = card();

  fireEvent.click(screen.getByRole("button", { name: "Skip" }));

  expect(onDone).toHaveBeenCalledWith(null);
});
