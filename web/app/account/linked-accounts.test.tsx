import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { LinkedAccounts } from "@/app/account/linked-accounts";
import { linkChesscom } from "@/lib/auth/linked";
import { playerExists } from "@/lib/chesscom/games";

vi.mock("@/lib/chesscom/games", () => ({ playerExists: vi.fn() }));
vi.mock("@/lib/auth/linked", async (original) => ({
  ...(await original<typeof import("@/lib/auth/linked")>()),
  linkChesscom: vi.fn(),
}));

beforeEach(() => {
  vi.mocked(playerExists).mockResolvedValue("found");
  vi.mocked(linkChesscom).mockImplementation(async (username) => ({
    ok: true,
    account: { provider: "chesscom", username },
  }));
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function enter(name: string) {
  fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: name } });
  fireEvent.submit(screen.getByLabelText("Chess.com username").closest("form")!);
}

test("a user with no link checks the name on Chess.com, then links it", async () => {
  render(<LinkedAccounts accounts={[]} />);
  expect(screen.getByText("Premove is not affiliated with Chess.com.")).toBeTruthy();

  enter(" Fixture_Alpha ");

  await waitFor(() =>
    expect(screen.getByTestId("chesscom-linked").textContent).toBe("Chess.com: Fixture_Alpha"),
  );
  expect(playerExists).toHaveBeenCalledWith("Fixture_Alpha");
  expect(linkChesscom).toHaveBeenCalledWith("Fixture_Alpha");
});

test("a bad name shows the format and calls nothing", () => {
  render(<LinkedAccounts accounts={[]} />);

  enter("a b");

  expect(screen.getByTestId("link-message").textContent).toContain("3 to 25 letters");
  expect(playerExists).not.toHaveBeenCalled();
});

test("a name Chess.com does not know is not linked", async () => {
  vi.mocked(playerExists).mockResolvedValue("not-found");
  render(<LinkedAccounts accounts={[]} />);

  enter("fixture_nobody");

  await waitFor(() =>
    expect(screen.getByTestId("link-message").textContent).toBe(
      "Chess.com has no player with that username.",
    ),
  );
  expect(linkChesscom).not.toHaveBeenCalled();
});

test("a linked user who enters a new name confirms first", async () => {
  render(<LinkedAccounts accounts={[{ provider: "chesscom", username: "Fixture_Alpha" }]} />);
  expect(screen.getByTestId("chesscom-linked").textContent).toBe("Chess.com: Fixture_Alpha");

  enter("fixture-bravo");

  expect(screen.getByText("Games from Fixture_Alpha will be removed.")).toBeTruthy();
  expect(playerExists).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Link fixture-bravo" }));

  await waitFor(() =>
    expect(screen.getByTestId("chesscom-linked").textContent).toBe("Chess.com: fixture-bravo"),
  );
});

test("keeping the old name cancels the change", () => {
  render(<LinkedAccounts accounts={[{ provider: "chesscom", username: "Fixture_Alpha" }]} />);

  enter("fixture-bravo");
  fireEvent.click(screen.getByRole("button", { name: "Keep Fixture_Alpha" }));

  expect(screen.getByLabelText("Chess.com username")).toBeTruthy();
  expect(linkChesscom).not.toHaveBeenCalled();
});

test("a case change links without a confirm", async () => {
  render(<LinkedAccounts accounts={[{ provider: "chesscom", username: "fixture_alpha" }]} />);

  enter("Fixture_Alpha");

  await waitFor(() => expect(linkChesscom).toHaveBeenCalledWith("Fixture_Alpha"));
});

test("a Lichess user sees the Lichess name and no form", () => {
  render(<LinkedAccounts accounts={[{ provider: "lichess", username: "FakeUser" }]} />);

  expect(screen.getByText("Lichess: FakeUser")).toBeTruthy();
  expect(screen.queryByLabelText("Chess.com username")).toBeNull();
});
