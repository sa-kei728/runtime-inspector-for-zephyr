import type { UsageChange, UsageComparison } from "./api.ts";
import { ChangeTable, Names, Origins, Verdict, type ChangeRow } from "./comparison.tsx";
import { bytes, percent, UNKNOWN } from "./format.ts";

const USAGE_FORMAT = 2; // The same number is in host/zri/result_file.py.

/** Tell whether a file is a result of zri usage. A broken file is not: zri serve then says what is wrong with it. */
export async function isUsage(file: File | undefined): Promise<boolean> {
  try {
    return JSON.parse(await file!.text()).format === USAGE_FORMAT;
  } catch {
    return false;
  }
}

export function UsageView({ comparison }: { comparison: UsageComparison }) {
  const { old, new: now, warnings, worse, lacking, cpu, stacks, heaps, stack_sizes, added, removed } = comparison;
  const names = (changes: UsageChange[], prefix = "") =>
    changes.filter((change) => change.worse).map((change) => prefix + change.name);
  const more = [...names(cpu, "CPU of "), ...names(stacks, "stack of "), ...names(heaps)];
  return (
    <div className="comparison">
      {lacking.length > 0 && (
        <Verdict bad>
          Cannot judge everything: the new result has no {lacking.join(" and ")}, but the old one has. Build both with the
          same settings.
        </Verdict>
      )}
      {worse && <Verdict bad>Uses more: {more.join(", ")}</Verdict>}
      {!worse && lacking.length === 0 && <Verdict bad={false}>Nothing uses more than allowed.</Verdict>}
      <Origins
        {...{ old, now, warnings }}
        simulator="A simulator took at least one of them. Its CPU use does not represent the performance of real hardware."
      />
      <p className="note">
        Measured: old {period(old)}, new {period(now)}
      </p>
      <ChangeTable title="CPU" rows={cpu.map((change) => row(change, percent, points))} />
      <ChangeTable title="Stack, most used" rows={stacks.map((change) => row(change, bytes, moreBytes))} />
      <ChangeTable title="Heap, most used" rows={heaps.map((change) => row(change, bytes, moreBytes))} />
      <ChangeTable title="Another size of the stack" rows={stack_sizes.map((change) => row(change, bytes, moreBytes))} />
      <Names title="Added" names={added} />
      <Names title="Removed" names={removed} />
    </div>
  );
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;
const period = ({ start_ms, end_ms }: UsageComparison["old"]) =>
  `for ${seconds(end_ms - start_ms)}, from ${seconds(start_ms)} after the boot`;

const sign = (value: number) => (value > 0 ? "+" : "");
const points = (value: number) => `${sign(value)}${value.toFixed(1)} points`;
const moreBytes = (value: number) => `${sign(value)}${bytes(value)}`;

function row(change: UsageChange, show: (value: number | null) => string, difference: (value: number) => string): ChangeRow {
  return {
    name: change.name,
    old: show(change.old),
    now: show(change.new),
    difference: change.increase === null ? UNKNOWN : difference(change.increase),
    mark: change.worse && "More",
  };
}
