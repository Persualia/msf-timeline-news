import { defineConfig, devices } from "@playwright/test";

const frontendPort = Number(process.env.FRONTEND_PORT ?? 4321);
const backendPort = Number(process.env.BACKEND_PORT ?? 8000);
const isCI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 0,
  reporter: isCI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // The smoke suite runs against the real stack: backend + frontend dev server (with /api proxy).
  webServer: [
    {
      command: `uv run uvicorn msf_timeline_news.bootstrap:create_app --factory --host 127.0.0.1 --port ${backendPort}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${backendPort}/api/health`,
      reuseExistingServer: !isCI,
    },
    {
      // --ignore-lock: always run in the foreground so Playwright owns the process.
      command: `pnpm exec astro dev --ignore-lock --host 127.0.0.1 --port ${frontendPort}`,
      // A tracked public file: `/` is the generated prototype, absent in CI (404 is never "ready").
      url: `http://127.0.0.1:${frontendPort}/favicon.svg`,
      reuseExistingServer: !isCI,
      env: { API_PROXY_TARGET: `http://127.0.0.1:${backendPort}` },
    },
  ],
});
