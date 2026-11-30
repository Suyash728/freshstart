import { defineConfig, devices } from "@playwright/test";

const USE_COMPOSE = process.env.E2E_USE_COMPOSE === "1";
const API_PORT = Number(process.env.E2E_API_PORT ?? (USE_COMPOSE ? 8787 : 8788));
const UI_PORT = Number(process.env.E2E_UI_PORT ?? (USE_COMPOSE ? 3000 : 3100));
const API_URL = `http://localhost:${API_PORT}`;
const UI_URL = `http://localhost:${UI_PORT}`;
const CI = !!process.env.CI;

export default defineConfig({
  testDir: "./e2e",
  // The kill switch is global state: run specs one at a time so a Kill test
  // can never refuse another test's run.
  fullyParallel: false,
  workers: 1,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: UI_URL, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: USE_COMPOSE
    ? undefined
    : [
        {
          command: `uv run uvicorn app.main:app --port ${API_PORT}`,
          cwd: "../backend",
          url: `${API_URL}/health`,
          env: { LLM_MOCK: "1", CORS_ORIGINS: UI_URL },
          reuseExistingServer: false,
          timeout: 60_000,
        },
        {
          command: CI
            ? `npm run build && npx next start -p ${UI_PORT}`
            : `npx next dev -p ${UI_PORT}`,
          url: UI_URL,
          env: { NEXT_PUBLIC_API_URL: API_URL },
          reuseExistingServer: false,
          timeout: 180_000,
        },
      ],
});
