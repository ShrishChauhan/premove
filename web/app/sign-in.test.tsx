import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { SignIn } from "@/app/sign-in";

afterEach(cleanup);

function parts() {
  const box = screen.getByRole("checkbox", { name: "I am 18 or older" });
  const button = screen.getByRole("button", { name: "Sign in with Lichess" });
  return { box: box as HTMLInputElement, button: button as HTMLButtonElement };
}

test("the box starts unticked and the button disabled", () => {
  render(<SignIn />);
  const { box, button } = parts();
  expect(box.checked).toBe(false);
  expect(button.disabled).toBe(true);
});

test("ticking the box enables the button, unticking disables it", () => {
  render(<SignIn />);
  const { box, button } = parts();
  fireEvent.click(box);
  expect(button.disabled).toBe(false);
  fireEvent.click(box);
  expect(button.disabled).toBe(true);
});

test("the button says why it is disabled", () => {
  render(<SignIn />);
  const { button } = parts();
  const hintId = button.getAttribute("aria-describedby") ?? "";
  expect(document.getElementById(hintId)?.textContent).toBe("Tick the box to sign in.");
});

test("the form GETs the start route with age_confirmed=true once ticked", () => {
  render(<SignIn />);
  const { box, button } = parts();
  const form = button.closest("form");
  expect(form?.getAttribute("method")).toBe("get");
  expect(form?.getAttribute("action")).toBe("/api/auth/lichess/start");
  if (!form) throw new Error("no form");
  expect(new FormData(form).get("age_confirmed")).toBeNull();
  fireEvent.click(box);
  expect(new FormData(form).get("age_confirmed")).toBe("true");
});

test("a custom label renders", () => {
  render(<SignIn label="Sign in with Lichess to save this session" />);
  expect(
    screen.getByRole("button", { name: "Sign in with Lichess to save this session" }),
  ).toBeTruthy();
});

test("two forms on one page keep separate boxes", () => {
  render(
    <>
      <SignIn />
      <SignIn label="Second" />
    </>,
  );
  const [first] = screen.getAllByRole("checkbox", { name: "I am 18 or older" });
  if (!first) throw new Error("no checkbox");
  fireEvent.click(first);
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Sign in with Lichess" }).disabled,
  ).toBe(false);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Second" }).disabled).toBe(true);
});

test("a Privacy link sits beside the hint", () => {
  render(<SignIn />);
  expect(screen.getByRole("link", { name: "Privacy" }).getAttribute("href")).toBe("/privacy");
});
