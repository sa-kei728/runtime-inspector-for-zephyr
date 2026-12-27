import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename } from "node:path";
import type { Reporter, TestCase, TestResult } from "@playwright/test/reporter";
import { archive } from "./archive.ts";
import { report, type Result } from "./report.ts";

const FOLDER = "../build";

export default class ReleaseReporter implements Reporter {
  readonly #results = new Map<string, Result>();
  #environment = "分からない(どのテストも始まらなかった)";

  onTestEnd(test: TestCase, { status, annotations }: TestResult) {
    for (const id of test.title.match(/E2E-\d\d/g) ?? []) {
      this.#results.set(id, status === "passed" && this.#results.get(id) !== "failed" ? "passed" : "failed");
    }
    this.#environment = annotations.find(({ type }) => type === "environment")?.description ?? this.#environment;
  }

  async onEnd() {
    const git = (...options: string[]) => execFileSync("git", options, { encoding: "utf8" }).trim();
    const changed = git("status", "--porcelain", "--untracked-files=no") ? "(コミットしていない変更あり)" : "";
    const version = basename(archive()).replace(/^zri-|\.zip$/g, "");
    const { text, failed } = report(readFileSync("../docs/e2e.md", "utf8"), this.#results, {
      version,
      commit: git("rev-parse", "HEAD") + changed,
      time: new Date().toISOString(),
      environment: `${this.#environment}, Chromium`,
    });
    mkdirSync(FOLDER, { recursive: true });
    const file = `${FOLDER}/e2e-${version}.md`;
    writeFileSync(file, text);
    console.log(`\n${file}: ${failed.length ? `failed: ${failed.join(", ")}` : "every automatic item has passed"}`);
    return { status: failed.length ? ("failed" as const) : undefined };
  }
}
