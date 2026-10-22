import { defineConfig, devices } from "@playwright/test";

// LAB_BENCH=1 runs only the engine pool run. /lab returns 404 in a production build,
// so the run needs the dev server and no API.
const labBench = !!process.env.LAB_BENCH;

// Starts a fake Lichess, the API and the web app. The API needs Postgres and Valkey running
// (`docker compose up -d` locally, service containers in CI).
// Run `npm run build` first. Use 127.0.0.1, not localhost (slow IPv6 lookup on Windows).
export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://127.0.0.1:3000",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: labBench
    ? [
        {
          command: "npm run dev",
          url: "http://127.0.0.1:3000/lab",
          reuseExistingServer: true,
          timeout: 180_000,
        },
      ]
    : [
        {
          // Fake Lichess for sign-in. Test-only, see e2e/fake-lichess.mjs.
          command: "node e2e/fake-lichess.mjs",
          port: 8090,
          reuseExistingServer: !process.env.CI,
        },
        {
          command: "uv run uvicorn premove.main:app --host 127.0.0.1 --port 8000",
          // The API reads .env from the repo root. These values win over .env.
          // A reused local API keeps its own values, so stop it before a sign-in run.
          cwd: "..",
          env: {
            APP_URL: "http://127.0.0.1:3000",
            COOKIE_SECURE: "false",
            LICHESS_URL: "http://127.0.0.1:8090",
            LICHESS_CLIENT_ID: "premove-e2e",
          },
          url: "http://127.0.0.1:8000/healthz",
          reuseExistingServer: !process.env.CI,
        },
        {
          command: "npm run start",
          url: "http://127.0.0.1:3000",
          reuseExistingServer: !process.env.CI,
        },
      ],
});
