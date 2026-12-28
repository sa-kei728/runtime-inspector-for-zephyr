import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App, Page } from "./App.tsx";
import { BootCard, CompareCard, ComparisonView } from "./boot.tsx";
import { receive, START, type Dashboard } from "./dashboard.ts";
import { firstLanguage, LanguageProvider, LanguageSwitch } from "./language.tsx";
import { en, ja, say } from "./messages.ts";
import { HistoryView } from "./past.tsx";
import { JAPANESE_REASONS, japaneseReason } from "./reasons.ts";
import { answers, at, BOOT, COMPARISON, NOON, TARGET, USAGE_COMPARISON } from "./samples.ts";
import { TraceCard } from "./trace.tsx";
import { UsageView } from "./usage.tsx";
import type { ReactNode } from "react";

const SCREENS = ["#/", "#/metrics", "#/threads", "#/history", "#/boot", "#/trace"];

/** Stand in for the storage of the browser. */
function storage(kept: Record<string, string> = {}) {
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => kept[key] ?? null,
    setItem: (key: string, value: string) => void (kept[key] = value),
  });
  return kept;
}

const browser = (language: string) => vi.spyOn(window.navigator, "language", "get").mockReturnValue(language);

beforeEach(() => {
  window.location.hash = "";
  storage();
  // Screens that ask on their own get nothing.
  vi.stubGlobal("fetch", () => new Promise(() => {}));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const press = (name: "English" | "日本語") => fireEvent.click(screen.getByRole("button", { name }));
const inJapanese = (node: ReactNode) => {
  storage({ "zri.language": "ja" });
  return render(<LanguageProvider>{node}</LanguageProvider>);
};

function full(): Dashboard {
  const given = answers(0, 10, {
    state: "disconnected",
    error: "no answer from 192.0.2.1. (timed out)",
    error_reason: { kind: "no_answer", values: { host: "192.0.2.1", detail: "timed out" } },
    elf_error: "not an ELF file",
    elf_error_reason: { kind: "elf_not_elf", values: {} },
    gaps: [{ start: at(-7), end: at(-5), restarted: true }],
  });
  const [heap] = given.metrics.data!.sources.heap.items;
  given.metrics.data!.sources.heap.items = [{ ...heap!, falling: { since: at(-9), left_ms: 130_000 } }];
  return receive(START, given, NOON);
}

test("F20-1: every screen can be put into Japanese and back, without loading the page again", () => {
  browser("en-US");
  const state = receive(START, answers(0), NOON);
  for (const path of SCREENS) {
    window.location.hash = path;
    render(
      <LanguageProvider>
        <Page dashboard={state} />
      </LanguageProvider>,
    );
    press("日本語");
    screen.getByRole("link", { name: "概要" });
    press("English");
    screen.getByRole("link", { name: "Overview" });
    cleanup();
  }
});

/** What stays as it is in Japanese: names, settings, commands, files, names of statistics, units, and terms. */
const KEPT_WORDS = [
  "Runtime Inspector for Zephyr", "Runtime", "Zephyr", "English", "zri serve", "zri usage", "Target", "ELF", "CPU",
  "FW", "Perfetto", "ui.perfetto.dev", "trace.json", "zri_app_ready()", "main()", "beat", "proto",
  // names that the sample data has
  "frdm_mcxn947", "demo_heap", "worker", "idle", "odd", "eth0", "bytes_sent", "errors", "work",
  "uart_init", "uart@40", "fast_init", "slow_init", "PRE_KERNEL_1", "POST_KERNEL", "history.sqlite",
  // words of Japanese, and the error of the operating system in the sample data
  "IP", "PC", "timed out",
  // names, commands, and terms that the help writes
  "native_sim", "QEMU", "pipeline", "zephyr.elf", "Agent", "zri", "intervals", "k_malloc()", "STATS", "MetaIRQ",
  "EARLY", "PRE_KERNEL_2", "APPLICATION", "SMP", "--history", "--save", "trace",
  // options and units
  "--elf", "--zephyr", "points", "bytes", "MB", "ms", "min", "s", "B", "h", "d",
]; // prettier-ignore

/** The English words that a page shows, without what stays as it is. */
function englishIn(element: Element): string[] {
  const parts = [element.textContent ?? ""];
  for (const node of element.querySelectorAll("[aria-label], [placeholder], option, optgroup")) {
    parts.push(node.getAttribute("aria-label") ?? "", node.getAttribute("label") ?? "");
  }
  // A space between elements, so that their words do not run together.
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  const texts: string[] = [];
  while (walker.nextNode()) texts.push(walker.currentNode.textContent!);
  let text = [...texts, ...parts.slice(1)].join(" ").replaceAll(/CONFIG_[A-Z0-9_=]+y?/g, " ");
  for (const kept of KEPT_WORDS.toSorted((a, b) => b.length - a.length)) {
    const escaped = kept.replaceAll(/[.*+?^${}()|[\]\\]/g, "\\$&");
    text = text.replaceAll(new RegExp(`(?<![A-Za-z_])${escaped}(?![A-Za-z_])`, "g"), " ");
  }
  return text.match(/[A-Za-z_]{2,}/g) ?? [];
}

test("F20-2, F20-3: all screens are in Japanese, with names, settings, and units as they are", () => {
  const states = [full(), receive(START, answers(0), NOON)];
  states.push(receive(START, answers(0, 0, { address: null, state: "no_target", firmware: null, uptime_ms: null }), NOON));
  for (const state of states) {
    for (const path of [...SCREENS, "#/help"]) {
      window.location.hash = path;
      const { container } = inJapanese(<Page dashboard={state} />);
      expect(englishIn(container), path).toEqual([]);
      cleanup();
    }
  }

  const trace = { state: "ready", cannot_start: null, ms: 1000, events: 2, lost: 1 } as const;
  const usage = {
    ...USAGE_COMPARISON,
    worse: true,
    lacking: ["threads", "heaps"],
    cpu: [{ name: "(all but idle)", old: 10, new: 30, increase: 20, worse: true }],
    stacks: [{ name: "work", old: 400, new: 900, increase: 500, worse: true }],
    added: ["thread work"],
    removed: ["heap demo_heap"],
  };
  const comparison = {
    ...COMPARISON,
    worse: true,
    reached: [{ name: "ready", old_ms: 1, new_ms: 9, increase_ms: 8, slower: true }],
    not_comparable: [{ name: "fast_init", old_ms: null, new_ms: 1, increase_ms: null, slower: false }],
    added: BOOT.steps,
    results: [{ name: "slow_init", old: 0, new: -5 }],
    warnings: ["the boards differ: a and b"],
    warning_reasons: [{ kind: "boards_differ", values: { old: "frdm_mcxn947", new: "frdm_mcxn947" } }],
  };
  const kept = {
    file: "history.sqlite",
    size_bytes: 1e6,
    limit_bytes: 1e9,
    error: null,
    runs: [{ run: 1, address: TARGET.address!, fw: "1.2.3", board: "frdm_mcxn947", zephyr: "4.5.1", start: at(0), end: at(9), goes_on: true }],
  }; // prettier-ignore
  for (const view of [
    <BootCard boot={BOOT} />,
    <CompareCard running={BOOT} />,
    <ComparisonView comparison={comparison} />,
    <UsageView comparison={usage} />,
    <TraceCard trace={trace} />,
    <HistoryView kept={kept} />,
  ]) {
    const { container } = inJapanese(view);
    expect(englishIn(container)).toEqual([]);
    cleanup();
  }
});

test("F20-2: the chart, its table, and what is said without data are in Japanese", () => {
  window.location.hash = "#/metrics";
  const { container } = inJapanese(<Page dashboard={receive(receive(START, answers(0), NOON), answers(1, 30), NOON + 1000)} />);
  const trend = within(screen.getByRole("region", { name: "推移" }));
  trend.getByRole("img", { name: /推移。左右の矢印キー/ });
  trend.getByText("表で表示する");
  expect(englishIn(container)).toEqual([]);
  cleanup();

  inJapanese(<Page dashboard={START} />);
  screen.getByText("開始しています");
});

test("F20-6: a change of the language keeps the chosen values and the drawn trend", () => {
  browser("en-US");
  window.location.hash = "#/metrics";
  render(
    <LanguageProvider>
      <Page dashboard={receive(receive(START, answers(0), NOON), answers(1, 30), NOON + 1000)} />
    </LanguageProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "demo_heap" }));
  fireEvent.click(screen.getByRole("checkbox"));
  const line = () => within(screen.getByRole("region", { name: /Trend|推移/ })).getByTestId("line").getAttribute("d");
  const drawn = line();
  press("日本語");
  within(screen.getByRole("region", { name: "推移" })).getByText("demo_heapの使用量");
  expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(true);
  expect(line()).toBe(drawn);
});

