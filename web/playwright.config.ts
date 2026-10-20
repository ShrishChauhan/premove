import { defineConfig, devices } from "@playwright/test";

// Starts the API and the web app. The API needs Postgres and Valkey running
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
  webServer: [
    {
      command: "uv run uvicorn premove.main:app --host 127.0.0.1 --port 8000",
      // The API reads .env from the repo root.
      cwd: "..",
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
