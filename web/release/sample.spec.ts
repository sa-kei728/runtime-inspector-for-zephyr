// F16-2: the item of docs/e2e.md that uses a sample of Zephyr as it is.

import { expect, go, row, test } from "./bench.ts";

test("E2E-10: an application without a change", async ({ page, bench }) => {
  const { elf, port } = await bench.start("hello_world");
  await page.goto(await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf));
  await expect(page.getByRole("region", { name: "Target" })).toContainText("Firmware unversioned on qemu_x86");
  await go(page, "Threads");
  await expect(row(page, "idle")).toContainText("%");
  await go(page, "Boot");
  await expect(row(page, "net_init")).toContainText(/\d ms/);
});
