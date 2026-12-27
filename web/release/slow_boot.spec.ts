// F16-2: the items of docs/e2e.md that use the demo slow_boot.

import { expect, row, test } from "./bench.ts";

test("E2E-05: which step of the boot got slower", async ({ page, bench }) => {
  const save = async (name: "slow_boot" | "slow_boot_all") => {
    const { elf, port } = await bench.start(name);
    const file = await bench.path(`${name}.json`);
    const { code, out } = await bench.zri("boot", "127.0.0.1", "--port", String(port), "--elf", elf, "--save", file);
    expect(code).toBe(0);
    expect(out).toContain("not measurable");
    return file;
  };
  const old = await save("slow_boot");
  await bench.stop("slow_boot");
  const now = await save("slow_boot_all");

  const { code, out } = await bench.zri("compare", old, now);
  expect(code, out).toBe(3);
  expect(out).toMatch(/check_storage/);

  const { elf, port } = await bench.build("slow_boot_all");
  await page.goto(`${await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf)}#/boot`);
  const buffer = Buffer.from(await bench.read("slow_boot.json"));
  await page.getByLabel("Old result").setInputFiles({ name: "old.json", mimeType: "application/json", buffer });
  await page.getByRole("button", { name: "Compare" }).click();
  // On a busy computer, another step can seem slower too.
  await expect(page.getByRole("region", { name: "Compare" }).getByRole("status")).toContainText(/^Slower: .*check_storage/);
});

test("E2E-09: the ELF file of another build", async ({ page, bench }) => {
  const { elf } = await bench.build("slow_boot");
  const { port } = await bench.start("slow_boot_all");
  const url = await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf);
  await page.goto(url);
  await expect(page.getByText(/Names are not shown.*from another build than the running firmware/)).toBeVisible();
  await page.goto(`${url}#/boot`);
  await expect(page.getByRole("row", { name: /0x[0-9a-f]+/ }).first()).toBeVisible();
  await expect(row(page, "check_storage")).toBeHidden();
});
