import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App, Page } from "./App.tsx";
import type { Target } from "./api.ts";
import { hearNothing, receive, START, type Dashboard } from "./dashboard.ts";
import { about } from "./format.ts";
import { isSimulator } from "./simulator.ts";
import { answers, at, NOON, TARGET, THREADS } from "./samples.ts";

beforeEach(() => {
  window.location.hash = "";
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** Stand in for zri serve. Returns what the page has posted. */
function answer(status: number, body: object): object[] {
  const posted: object[] = [];
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url !== "/api/target") {
      return Response.json({ format: 1, runs: ["192.0.2.1:4243", "192.0.2.9:4243", "192.0.2.1:4243"].map((address) => ({ address })) });
    }
    posted.push(JSON.parse(String(options.body)));
    return Response.json({ format: 1, ...body }, { status });
  });
  return posted;
}

function enter(address: string) {
  fireEvent.change(screen.getByLabelText("Address of the target"), { target: { value: address } });
  fireEvent.click(screen.getByRole("button", { name: "Connect" }));
}

const dashboard = (target: Partial<Target> = {}) => receive(START, answers(0, 10, target), NOON);

function show(state: Dashboard, path = "#/") {
  window.location.hash = path;
  return render(<Page dashboard={state} />);
}

test("simulators are named, and real boards are not", () => {
  expect(["native_sim", "native_sim/native/64", "qemu_x86", "qemu_cortex_m3"].every(isSimulator)).toBe(true);
  expect(["frdm_mcxn947", "my_qemu_board"].some(isSimulator)).toBe(false);
  show(dashboard());
  expect(screen.queryByText(/real hardware/)).toBeNull();
  cleanup();
  show(dashboard({ firmware: { ...TARGET.firmware!, board: "qemu_x86" } }));
  screen.getByText(/do not represent the performance of real hardware/);
});

test("old values do not look like those of now", () => {
  const { container } = show(dashboard({ state: "disconnected", error: "Connection refused" }));
  screen.getByText("Disconnected");
  screen.getByText(/Connection refused.*The values below are from/);
  expect(container.querySelector(".stale")).not.toBeNull();
  cleanup();

  show(hearNothing(dashboard()));
  screen.getByText("zri serve does not answer");
  cleanup();

  show(dashboard({ state: "recording" }));
  screen.getByText("Recording a trace");
  expect(screen.queryByText("Disconnected")).toBeNull();
  cleanup();

  expect(show(dashboard()).container.querySelector(".stale")).toBeNull();
});

test("F09-9: answers of another version are not shown, and the page asks to be loaded again", async () => {
  let format = 1;
  const { target, threads, metrics } = answers(0, 10);
  const bodies: Record<string, object | null> = { target, threads: threads.data, metrics: metrics.data };
  vi.stubGlobal("fetch", async (url: string) => Response.json({ format, ...bodies[url.replace("/api/", "")] }));
  render(<App />);
  await screen.findByText("Connected");
  screen.getByText("Fullest memory");

  format = 2;
  const alert = await screen.findByRole("alert", {}, { timeout: 3000 });
  expect(alert.textContent).toContain("zri serve is now another version. Reload this page.");
  within(alert).getByRole("button", { name: "Reload" });
  screen.getByText("Another version");
  expect(screen.queryByText("Fullest memory")).toBeNull();
  expect(document.body.textContent).not.toContain(TARGET.address);

  format = 1; // the version before is back
  await screen.findByText("Connected", {}, { timeout: 3000 });
  expect(screen.queryByRole("alert")).toBeNull();
});

test("F09-9: a request is not taken for done when another version answers", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ format: 2 }));
  show(dashboard());
  fireEvent.click(screen.getByRole("button", { name: "Change target" }));
  enter("192.0.2.1");
  await screen.findByText("Not changed: zri serve is now another version. Reload this page.");
});

test("without a target, the page asks for one and shows no fault", async () => {
  const posted = answer(200, {});
  const none = answers(0, 0, { address: null, state: "no_target", firmware: null, updated: null, uptime_ms: null });
  none.threads = none.metrics = { data: null, missing: "no target has been chosen" };
  const { container } = show(receive(START, none, NOON));
  screen.getByText("No target");
  expect(screen.queryByText(/No connection/)).toBeNull();
  expect(container.querySelector(".stale")).toBeNull();
  await vi.waitFor(() => expect(container.querySelectorAll("option")).toHaveLength(2)); // each address once

  enter(" 192.0.2.1 ");
  await vi.waitFor(() => expect(posted).toEqual([{ host: "192.0.2.1" }]));
});

