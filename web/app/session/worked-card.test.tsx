import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { WorkedCard } from "@/app/session/worked-card";
import { workedSteps } from "@/lib/concepts/worked";

afterEach(cleanup);

const EPD = "r3k3/8/8/3N4/8/8/8/4K3 w - -";
const steps = workedSteps(EPD, ["d5c7", "e8d7", "c7a8"], "One piece hit two.");

function card() {
  const onDone = vi.fn();
  render(<WorkedCard epd={EPD} steps={steps} onDone={onDone} />);
  return onDone;
}

test("Next step reads each step in the status region, then Continue ends as watched", () => {
  const onDone = card();
  const status = screen.getByRole("status");
  const button = screen.getByRole("button", { name: "Next step" });
  expect(status.textContent).toBe("");

  fireEvent.click(button);
  expect(status.textContent).toBe(
    "Step 1 of 3. Knight from d5 to c7, with check. Black answers: king from e8 to d7.",
  );
  fireEvent.click(button);
  fireEvent.click(button);
  expect(status.textContent).toBe("Step 3 of 3. One piece hit two.");

  // The same button turns into Continue, so focus stays put.
  expect(button.textContent).toBe("Continue");
  expect(screen.queryByRole("button", { name: "I know this one" })).toBeNull();
  fireEvent.click(button);
  expect(onDone).toHaveBeenCalledWith("watched");
});

test("I know this one ends as known", () => {
  const onDone = card();

  fireEvent.click(screen.getByRole("button", { name: "I know this one" }));

  expect(onDone).toHaveBeenCalledWith("known");
});

test("the board is read-only and marks the last move", () => {
  card();

  fireEvent.click(screen.getByRole("button", { name: "Next step" }));

  const squares = screen.getAllByRole("button").filter((b) => b.dataset.shade);
  expect(squares.every((square) => (square as HTMLButtonElement).disabled)).toBe(true);
  expect(squares.filter((square) => square.dataset.lastMove).length).toBe(2);
});
