import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Page } from "./App.tsx";
import { CompareCard } from "./boot.tsx";
import { hearNothing, receive, START, type Dashboard } from "./dashboard.ts";
import { KEPT_MS } from "./history.ts";
import { LanguageProvider } from "./language.tsx";
import { FALLING } from "./limits.ts";
import { en, ja, type Messages } from "./messages.ts";
import places from "./pictures/places.json";
import { answers, at, BOOT, NOON, THREADS } from "./samples.ts";
import { ThreadsScreen, warningsOf } from "./screens.tsx";

const SCREENS = ["overview", "metrics", "threads", "history", "boot", "trace"] as const;
const PATHS = { overview: "#/", metrics: "#/metrics", threads: "#/threads", history: "#/history", boot: "#/boot", trace: "#/trace" };
const scrolled: string[] = [];

beforeEach(() => {
  window.location.hash = "";
  scrolled.length = 0;
  // A new browser returns a promise here, and jsdom has no scrollIntoView of its own.
  Element.prototype.scrollIntoView = function () {
    scrolled.push(this.id);
    return Promise.resolve();
  };
  // Nothing comes from zri serve, or from anywhere else.
  vi.stubGlobal("fetch", () => new Promise(() => {}));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
});

const state = () => receive(START, answers(0), NOON);

function show(path: string, dashboard: Dashboard = state(), language: "en" | "ja" = "en") {
  vi.stubGlobal("localStorage", { getItem: () => language, setItem: () => {} });
  window.location.hash = path;
  return render(
    <LanguageProvider>
      <Page dashboard={dashboard} />
    </LanguageProvider>,
  );
}

const section = (name: string) => within(screen.getByRole("region", { name }));

/** The text of the whole help. */
const helpText = (language: "en" | "ja" = "en") => show("#/help", state(), language).container.querySelector(".help")!.textContent!;

test("F21-1: every screen has a menu that opens the help", () => {
  for (const name of SCREENS) {
    show(PATHS[name]);
    const menu = within(screen.getByRole("banner")).getByRole("link", { name: "Help" });
    expect(menu.getAttribute("href")).toBe("#/help");
    cleanup();
  }
  show("#/help");
  expect(screen.getByRole("link", { name: "Help" }).getAttribute("aria-current")).toBe("page");
});

test("F21-2: each of the six screens is explained", () => {
  show("#/help");
  for (const name of SCREENS) {
    const part = section(en.nav[name]);
    for (const heading of ["Values", "How to read them", "What you see, and what to do"]) part.getByRole("heading", { name: heading });
    expect(part.getByRole("link", { name: `Open the ${en.nav[name]} screen` }).getAttribute("href")).toBe(PATHS[name]);
  }
});

test("F21-3: each screen leads to its own part of the help", () => {
  for (const name of SCREENS) {
    show(PATHS[name]);
    const link = screen.getByRole("link", { name: "How to read this screen" });
    expect(link.getAttribute("href")).toBe(`#/help/${name}`);
    cleanup();

    scrolled.length = 0;
    show(`#/help/${name}`);
    expect(scrolled).toEqual([`help-${name}`]);
    // The list at the top scrolls there again, although the address stays.
    fireEvent.click(within(screen.getByRole("navigation", { name: "Screens" })).getByRole("link", { name: en.nav[name] }));
    expect(scrolled.at(-1)).toBe(`help-${name}`);
    cleanup();
  }
});