test("another target can be chosen on every screen", async () => {
  const posted = answer(400, { error: "port must be a whole number from 1 to 65535" });
  for (const path of ["#/", "#/metrics", "#/threads", "#/history", "#/boot", "#/trace"]) {
    show(dashboard(), path);
    screen.getByRole("button", { name: "Change target" });
    cleanup();
  }
  show(dashboard());
  expect(screen.queryByLabelText("Address of the target")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Change target" }));
  enter("192.0.2.1:99999");
  await screen.findByText(/^Not changed: port must be/);
  expect(posted).toEqual([{ host: "192.0.2.1", port: 99999 }]);

  for (const wrong of ["192.0.2.1:", "http://192.0.2.1", "a b", "fe80::1"]) {
    enter(wrong);
    await screen.findByText(/^Not changed: write a name or an IPv4 address/);
  }
  expect(posted).toHaveLength(1);

  answer(200, {});
  enter("board.local:4244");
  await vi.waitFor(() => expect(screen.queryByLabelText("Address of the target")).toBeNull()); // closed again
});

test("the overview warns about what needs attention", () => {
  const gaps = [
    { start: at(-9), end: at(-8), restarted: false },
    { start: at(-7), end: at(-5), restarted: true },
  ];
  show(dashboard({ gaps, elf_error: "not an ELF file" }));
  const warnings = within(screen.getByRole("region", { name: "Warnings" })).getAllByRole("listitem");
  expect(warnings.map((item) => item.textContent)).toEqual([
    "worker has used 80.1% of its stack (801 of 1,000 B).",
    expect.stringMatching(/^The target has started again once\./),
    expect.stringMatching(/not an ELF file$/),
  ]);
});

test("F19-7: memory that is running out is shown, with an estimate of the time that is left", () => {
  const state = structuredClone(answers(0));
  const [heap] = state.metrics.data!.sources.heap.items;
  const memory = (name: string, left_ms: number | null) => ({ ...heap!, id: name, name, falling: { since: at(-9), left_ms } });
  state.metrics.data!.sources.heap.items = [heap!, memory("messages", 130_000), memory("full", null)];
  state.metrics.data!.sources.slab.items = [memory("frames", 3 * 86_400_000)];
  const dashboard = receive(START, state, NOON);

  show(dashboard);
  const warnings = within(screen.getByRole("region", { name: "Warnings" })).getAllByRole("listitem");
  expect(warnings.map((item) => item.textContent).slice(1)).toEqual([
    expect.stringMatching(/^messages is running out: .* since \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\. .* in about 2 minutes\.$/),
    expect.stringMatching(/^full is nearly used up: .* does not come back\. 300 B are free\.$/),
    expect.stringMatching(/^frames is running out: .* in about 3 days\.$/),
  ]);
  cleanup();

  show(dashboard, "#/metrics");
  const badges = ["demo_heap", "messages", "full", "frames"].map(
    (name) => screen.getByRole("row", { name: new RegExp(`^${name}`) }).querySelector(".badge")?.textContent,
  );
  expect(badges).toEqual([undefined, "Full in about 2 minutes", "Nearly used up", "Full in about 3 days"]);
});

test("a time that is left is rounded", () => {
  const minute = 60_000;
  const times = [0.9 * minute, minute, 89 * minute, 90 * minute, 47 * 60 * minute, 48 * 60 * minute, 5e4 * 1440 * minute];
  expect(times.map(about)).toEqual([
    "less than a minute", "about 1 minute", "about 89 minutes", "about 2 hours", "about 47 hours", "about 2 days", "about 50,000 days",
  ]);
});

test("without problems, there are no warnings", () => {
  const calm = answers(0);
  calm.threads = { data: { ...THREADS, threads: THREADS.threads.slice(1) }, missing: null };
  show(receive(START, calm, NOON));
  expect(screen.queryByRole("region", { name: "Warnings" })).toBeNull();
});

test("what is not collected is not shown as 0", () => {
  show(dashboard(), "#/metrics");
  const stats = screen.getByRole("region", { name: /Statistics/ });
  expect(stats.textContent).toContain("Not collected. The firmware needs CONFIG_STATS=y.");
  expect(screen.getByRole("region", { name: "Memory slabs" }).textContent).toContain("The firmware has none.");
});

test("network values that are 0 are shown on request", () => {
  show(dashboard(), "#/metrics");
  expect(screen.queryByText("eth0: errors")).toBeNull();
  fireEvent.click(screen.getByRole("checkbox"));
  screen.getByText("eth0: errors");
});

test("a chosen value is drawn with its change", () => {
  show(dashboard(), "#/metrics");
  const trend = screen.getByRole("region", { name: "Trend" });
  within(trend).getByText("Load of CPU 0");
  fireEvent.click(screen.getByRole("button", { name: "eth0: bytes_sent" }));
  within(trend).getByText("eth0: bytes_sent");
  within(trend).getByText("+500");
  fireEvent.click(screen.getByRole("button", { name: "demo_heap" }));
  within(trend).getByText("Used in demo_heap");
});

test("the values of a chart can be read with the keyboard and in a table", () => {
  const later = receive(dashboard(), answers(1, 30), NOON + 1000);
  show(later, "#/metrics");
  const trend = within(screen.getByRole("region", { name: "Trend" }));
  const chart = trend.getByRole("img");
  fireEvent.keyDown(chart, { key: "ArrowLeft" });
  expect(trend.getByRole("status").textContent).toMatch(/^10\.0%/);
  fireEvent.keyDown(chart, { key: "ArrowRight" });
  expect(trend.getByRole("status").textContent).toMatch(/^30\.0%/);
});

test("threads", () => {
  show(dashboard(), "#/threads");
  const [, ...rows] = screen.getAllByRole("row");
  expect(rows).toHaveLength(3);
  expect(rows[0]!.textContent).toMatch(/worker25\.0%5801 B \(80\.1%\)1,000 BStack low/);
  expect(rows[1]!.textContent).not.toContain("Stack low"); // exactly 80%
  expect(rows[2]!.textContent).toMatch(/odd–-2not measured/);
});

test("a feature that the firmware lacks says what turns it on", () => {
  const given = answers(0);
  given.threads = { data: null, missing: "Build it with CONFIG_ZRI_THREADS=y." };
  show(receive(START, given, NOON), "#/threads");
  screen.getByText(/CONFIG_ZRI_THREADS=y/);
});
