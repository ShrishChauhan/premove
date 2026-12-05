import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { AccountView } from "@/app/account/account-view";

afterEach(cleanup);

test("an unreachable API says the account is not available", () => {
  render(<AccountView me="unreachable" />);
  expect(screen.getByText("Your account is not available right now.")).toBeTruthy();
});

test("a signed-out visitor sees the sign-in form", () => {
  render(<AccountView me="signed-out" />);
  expect(screen.getByText("Sign in to manage your account.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Sign in with Lichess" })).toBeTruthy();
});

test("a signed-in user sees the export link, the delete form and the privacy link", () => {
  render(<AccountView me={{ user_id: "u1", username: "FakeUser", email: null }} />);
  expect(screen.getByText("Signed in as FakeUser")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Download my data" }).getAttribute("href")).toBe(
    "/api/me/export",
  );
  expect(screen.getByRole("button", { name: "Delete my account" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Privacy" }).getAttribute("href")).toBe("/privacy");
});

test("a Google user without a username sees the email", () => {
  render(<AccountView me={{ user_id: "u1", username: null, email: "fake@example.com" }} />);
  expect(screen.getByText("Signed in as fake@example.com")).toBeTruthy();
});

test("a signed-in user sees the Chess.com link form when nothing is linked", () => {
  render(
    <AccountView me={{ user_id: "u1", username: null, email: "fake@example.com" }} linked={[]} />,
  );
  expect(screen.getByLabelText("Chess.com username")).toBeTruthy();
});

test("an unreachable linked list says so and shows no form", () => {
  render(<AccountView me={{ user_id: "u1", username: null, email: "fake@example.com" }} />);
  expect(screen.getByText("Linked accounts are not available right now.")).toBeTruthy();
  expect(screen.queryByLabelText("Chess.com username")).toBeNull();
});
