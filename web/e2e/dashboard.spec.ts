// The built dashboard in a real browser, with zri serve and a stand-in for the Target.

import { readFile } from "node:fs/promises";
import type { Page } from "@playwright/test";
import places from "../src/pictures/places.json" with { type: "json" };
import { expect, test } from "./backend.ts";

const row = (page: Page, name: string) => page.getByRole("row").filter({ has: page.getByText(name, { exact: true }) });

async function choose(page: Page, address: string) {
  const change = page.getByRole("button", { name: "Change target" });
  if (await change.isVisible()) await change.click();
  await page.getByLabel("Address of the target").fill(address);
  await page.getByRole("button", { name: "Connect" }).click();
}

test("F09-1, F09-4: values are updated without a click", async ({ page, backend }) => {
  await page.goto(backend.url);
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByText(/Firmware 0\.1\.0 on qemu_x86/)).toBeVisible();
  await expect(page.getByText(/do not represent the performance of real hardware/)).toBeVisible();
  await expect(page.getByText(/worker has used 90\.0% of its stack/)).toBeVisible();

  const load = page.locator("figcaption strong");
  await expect(load).toHaveText(/%$/);
  const before = await load.textContent();
  await expect(load).not.toHaveText(before!);

  await page.getByRole("link", { name: "Threads" }).click();
  await expect(row(page, "worker")).toContainText("Stack low");
  await expect(row(page, "<b>odd</b>")).toContainText("not measured");
});

test("F09-7: any value can be followed", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/metrics`);
  await expect(row(page, "demo_heap")).toContainText("200 B");
  await expect(page.getByRole("region", { name: "Network" })).toContainText("CONFIG_NET_STATISTICS=y");

  await page.getByRole("button", { name: "sensor: reads" }).click();
  const trend = page.getByRole("region", { name: "Trend" });
  await expect(trend.locator("figcaption").nth(1)).toContainText("+2");
  await trend.getByRole("img").first().hover();
  await expect(trend.getByRole("status")).toContainText(/\d+ \d\d:\d\d:\d\d/);
  await trend.getByText("Show as a table").first().click();
  await expect(trend.getByRole("row")).not.toHaveCount(0);
});

test("F09-2: a boot is saved and compared with that of the running firmware", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/boot`);
  await expect(row(page, "spi_init (spi@40008000)")).toContainText("5.000 msspi_init (spi@40008000)Failed (-5)");
  const saving = page.waitForEvent("download");
  await page.getByRole("button", { name: "Save this result" }).click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toMatch(/^boot-0\.1\.0-.*\.json$/);

  // A firmware from before, in which this step was faster.
  const old = JSON.parse(await readFile(await saved.path(), "utf8"));
  old.steps[3].end = old.steps[3].start + 12_000; // 1 ms
  const file = { name: "old.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(old)) };
  await page.getByLabel("Old result").setInputFiles(file);
  await page.getByRole("button", { name: "Compare" }).click();
  const comparison = page.getByRole("region", { name: "Compare" });
  await expect(comparison.getByRole("status")).toHaveText("Slower: spi_init (spi@40008000)");
  await expect(comparison.getByRole("row").nth(1)).toContainText("1.000 ms5.000 ms+4.000 ms (+400%)Slower");

  await comparison.getByLabel(/Allow a time/).fill("500");
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(comparison.getByRole("status")).toHaveText("Nothing got slower by more than allowed.");
});

