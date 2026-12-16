import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { RulePrompt, RuleQuoteCard } from "@/app/session/rule-card";

afterEach(cleanup);

function prompt(result: "saved" | "error" = "saved") {
  const save = vi.fn(async () => result);
  const onDone = vi.fn();
  render(<RulePrompt cardKey="fork" title="Fork" onDone={onDone} save={save} />);
  return { save, onDone, input: screen.getByLabelText("In one line, what is the rule?") };
}

test("Save sends the trimmed text and moves on", async () => {
  const { save, onDone, input } = prompt();

  fireEvent.change(input, { target: { value: "  Look for two targets. " } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));

  await waitFor(() => expect(onDone).toHaveBeenCalledOnce());
  expect(save).toHaveBeenCalledWith("fork", "Look for two targets.");
});

test("Save waits for text", () => {
  prompt();

  expect(screen.getByRole("button", { name: "Save" })).toHaveProperty("disabled", true);
});

test("Skip sends nothing", () => {
  const { save, onDone } = prompt();

  fireEvent.click(screen.getByRole("button", { name: "Skip" }));

  expect(onDone).toHaveBeenCalledOnce();
  expect(save).not.toHaveBeenCalled();
});

test("a failed save says so and keeps the prompt", async () => {
  const { onDone, input } = prompt("error");

  fireEvent.change(input, { target: { value: "Check first." } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));

  expect(await screen.findByTestId("rule-error")).toHaveProperty(
    "textContent",
    "Could not save your rule.",
  );
  expect(onDone).not.toHaveBeenCalled();
  expect(input).toHaveProperty("value", "Check first.");
});

test("the input caps the rule at 140 characters", () => {
  const { input } = prompt();

  expect(input.getAttribute("maxlength")).toBe("140");
});

test("the quote names the date and shows markup as text", () => {
  const onContinue = vi.fn();
  const text = "<b>Two targets</b> & a check";
  render(
    <RuleQuoteCard
      quote={{ concept_key: "fork", text, saved_at: "2026-12-02T12:00:00Z" }}
      title="Fork"
      onContinue={onContinue}
    />,
  );

  expect(screen.getByTestId("rule-label").textContent).toBe("Your rule, Dec 2:");
  const quote = screen.getByText(text);
  expect(quote.tagName).toBe("BLOCKQUOTE");
  expect(quote.querySelector("b")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(onContinue).toHaveBeenCalledOnce();
});
