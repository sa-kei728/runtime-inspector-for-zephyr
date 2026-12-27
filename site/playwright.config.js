import { defineConfig } from "@playwright/test";

const PORT = 8399;
const published = process.env.ZRI_PUBLISHED_COMMIT;

// "npm test" looks at the result of "npm run build". With ZRI_PUBLISHED_COMMIT, it looks at the public site instead.
export default defineConfig({
  testDir: "tests",
  testMatch: published ? "published.spec.js" : "built.spec.js",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  use: {
    browserName: "chromium",
    viewport: { width: 1280, height: 900 },
    baseURL: `${published ? "https://sa-kei728.github.io" : `http://127.0.0.1:${PORT}`}/runtime-inspector-for-zephyr/`,
  },
  webServer: published
    ? undefined
    : {
        command: `npx docusaurus serve --no-open --host 127.0.0.1 --port ${PORT}`,
        url: `http://127.0.0.1:${PORT}/runtime-inspector-for-zephyr/`,
      },
});
