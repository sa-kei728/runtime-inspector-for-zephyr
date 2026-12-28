// Takes the pictures of the documents and of the help from a running zri serve. README.md in this folder says how.

import { spawnSync } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { en, ja } from "./src/messages.ts";

const SERVER = "http://127.0.0.1:8243/";
const DEMO_VALUE = "pipeline: sent_bytes";
const PERSONAL = /\/home\/|\/Users\/|\\Users\\/; // folders with the name of a user
const WAIT_MS = 62_000; // so that the lines show more than one round of the demo
const MARGIN = 8; // around the part of a screen that the help shows

const card = (number) => (page) => page.locator(".card").nth(number);
const lastCard = (page) => page.locator(".card").last();
const showDemoValue = async (page, t) => {
  await page.getByRole("combobox").selectOption({ label: DEMO_VALUE });
  await page.getByRole("button", { name: t.history.latest }).click();
  await page.waitForTimeout(1000);
};

const DOCUMENTS = [
  { name: "overview", path: "#/", ready: "Busiest threads" },
  { name: "threads", path: "#/threads", ready: "zri_agent" },
  { name: "boot", path: "#/boot", ready: "Boot of the running firmware", prepare: (page) => page.getByLabel("Slowest first").check() },
  { name: "history", path: "#/history", ready: "Runs of the target", finish: showDemoValue },
];
// from, to: the first and the last thing on the screen that the picture shows
const HELP = [
  { name: "overview", path: "#/", from: (page) => page.locator("header"), to: lastCard },
  { name: "metrics", path: "#/metrics", from: card(1), to: card(4) },
  { name: "threads", path: "#/threads", from: card(0), to: card(0) },
  { name: "history", path: "#/history", from: card(0), to: lastCard, finish: showDemoValue },
  { name: "boot", path: "#/boot", from: card(0), to: card(0) },
  { name: "trace", path: "#/trace", from: card(0), to: card(0) },
];

/** Record once, before the wait: the target sends no values meanwhile, and the history then shows the gap. */
async function recordTrace(screens) {
  // Every page shows the same trace, so its length belongs in all of them.
  for (const { page } of screens) {
    const length = page.getByRole("spinbutton");
    await length.fill("100");
    await length.blur(); // The mark of the focus does not belong in a picture.
  }
  const [{ page, t }] = screens;
  await page.getByRole("button", { name: t.trace.start }).click();
  await page.getByRole("link", { name: t.trace.save }).waitFor();
}

const folderOf = (path) => fileURLToPath(new URL(path, import.meta.url));
const documents = folderOf("../docs/images/");
const pictures = folderOf("src/pictures/");

/** Open a screen. The colors are the light ones, also for readers who use the dark ones. */
async function open(browser, language, path, viewport) {
  const page = await browser.newPage({ colorScheme: "light", locale: language, viewport });
  await page.addInitScript((value) => localStorage.setItem("zri.language", value), language);
  await page.goto(SERVER + path);
  return page;
}

async function refuseFolders(page, name) {
  const personal = PERSONAL.exec(await page.locator("body").innerText());
  if (personal) throw new Error(`the ${name} screen shows a folder with a user name (${personal[0]})`);
}

/** The middle of the left edge of each of the words that the page shows, in the order of the words. */
const placesOf = (page, words) =>
  page.evaluate((wanted) => {
    const isShown = ({ width, height }) => width > 0 && height > 0;
    const boxOf = (node) => {
      const range = document.createRange();
      range.selectNodeContents(node);
      return range.getBoundingClientRect();
    };
    const texts = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) texts.push(walker.currentNode);
    const find = (word) => {
      const text = texts.find((node) => node.data.trim() === word && isShown(boxOf(node)));
      // A card can have a word as its name only. Its heading stands for it.
      return text ?? document.querySelector(`[aria-label="${CSS.escape(word)}"] h2`);
    };
    return wanted.flatMap((word) => {
      const node = find(word);
      if (!node) return [];
      const { left, top, height } = boxOf(node);
      return [{ word, x: left + window.scrollX, y: top + window.scrollY + height / 2 }];
    });
  }, words);

