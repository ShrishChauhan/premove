import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { type ArchiveGame, linkOnAccountPage, mockChesscom, playerUrl } from "./chesscom-api";
import { emptyExport } from "./lichess-export";

// A Chess.com guest: the report from the landing page, the guest session, Google sign-in, the
// link, then the upload and the import convert the session. api.chess.com is mocked. The
// engine, the API and the web app are real.
const USERNAME = "ccguest";
const NOT_AFFILIATED = "Premove is not affiliated with Chess.com.";

// Four of thibault's games as Chess.com archive games, with ccguest on thibault's side. The
// fixture's own Chess.com games are too short to analyze. Daily games carry no clocks.
type LichessGame = {
  moves: string;
  players: { white: { user?: { id: string } }; black: { user?: { id: string } } };
};

function toArchiveGame(game: LichessGame, endTime: number): ArchiveGame {
  const white = game.players.white.user?.id === "thibault";
  const names = white ? [USERNAME, "e2e-opponent"] : ["e2e-opponent", USERNAME];
  const movetext = game.moves
    .split(" ")
    .map((san, ply) => (ply % 2 === 0 ? `${ply / 2 + 1}. ${san}` : san))
    .join(" ");
  return {
    uuid: randomUUID(),
    url: "https://www.chess.com/game/daily/150000000002",
    pgn: `[Event "Daily"]\n[White "${names[0]}"]\n[Black "${names[1]}"]\n\n${movetext} *`,
    time_control: "1/86400",
    time_class: "daily",
    rated: true,
    rules: "chess",
    initial_setup: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    end_time: endTime,
    white: { username: names[0], rating: 1500, result: "agreed" },
    black: { username: names[1], rating: 1500, result: "agreed" },
  };
}

const GAMES: ArchiveGame[] = readFileSync(
  resolve(process.cwd(), "../packages/chess-core/fixtures/lichess-50.ndjson"),
  "utf8",
)
  .split("\n")
  .filter(Boolean)
  .map((line) => JSON.parse(line) as LichessGame)
  .filter((game) => {
    const plies = game.moves.split(" ").length;
    return plies >= 40 && plies <= 70;
  })
  .slice(0, 4)
  // Oldest first, as an archive lists them.
  .map((game, i) => toArchiveGame(game, Math.floor(Date.now() / 1000) - 3600 * (4 - i)));

// Runs in the page: reads or replaces the guest record, as `openDb` in lib/report/store.ts opens it.
function guestRecord(value: unknown): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open("premove", 2);
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const tx = db.transaction("guest", "readwrite");
      const store = tx.objectStore("guest");
      const req = value === undefined ? store.get("current") : store.put(value, "current");
      tx.oncomplete = () => {
        db.close();
        resolve(req.result);
      };
      tx.onerror = () => reject(tx.error);
    };
  });
}

type GuestItem = {
  item_id: string;
  kind: string;
  role: string;
  game_id: string;
  ply: number;
  epd: string;
  solution_uci: string[];
};
type Guest = { provider: string; status: string; upload: string; items: GuestItem[] };

// Finishes the guest session with every item skipped. guest-session.spec.ts covers play.
async function finishSession(page: Page) {
  const record = (await page.evaluate(guestRecord, undefined)) as Guest;
  const attempts = record.items.map((item) => ({
    item_id: item.item_id,
    correct: false,
    hints_used: 0,
    skipped: true,
    time_ms: 1000,
    kind: item.kind,
    role: item.role,
    game_id: item.game_id,
    ply: item.ply,
    epd: item.epd,
    solution_uci: item.solution_uci,
  }));
  // The close item replays the warm-up item, so the first attempt per item stays.
  const first = attempts.filter((a, i) => attempts.findIndex((b) => b.item_id === a.item_id) === i);
  await page.evaluate(guestRecord, { ...record, status: "completed", attempts: first });
}

function isPost(path: string) {
  return (response: { request: () => { method: () => string }; url: () => string }) =>
    response.request().method() === "POST" && new URL(response.url()).pathname === path;
}

