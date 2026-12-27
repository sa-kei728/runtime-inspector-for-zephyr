// The tests before a release, as docs/e2e.md describes them.

import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "release",
  testMatch: "*.spec.ts",
  outputDir: "test-results/release",
  globalSetup: "./release/archive.ts",
  // One firmware for each file at the same time. The tests of a file share it, and run one after another.
  workers: 5,
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"], ["./release/reporter.ts"]],
  timeout: 300_000, // the first test of a file waits for its build
  expect: { timeout: 20_000 },
  use: { browserName: "chromium", viewport: { width: 1280, height: 900 }, trace: "retain-on-failure" },
});