test("F20-6: a change of the language keeps what was typed and chosen, and says again what was refused", async () => {
  browser("en-US");
  render(
    <LanguageProvider>
      <LanguageSwitch />
      <CompareCard running={BOOT} />
    </LanguageProvider>,
  );
  fireEvent.change(screen.getByLabelText(/Allow a time/), { target: { value: "25" } });
  fireEvent.change(screen.getByLabelText("Old result"), { target: { files: [new File(["no"], "old.json")] } });
  fireEvent.submit(screen.getByRole("button", { name: "Compare" }).closest("form")!);
  await screen.findByRole("alert");
  press("日本語");
  expect(screen.getByRole("alert").textContent).toContain("比較できません:");
  expect((screen.getByLabelText(/時間の増加の許容範囲/) as HTMLInputElement).value).toBe("25");
  screen.getByText("old.json");
  expect((screen.getByLabelText("前の結果") as HTMLInputElement).files![0]!.name).toBe("old.json");
});

test("F20-7: without a choice before, the language is that of the browser", () => {
  for (const [language, expected] of [["ja", "ja"], ["ja-JP", "ja"], ["en-US", "en"], ["fr", "en"], ["", "en"]] as const) {
    browser(language);
    expect(firstLanguage(), language).toBe(expected);
  } // prettier-ignore
  browser("ja-JP");
  render(<App />);
  screen.getByRole("link", { name: "概要" });
  expect(document.documentElement.lang).toBe("ja");
});

