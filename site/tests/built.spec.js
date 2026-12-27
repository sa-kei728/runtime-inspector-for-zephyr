import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(__dirname, "../..");
const REPOSITORY = "https://github.com/sa-kei728/runtime-inspector-for-zephyr";
const FILES = execFileSync("git", ["ls-files", "--cached", "--others", "--exclude-standard"], { cwd: ROOT, encoding: "utf8" })
  .split("\n")
  .filter((file) => file && fs.existsSync(path.join(ROOT, file)));
const DOCUMENTS = FILES.filter((file) => /^(README.*|docs\/.*|web\/README|site\/README)\.md$/.test(file));
const MENUS = ["Guide", "使い方", "仕様", "Releases"];

/** Return the address of a document in the site. README.md is the page of its folder, as on GitHub. */
const pageOf = (file) => file.replace(/\.md$/, "").replace(/(^|\/)README$/, "$1");
const read = (file) => fs.readFileSync(path.join(ROOT, file), "utf8");
const sidebar = (page) => page.getByRole("navigation", { name: "Docs sidebar" });

test("F15-1: every document can be reached from the menus", async ({ page, baseURL }) => {
  const found = new Set();
  for (const menu of MENUS) {
    await page.goto("");
    const entry = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: menu, exact: true });
    await entry.click();
    await expect(entry).toHaveClass(/navbar__link--active/); // until then, the sidebar is that of the page before
    const links = sidebar(page).getByRole("link");
    for (const category of await sidebar(page).getByRole("listitem").filter({ has: page.locator("[aria-expanded]") }).all()) {
      await category.locator("[aria-expanded]").click();
      await expect(category.getByRole("list").getByRole("link").last()).toBeVisible();
    }
    for (const link of await links.all()) {
      const href = new URL(await link.getAttribute("href"), baseURL).href;
      if (href.startsWith(baseURL)) found.add(href.slice(baseURL.length).replace(/\/$/, ""));
    }
  }
  const missing = DOCUMENTS.filter((file) => !found.has(pageOf(file).replace(/\/$/, "")));
  expect(DOCUMENTS.length).toBeGreaterThan(40);
  expect(missing).toEqual([]);
});

const WITH_DIAGRAMS = DOCUMENTS.filter((file) => read(file).includes("```mermaid"));

for (const file of WITH_DIAGRAMS) {
  test(`F15-1: the diagrams of ${file} are drawn, and nothing comes from another site`, async ({ page, baseURL }) => {
    const elsewhere = [];
    const errors = [];
    page.on("request", (request) => {
      if (/^https?:/.test(request.url()) && new URL(request.url()).origin !== new URL(baseURL).origin)
        elsewhere.push(request.url());
    });
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(pageOf(file));
    await expect(page.locator(".docusaurus-mermaid-container svg")).toHaveCount(read(file).split("```mermaid").length - 1);
    expect(errors).toEqual([]);
    expect(elsewhere).toEqual([]);
  });
}

test("F15-1: pages name their language", async ({ page }) => {
  for (const [address, language] of [["", "en"], ["README.ja", "ja"], ["docs/ja/board", "ja"], ["docs/features/F01-connection", "ja"]]) {
    await page.goto(address);
    await expect(page.locator("html")).toHaveAttribute("lang", language);
  }
});

test("F15-3: links to files that are not in the site lead to GitHub", async ({ page }) => {
  await page.goto("");
  const article = page.getByRole("article");
  await expect(article.getByRole("link", { name: "AGENTS.md" })).toHaveAttribute("href", `${REPOSITORY}/blob/main/AGENTS.md`);
  await expect(article.getByRole("link", { name: "feature specifications" })).toHaveAttribute("href", `${REPOSITORY}/tree/main/docs/features`);
  await expect(article.getByRole("link", { name: "requirements" })).toHaveAttribute("href", /\/docs\/requirements$/);
});

for (const [what, link, message] of [
  ["a file", "../target/missing.c", "missing.c"],
  ["a document", "missing.md", "missing.md"],
  ["a heading", "host.md#missing-heading", "missing-heading"],
]) {
  test(`F15-3: a link to ${what} that does not exist stops the build`, async () => {
    test.setTimeout(120_000);
    const copy = fs.mkdtempSync(path.join(os.tmpdir(), "zri-site-"));
    try {
      for (const file of FILES) fs.cpSync(path.join(ROOT, file), path.join(copy, file));
      fs.symlinkSync(path.join(ROOT, "site/node_modules"), path.join(copy, "site/node_modules"), "junction");
      fs.appendFileSync(path.join(copy, "docs/board.md"), `\n[broken](${link})\n`);
      const build = spawn(process.execPath, ["node_modules/@docusaurus/core/bin/docusaurus.mjs", "build"], { cwd: path.join(copy, "site") });
      let output = "";
      for (const stream of [build.stdout, build.stderr]) stream.on("data", (data) => (output += data));
      const code = await new Promise((resolve) => build.on("close", resolve));
      expect(output).toContain(message);
      expect(code).toBe(1);
    } finally {
      fs.rmSync(path.join(copy, "site/node_modules")); // only the link, before what is around it
      fs.rmSync(copy, { recursive: true });
    }
  });
}

test("F15-4: the site shows the license of each package in it", async ({ page }) => {
  await page.goto("docs/board");
  const link = page.getByRole("contentinfo").getByRole("link", { name: "Licenses of the software in this site" });
  const text = await (await page.request.get(await link.getAttribute("href"))).text();
  const packages = text.split(`${"=".repeat(80)}\n`).slice(1);
  for (const found of packages) {
    const [title, ...license] = found.split("\n");
    expect(title).toMatch(/^\S+ \d+\.\d+\.\S+ \(.+\)$/);
    expect(license.join("\n"), title).toMatch(/permission|licensed under|redistribution/i);
  }
  // Code, styles, the runtime of the bundler, and code that a package took from others.
  for (const name of ["react", "mermaid", "@docusaurus/theme-classic", "infima", "@rspack/core"])
    expect(packages.some((found) => found.startsWith(`${name} `)), name).toBe(true);
  expect(text).toContain("Mike Bostock");
});