/** The picture as a WebP without any loss, which is half as large as a PNG. */
function toWebp(png) {
  const [command, ...options] = (process.env.ZRI_PYTHON ?? "python3").split(" ");
  // A relative path, as Python can be in WSL2.
  const { status, stdout, error } = spawnSync(command, [...options, "../scripts/to_webp.py"], {
    cwd: folderOf("."),
    input: png,
    stdio: ["pipe", "pipe", "inherit"],
  });
  if (error || status !== 0) throw new Error("scripts/to_webp.py failed", { cause: error });
  return stdout;
}

const share = (part, whole) => Number(((100 * part) / whole).toFixed(2));

/** Take the picture of one screen for the help, and return where its words are, in percent of its size. */
async function takeForHelp({ page, t, language, name, from, to }) {
  await page.evaluate(() => window.scrollTo(0, 0)); // A click scrolls, and a box is relative to the window.
  const [first, last] = [await from(page).boundingBox(), await to(page).boundingBox()];
  const area = {
    x: Math.max(0, Math.floor(Math.min(first.x, last.x)) - MARGIN),
    y: Math.max(0, Math.floor(first.y) - MARGIN),
  };
  area.width = Math.ceil(Math.max(first.x + first.width, last.x + last.width)) + MARGIN - area.x;
  area.width = Math.min(area.width, page.viewportSize().width - area.x);
  area.height = Math.ceil(last.y + last.height) + MARGIN - area.y;

  const words = t.help(t).screens[name].values.map(([word]) => word);
  const places = (await placesOf(page, words)).filter(({ y }) => y > area.y && y < area.y + area.height);
  const png = await page.screenshot({ clip: area, fullPage: true });
  await writeFile(`${pictures}${name}.${language}.webp`, toWebp(png));
  const without = words.filter((word) => !places.some((place) => place.word === word));
  console.log(`src/pictures/${name}.${language}.webp${without.length ? `, without a number: ${without.join(", ")}` : ""}`);
  const marks = places.map(({ word, x, y }) => [word, [share(x - area.x, area.width), share(y - area.y, area.height)]]);
  return { width: area.width, height: area.height, marks: Object.fromEntries(marks) };
}

// Chromium writes dates in its own language, not in that of the page.
const browsers = { en: await chromium.launch({ args: ["--lang=en-US"] }), ja: await chromium.launch({ args: ["--lang=ja"] }) };
try {
  await Promise.all([documents, pictures].map((folder) => mkdir(folder, { recursive: true })));
  const forDocuments = await Promise.all(
    DOCUMENTS.map(async (screen) => {
      // Low, as the picture is as high as the page, but not lower than the window.
      const page = await open(browsers.en, "en", screen.path, { width: 1100, height: 400 });
      await page.getByText(screen.ready, { exact: true }).first().waitFor();
      await screen.prepare?.(page);
      return { ...screen, page };
    }),
  );
  const forHelp = await Promise.all(
    HELP.flatMap((screen) =>
      Object.entries({ en, ja }).map(async ([language, t]) => {
        // As narrow as the tables allow, so that the words can be read when the picture is made smaller.
        const page = await open(browsers[language], language, screen.path, { width: 800, height: 400 });
        await page.locator(".card").first().waitFor();
        return { ...screen, page, language, t };
      }),
    ),
  );
  await recordTrace(forHelp.filter(({ name }) => name === "trace"));
  await new Promise((resolve) => setTimeout(resolve, WAIT_MS));

  for (const { name, page, finish } of forDocuments) {
    await finish?.(page, en);
    await refuseFolders(page, name);
    await page.screenshot({ path: `${documents}dashboard-${name}.png`, fullPage: true });
    console.log(`docs/images/dashboard-${name}.png`);
  }
  const places = {};
  for (const screen of forHelp) {
    await screen.finish?.(screen.page, screen.t);
    await refuseFolders(screen.page, screen.name);
    places[screen.name] ??= {};
    places[screen.name][screen.language] = await takeForHelp(screen);
  }
  await writeFile(`${pictures}places.json`, `${JSON.stringify(places, null, 2)}\n`);
} finally {
  await Promise.all(Object.values(browsers).map((browser) => browser.close()));
}
