import { expect, type Page, type Route, test } from "@playwright/test";

// The /focus page with a mocked focus API. The page only calls the mocked routes, so no
// sign-in is needed.
const CHOICES = [
  { kind: "conversion", label: "Convert winning positions" },
  { kind: "better_move", label: "Find the better move" },
  { kind: "which_blunder", label: "Spot the blunder" },
  { kind: "anything_here", label: "Anything here?" },
];

const PROPOSE = {
  state: "propose",
  propose_text: ["You let 3 winning positions slip in your last 20 games.", "Work on it?"],
  ask_text: ["What should we work on this week?"],
  proposals: [
    {
      kind: "conversion",
      label: "Convert winning positions",
      misses: 3,
      evidence: "3 winning positions slipped.",
    },
  ],
  choices: CHOICES,
  due: true,
  active: null,
  games: 20,
};

const ASK = { ...PROPOSE, state: "ask", propose_text: [], proposals: [] };

function saved(kind: string, label: string) {
  return {
    kind,
    label,
    source: "chosen",
    starts_on: "2026-12-01",
    ends_on: "2026-12-07",
    confirm: `Focus set: ${label}, until Mon Dec 7.`,
  };
}

function json(route: Route, status: number, body: unknown) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

// Mocks both focus routes and records each PUT body.
async function mockFocus(page: Page, answer: unknown, status: number, body: unknown) {
  const puts: unknown[] = [];
  await page.route("**/api/focus/check-in", (route) => json(route, 200, answer));
  await page.route("**/api/focus", (route) => {
    puts.push(route.request().postDataJSON());
    return json(route, status, body);
  });
  return puts;
}

test("Yes saves the proposed focus and links to today's session", async ({ page }) => {
  const puts = await mockFocus(
    page,
    PROPOSE,
    201,
    saved("conversion", "Convert winning positions"),
  );
  await page.goto("/focus");

  await expect(page.getByText(PROPOSE.propose_text[0]!)).toBeVisible();
  await page.getByRole("button", { name: "Yes" }).click();

  await expect(
    page.getByText("Focus set: Convert winning positions, until Mon Dec 7."),
  ).toBeVisible();
  expect(puts).toEqual([{ focus: "conversion" }]);
  await expect(page.getByRole("link", { name: "Today's session" })).toHaveAttribute(
    "href",
    "/session",
  );
});

test("an ask turn saves a picked choice and shows a repeat confirm", async ({ page }) => {
  const puts = await mockFocus(page, ASK, 200, saved("anything_here", "Anything here?"));
  await page.goto("/focus");

  await page.getByRole("button", { name: "Anything here?" }).click();

  await expect(page.getByText("Focus set: Anything here?, until Mon Dec 7.")).toBeVisible();
  expect(puts).toEqual([{ focus: "anything_here" }]);
});
