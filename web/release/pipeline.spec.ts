// F16-2: the items of docs/e2e.md that use the demo pipeline. Nothing here stands in for a real part.

import { choose, expect, go, row, test } from "./bench.ts";

const LOOKS = 47; // one in a second. The demo needs 45 s for its three phases.

test("E2E-01: from the archive to the first values", async ({ page, bench }) => {
  const { port } = await bench.start("pipeline");
  await page.goto(await bench.serve());
  await expect(page.getByText("No target yet.")).toBeVisible();

  await choose(page, port);
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByRole("region", { name: "Target" })).toContainText(/Firmware 0\.1\.0 on qemu_x86, Zephyr 4\.5\.1/);
  await expect(page.getByText(/do not represent the performance of real hardware/)).toBeVisible();
  await expect(page.locator("figcaption strong")).toHaveText(/%$/);
  await expect(row(page, "process_thread")).toBeVisible();
});

test("E2E-02: the values follow the firmware", async ({ page, bench }) => {
  const { elf, port } = await bench.start("pipeline");
  await page.goto(`${await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf)}#/threads`);
  await expect(row(page, "measure_thread")).toContainText(/\d/);
  for (const name of ["process_thread", "send_thread"]) await expect(row(page, name)).toContainText("%");

  await go(page, "Metrics");
  const cell = async (name: string, place: number) =>
    Number((await row(page, name).getByRole("cell").nth(place).innerText()).replace(/[+,%]/g, ""));
  await expect(row(page, "results_heap")).toBeVisible();
  const looks: { phase: number; load: number; change: number }[] = [];
  for (let i = 0; i < LOOKS; i++) {
    looks.push({
      phase: await cell("pipeline: phase", 0),
      load: await cell("CPU 0", 0),
      change: await cell("pipeline: sent_bytes", 1),
    });
    await page.waitForTimeout(1000);
  }

  const middle = (phase: number, value: "load" | "change") => {
    // Not while the phase changes.
    const steady = looks.filter((look, i) => [looks[i - 1], look, looks[i + 1]].every((near) => near?.phase === phase));
    const values = steady.map((look) => look[value]).sort((a, b) => a - b);
    return values[Math.floor(values.length / 2)]!;
  };
  // On a busy computer the load is higher in every phase, but never above 100%, so the steps get smaller (D-057).
  for (const [value, factor] of [["load", 1], ["change", 1.4]] as const) {
    const [light, normal, heavy] = [middle(0, value), middle(1, value), middle(2, value)];
    expect(normal, `${value} ${light} ${normal} ${heavy}`).toBeGreaterThan(light * factor);
    expect(heavy, `${value} ${light} ${normal} ${heavy}`).toBeGreaterThan(normal * factor);
  }
});

test("E2E-06: the firmware starts again", async ({ page, bench }) => {
  const { elf, port } = await bench.start("pipeline");
  const history = await bench.path("again.sqlite");
  const address = ["127.0.0.1", "--port", String(port), "--elf", elf];
  await page.goto(await bench.serve(...address, "--history", history));
  await expect(page.getByText("Connected")).toBeVisible();
  await expect(page.getByTestId("line")).toHaveAttribute("d", /^M[^ML]+(L[^ML]+){3,}$/);

  await bench.stop("pipeline");
  await expect(page.getByText("Disconnected")).toBeVisible();
  await page.waitForTimeout(3000);
  await bench.start("pipeline");
  await expect(page.getByText("Connected")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/The target has started again once\. Last time, there was no data from/)).toBeVisible();
  await expect(page.getByTestId("line")).toHaveAttribute("d", /^M[^M]+M[^M]+$/); // one hole

  await go(page, "History");
  const runs = page.getByRole("region", { name: "Runs" }).getByRole("row");
  await expect(runs).toHaveCount(3); // with the heading
  await expect(runs.nth(1)).toContainText("goes on");
  await expect(runs.nth(2)).not.toContainText("goes on");
});

test("E2E-07: an old run after the backend starts again", async ({ page, bench }) => {
  const { elf, port } = await bench.start("pipeline");
  const history = await bench.path("kept.sqlite");
  await page.goto(await bench.serve("127.0.0.1", "--port", String(port), "--elf", elf, "--history", history));
  await expect(page.getByTestId("line")).toHaveAttribute("d", /^M[^ML]+(L[^ML]+){5,}$/);
  await bench.endServe();

  await page.goto(`${await bench.serve("--history", history)}#/history`);
  await expect(page.getByText("No target", { exact: true })).toBeVisible();
  const run = page.getByRole("region", { name: "Run", exact: true });
  await expect(run).toContainText("Firmware 0.1.0 on qemu_x86");
  await run.getByRole("combobox").selectOption({ label: "results_heap: used" });
  await expect(run.getByTestId("line")).toHaveAttribute("d", /^M[^M]*L/);
});

test("E2E-08: another target, and one that is not there", async ({ page, bench, context }) => {
  const [first, second] = await Promise.all([bench.start("pipeline"), bench.start("leak")]);
  const url = `${await bench.serve("127.0.0.1", "--port", String(first.port))}#/threads`;
  const other = await context.newPage();
  await Promise.all([page.goto(url), other.goto(url)]);
  for (const each of [page, other]) await expect(row(each, "process_thread")).toBeVisible();

  await choose(page, second.port);
  for (const each of [page, other]) {
    await expect(row(each, "reader_thread")).toBeVisible();
    await expect(row(each, "process_thread")).toBeHidden();
    await expect(each.getByRole("region", { name: "Target" })).toContainText(`127.0.0.1:${second.port}`);
  }

  await choose(page, await bench.closedPort());
  for (const each of [page, other]) {
    const reason = each.getByText(/^No connection to the target: .* refused the connection to port \d+\. Check that/);
    await expect(reason).toBeVisible();
    await expect(row(each, "reader_thread")).toBeHidden();
  }
});