test("F18-9: two results of zri usage are compared", async ({ page, backend }) => {
  const usage = (used: number, heaps: object | null) => ({
    format: 2,
    time: "2026-12-27T00:00:00+00:00",
    fw: "0.1.0",
    board: "qemu_x86",
    zephyr: "4.5.1",
    start_ms: 5000,
    end_ms: 15000,
    threads: { cycles: 1000, lost: 0, items: [{ name: "work", cycles: 100, stack: 1000, used }] },
    heaps,
  });
  const choose = (label: string, result: object) =>
    page
      .getByLabel(label)
      .setInputFiles({ name: "usage.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(result)) });
  const heaps = { full: false, items: [{ name: "demo_heap", most_used: 100, size: 4000 }] };
  const comparison = page.getByRole("region", { name: "Compare" });
  const compare = () => comparison.getByRole("button", { name: "Compare" }).click();

  await page.goto(`${backend.url}#/boot`);
  await expect(comparison.getByLabel(/Compare it with the running firmware/)).toBeChecked();
  await choose("Old result", usage(400, heaps));
  await choose("New result", usage(700, heaps));
  await compare();
  await expect(comparison.getByRole("status")).toHaveText("Uses more: stack of work");
  await expect(comparison.getByRole("row", { name: /work.*400/ })).toContainText("400 B700 B+300 BMore");

  await comparison.getByLabel("Allowed bytes").fill("300");
  await compare();
  await expect(comparison.getByRole("status")).toHaveText("Nothing uses more than allowed.");

  await choose("New result", usage(400, null));
  await compare();
  await expect(comparison.getByRole("status")).toContainText("the new result has no heaps");
});

test("F09-6: a trace is recorded and saved", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/trace`);
  await page.getByLabel(/Record for/).fill("3000");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("Recording a trace")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start" })).toBeDisabled();
  await expect(page.getByText("Disconnected")).toBeHidden();

  await expect(page.getByText("2 events in 3,000 ms")).toBeVisible();
  await expect(page.getByText(/7 later events were not recorded/)).toBeVisible();
  const saving = page.waitForEvent("download");
  await page.getByRole("link", { name: "Save trace.json" }).click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toBe("trace.json");
  expect(await readFile(await saved.path(), "utf8")).toBe("2 events for Perfetto");
  await expect(page.getByRole("button", { name: "Start" })).toBeEnabled();
});

test("F10-6: an old run can be looked at", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/history`);
  const runs = page.getByRole("region", { name: "Runs" });
  await expect(runs.getByRole("row")).toHaveCount(3); // with the heading
  await expect(runs.getByRole("row").nth(1)).toContainText("goes on");
  await runs.getByRole("row", { name: /0\.0\.9/ }).getByRole("button").click();

  const run = page.getByRole("region", { name: "Run", exact: true });
  await expect(run).toContainText("Firmware 0.0.9 on frdm_mcxn947");
  await expect(run.getByRole("row", { name: /There was no connection/ })).toContainText("1 h");
  const summary = run.locator("figcaption strong").first();
  await expect(summary).toHaveText("10.0% to 97.0%"); // one high value in a whole day
  await expect(run.getByTestId("line")).toHaveAttribute("d", /^M[^M]+M[^M]+$/); // one hole

  await run.getByRole("button", { name: "Last hour" }).click();
  await expect(summary).toHaveText("10.0% to 14.0%");
  await run.getByRole("button", { name: "Whole run" }).click();
  await expect(summary).toHaveText("10.0% to 97.0%");

  // The high value is five hours after the start. Zoom in from two hours to four hours.
  const chart = run.getByRole("img");
  const { x, y, width } = (await chart.boundingBox())!;
  const place = (hours: number) => x + 56 + ((width - 68) * hours) / 24;
  await page.mouse.move(place(2), y + 80);
  await page.mouse.down();
  await page.mouse.move(place(4), y + 90, { steps: 4 });
  await page.mouse.up();
  await expect(summary).toHaveText("10.0% to 14.0%");
  await expect(run.getByLabel("From")).not.toHaveValue("");

  await run.getByRole("combobox").selectOption({ label: "sensor: reads" });
  await expect(run.locator("figcaption").nth(1)).toContainText("+3");
  // The same value of the running firmware, although its address differs.
  await runs.getByRole("row", { name: /goes on/ }).getByRole("button").click();
  await expect(run).toContainText("Firmware 0.1.0 on qemu_x86");
  await expect(run.locator("figcaption").nth(1)).toContainText("+2");
});

