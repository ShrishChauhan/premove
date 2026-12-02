import { randomUUID } from "node:crypto";

import { expect, type Page, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// A guest signs in after the first session. The home page uploads the seeded report and
// attempts once. The client id is new per run, so a retry still gets a 201.
const EPD = "k7/8/1K6/2Q5/8/8/8/8 w - -";

function attempt(itemId: string, role: string, correct: boolean, hints: number) {
  return {
    item_id: itemId,
    correct,
    hints_used: hints,
    skipped: false,
    time_ms: 4200,
    kind: "better_move",
    role,
    game_id: "aaaaaaa1",
    ply: 41,
    epd: EPD,
    solution_uci: ["c5c8"],
  };
}

const REPORT = {
  version: 1,
  username: "FakeUser",
  kind: "full",
  savedAt: "2026-11-27T10:00:00.000Z",
  report: { username: "FakeUser", sample: { games: 1 } },
};

function record(clientId: string) {
  return {
    version: 1,
    clientId,
    username: "FakeUser",
    createdAt: "2026-11-27T10:00:00.000Z",
    status: "completed",
    upload: "pending",
    items: [],
    attempts: [
      attempt("aaaaaaa1:41:better_move", "warm_up", true, 0),
      attempt("aaaaaaa1:41:better_move:close", "close", false, 1),
    ],
  };
}

// Runs in the page: puts a value in a store, or reads it when `value` is undefined. It opens
// the app's database at version 2 and creates both stores, as `openDb` in lib/report/store.ts does.
function storeValue(args: { store: string; key: string; value?: unknown }): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open("premove", 2);
    opening.onupgradeneeded = () => {
      for (const name of ["reports", "guest"]) {
        if (!opening.result.objectStoreNames.contains(name)) {
          opening.result.createObjectStore(name);
        }
      }
    };
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const tx = db.transaction(args.store, "readwrite");
      const store = tx.objectStore(args.store);
      const req = args.value === undefined ? store.get(args.key) : store.put(args.value, args.key);
      tx.oncomplete = () => {
        db.close();
        resolve(req.result);
      };
      tx.onerror = () => reject(tx.error);
    };
  });
}

async function readUpload(page: Page): Promise<unknown> {
  const value = await page.evaluate(storeValue, { store: "guest", key: "current" });
  return (value as { upload: string }).upload;
}

test("sign-in uploads the guest session once", async ({ page }) => {
  // The signed-in home page imports games. The export is mocked, never the real Lichess.
  await emptyExport(page);
  const uploads: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().includes("/api/guest-upload")) {
      uploads.push(request.url());
    }
  });
  await page.goto("/");
  await page.evaluate(storeValue, { store: "reports", key: "fakeuser", value: REPORT });
  await page.evaluate(storeValue, { store: "guest", key: "current", value: record(randomUUID()) });

  const uploaded = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().includes("/api/guest-upload"),
  );
  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();

  expect((await uploaded).status()).toBe(201);
  await expect(page.getByTestId("guest-upload-status")).toHaveText("Your first session is saved.");
  await expect.poll(() => readUpload(page)).toBe("done");

  await page.reload();
  await expect(page.getByText("Signed in as FakeUser")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(uploads).toHaveLength(1);
  await expect(page.getByTestId("guest-upload-status")).toHaveCount(0);
});
