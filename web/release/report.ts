// Writes what has been checked, and what has not, for every item of docs/e2e.md.

export type Result = "passed" | "failed";

interface Item {
  id: string;
  what: string;
  automatic: boolean;
  reason: string; // why a computer does not check it
}

export interface About {
  version: string;
  commit: string;
  time: string;
  environment: string;
}

const AUTOMATIC = "自動";

/** Read the tables. The first column has the number, and the last one the reason, if a person has to do it. */
export function itemsOf(plan: string): Item[] {
  let section = "";
  let headings: string[] = [];
  const items: Item[] = [];
  for (const line of plan.split(/\r?\n/)) {
    if (line.startsWith("## ")) section = line.slice(3).trim();
    if (!line.startsWith("|")) continue;
    const cells = line.split("|").slice(1, -1).map((cell) => cell.trim());
    if (cells[0] === "番号") headings = cells;
    if (!/^E2E-\d\d$/.test(cells[0]!)) continue;
    const cell = (...names: string[]) => cells[headings.findIndex((heading) => names.includes(heading))] ?? "";
    const automatic = section === AUTOMATIC;
    const reason = automatic ? "" : `${section}。${cell("自動で回せない理由", "できない理由")}`;
    items.push({ id: cells[0]!, what: cell("確かめること", "手順"), automatic, reason });
  }
  return items;
}

/** The results have the numbers of the items. An item that should be automatic and has no result has failed. */
export function report(plan: string, results: Map<string, Result>, about: About): { text: string; failed: string[] } {
  const items = itemsOf(plan);
  const failed: string[] = [];
  const rows = items.map(({ id, what, automatic, reason }) => {
    if (!automatic) return [id, what, "実行していない", reason];
    const result = results.get(id);
    if (result === "passed") return [id, what, "通った", ""];
    failed.push(id);
    return [id, what, "失敗", result ? "" : "自動の項目なのに、実行されなかった"];
  });
  for (const id of results.keys()) {
    if (items.some((item) => item.id === id && item.automatic)) continue;
    failed.push(id);
    rows.push([id, "", "失敗", "テスト仕様書の「自動」にない"]);
  }
  const passed = rows.filter((row) => row[2] === "通った").length;
  const text = [
    `# ${about.version}のE2Eテストの結果`,
    "",
    `通った: ${passed}、失敗: ${failed.length}、実行していない: ${rows.length - passed - failed.length}`,
    "",
    `- コミット: ${about.commit}`,
    `- 日時: ${about.time}`,
    `- 環境: ${about.environment}`,
    "",
    "QEMUで動かしたので、確かめたのは動作だけです。実機の性能は分かりません。項目の説明は`docs/e2e.md`にあります。",
    "",
    "| 番号 | 確かめたこと | 結果 | 理由 |",
    "|---|---|---|---|",
    ...rows.map((row) => `| ${row.join(" | ")} |`),
    "",
  ].join("\n");
  return { text, failed };
}
