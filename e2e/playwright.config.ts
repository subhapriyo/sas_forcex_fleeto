import { defineConfig, devices } from "@playwright/test";
import * as dotenv from "dotenv";
import * as path from "path";

dotenv.config({ path: path.resolve(__dirname, ".env") });

const BASE_URL = process.env.FLEETO_BASE_URL || "http://fleeto.localhost:8000";

export default defineConfig({
  testDir: "./tests",
  // Agent-state tests share tickets through the DB; running one worker at a
  // time keeps "which ticket is in which stage" unambiguous without needing
  // per-test fixtures that create and tear down a whole lane's worth of docs.
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [
    ["html", { outputFolder: "playwright-report", open: "never" }],
    ["json", { outputFile: "test-results/results.json" }],
    ["list"],
  ],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "setup",
      testMatch: /auth\.setup\.ts/,
    },
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        storageState: "playwright/.auth/agent.json",
      },
      dependencies: ["setup"],
    },
  ],
});
