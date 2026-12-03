import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { DeleteForm } from "@/app/account/delete-form";

afterEach(cleanup);

function parts() {
  const box = screen.getByRole<HTMLInputElement>("checkbox", {
    name: "I understand this deletes my account and all my data",
  });
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Delete my account" });
  return { box, button };
}

test("the button stays disabled until the box is ticked", () => {
  render(<DeleteForm />);
  const { box, button } = parts();
  expect(box.checked).toBe(false);
  expect(button.disabled).toBe(true);
  fireEvent.click(box);
  expect(button.disabled).toBe(false);
  fireEvent.click(box);
  expect(button.disabled).toBe(true);
});

test("the form posts to the delete route", () => {
  render(<DeleteForm />);
  const form = parts().button.closest("form");
  expect(form?.getAttribute("method")).toBe("post");
  expect(form?.getAttribute("action")).toBe("/api/me/delete");
});

test("the hint describes the button", () => {
  render(<DeleteForm />);
  const hintId = parts().button.getAttribute("aria-describedby") ?? "";
  expect(document.getElementById(hintId)?.textContent).toBe("Tick the box to delete your account.");
});
