import type { UsageChange, UsageComparison } from "./api.ts";
import { ChangeTable, Names, Origins, Verdict, type ChangeRow } from "./comparison.tsx";
import { bytes, percent, UNKNOWN } from "./format.ts";
import { useText } from "./language.tsx";
import type { Messages } from "./messages.ts";

const USAGE_FORMAT = 2; // The same number is in host/zri/result_file.py.

/** Tell whether a file is a result of zri usage. A broken file is not: zri serve then says what is wrong with it. */
export async function isUsage(file: File | undefined): Promise<boolean> {
  try {
    return JSON.parse(await file!.text()).format === USAGE_FORMAT;
  } catch {
    return false;
  }
}

const LOAD = "(all but idle)"; // The same name is in host/zri/compare_usage.py.

export function UsageView({ comparison }: { comparison: UsageComparison }) {
  const t = useText();
  const { old, new: now, warnings, worse, lacking, cpu, stacks, heaps, stack_sizes, added, removed } = comparison;
  const names = (changes: UsageChange[]) => changes.filter((change) => change.worse).map((change) => change.name);
  const loads = cpu.map((change) => (change.name === LOAD ? { ...change, name: t.usage.allButIdle } : change));
  const more = [
    ...names(loads).map(t.usage.cpuOf),
    ...names(stacks).map(t.usage.stackOf),
    ...names(heaps),
  ];
  /** Say "thread main" and "heap demo_heap", as zri serve names what was added or removed, in this language. */
  const item = (text: string) => {
    const [, kind, name] = /^(thread|heap) ([\s\S]*)$/.exec(text) ?? [];
    return kind ? t.usage.item(kind as "thread" | "heap", name!) : text;
  };
  const points = (value: number) => t.usage.points(`${sign(value)}${value.toFixed(1)}`);
  const period = ({ start_ms, end_ms }: UsageComparison["old"]) =>
    t.usage.period(seconds(end_ms - start_ms), seconds(start_ms));
  return (
    <div className="comparison">
      {lacking.length > 0 && (
        <Verdict bad>
          {t.usage.lacking(lacking.map((kind) => t.usage.kinds[kind] ?? kind))}
        </Verdict>
      )}
      {worse && <Verdict bad>{t.usage.usesMore(more.join(", "))}</Verdict>}
      {!worse && lacking.length === 0 && <Verdict bad={false}>{t.usage.nothingMore}</Verdict>}
      <Origins
        {...{ old, now, warnings, reasons: comparison.warning_reasons }}
        simulator={t.usage.simulatorCpu}
      />
      <p className="note">
        {t.usage.measured(period(old), period(now))}
      </p>
      <ChangeTable title={t.usage.cpu} rows={loads.map((change) => row(change, percent, points, t))} />
      <ChangeTable title={t.usage.stacks} rows={stacks.map((change) => row(change, bytes, moreBytes, t))} />
      <ChangeTable title={t.usage.heaps} rows={heaps.map((change) => row(change, bytes, moreBytes, t))} />
      <ChangeTable title={t.usage.stackSizes} rows={stack_sizes.map((change) => row(change, bytes, moreBytes, t))} />
      <Names title={t.comparison.added} names={added.map(item)} />
      <Names title={t.comparison.removed} names={removed.map(item)} />
    </div>
  );
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

const sign = (value: number) => (value > 0 ? "+" : "");
const moreBytes = (value: number) => `${sign(value)}${bytes(value)}`;

function row(
  change: UsageChange,
  show: (value: number | null) => string,
  difference: (value: number) => string,
  t: Messages,
): ChangeRow {
  return {
    name: change.name,
    old: show(change.old),
    now: show(change.new),
    difference: change.increase === null ? UNKNOWN : difference(change.increase),
    mark: change.worse && t.usage.moreMark,
  };
}