test("F09-9: a page from before asks to be loaded again when zri serve is another version", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/metrics`);
  await expect(row(page, "demo_heap")).toBeVisible();

  await page.route("**/api/**", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), format: 2 } });
  });
  await expect(page.getByRole("alert")).toContainText("zri serve is now another version. Reload this page.");
  await expect(page.getByText("demo_heap")).toHaveCount(0);

  // The page that comes now is of the same version again.
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.evaluate(() => Object.assign(window, { isOld: true }));
  await page.getByRole("button", { name: "Reload" }).click();
  await expect(row(page, "demo_heap")).toBeVisible();
  expect(await page.evaluate(() => "isOld" in window)).toBe(false);
});

test("F11-3, F11-4: what to check when the target or the ELF file is not right", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/boot`);
  await expect(row(page, "spi_init (spi@40008000)")).toBeVisible();

  await backend.tell("stop");
  await expect(page.getByText(/refused the connection to port \d+\. Check that the firmware is running/)).toBeVisible();

  await backend.tell("rebuild");
  await backend.tell("start");
  await expect(row(page, "0x2301 (spi@40008000)")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save this result" })).toBeDisabled();
  await expect(page.getByLabel("Compare it with the running firmware")).toBeDisabled();
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByText(/Names are not shown.*from another build than the running firmware/)).toBeVisible();
});

test.describe("without a target", () => {
  test.use({ mode: "no-target" });

  test("F11-1: the history and saved results can be looked at, and a target chosen", async ({ page, backend }) => {
    await page.goto(`${backend.url}#/history`);
    await expect(page.getByText("No target", { exact: true })).toBeVisible();
    const run = page.getByRole("region", { name: "Run", exact: true });
    await expect(run).toContainText("Firmware 0.0.9 on frdm_mcxn947");
    await expect(run.locator("figcaption strong").first()).toHaveText("10.0% to 97.0%");

    await page.getByRole("link", { name: "Boot" }).click();
    const step = { level: "POST_KERNEL", function: "spi_init", device: null, start: 0, end: 12_000, result: 0 };
    const saved = { format: 1, time: "2026-12-26T00:00:00+00:00", fw: "1.0.0", board: "demo", zephyr: "4.5.1", hz: 12_000_000, lost: 0, main: 120_000, ready: 240_000, steps: [step] }; // prettier-ignore
    const file = (name: string, content: object) => ({
      name,
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(content)),
    });
    await page.getByLabel("Old result").setInputFiles(file("old.json", saved));
    await page
      .getByLabel("New result")
      .setInputFiles(file("new.json", { ...saved, fw: "1.1.0", steps: [{ ...step, end: 60_000 }] }));
    await page.getByRole("button", { name: "Compare" }).click();
    await expect(page.getByRole("region", { name: "Compare" }).getByRole("status")).toHaveText("Slower: spi_init");

    await choose(page, backend.target);
    await expect(page.getByText("Connected")).toBeVisible();
    await expect(row(page, "spi_init (spi@40008000)")).toBeVisible();
  });
});

test("F11-2: nothing of the target before remains", async ({ page, backend }) => {
  await page.goto(backend.url);
  const target = page.getByRole("region", { name: "Target" });
  await expect(target).toContainText(`Firmware 0.1.0 on qemu_x86, Zephyr 4.5.1 at ${backend.target}`);
  const line = page.getByTestId("line");
  await expect(line).toHaveAttribute("d", /^M[^ML]+(L[^ML]+){3,}$/);
  const points = async () => (await line.getAttribute("d"))!.split("L").length;
  const before = await points();

  await choose(page, backend.other);
  await expect(target).toContainText(`Firmware 0.2.0 on qemu_x86, Zephyr 4.5.1 at ${backend.other}`);
  await expect(page.getByLabel("Address of the target")).toBeHidden();
  await expect(page.getByText(/^other_worker has used 90\.0%/)).toBeVisible();
  await expect(page.getByText(/^worker has used/)).toBeHidden();
  await expect(line).toBeVisible();
  expect(await points()).toBeLessThan(before);
  await expect(page.getByText(/The target has started again/)).toBeHidden();

  await page.getByRole("link", { name: "History" }).click();
  const runs = page.getByRole("region", { name: "Runs" }).getByRole("row");
  await expect(runs).toHaveCount(4); // with the heading and the old run
  await expect(runs.nth(1)).toContainText("goes on");
  await expect(runs.nth(1)).toContainText(backend.other);
  await expect(runs.nth(2)).not.toContainText("goes on");
  await expect(runs.nth(2)).toContainText(backend.target);
});

