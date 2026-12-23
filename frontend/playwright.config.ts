import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30 * 1000,
  expect: {
    timeout: 5000,
  },
  workers: 1, // the tests share one account, and blind review is a setting of that account
  reporter: "list",
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || "http://localhost:8000",
    colorScheme: "dark",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        colorScheme: "dark",
        // PLAYWRIGHT_CHANNEL=chrome uses the installed Chrome instead of a downloaded browser
        channel: process.env.PLAYWRIGHT_CHANNEL,
      },
    },
  ],
  webServer: process.env.PLAYWRIGHT_BASE_URL ? undefined : {
    command: "npm run preview -- --port 4173 --host",
    port: 4173,
    reuseExistingServer: true,
  },
});
