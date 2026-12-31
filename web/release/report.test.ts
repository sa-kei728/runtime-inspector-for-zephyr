import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { itemsOf, report, type Result } from "./report.ts";

const PLAN = `
## 自動

| 番号 | 確認すること | 要求 | 手順 |
|---|---|---|---|
| E2E-01 | 接続 | REQ-001 | つなぐ |
| E2E-02 | 表示 | REQ-002 | 見る |

## 手動

| 番号 | 確認すること | 要求 | 手順 | 自動で回せない理由 |
|---|---|---|---|---|
| E2E-03 | 写真 | REQ-003 | 比べる | 人が判断する |

## 今はできない

| 番号 | 確認すること | 要求 | できない理由 |
|---|---|---|---|
| E2E-04 | 実機 | REQ-004 | ボードがない |
`;
const ABOUT = { version: "v1.2.3", commit: "abc", time: "2026-12-27T00:00:00Z", environment: "Linux" };
const run = (...results: [string, Result][]) => report(PLAN, new Map(results), ABOUT);

test("F16-4: what nobody has run is listed with its reason, and not as passed", () => {
  const { text, failed } = run(["E2E-01", "passed"], ["E2E-02", "passed"]);
  expect(failed).toEqual([]);
  expect(text).toContain("通った: 2、失敗: 0、実行していない: 2");
  expect(text).toContain("確認したのは動作だけです");
  expect(text).toContain("| 番号 | 確認したこと | 結果 | 理由 |");
  expect(text).toContain("| E2E-01 | 接続 | 通った |  |");
  expect(text).toContain("| E2E-03 | 写真 | 実行していない | 手動。人が判断する |");
  expect(text).toContain("| E2E-04 | 実機 | 実行していない | 今はできない。ボードがない |");
});

test("F16-3: an automatic item that failed or has no test fails the run", () => {
  const { text, failed } = run(["E2E-01", "failed"]);
  expect(failed).toEqual(["E2E-01", "E2E-02"]);
  expect(text).toContain("| E2E-01 | 接続 | 失敗 |  |");
  expect(text).toContain("| E2E-02 | 表示 | 失敗 | 自動の項目なのに、実行されなかった |");
});

test("F16-3: a test for an item that is not automatic fails the run", () => {
  const { failed } = run(["E2E-01", "passed"], ["E2E-02", "passed"], ["E2E-03", "passed"], ["E2E-99", "passed"]);
  expect(failed).toEqual(["E2E-03", "E2E-99"]);
});

test("F16-4: every item of the real plan has a name, and a reason if a person has to do it", () => {
  const items = itemsOf(readFileSync("../docs/e2e.md", "utf8"));
  expect(items.filter((item) => item.automatic)).toHaveLength(12);
  expect(new Set(items.map((item) => item.id)).size).toBe(items.length);
  for (const { what, automatic, reason } of items) {
    expect(what).not.toBe("");
    if (!automatic) expect(reason).toMatch(/。./);
  }
});