test("F11-6: the target is changed while a trace is recorded", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/trace`);
  await page.getByLabel(/Record for/).fill("20000");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("Recording a trace")).toBeVisible();

  await choose(page, backend.other);
  await expect(page.getByText(/The last recording failed: another target was chosen/)).toBeVisible();
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start" })).toBeEnabled();
  await page.getByRole("link", { name: "Threads" }).click();
  await expect(row(page, "other_worker")).toBeVisible();
});

test("F09-3: a target that stops and starts again", async ({ page, backend }) => {
  await page.goto(backend.url);
  const line = page.getByTestId("line");
  // One segment: a move, a point, and at least two lines.
  await expect(line).toHaveAttribute("d", /^M[^ML]+(L[^ML]+){3,}$/);

  await backend.tell("stop");
  await expect(page.getByText("Disconnected")).toBeVisible();
  await expect(page.getByText(/The values below are from \d\d:\d\d:\d\d/)).toBeVisible();

  await backend.tell("start");
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByText(/The values below are from/)).toBeHidden();
  await expect(page.getByText(/The target has started again once/)).toBeVisible();
  await expect(line).toHaveAttribute("d", /^M[^M]+M[^M]+$/);
});

test("F21-3, F21-10: each screen leads to its part of the help, which needs no network", async ({ page, backend, context }) => {
  await page.goto(`${backend.url}#/trace`);
  await page.getByRole("link", { name: "How to read this screen" }).click();
  await expect(page.locator("#help-trace")).toBeInViewport();
  await expect(page.locator("#help-overview")).not.toBeInViewport();

  await context.setOffline(true);
  await page.getByRole("navigation", { name: "Screens" }).getByRole("link", { name: "Boot" }).click();
  await expect(page.locator("#help-boot")).toBeInViewport();
  await page.getByRole("link", { name: "Help", exact: true }).click();
  await expect(page.getByRole("heading", { name: "How to read the screens" })).toBeInViewport();
});

test("F09-10, F09-11: the menu stays while a page scrolls, and leads to the top of the next one", async ({ page, backend }) => {
  const menu = page.getByRole("navigation").first();
  const scrolled = () => page.evaluate(() => window.scrollY);
  for (const [width, height] of [[1280, 600], [768, 600], [375, 667], [667, 375]] as const) {
    const where = `${width} x ${height}`;
    await page.setViewportSize({ width, height });
    await page.goto(`${backend.url}#/help`);
    await page.getByRole("navigation", { name: "Screens" }).getByRole("link", { name: "Trace" }).click();
    await expect.poll(scrolled, where).toBeGreaterThan(1000);

    // The menu is there as a whole, nothing lies over it, and most of the window is left for the page.
    const box = (await menu.boundingBox())!;
    expect(box.y, where).toBeGreaterThanOrEqual(0);
    const covered = await page.locator("header").evaluate((header) => header.getBoundingClientRect().bottom);
    expect(covered, where).toBeLessThan(height * 0.15);
    // The part of the help that was asked for begins below it.
    expect((await page.locator("#help-trace").boundingBox())!.y, where).toBeGreaterThanOrEqual(covered);

    const link = menu.getByRole("link", { name: "Metrics" });
    const isOnTop = (element: Element) => {
      const { left, top, width, height } = element.getBoundingClientRect();
      return document.elementFromPoint(left + width / 2, top + height / 2) === element;
    };
    expect(await link.evaluate(isOnTop), where).toBe(true);
    await link.click();
    await expect(page.locator("#help")).toHaveCount(0); // It has a heading of this name, too.
    await expect(page.getByRole("heading", { name: "CPU load" })).toBeVisible();
    expect(await scrolled(), where).toBe(0);
    await expect(page.getByRole("heading", { level: 1 })).toBeInViewport({ ratio: 1 });
  }
});

