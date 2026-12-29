import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { expect, test } from "@playwright/test";
import version from "../version.js";

const ROOT = path.resolve(__dirname, "../..");
const REPOSITORY = "https://github.com/sa-kei728/runtime-inspector-for-zephyr";
const git = (...options) => execFileSync("git", options, { cwd: ROOT, encoding: "utf8" }).trim();
const FILES = git("ls-files", "--cached", "--others", "--exclude-standard")
  .split("\n")
  .filter((file) => file && fs.existsSync(path.join(ROOT, file)));
const ALL_DOCUMENTS = FILES.filter((file) => /^(README.*|docs\/.*|web\/README|site\/README)\.md$/.test(file));
// For the development only. People who use the tool do not need them.
const INTERNAL = /^docs\/((requirements|decisions|e2e|rules|STATUS)\.md|(features|decisions)\/)/;
const DOCUMENTS = ALL_DOCUMENTS.filter((file) => !INTERNAL.test(file));
const isJapanese = (file) => /^(README\.ja\.md|docs\/ja\/)/.test(file);

const LANGUAGES = {
  en: {
    folder: "",
    name: "English",
    menus: ["Guide", "Releases", "Architecture (Japanese)"],
    words: ["On this page", "Next"],
    documents: DOCUMENTS.filter((file) => !isJapanese(file)),
  },
  ja: {
    folder: "ja/",
    name: "日本語",
    menus: ["使い方", "全体仕様", "リリースノート"],
    words: ["このページの見出し", "次へ"],
    // Of a document in both languages, only the Japanese one.
    documents: DOCUMENTS.filter((file) => isJapanese(file) || !inJapanese(file)),
  },
};