test("F20-8, F20-11: the chosen language is kept for the next time, and is the lang of the page", () => {
  browser("en-US");
  const kept = storage();
  render(<App />);
  expect(document.documentElement.lang).toBe("en");
  press("日本語");
  expect(document.documentElement.lang).toBe("ja");
  expect(kept).toEqual({ "zri.language": "ja" });
  cleanup();

  render(<App />); // opened again
  screen.getByRole("link", { name: "概要" });
  press("English");
  expect(document.documentElement.lang).toBe("en");
  cleanup();

  browser("ja"); // the choice counts, not the browser
  render(<App />);
  screen.getByRole("link", { name: "Overview" });
});

test("F20-10: a browser that keeps nothing shows the page, and its language can be changed", () => {
  browser("en-US");
  const forbidden = () => {
    throw new DOMException("forbidden", "SecurityError");
  };
  for (const kept of [{ getItem: forbidden, setItem: forbidden }, undefined]) {
    vi.stubGlobal("localStorage", kept);
    render(<App />);
    press("日本語");
    screen.getByRole("link", { name: "概要" });
    cleanup();
  }
  Object.defineProperty(window, "localStorage", { configurable: true, get: forbidden });
  render(<App />);
  press("日本語");
  screen.getByRole("link", { name: "概要" });
});

test("F20-5: in English, what zri serve says is shown as it is", () => {
  const why = { kind: "no_answer", values: { host: "192.0.2.1", detail: "timed out" } };
  expect(say(en, "no answer from 192.0.2.1.", why)).toBe("no answer from 192.0.2.1.");
});

/** The kinds of host/zri/reason.py and the names of their values. */
function kinds(): [string, string[]][] {
  const source = readFileSync(resolve(import.meta.dirname, "../../host/zri/reason.py"), "utf8");
  const table = /^KINDS = \{$([\s\S]*?)^\}$/m.exec(source)![1]!;
  return [...table.matchAll(/^ {4}"(\w+)": \((.*)\),$/gm)].map(([, kind, names]) => [
    kind!,
    [...names!.matchAll(/"(\w+)"/g)].map(([, name]) => name!),
  ]);
}