test("F21-10, F21-12, F21-15: the pictures of the help fit on a phone and on a wide screen, also without a network", async ({ page, backend, context }) => {
  await page.goto(`${backend.url}#/help`);
  const pictures = page.locator(".help img");
  const marks = Object.values(places).map(({ en }) => en.marks as Record<string, number[]>);
  await expect(pictures).toHaveCount(6);
  const areLoaded = () => pictures.evaluateAll((all: HTMLImageElement[]) => all.every((picture) => picture.complete && picture.naturalWidth > 0));
  await expect.poll(areLoaded).toBe(true);
  await context.setOffline(true);

  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${width} px`).toBeLessThanOrEqual(width);
    for (const [index, picture] of (await pictures.all()).entries()) {
      const box = (await picture.boundingBox())!;
      const natural = await picture.evaluate((element: HTMLImageElement) => element.naturalWidth / element.naturalHeight);
      expect(box.width / box.height).toBeCloseTo(natural, 1);
      expect(box.width).toBeGreaterThanOrEqual(600);
      const numbers = await picture.locator("xpath=..").locator(".mark").all();
      expect(numbers).toHaveLength(Object.keys(marks[index]!).length);
      const words = page.locator(".help section").nth(index + 1).locator("dt:has(.mark)");
      for (const [order, number] of numbers.entries()) {
        // Its right edge is where the word begins in the picture, and its middle is that of the word.
        const { x, y, width: size, height } = (await number.boundingBox())!;
        const word = (await words.nth(order).textContent())!.replace(/^\d+/, "");
        const [left, middle] = marks[index]![word]!;
        expect(Math.abs(x + size - (box.x + (left! / 100) * box.width)), word).toBeLessThan(1);
        expect(Math.abs(y + height / 2 - (box.y + (middle! / 100) * box.height)), word).toBeLessThan(1);
        expect(x, word).toBeGreaterThanOrEqual(box.x);
      }
    }
  }
});

test("F22-1, F22-5, F22-7, F22-8: the explanations of the metrics", async ({ page, backend }) => {
  await page.goto(`${backend.url}#/metrics`);
  const tooltip = page.getByRole("tooltip");
  await page.getByRole("heading", { name: "CPU load" }).hover();
  await expect(tooltip).toContainText("Watch out");
  // It stays while the values are updated.
  const load = page.locator("figcaption strong");
  const before = await load.textContent();
  await expect(load).not.toHaveText(before!);
  await expect(tooltip).toBeVisible();
  await page.mouse.move(0, 0);
  await expect(tooltip).toHaveCount(0);

  await page.getByRole("button", { name: "About Heaps" }).focus();
  await expect(tooltip).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(tooltip).toHaveCount(0);

  await page.setViewportSize({ width: 320, height: 640 });
  for (const name of ["CPU load", "Heaps", "Memory slabs", "Statistics of the application and drivers", "Network"]) {
    await page.getByRole("button", { name: `About ${name}` }).focus();
    await tooltip.scrollIntoViewIfNeeded();
    const { x, width } = (await tooltip.boundingBox())!;
    expect(x).toBeGreaterThanOrEqual(0);
    expect(x + width).toBeLessThanOrEqual(320);
    // Nothing of its text is cut off, and nothing lies over it.
    expect(
      await tooltip.evaluate((element) => {
        const box = element.getBoundingClientRect();
        const onTop = document.elementFromPoint(box.left + box.width / 2, box.top + 4);
        return element.scrollWidth <= element.clientWidth && element.contains(onTop);
      }),
    ).toBe(true);
  }
});