/** Go to an address in the page that is shown, as a link does. */
function go(path: string) {
  act(() => {
    window.location.hash = path;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

test("F21-3: the help stays when its topic changes, and can be left for a screen", () => {
  show("#/help/metrics");
  go("#/help/boot");
  expect(scrolled.at(-1)).toBe("help-boot");
  screen.getByRole("heading", { name: "How to read the screens" });

  go("#/threads");
  within(screen.getByRole("banner")).getByRole("link", { name: "Help" });
  screen.getByRole("link", { name: "How to read this screen" });
  expect(screen.queryByRole("heading", { name: "How to read the screens" })).toBeNull();
});

test("F21-4: the help of the metrics has all five kinds, with the short text of each", () => {
  show("#/help");
  const metrics = section("Metrics");
  for (const source of ["cpu", "heap", "slab", "stats", "net"] as const) {
    metrics.getByRole("heading", { name: en.sources[source] });
    metrics.getByText(en.about[source].what, { selector: "p" });
    metrics.getByText(en.about[source].watch);
    // Several kinds have the same words about their columns.
    expect(metrics.getAllByText(en.about[source].columns).length).toBeGreaterThan(0);
  }
});

test("F21-5: each screen has an example of what is seen, what it may mean, and what to check next", () => {
  for (const [messages, language] of [[en, "en"], [ja, "ja"]] as const) {
    show("#/help", state(), language);
    const help = messages.help(messages);
    for (const name of SCREENS) {
      const part = section(messages.nav[name]);
      const { sees, means, next } = help.headings;
      expect(part.getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([sees, means, next]);
      const rows = part.getAllByRole("row").slice(1);
      expect(rows.length).toBeGreaterThan(0);
      for (const row of rows) for (const cell of row.children) expect(cell.textContent).not.toBe("");
    }
    cleanup();
  }
});

/** Every warning that the dashboard can show, with these names where it has values. */
function everyWarning(t: Messages) {
  return [
    t.warnings.stack("‹a›", "‹b›", "‹c›", "‹d›"),
    t.warnings.runningOut("‹a›", "‹b›", 300_000),
    t.warnings.nearlyFull("‹a›", "‹b›", "‹c›"),
    t.warnings.restarted(1, "‹a›", "‹b›"),
    t.warnings.noNames("‹a›"),
  ];
}

test("F21-6: every warning of the dashboard is explained, in the words of the screen", () => {
  // All of them come up, so that one that is added later is noticed here.
  const given = answers(0, 10, { elf_error: "not an ELF file", gaps: [{ start: at(-7), end: at(-5), restarted: true }] });
  const [heap] = given.metrics.data!.sources.heap.items;
  given.metrics.data!.sources.heap.items = [
    { ...heap!, falling: { since: at(-9), left_ms: 130_000 } },
    { ...heap!, id: "2", falling: { since: at(-9), left_ms: null } },
  ];
  expect(warningsOf(receive(START, given, NOON))).toHaveLength(everyWarning(en).length);
  expect(Object.keys(en.warnings)).toHaveLength(1 + everyWarning(en).length); // and the title

  for (const [t, language] of [[en, "en"], [ja, "ja"]] as const) {
    // The words between the values of a warning, such as "has used" and "of its stack".
    const table = t.help(t).screens.overview.table.map(([sees]) => sees);
    const fixed = (text: string) => text.replaceAll(/‹[^›]*›/g, "‹›");
    for (const warning of everyWarning(t)) expect(table.map(fixed), language).toContain(fixed(warning));
  }
});

test("F21-7: the stack limit of the help is the one that the screen judges with", () => {
  const help = helpText();
  const limit = Number(/more than (\d+)% of its stack/.exec(help)![1]);
  const thread = (name: string, share: number) => ({ ...THREADS.threads[0]!, id: name, name, stack_size: 10_000, stack_used: share * 100 });
  const dashboard = {
    ...state(),
    threads: { data: { ...THREADS, threads: [thread("at", limit), thread("over", limit + 0.01)] }, missing: null },
  };
  cleanup();
  render(<ThreadsScreen dashboard={dashboard} />);
  const row = (name: string) => within(screen.getByRole("rowheader", { name }).closest("tr")!);
  expect(row("at").queryByText("Stack low")).toBeNull();
  row("over").getByText("Stack low");
  expect(warningsOf(dashboard).filter((warning) => warning.includes("stack"))).toHaveLength(1);
});

test("F21-7: the limits of a comparison in the help are those that the screen starts with", async () => {
  const help = helpText();
  const [, percent, ms] = /more than both (\d+)% and (\d+) ms/.exec(help)!;
  const [, memory, bytes, points] = /both (\d+)% and (\d+) bytes, or the CPU use by more than (\d+) points/.exec(help)!;
  cleanup();
  render(<CompareCard running={BOOT} />);
  const value = (name: RegExp | string) => (screen.getByLabelText(name) as HTMLInputElement).value;
  expect([value(/Allow a time/), value("Allowed ms")]).toEqual([percent, ms]);
  // With a result of zri usage as the old one, the form has the limits for usage.
  const old = new File([JSON.stringify({ format: 2 })], "old.json");
  fireEvent.change(screen.getByLabelText("Old result"), { target: { files: [old] } });
  await screen.findByLabelText("Allowed bytes");
  expect([value(/Allow memory/), value("Allowed bytes"), value(/CPU use by/)]).toEqual([memory, bytes, points]);
});

/** A number of host/zri/falling.py. */
function ofFalling(name: string): number {
  const source = readFileSync(resolve(import.meta.dirname, "../../host/zri/falling.py"), "utf8");
  return Number(new RegExp(`^${name} = ([\\d.]+)`, "m").exec(source)![1]);
}

test("F21-7: the numbers of the falling memory and of the trends are those that are used", () => {
  expect(FALLING).toEqual({
    secondsAtLeast: ofFalling("PERIOD_S") * ofFalling("PERIODS"),
    leastPercent: ofFalling("LEAST_SHARE") * 100,
    nearlyUsedUpPercent: ofFalling("NEARLY_USED_UP") * 100,
  });
  const help = helpText();
  expect(help).toContain(`at least ${FALLING.secondsAtLeast} seconds of values`);
  expect(help).toContain(`at least ${FALLING.leastPercent}% of the memory`);
  expect(help).toContain(`less than ${FALLING.nearlyUsedUpPercent}% of it is free`);
  expect(help).toContain(`the last ${KEPT_MS / 60_000} minutes`);
});

test("F21-8: what can have more than one cause is not stated as certain", () => {
  for (const [t, name, hedge] of [[en, "‹reason›", /\bmay\b|\bcan\b/], [ja, "‹設定名›", /かもしれ|ことがあ|おそれ|考えられ|のかも/]] as const) {
    const settings = name === "‹reason›" ? "‹settings›" : name;
    const count = name === "‹reason›" ? "‹count›" : "‹件数›";
    const [memory, time, size] = name === "‹reason›" ? ["‹name›", "‹time›", "‹bytes›"] : ["‹名前›", "‹時刻›", "‹バイト数›"];
    // These have one meaning only, so the help states them.
    const certain = [
      t.trace.full(count),
      t.metrics.notCollected(settings),
      `${t.sources.slab}${name === "‹reason›" ? `: ${t.metrics.used} 100%` : `の${t.metrics.used}が100%`}`,
      t.warnings.nearlyFull(memory!, time!, size!),
    ];
    const rows = Object.values(t.help(t).screens).flatMap(({ table }) => table);
    expect(rows.map(([sees]) => sees)).toEqual(expect.arrayContaining(certain));
    for (const [sees, means] of rows) if (!certain.includes(sees)) expect(means, sees).toMatch(hedge);
  }
});

test("F21-9: the help says that a simulator does not show the performance of real hardware", () => {
  expect(helpText()).toContain("Times and loads of a simulator (native_sim and QEMU) do not represent the performance of real hardware.");
  cleanup();
  expect(helpText("ja")).toContain("シミュレーター(native_simとQEMU)の時間と負荷は、実機の性能ではありません。");
});

test("F21-10: the help can be read without a target, without zri serve, and links only to the dashboard", () => {
  const none = answers(0, 0, { address: null, state: "no_target", firmware: null, uptime_ms: null });
  const states = [
    START,
    receive(START, none, NOON),
    receive(START, answers(0, 10, { state: "disconnected", error: "Connection refused" }), NOON),
    hearNothing(state()),
    { ...START, backend: "other version" as const },
  ];
  for (const dashboard of states) {
    const { container } = show("#/help/trace", dashboard);
    for (const name of SCREENS) section(en.nav[name]);
    // Nothing of the help is dimmed, or says that it has values from before.
    expect(container.querySelector(".stale")).toBeNull();
    expect(screen.queryByText(/The values below are from/)).toBeNull();
    const links = [...container.querySelectorAll(".help a")];
    expect(links.length).toBeGreaterThan(0);
    for (const link of links) expect(link.getAttribute("href")).toMatch(/^#\//);
    const pictures = [...container.querySelectorAll(".help [src]")];
    expect(pictures).toHaveLength(SCREENS.length);
    for (const picture of pictures) expect(picture.getAttribute("src")).toMatch(/^\/src\/pictures\//);
    cleanup();
  }
});

test("F21-11: the help is in the language of the page", () => {
  show("#/help", state(), "ja");
  screen.getByRole("heading", { name: "画面の見方" });
  fireEvent.click(screen.getByRole("button", { name: "English" }));
  screen.getByRole("heading", { name: "How to read the screens" });
  expect(screen.queryByText("画面の見方")).toBeNull();
});

const LANGUAGES = [[en, "en"], [ja, "ja"]] as const;
const marksOf = (name: (typeof SCREENS)[number], language: "en" | "ja") => Object.keys(places[name][language].marks);

test("F21-12: each screen has its picture in the language of the page, which says what it is", () => {
  for (const [t, language] of LANGUAGES) {
    show("#/help", state(), language);
    for (const name of SCREENS) {
      const part = section(t.nav[name]);
      const picture = part.getByRole("img");
      expect(picture.getAttribute("src")).toMatch(new RegExp(`/${name}\\.${language}\\.webp$`));
      expect(picture.getAttribute("alt")).toContain(t.nav[name]);
      part.getByText(t.help(t).picture.caption);
    }
    cleanup();
  }
  expect(en.help(en).picture.caption).toContain("simulator QEMU, not the performance of real hardware");
  expect(ja.help(ja).picture.caption).toContain("シミュレーターのQEMU");
});

test("F21-13: each number in a picture has its explanation, which has the same number", () => {
  for (const [t, language] of LANGUAGES) {
    show("#/help", state(), language);
    for (const name of SCREENS) {
      const part = screen.getByRole("region", { name: t.nav[name] });
      const inPicture = [...part.querySelectorAll("figure .mark")].map((mark) => mark.textContent);
      const explained = [...part.querySelectorAll("dt .mark")].map((mark) => [mark.textContent, mark.nextSibling!.textContent]);
      expect(inPicture.length, name).toBeGreaterThan(0);
      expect(inPicture).toEqual(inPicture.map((_, index) => String(index + 1)));
      expect(explained.map(([number]) => number)).toEqual(inPicture);
      // Fails when a word of a screen has changed, or is gone, but its picture is the old one: npm run screenshots
      expect(explained.map(([, word]) => word).sort(), name).toEqual(marksOf(name, language).sort());
    }
    cleanup();
  }
});

test("F21-13: the pictures of both languages have numbers at the same values", () => {
  for (const name of SCREENS) {
    const numbered = LANGUAGES.map(([t, language]) =>
      t.help(t).screens[name].values.flatMap(([word], index) => (marksOf(name, language).includes(word) ? [index] : [])),
    );
    expect(numbered[0], name).toEqual(numbered[1]);
  }
});

test("F21-14: without its picture, a screen is explained without numbers", () => {
  show("#/help");
  const part = screen.getByRole("region", { name: "Trace" });
  fireEvent.error(within(part).getByRole("img"));
  expect(part.querySelector("figure, .mark")).toBeNull();
  within(part).getByRole("heading", { name: "Values" });
  // The other pictures stay, and so do those of the other language.
  expect(screen.getAllByRole("img")).toHaveLength(SCREENS.length - 1);
  fireEvent.click(screen.getByRole("button", { name: "日本語" }));
  expect(screen.getAllByRole("img")).toHaveLength(SCREENS.length);
});
