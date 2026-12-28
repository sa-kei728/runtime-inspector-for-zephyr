import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Page } from "./App.tsx";
import { receive, START, type Dashboard } from "./dashboard.ts";
import { LanguageProvider } from "./language.tsx";
import { en, ja } from "./messages.ts";
import { answers, NOON } from "./samples.ts";

const KINDS = ["cpu", "heap", "slab", "stats", "net"] as const;

beforeEach(() => {
  window.location.hash = "#/metrics";
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const state = (seconds = 0) => receive(START, answers(seconds), NOON);

const page = (dashboard: Dashboard) => (
  <LanguageProvider>
    <Page dashboard={dashboard} />
  </LanguageProvider>
);

function show(dashboard: Dashboard = state(), language: "en" | "ja" = "en") {
  vi.stubGlobal("localStorage", { getItem: () => language, setItem: () => {} });
  return render(page(dashboard));
}

const mark = (kind: (typeof KINDS)[number] = "heap", t = en) => screen.getByRole("button", { name: t.hint(t.sources[kind]) });
const heading = (name: string) => screen.getByRole("heading", { level: 2, name });
const shown = () => screen.queryByRole("tooltip");
const texts = () => [...shown()!.querySelectorAll("p")].map((text) => text.textContent);

/** A press as a browser reports it, with the focus that comes after it. */
function press(element: HTMLElement, pointerType: "mouse" | "touch") {
  fireEvent.pointerDown(element, { pointerType });
  fireEvent.focus(element);
  fireEvent.click(element, { detail: 1 });
}

test("F22-1: a mouse over each of the five headings shows its explanation, and leaving hides it", () => {
  show();
  for (const kind of KINDS) {
    expect(shown()).toBeNull();
    fireEvent.pointerEnter(heading(en.sources[kind]).parentElement!, { pointerType: "mouse" });
    const { what, watch, columns } = en.about[kind];
    expect(texts()).toEqual([what, watch, columns]);
    fireEvent.pointerLeave(heading(en.sources[kind]).parentElement!, { pointerType: "mouse" });
    expect(shown()).toBeNull();
  }
});

test("F22-2: the explanations name the columns of their tables, which have none of their own", () => {
  for (const t of [en, ja]) {
    const { used, free, mostUsed, change, load } = t.metrics;
    expect(t.about.cpu.columns).toContain(load);
    for (const word of [used, free, mostUsed]) {
      expect(t.about.heap.columns).toContain(word);
      expect(t.about.slab.columns).toContain(word);
    }
    expect(t.about.stats.columns).toContain(change);
    expect(t.about.net.columns).toContain(change);
  }
});

test("F22-4: every heading has a mark before anything is hovered", () => {
  show();
  for (const kind of KINDS) {
    expect(mark(kind).textContent).toBe("?");
    expect(mark(kind).getAttribute("aria-expanded")).toBe("false");
  }
});

test("F22-5: the keyboard shows the explanation, and Escape hides it", () => {
  show();
  const button = mark();
  fireEvent.focus(button);
  expect(button.getAttribute("aria-describedby")).toBe(shown()!.id);
  fireEvent.keyDown(button, { key: "Escape" });
  expect(shown()).toBeNull();
  // Enter and Space click without a pointer: they show it again, and hide it.
  fireEvent.click(button);
  expect(shown()).not.toBeNull();
  fireEvent.click(button);
  expect(shown()).toBeNull();
  // And it goes with the focus.
  fireEvent.focus(button);
  fireEvent.blur(button);
  expect(shown()).toBeNull();
});

test("F22-5: Escape hides also what the mouse shows", () => {
  show();
  fireEvent.pointerEnter(heading(en.sources.net).parentElement!, { pointerType: "mouse" });
  fireEvent.keyDown(document.body, { key: "Escape" });
  expect(shown()).toBeNull();
});

test("F22-6: a finger shows the explanation by pressing the mark, and hides it by pressing again or elsewhere", () => {
  show();
  const button = mark();
  // A finger "enters" the heading too, which is not hovering.
  fireEvent.pointerEnter(heading(en.sources.heap).parentElement!, { pointerType: "touch" });
  expect(shown()).toBeNull();
  press(button, "touch");
  expect(shown()).not.toBeNull();
  // A press on the explanation itself keeps it.
  fireEvent.blur(button, { relatedTarget: shown() });
  fireEvent.click(shown()!);
  expect(shown()).not.toBeNull();
  press(button, "touch");
  expect(shown()).toBeNull();
  press(button, "touch");
  fireEvent.click(heading(en.sources.net));
  expect(shown()).toBeNull();
});

test("F22-6: a click with a mouse keeps what hovering has shown", () => {
  show();
  fireEvent.pointerEnter(heading(en.sources.heap).parentElement!, { pointerType: "mouse" });
  press(mark(), "mouse");
  expect(shown()).not.toBeNull();
});

test("F22-7: new values leave the explanation on the screen", () => {
  const { rerender } = show();
  press(mark("cpu"), "touch");
  const before = shown();
  rerender(page(receive(state(), answers(1), NOON + 1000)));
  expect(shown()).toBe(before);
});

test("F22-8: the explanation is never wider than its card", () => {
  const css = readFileSync(resolve("src/style.css"), "utf8");
  // jsdom does not lay out. The browser test (web/e2e) measures it on a narrow screen.
  expect(css).toMatch(/\.hint \{[^}]*position: relative/);
  expect(css).toMatch(/\.hint-text \{[^}]*left: 0;[^}]*max-width: min\(420px, 100%\)/);
});

test("F22-9: a kind that the firmware does not collect, or that has nothing, is explained too", () => {
  const given = state();
  given.metrics.data!.sources.net = { collected: false, needs: "CONFIG_NET_STATISTICS=y", items: [] };
  given.metrics.data!.sources.slab.items = [];
  show(given);
  const net = within(screen.getByRole("region", { name: en.sources.net }));
  net.getByText(/CONFIG_NET_STATISTICS=y/);
  fireEvent.focus(mark("net"));
  expect(texts()[0]).toBe(en.about.net.what);
  fireEvent.blur(mark("net"));
  fireEvent.focus(mark("slab"));
  expect(texts()[0]).toBe(en.about.slab.what);
});

test("F22-10: the explanation is in the chosen language", () => {
  show(state(), "ja");
  for (const kind of KINDS) {
    fireEvent.focus(mark(kind, ja));
    const { what, watch, columns } = ja.about[kind];
    expect(texts()).toEqual([what, watch, columns]);
    fireEvent.blur(mark(kind, ja));
  }
  cleanup();
  show(state(), "en");
  fireEvent.focus(mark("cpu"));
  expect(texts()[0]).toBe(en.about.cpu.what);
});

test("F22-2: each explanation says what the value is, and when to watch out", () => {
  for (const kind of KINDS) {
    expect(en.about[kind].what).not.toBe("");
    expect(en.about[kind].watch).toMatch(/^Watch out when /);
    expect(ja.about[kind].what).not.toBe("");
    expect(ja.about[kind].watch).toMatch(/注意してください|疑ってください/);
  }
});

test("F22-3: a term is explained where it is used, or not used", () => {
  const all = (kind: (typeof KINDS)[number], t = en) => Object.values(t.about[kind]).join(" ");
  for (const kind of KINDS) {
    expect(all(kind)).not.toMatch(/idle|thread|alloc|k_malloc|segment|packet/i);
    expect(all(kind, ja)).not.toMatch(/アイドル|スレッド|k_malloc|セグメント|パケット|確保|解放/);
  }
  // The terms that they use come with their meaning.
  for (const [kind, term] of [["cpu", "priority ("], ["slab", "blocks ("], ["stats", "drivers ("], ["stats", "STATS, a list"], ["net", "network interface ("]] as const) {
    expect(all(kind)).toContain(term);
  }
  for (const [kind, term] of [["cpu", "優先度("], ["slab", "ブロック("], ["stats", "ドライバー("], ["stats", "STATS("], ["net", "ネットワークインターフェース("]] as const) {
    expect(all(kind, ja)).toContain(term);
  }
});