/** Return the translation of an English document, if there is one. */
function inJapanese(file) {
  const translation = file === "README.md" ? "README.ja.md" : file.replace(/^docs\//, "docs/ja/");
  return translation !== file && DOCUMENTS.includes(translation) ? translation : undefined;
}

/** Return the address of a document in both languages. README.md is the page of its folder, as on GitHub. */
const pageOf = (file) =>
  file
    .replace("README.ja.md", "README.md")
    .replace(/^docs\/ja\//, "docs/")
    .replace(/\.md$/, "")
    .replace(/(^|\/)README$/, "$1");
const read = (file) => fs.readFileSync(path.join(ROOT, file), "utf8");
const sidebar = (page) => page.getByRole("complementary").getByRole("navigation");
const mainMenu = (page) => page.getByRole("navigation", { name: /^(Main|ナビゲーション)$/ });

for (const [language, { folder, menus, documents }] of Object.entries(LANGUAGES)) {
  test(`F15-1: every document can be reached from the menus in ${language}`, async ({ page, baseURL }) => {
    const site = baseURL + folder;
    const found = new Set();
    for (const menu of menus) {
      await page.goto(folder);
      const entry = mainMenu(page).getByRole("link", { name: menu, exact: true });
      await entry.click();
      await expect(entry).toHaveClass(/navbar__link--active/); // until then, the sidebar is that of the page before
      const links = sidebar(page).getByRole("link");
      for (const category of await sidebar(page).getByRole("listitem").filter({ has: page.locator("[aria-expanded]") }).all()) {
        await category.locator("[aria-expanded]").click();
        await expect(category.getByRole("list").getByRole("link").last()).toBeVisible();
      }
      for (const link of await links.all()) {
        const href = new URL(await link.getAttribute("href"), baseURL).href;
        if (href.startsWith(site)) found.add(href.slice(site.length).replace(/\/$/, ""));
      }
    }
    const missing = documents.filter((file) => !found.has(pageOf(file).replace(/\/$/, "")));
    expect(documents.length).toBeGreaterThan(20);
    expect(missing).toEqual([]);
  });
}

test("F15-8: no internal document is in the site", () => {
  const internal = ALL_DOCUMENTS.filter((file) => INTERNAL.test(file));
  expect(internal.length).toBeGreaterThan(30);
  const build = path.join(__dirname, "../build");
  const isBuilt = (folder, file) => fs.existsSync(path.join(build, folder, pageOf(file), "index.html"));
  for (const { folder } of Object.values(LANGUAGES)) {
    expect(isBuilt(folder, "docs/architecture.md")).toBe(true);
    expect(internal.filter((file) => isBuilt(folder, file))).toEqual([]);
  }
});

// In Japanese, no space follows a word in bold. Then "**" after a sign such as "?" does not end it.
test("F15-1: no document shows the marks for bold text", async ({ page }) => {
  const marks = [];
  for (const { folder, documents } of Object.values(LANGUAGES)) {
    for (const file of documents) {
      const html = await (await page.request.get(folder + pageOf(file))).text();
      const text = await page.evaluate((source) => {
        const article = new DOMParser().parseFromString(source, "text/html").querySelector("article");
        article.querySelectorAll("code").forEach((code) => code.replaceWith("code"));
        return article.textContent;
      }, html);
      marks.push(...(text.match(/.{0,20}\*\*.{0,20}/g) ?? []).map((found) => `${file}: ${found}`));
    }
  }
  expect(marks).toEqual([]);
});

for (const [language, { folder }] of Object.entries(LANGUAGES)) {
  test(`F15-1: the newest release is the first in the menu in ${language}`, async ({ page }) => {
    await page.goto(`${folder}docs/releases/v0.1.0`);
    const versions = (await sidebar(page).getByRole("link").allInnerTexts()).filter((label) => /^v\d/.test(label));
    const numbers = versions.map((label) => label.match(/\d+/g).map(Number));
    expect(versions.length).toBe(FILES.filter((file) => /^docs\/releases\/v.*\.md$/.test(file)).length);
    expect(numbers).toEqual(numbers.toSorted((one, other) => other[0] - one[0] || other[1] - one[1] || other[2] - one[2]));
  });
}

test("F15-5: every Japanese document is the translation of an English one", () => {
  expect(DOCUMENTS.filter(inJapanese).length).toBe(DOCUMENTS.filter(isJapanese).length);
});

// One test for each document, so that the time limit of a test does not depend on the number of releases.
for (const file of DOCUMENTS.filter(inJapanese)) {
  test(`F15-5: the menu of languages leads to the same document in the other language for ${file}`, async ({ page }) => {
    // The notes of a release have no title of their own, so the site takes the name of the file.
    const title = (name) => (name.includes("/releases/") ? path.basename(name, ".md") : /^# (.+)$/m.exec(read(name))[1].replaceAll("`", ""));
    await page.goto(pageOf(file));
    for (const [from, to, text] of [["English", "日本語", inJapanese(file)], ["日本語", "English", file]]) {
      await mainMenu(page).getByRole("button", { name: from }).hover();
      await mainMenu(page).getByRole("link", { name: to, exact: true }).click();
      await expect(mainMenu(page).getByRole("button", { name: to })).toBeVisible();
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title(text));
      expect(await page.locator("article").evaluate((article) => article.closest("[lang]").lang)).toBe(to === "English" ? "en" : "ja");
    }
  });
}

for (const [language, { folder, menus, words, name }] of Object.entries(LANGUAGES)) {
  test(`F15-6: the menus and the words around a document are in ${language}`, async ({ page }) => {
    await page.goto(`${folder}docs/board`);
    await expect(page.locator("html")).toHaveAttribute("lang", language);
    await expect(mainMenu(page).getByRole("button", { name })).toBeVisible();
    for (const menu of menus) await expect(mainMenu(page).getByRole("link", { name: menu, exact: true })).toBeVisible();
    for (const word of words) await expect(page.locator("body")).toContainText(word);
    const labels = await sidebar(page).getByRole("link").allInnerTexts();
    if (language === "en") expect(labels.join()).not.toMatch(/[ぁ-んァ-ヶ一-龠]/);
    else expect(labels).toContain("デモ");
    expect(await page.getByRole("contentinfo").innerText()).toMatch(language === "en" ? /unofficial/ : /非公式/);
  });
}

for (const [language, { folder }] of Object.entries(LANGUAGES)) {
  test(`F15-7: every page tells which version it describes in ${language}`, async ({ page }) => {
    const { release, hasChanged } = version(ROOT);
    const changes = { en: ["unreleased", "not released yet"], ja: ["未公開の変更", "まだ公開していない変更"] }[language];
    const label = hasChanged ? `${release} + ${changes[0]}` : release;
    for (const address of ["", "docs/host", "docs/architecture", "docs/releases/v0.1.0"]) {
      await page.goto(folder + address);
      await expect(mainMenu(page).getByRole("link", { name: label, exact: true })).toBeVisible();
      const about = await page.getByRole("contentinfo").innerText();
      expect(about).toContain(release);
      expect(about.includes(changes[1])).toBe(hasChanged);
    }
    await mainMenu(page).getByRole("link", { name: label, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/${folder}docs/releases/${release}/?$`));
  });
}

test("F15-7: only a change of the software since the release is unreleased", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "zri-version-"));
  const run = (...options) =>
    execFileSync("git", ["-c", "user.name=test", "-c", "user.email=test@example.com", ...options], { cwd: root, stdio: "pipe" });
  const change = (file) => {
    fs.mkdirSync(path.dirname(path.join(root, file)), { recursive: true });
    fs.appendFileSync(path.join(root, file), "x");
    run("add", ".");
    run("commit", "-m", file);
  };
  try {
    run("init");
    change("host/a.py");
    expect(() => version(root)).toThrow("git fetch --tags");
    change("docs/releases/v1.0.0.md");
    run("tag", "v1.0.0");
    expect(version(root)).toEqual({ release: "v1.0.0", hasChanged: false });
    change("docs/host.md");
    expect(version(root)).toEqual({ release: "v1.0.0", hasChanged: false });
    change("web/src/App.tsx");
    expect(version(root)).toEqual({ release: "v1.0.0", hasChanged: true });
    change("docs/releases/v1.9.0.md");
    run("tag", "v1.9.0");
    expect(version(root)).toEqual({ release: "v1.9.0", hasChanged: false });
    // The tests failed after this tag, so its notes went to the next version.
    change("host/a.py");
    change("docs/releases/v1.10.0.md");
    run("tag", "v1.10.0");
    run("mv", "docs/releases/v1.10.0.md", "docs/releases/v1.10.1.md");
    run("commit", "-m", "rename");
    expect(version(root)).toEqual({ release: "v1.9.0", hasChanged: true });
    run("tag", "v1.10.1");
    expect(version(root)).toEqual({ release: "v1.10.1", hasChanged: false });
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("F15-6: a document in one language names it, whatever language is around it", async ({ page }) => {
  for (const [address, language] of [["docs/architecture", "ja"], ["ja/docs/releases/", "en"], ["ja/web/", "en"]]) {
    await page.goto(address);
    await expect(page.locator("html")).toHaveAttribute("lang", address.startsWith("ja/") ? "ja" : "en");
    expect(await page.locator("article").evaluate((article) => article.closest("[lang]").lang)).toBe(language);
  }
});

test("F15-3: links to the other language lead to a page and a heading that exist", async () => {
  const build = path.join(__dirname, "../build");
  const base = "/runtime-inspector-for-zephyr/";
  const links = new Set();
  for (const file of fs.readdirSync(build, { recursive: true }).filter((file) => file.endsWith("index.html"))) {
    const html = fs.readFileSync(path.join(build, file), "utf8");
    for (const [tag] of html.matchAll(/<a [^>]*hreflang=[^>]*>/gi)) links.add(/href="([^"]*)"/.exec(tag)[1]);
  }
  expect(links.size).toBeGreaterThan(20);
  for (const link of links) {
    const [address, heading] = decodeURI(link).split("#");
    expect(address.startsWith(base), link).toBe(true);
    const file = path.join(build, address.slice(base.length), "index.html");
    expect(fs.existsSync(file), link).toBe(true);
    if (heading) expect(fs.readFileSync(file, "utf8"), link).toContain(`id="${heading}"`);
  }
});

const WITH_DIAGRAMS = LANGUAGES.en.documents.filter((file) => read(file).includes("```mermaid"));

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

test("F15-3, F15-8: links to files that are not in the site lead to GitHub", async ({ page }) => {
  await page.goto("");
  const article = page.getByRole("article");
  await expect(article.getByRole("link", { name: "AGENTS.md" })).toHaveAttribute("href", `${REPOSITORY}/blob/main/AGENTS.md`);
  await expect(article.getByRole("link", { name: "feature specifications" })).toHaveAttribute("href", `${REPOSITORY}/tree/main/docs/features`);
  await expect(article.getByRole("link", { name: "requirements" })).toHaveAttribute("href", `${REPOSITORY}/blob/main/docs/requirements.md`);
  await expect(article.getByRole("link", { name: "architecture" })).toHaveAttribute("href", /\/docs\/architecture$/);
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
      const build = spawn(process.execPath, ["node_modules/@docusaurus/core/bin/docusaurus.mjs", "build"], {
        cwd: path.join(copy, "site"),
        env: { ...process.env, GIT_DIR: git("rev-parse", "--absolute-git-dir") }, // for the version
      });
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