/** The words of the page that are cut in two, the number of lines of the menu, and the width of the whole page. */
const layout = (page: Page) =>
  page.evaluate(() => {
    const cut: string[] = [];
    for (const cell of document.querySelectorAll("thead th, tbody th")) {
      const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        for (const word of node.textContent!.matchAll(/\S+/g)) {
          const range = document.createRange();
          range.setStart(node, word.index);
          range.setEnd(node, word.index + word[0].length);
          if (new Set([...range.getClientRects()].map((box) => Math.round(box.top))).size > 1) cut.push(word[0]);
        }
      }
    }
    const links = [...document.querySelectorAll("nav a")];
    return {
      cut,
      menuLines: new Set(links.map((link) => Math.round(link.getBoundingClientRect().top))).size,
      width: document.documentElement.scrollWidth,
    };
  });

const expectToFit = async (page: Page, width: number, where: string) =>
  expect((await layout(page)).width, where).toBeLessThanOrEqual(width);

/** Give the names of the stand-in other ones in what the page receives. */
const rename = (page: Page, names: Record<string, string>) =>
  page.route("**/api/**", async (route) => {
    const response = await route.fetch();
    let body = await response.text();
    for (const [from, to] of Object.entries(names)) body = body.replaceAll(from, to);
    await route.fulfill({ response, body });
  });

interface Resizes {
  holdResizes: () => void;
  releaseResizes: () => void;
}

/** Let the test keep back what ResizeObserver tells the page, as if it had not arrived yet. */
const controlResizes = (page: Page, isHeldAtFirst: boolean) =>
  page.addInitScript((isHeldAtFirst) => {
    let isHeld = isHeldAtFirst;
    const held: (() => void)[] = [];
    window.ResizeObserver = class extends window.ResizeObserver {
      constructor(callback: ResizeObserverCallback) {
        super((entries, observer) => {
          const deliver = () => callback(entries, observer);
          if (isHeld) held.push(deliver);
          else deliver();
        });
      }
    };
    const resizes: Resizes = {
      holdResizes: () => (isHeld = true),
      releaseResizes: () => {
        isHeld = false;
        for (const deliver of held.splice(0)) deliver();
      },
    };
    Object.assign(window, resizes);
  }, isHeldAtFirst);

const releaseResizes = (page: Page) => page.evaluate(() => (window as unknown as Resizes).releaseResizes());

/** Whether each chart is as wide as its card. */
const chartsFit = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll(".plot")].every(
      (plot) => Math.abs(plot.querySelector("svg")!.width.baseVal.value - plot.getBoundingClientRect().width) < 0.5,
    ),
  );

