// Gives each test real firmware in QEMU, and the Host of an unpacked release.

import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { expect, test as base, type Page } from "@playwright/test";
import { archive } from "./archive.ts";
import { PYTHON, PYTHON_OPTIONS } from "./python.ts";

export { expect };

interface Firmware {
  elf: string;
  port: number;
}

interface Ended {
  code: number;
  out: string;
  err: string;
}

/** The demos and samples that the tests use, by their name in a test. */
const FIRMWARE: Record<string, string[]> = {
  pipeline: ["pipeline"],
  leak: ["leak"],
  leak_fixed: ["leak", "-DCONFIG_LEAK_FIXED=y"],
  late: ["late"],
  slow_boot: ["slow_boot"],
  slow_boot_all: ["slow_boot", "-DCONFIG_SLOW_BOOT_CHECK_ALL=y"],
  hello_world: ["hello_world"],
};

export type Name = "pipeline" | "leak" | "leak_fixed" | "late" | "slow_boot" | "slow_boot_all" | "hello_world";
type Ask = <Answer>(...request: string[]) => Promise<Answer>;

export class Bench {
  readonly #ask: Ask;
  readonly #built = new Map<Name, Promise<Firmware>>();
  readonly #running = new Set<Name>();

  constructor(ask: Ask) {
    this.#ask = ask;
  }

  build(name: Name): Promise<Firmware> {
    const known = this.#built.get(name) ?? this.#ask<Firmware>("build", name, ...FIRMWARE[name]!);
    this.#built.set(name, known);
    return known;
  }

  /** Build the firmware if necessary, and let it run. */
  async start(name: Name): Promise<Firmware> {
    const firmware = await this.build(name);
    if (!this.#running.has(name)) await this.#ask("start", name);
    this.#running.add(name);
    return firmware;
  }

  async stop(name: Name) {
    await this.#ask("stop", name);
    this.#running.delete(name);
  }

  async stopAll() {
    for (const name of [...this.#running]) await this.stop(name);
  }

  async serve(...options: string[]): Promise<string> {
    const url = await this.#ask<string>("serve", ...options);
    // WSL2 takes a moment to open the port to Windows.
    await expect(async () => expect((await fetch(url)).ok).toBe(true)).toPass({ timeout: 10_000 });
    return url;
  }

  endServe = () => this.#ask<null>("end_serve");
  zri = (...options: string[]) => this.#ask<Ended>("zri", ...options);
  path = (name: string) => this.#ask<string>("path", name);
  read = (name: string) => this.#ask<string>("read", name);
  workspace = () => this.#ask<string>("workspace");
  closedPort = () => this.#ask<number>("closed_port");
  about = () => this.#ask<{ system: string; zephyr: string }>("about");
}


export const test = base.extend<{ bench: Bench }, { sharedBench: Bench }>({
  sharedBench: [
    async ({}, use) => {
      const child = spawn(PYTHON, [...PYTHON_OPTIONS, "release/bench.py", archive()], {
        cwd: fileURLToPath(new URL("..", import.meta.url)),
        stdio: ["pipe", "pipe", "inherit"],
      });
      const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
      let last: Promise<unknown> = Promise.resolve();
      const ask = <Answer>(...request: string[]) => {
        const answer = last.then(async () => {
          child.stdin.write(`${JSON.stringify(request)}\n`);
          const { value, done } = await lines.next();
          if (done) throw new Error("bench.py has ended");
          const { error, value: result } = JSON.parse(value);
          if (error) throw new Error(`${request.join(" ")}: ${error}`);
          return result as Answer;
        });
        last = answer.catch(() => {});
        return answer;
      };
      await use(new Bench(ask));
      child.stdin.end();
      await once(child, "exit");
    },
    { scope: "worker", timeout: 60_000 },
  ],
  bench: async ({ sharedBench, page }, use, info) => {
    const { system, zephyr } = await sharedBench.about();
    info.annotations.push({ type: "environment", description: `${system}, Zephyr ${zephyr}` });
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(String(error)));
    await use(sharedBench);
    await sharedBench.endServe(); // The firmware talks to one Host at a time.
    await sharedBench.stopAll();
    expect(problems).toEqual([]);
  },
});

export const row = (page: Page, name: string) =>
  page.getByRole("row").filter({ has: page.getByText(name, { exact: true }) });

export async function choose(page: Page, port: number) {
  const change = page.getByRole("button", { name: "Change target" });
  if (await change.isVisible()) await change.click();
  await page.getByLabel("Address of the target").fill(`127.0.0.1:${port}`);
  await page.getByRole("button", { name: "Connect" }).click();
}

// The help also has links with the names of the screens.
export const go = (page: Page, screen: string) =>
  page.getByRole("banner").getByRole("link", { name: screen, exact: true }).click();
