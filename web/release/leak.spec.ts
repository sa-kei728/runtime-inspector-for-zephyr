// F16-2: the item of docs/e2e.md that uses the demo leak.

import { expect, go, row, test } from "./bench.ts";

const SECONDS = 80;

test("E2E-03: memory that does not come back", async ({ page, bench }) => {
  const { elf, port } = await bench.start("leak");
  await page.goto(`${await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf)}#/metrics`);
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
});
