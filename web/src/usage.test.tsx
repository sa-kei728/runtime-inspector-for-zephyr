import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { CompareCard } from "./boot.tsx";
import { BOOT, USAGE_COMPARISON } from "./samples.ts";
import { UsageView } from "./usage.tsx";

afterEach(cleanup);

const verdicts = () => screen.getAllByRole("status").map((verdict) => verdict.textContent);
const rows = () =>
  screen
    .getAllByRole("row")
    .map((row) => row.textContent)
    .filter((text) => !text?.startsWith("Name"));

test("F18-9: the verdict of a comparison of usage", () => {
  render(<UsageView comparison={USAGE_COMPARISON} />);
  expect(verdicts()).toEqual(["Nothing uses more than allowed."]);
  expect(rows()).toEqual(["work10.0%10.3%+0.3 points", "work400 B400 B0 B", "demo_heap–1,200 B–"]);
  screen.getByText("Measured: old for 10.0 s, from 5.0 s after the boot, new for 10.0 s, from 5.0 s after the boot");
  expect(screen.queryByText(/simulator/)).toBeNull();
  cleanup();

  const more = {
    ...USAGE_COMPARISON,
    old: { ...USAGE_COMPARISON.old, board: "qemu_x86" },
    warnings: ["the boards differ"],
    worse: true,
    cpu: [{ name: "work", old: 10, new: 30, increase: 20, worse: true }],
    stacks: [{ name: "work", old: 400, new: 900, increase: 500, worse: true }],
    heaps: [{ name: "demo_heap", old: 100, new: 1200, increase: 1100, worse: true }],
    added: ["thread extra"],
  };
  render(<UsageView comparison={more} />);
  expect(verdicts()).toEqual(["Uses more: CPU of work, stack of work, demo_heap"]);
  expect(rows()).toEqual([
    "work10.0%30.0%+20.0 pointsMore",
    "work400 B900 B+500 BMore",
    "demo_heap100 B1,200 B+1,100 BMore",
  ]);
  screen.getByText(/CPU use does not represent the performance of real hardware/);
  screen.getByText("the boards differ");
  screen.getByText("thread extra");
});

test("F18-9: a kind that only the old result has is never good news", () => {
  const lacking = { ...USAGE_COMPARISON, lacking: ["threads"], cpu: [], stacks: [] };
  render(<UsageView comparison={lacking} />);
  expect(verdicts()).toEqual([expect.stringMatching(/^Cannot judge everything: the new result has no threads/)]);
  cleanup();
  const heaps = [{ name: "demo_heap", old: 100, new: 1200, increase: 1100, worse: true }];
  render(<UsageView comparison={{ ...lacking, worse: true, heaps }} />);
  expect(verdicts()).toEqual([expect.stringMatching(/^Cannot judge/), "Uses more: demo_heap"]);
});

test("the form fits the kind of the old result", async () => {
  render(<CompareCard running={BOOT} />);
  const choose = (text: string) =>
    fireEvent.change(screen.getByLabelText("Old result"), { target: { files: [new File([text], "old.json")] } });
  expect(screen.queryByLabelText("New result")).toBeNull();

  choose('{"format": 2}');
  await screen.findByLabelText("New result"); // the running firmware has no such result
  screen.getByText("What uses more?");
  screen.getByLabelText("Allowed bytes");
  expect(screen.queryByLabelText("Allowed ms")).toBeNull();

  for (const other of ['{"format": 1}', "null", "no JSON"]) {
    choose('{"format": 2}');
    await screen.findByLabelText("Allowed bytes");
    choose(other);
    await waitFor(() => screen.getByLabelText("Allowed ms"));
    expect(screen.queryByLabelText("New result")).toBeNull();
  }
});