for (const width of [320, 390]) {
  test(`F09: a chart does not make the page wider before its new width is known, opened at ${width} px`, async ({ page, backend }) => {
    await controlResizes(page, true);
    await page.setViewportSize({ width, height: 844 });
    const metrics = page.getByRole("region", { name: "Trend" }); // only that screen has it
    for (const [path, part] of [["", page.locator("main")], ["metrics", metrics]] as const) {
      await page.goto(`${backend.url}#/${path}`);
      const chart = part.locator(".plot svg").first();
      await expect(chart).toBeVisible();
      await expect(chart).toHaveAttribute("width", "640"); // the width before it is measured
      await expectToFit(page, width, `${path} at ${width}`);
    }
    await releaseResizes(page);
    await expect.poll(() => chartsFit(page)).toBe(true);
  });

  test(`F09: a chart does not make the page wider before its new width is known, narrowed to ${width} px`, async ({ page, backend }) => {
    await controlResizes(page, false);
    await page.goto(`${backend.url}#/metrics`);
    const chart = page.locator(".plot svg").first();
    const tooltip = page.locator(".plot").first().getByRole("status");
    // A chosen point has a tooltip, which is placed by the width too.
    await expect(page.getByTestId("line").first()).toHaveAttribute("d", /L/);
    await chart.focus();
    await page.keyboard.press("ArrowLeft");
    await expect(tooltip).toBeVisible();
    await expect.poll(() => chartsFit(page)).toBe(true);

    await page.evaluate(() => (window as unknown as Resizes).holdResizes());
    const before = await chart.getAttribute("width");
    await page.setViewportSize({ width, height: 844 });
    await expectToFit(page, width, `narrowed to ${width}`);
    await expect(chart).toHaveAttribute("width", before!); // the page has not heard of the new width

    await releaseResizes(page);
    await expect.poll(() => chartsFit(page)).toBe(true);
    // The tooltip is at its point again.
    const off = await page.locator(".plot").first().evaluate((plot) => {
      const tip = plot.querySelector<HTMLElement>(".tooltip")!;
      const margin = parseFloat(getComputedStyle(tip).marginLeft);
      return Math.abs(tip.offsetLeft - margin - plot.querySelector("circle")!.cx.baseVal.value);
    });
    expect(off).toBeLessThanOrEqual(1);
  });
}

for (const locale of ["en-US", "ja-JP"]) {
  test.describe(`on a narrow screen, ${locale}`, () => {
    test.use({ locale, viewport: { width: 390, height: 844 } });

    test("F09: short names and the menu stay on their lines", async ({ page, backend }) => {
      await rename(page, { demo_heap: "_system_heap", spi_init: "loapic_init" });
      for (const width of [320, 390, 768]) {
        await page.setViewportSize({ width, height: 844 });
        for (const [path, name] of [["", "_system_heap"], ["metrics", "0x2000"], ["threads", "worker"], ["boot", "loapic_init"]]) {
          await page.goto(`${backend.url}#/${path}`);
          await expect(page.getByRole("rowheader", { name: new RegExp(name!) }).first()).toBeVisible();
          await expectToFit(page, width, `${path} at ${width}`);
          const { cut, menuLines } = await layout(page);
          expect(cut, `${path} at ${width}`).toEqual([]);
          // All seven items fit in one line at 768 px, and in few lines below.
          expect(menuLines).toBeLessThanOrEqual(width === 768 ? 1 : width === 390 ? 2 : 3);
        }
      }
    });

    test("F09: a long name does not make the whole page wider", async ({ page, backend }) => {
      const long = (name: string) => `${name}_of_a_very_long_name_that_does_not_fit_on_a_narrow_screen`;
      await rename(page, { demo_heap: long("heap"), worker: long("thread"), spi_init: long("init") });
      for (const width of [320, 390]) {
        await page.setViewportSize({ width, height: 844 });
        for (const [path, name] of [["", "thread"], ["metrics", "heap"], ["threads", "thread"], ["boot", "init"]]) {
          await page.goto(`${backend.url}#/${path}`);
          await expect(page.getByText(new RegExp(long(name!))).first()).toBeVisible();
          await expectToFit(page, width, `${path} at ${width}`);
        }
      }
    });
  });
}

test.describe("with a touch screen", () => {
  test.use({ hasTouch: true });

  test("F22-6: the mark is pressed to show an explanation", async ({ page, backend }) => {
    await page.goto(`${backend.url}#/metrics`);
    const mark = page.getByRole("button", { name: "About Memory slabs" });
    const tooltip = page.getByRole("tooltip");
    await mark.tap();
    await expect(tooltip).toBeVisible();
    await tooltip.tap();
    await expect(tooltip).toBeVisible();
    await mark.tap();
    await expect(tooltip).toHaveCount(0);
    await mark.tap();
    await page.getByRole("heading", { name: "Network" }).tap();
    await expect(tooltip).toHaveCount(0);
  });
});
