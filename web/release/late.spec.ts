// F16-2: the item of docs/e2e.md that uses the demo late.

import { readFile } from "node:fs/promises";
import { expect, test } from "./bench.ts";

test("E2E-04: why a thread runs late", async ({ page, bench }) => {
  const { elf, port } = await bench.start("late");
  const zephyr = ["--zephyr", await bench.workspace()];
  const address = ["127.0.0.1", "--port", String(port)];
  await page.goto(`${await bench.serve(...address, "--elf", elf, ...zephyr)}#/trace`);
  await expect(page.getByText("Connected")).toBeVisible();
  await page.getByLabel(/Record for/).fill("300");
  await page.getByRole("button", { name: "Start" }).click();
  const saving = page.waitForEvent("download");
  await page.getByRole("link", { name: "Save trace.json" }).click();
  const saved = await readFile(await (await saving).path(), "utf8");
  JSON.parse(saved);
  for (const name of ["save_thread", "control_thread"]) expect(saved).toContain(name);
  await bench.endServe();

  const folder = await bench.path("late-trace");
  expect(await bench.zri("trace", ...address, "--ms", "300", "--save", folder, ...zephyr)).toMatchObject({ code: 0, err: "" });
  const { code, out } = await bench.zri("intervals", folder, "control_thread", ...zephyr);
  expect(code).toBe(0);
  const [, waited] = /waited ([\d.]+) ms for the CPU/.exec(out)!;
  const [, ran] = /([\d.]+) ms +save_thread/.exec(out)!;
  expect(Number(waited), out).toBeGreaterThan(14);
  expect(Number(ran), out).toBeGreaterThan(14);
});
