// F16-2: the items of docs/e2e.md that use the demo leak.

import { expect, go, row, test } from "./bench.ts";

const SECONDS = 80;
const WARNING_MS = 60_000; // after that. The warning about the heap comes when it has fallen for 100 s.

test("E2E-03: memory that does not come back", async ({ page, bench }) => {
  const { elf, port } = await bench.start("leak");
  const history = ["--history", await bench.path("leak.sqlite")];
  await page.goto(`${await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf, ...history)}#/metrics`);
  const used = async () => Number(/\(([\d.]+)%\)/.exec(await row(page, "messages_heap").innerText())?.[1]);
  await expect(row(page, "messages_heap")).toBeVisible();
  const shares: number[] = [];
  for (let second = 0; second < SECONDS; second += 5) {
    shares.push(await used());
    await page.waitForTimeout(5000);
  }
  expect(shares).toEqual(shares.toSorted((a, b) => a - b));
  expect(shares.at(-1)! - shares[0]!, shares.join(" ")).toBeGreaterThan(20);

  await go(page, "Overview");
  await expect(page.getByRole("region", { name: "Warnings" })).toContainText(/reader_thread has used \d+\.\d% of its stack/);
  await expect(page.getByRole("region", { name: "Warnings" })).toContainText(
    /messages_heap is running out: .* it will be used up in (less than a minute|about \d+ minutes?)\./,
    { timeout: WARNING_MS },
  );
  await go(page, "Metrics");
  await expect(row(page, "messages_heap")).toContainText(/Full in|Nearly used up/);
  await go(page, "History");
  const past = page.getByRole("table").filter({ hasText: "Falling since" });
  await expect(past.getByRole("row", { name: /messages_heap/ })).toContainText("goes on");
  await expect(past.getByRole("row")).toHaveCount(2); // with the heading
});

test("E2E-20: what uses more than before", async ({ page, bench }) => {
  const save = async (name: "leak_fixed" | "leak") => {
    const { elf, port } = await bench.start(name);
    const file = await bench.path(`${name}.json`);
    // As in docs/host.md. After 20 s, the stack has not grown by more than what is allowed.
    const options = ["--from", "10", "--seconds", "30", "--elf", elf, "--save", file];
    const { code, err } = await bench.zri("usage", "127.0.0.1", "--port", String(port), ...options);
    expect(code, err).toBe(0);
    await bench.stop(name);
    return file;
  };
  const old = await save("leak_fixed");
  const now = await save("leak");

  const { code, out } = await bench.zri("compare", old, now);
  expect(code, out).toBe(3);
  // On a busy computer, the CPU use can seem higher too.
  const verdict = /[Uu](ses|SES) (more|MORE).*: .*stack of reader_thread.*messages_heap/;
  expect(out).toMatch(verdict);

  await page.goto(`${await bench.serve()}#/boot`);
  for (const [label, name] of [["Old result", "leak_fixed"], ["New result", "leak"]] as const) {
    const buffer = Buffer.from(await bench.read(`${name}.json`));
    await page.getByLabel(label).setInputFiles({ name: `${name}.json`, mimeType: "application/json", buffer });
  }
  await page.getByRole("heading", { name: "What uses more?" }).waitFor();
  await page.getByRole("button", { name: "Compare" }).click();
  const comparison = page.getByRole("region", { name: "Compare" });
  await expect(comparison.getByRole("status")).toHaveText(verdict);
  await expect(comparison.getByRole("row", { name: /messages_heap/ })).toContainText("More");
});

test("E2E-21: the page and its help in Japanese", async ({ page, bench }) => {
  const { elf, port } = await bench.start("leak");
  await page.goto(await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf));
  await expect(page.getByText("Connected")).toBeVisible();
  await page.getByRole("button", { name: "日本語" }).click();
  await expect(page.getByText("接続中")).toBeVisible();

  // Not only the first screen, and the names of the firmware stay.
  await go(page, "メトリクス");
  await expect(row(page, "messages_heap")).toContainText(/\d/);
  await page.reload();
  const heading = page.getByRole("heading", { name: "ヒープ", exact: true });
  await heading.hover();
  await expect(page.getByRole("tooltip")).toContainText("返し忘れ");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);

  await page.getByRole("link", { name: "この画面の見方" }).click();
  await expect(page.locator("#help-metrics")).toBeInViewport();
  await expect(page.locator("#help-metrics")).toContainText("CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION");
  // The archive has the pictures too.
  const pictures = page.locator(".help img");
  await expect(pictures).toHaveCount(6);
  const areLoaded = () => pictures.evaluateAll((all: HTMLImageElement[]) => all.every((picture) => picture.complete && picture.naturalWidth > 0));
  await expect.poll(areLoaded).toBe(true);

  await go(page, "概要");
  await expect(page.getByRole("region", { name: "警告" })).toContainText(
    /reader_threadは、スタックの\d+\.\d%を使いました/,
    { timeout: SECONDS * 1000 }, // the stack fills up while the firmware runs
  );
  await go(page, "スレッド");
  await expect(row(page, "reader_thread")).toContainText("スタック残りわずか");

  await page.getByRole("button", { name: "English" }).click();
  await expect(row(page, "reader_thread")).toContainText("Stack low");
});