test("a Chess.com guest keeps the report and first session after Google sign-in and a link", async ({
  page,
}) => {
  test.setTimeout(300_000);
  await emptyExport(page);
  const chesscom = await mockChesscom(page, USERNAME, GAMES);
  const sub = `e2e-${randomUUID().replace(/-/g, "")}`;
  await page
    .context()
    .addCookies([{ name: "fake_google_sub", value: sub, url: "http://127.0.0.1:8091" }]);

  // The landing page links the Chess.com report.
  await page.goto("/");
  await expect(page.getByTestId("report-links")).toContainText(NOT_AFFILIATED);
  await page.getByTestId("report-links").getByRole("link", { name: "Chess.com" }).click();
  await expect(page).toHaveURL("/report?site=chesscom");
  await expect(page.getByText(NOT_AFFILIATED)).toBeVisible();

  // A fill or click before hydration is lost, so retry until the run starts.
  await expect(async () => {
    await page.getByLabel("Chess.com username").fill(USERNAME);
    await page.getByRole("button", { name: "Analyze" }).click();
    await expect(page.getByTestId("report-status")).not.toHaveText("Ready", { timeout: 3_000 });
  }).toPass({ timeout: 30_000 });
  await expect(page.getByTestId("report-kind")).toHaveAttribute("data-kind", "full", {
    timeout: 270_000,
  });
  await expect(page.getByTestId("report-saved")).toHaveText("Saved on this device");
  // The session link shows once the guest session is saved. A reload before it loses it.
  await expect(page.getByRole("link", { name: "Play your first session" })).toBeVisible();
  await expect(page).toHaveURL(`/report?site=chesscom&user=${USERNAME}`);

  // A reload shows the saved report with no new Chess.com request.
  const asked = chesscom.length;
  await page.reload();
  await expect(page.getByTestId("report-kind")).toHaveAttribute("data-kind", "full");
  expect(chesscom).toHaveLength(asked);

  // The guest session is the report's. It plays on this device.
  await page.goto("/session");
  await expect(page.getByRole("button", { name: "Start" })).toBeVisible({ timeout: 60_000 });
  const record = (await page.evaluate(guestRecord, undefined)) as Guest;
  expect(record.provider).toBe("chesscom");
  expect(record.items.length).toBeGreaterThan(0);
  await finishSession(page);
  await page.reload();
  await expect(page.getByText("First session done")).toBeVisible();
  await expect(page.getByTestId("guest-chesscom-sign-in")).toBeVisible();

  // Google sign-in. The user has no Chess.com link yet, so the upload waits.
  const waiting = page.waitForResponse(isPost("/api/guest-upload"));
  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Google" }).click();
  expect((await waiting).status()).toBe(409);
  await expect(page.getByTestId("guest-upload-status")).toHaveText(
    "Link your Chess.com username on the Account page to keep your report.",
  );
  expect(((await page.evaluate(guestRecord, undefined)) as Guest).upload).toBe("pending");

  // Link the same name. Home then stores the upload and imports the games.
  await page.goto("/account");
  await linkOnAccountPage(page, USERNAME);
  const stored = page.waitForResponse(isPost("/api/guest-upload"));
  const imported = page.waitForResponse(isPost("/api/games/import/chesscom"));
  await page.goto("/");
  expect((await stored).status()).toBe(201);
  expect((await imported).status()).toBe(201);
  await expect(page.getByTestId("guest-upload-status")).toHaveText("Your first session is saved.");
  expect(chesscom).toContain(`${playerUrl(USERNAME)}/games/archives`);

  // Whichever landed second converted the guest attempts into one completed session.
  await expect
    .poll(async () => {
      const data = (await (await page.request.get("/api/me/export")).json()) as {
        sessions: { status: string; guest_upload_id: string | null }[];
      };
      return data.sessions.filter((s) => s.guest_upload_id && s.status === "completed").length;
    })
    .toBe(1);
});