test("F20-9, F20-12: every kind of reason of zri serve has a Japanese sentence that says its values", () => {
  const all = kinds();
  expect(all.length).toBeGreaterThan(30);
  expect(Object.keys(JAPANESE_REASONS).toSorted()).toEqual(all.map(([kind]) => kind).toSorted());
  // These say in Japanese which of the two results, or which part of a command, they are about.
  const inOtherWords = new Set(["title"]);
  for (const [kind, names] of all) {
    const values = Object.fromEntries(names.map((name) => [name, `<${name}>`]));
    const sentence = japaneseReason({ kind, values })!;
    expect(sentence, kind).toMatch(/[ぁ-んァ-ヶ一-龠]/);
    for (const name of names.filter((name) => !inOtherWords.has(name))) expect(sentence, kind).toContain(`<${name}>`);
    expect(sentence, kind).not.toContain("undefined");
  }
});

test("F20-9: a reason is in Japanese, and one without a known kind stays in English", () => {
  const { container } = inJapanese(<Page dashboard={full()} />);
  expect(container.textContent).toContain("Targetに接続できません: 192.0.2.1から応答がありません。");
  expect(container.textContent).toContain("ELFファイルに問題があるため、名前を表示しません: ELFファイルではありません");
  cleanup();

  inJapanese(<Page dashboard={receive(START, answers(0, 10, { state: "disconnected", error: "[Errno 5] broken" }), NOON)} />);
  screen.getByText(/Targetに接続できません: \[Errno 5\] broken/);
  expect(say(ja, "from a newer version", { kind: "unheard_of", values: {} })).toBe("from a newer version");
  const why = { kind: "result_not_json", values: { side: "old" } };
  expect(say(ja, "old: not JSON, or damaged", why)).toBe("前の結果: JSONではないか、壊れています");
});

test("F20-9: answers of zri serve keep their reasons on the way to the page", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json(
      { format: 1, error: "port must be a whole number from 1 to 65535", error_reason: { kind: "port_invalid", values: {} } },
      { status: 400 },
    ),
  );
  inJapanese(<Page dashboard={receive(START, answers(0), NOON)} />);
  fireEvent.click(screen.getByRole("button", { name: "接続先を変える" }));
  fireEvent.change(screen.getByLabelText("Targetのアドレス"), { target: { value: "192.0.2.1:99999" } });
  fireEvent.click(screen.getByRole("button", { name: "接続" }));
  await screen.findByText("変えていません: ポートは1から65535までの整数にしてください");
});

/** Every text of one language, by where it is. Those with values get names in place of them. */
function textsOf(value: unknown, messages: typeof en, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") {
    if (path === "reason") return [];
    // The help takes the texts, so that it can write the words of the screens.
    const given =
      path === "help" ? [messages] : path === "usage.lacking" ? [["<a>", "<b>"]] : ["<a>", "<b>", "<c>", "<d>"];
    return textsOf((value as (...values: unknown[]) => unknown)(...given), messages, path);
  }
  return Object.entries(value as object).flatMap(([key, item]) => textsOf(item, messages, path ? `${path}.${key}` : key));
}

test("F20-12: each text is there in both languages", () => {
  const paths = (messages: typeof en) => textsOf(messages, messages).map(([path]) => path);
  expect(paths(ja)).toEqual(paths(en));
});

test("F20-4: the same thing is written in the same way on all screens", () => {
  const sample = Object.fromEntries(kinds().flatMap(([, names]) => names.map((name) => [name, "x"])));
  const texts = [...textsOf(ja, ja).map(([, text]) => text), ...Object.values(JAPANESE_REASONS).map((say) => say(sample))];
  // Each of these has one way of writing, which docs/features/F20-language.md lists.
  const other =
    /ターゲット|ファームウ[ェエ]ア|メモリー|ドライバ(?!ー)|ブラウザ(?!ー)|バッファ(?!ー)|サーバ|エージェント|ホスト/;
  expect(texts.filter((text) => other.test(text))).toEqual([]);
});
