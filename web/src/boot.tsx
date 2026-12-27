import { useState, type FormEvent } from "react";
import { post, type Answer, type Boot, type Comparison, type Step, type TimeChange, type UsageComparison } from "./api.ts";
import { Meter } from "./charts.tsx";
import { ChangeTable, Names, Origins, Verdict } from "./comparison.tsx";
import { useAnswer } from "./dashboard.ts";
import { ms, number, UNKNOWN } from "./format.ts";
import { Missing } from "./screens.tsx";
import { isUsage, UsageView } from "./usage.tsx";

export function BootScreen() {
  const boot = useAnswer<Boot>("boot");
  return (
    <>
      {boot.data ? <BootCard boot={boot.data} /> : <Missing title="Boot" reason={boot.missing} />}
      <CompareCard running={boot.data} />
    </>
  );
}

const nameOf = (step: Step) => (step.device ? `${step.function} (${step.device})` : step.function);

export function BootCard({ boot }: { boot: Boot }) {
  const [byTime, setByTime] = useState(false);
  const numbered = boot.steps.map((step, i) => ({ step, position: i + 1 }));
  const rows = byTime ? numbered.toSorted((a, b) => (b.step.ms ?? -1) - (a.step.ms ?? -1)) : numbered;
  const longest = Math.max(...boot.steps.map((step) => step.ms ?? 0));
  const from = boot.counted_from_step;
  const reached = (time: number | null, otherwise: string) =>
    time !== null ? ms(time) : from === null ? "unknown" : otherwise;

  return (
    <section className="card" aria-label="Boot">
      <h2>Boot of the running firmware</h2>
      <dl>
        <dt>main() reached after</dt>
        <dd>{reached(boot.main_ms, "not reached yet")}</dd>
        <dt>Ready after</dt>
        <dd>{reached(boot.ready_ms, "zri_app_ready() has not been called")}</dd>
      </dl>
      {from !== null && (
        <p className="note">
          Counted from the start of step {from} ({boot.steps[from - 1]!.function}), not from power-on.
        </p>
      )}
      <p className="controls">
        <label>
          <input type="checkbox" checked={byTime} onChange={(event) => setByTime(event.target.checked)} /> Slowest first
        </label>
        <button type="button" disabled={!boot.result} onClick={() => save(boot)}>
          Save this result
        </button>
        {!boot.result && (
          <span className="note">
            To save and compare it, start zri serve with --elf and the file from the build that is running.
          </span>
        )}
      </p>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th className="number">#</th>
              <th>Level</th>
              <th className="number">Time</th>
              <th />
              <th>Function</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ step, position }) => (
              <tr key={position}>
                <td className="number">{position}</td>
                <td>{step.level}</td>
                <td className="number">{ms(step.ms)}</td>
                <td>
                  <Meter share={step.ms === null || longest === 0 ? null : (step.ms * 100) / longest} />
                </td>
                <th scope="row">{nameOf(step)}</th>
                <td>{step.result !== 0 && <span className="badge critical">Failed ({step.result})</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {boot.lost > 0 && (
        <p className="note">Not recorded: {boot.lost} more. Raise CONFIG_ZRI_BOOT_RECORDS to record them.</p>
      )}
    </section>
  );
}

/** Let the browser save the file that boot --save would write. */
function save(boot: Boot) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(boot.result, null, 2) + "\n"], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `boot-${boot.fw}-${boot.time}.json`.replaceAll(/[^\w.+-]/g, "-");
  link.click();
  URL.revokeObjectURL(url);
}

async function read(form: FormData, field: string): Promise<object> {
  const file = form.get(field) as File;
  if (!file.name) throw new Error(`Choose the ${field} result.`);
  try {
    return JSON.parse(await file.text());
  } catch {
    throw new Error(`${file.name} is not a saved result: it is not JSON.`);
  }
}

type Shown = { boots: Answer<Comparison> } | { usages: Answer<UsageComparison> };

export function CompareCard({ running }: { running: Boot | null }) {
  const [usesFile, setUsesFile] = useState(false);
  const [ofUsage, setOfUsage] = useState(false); // whether the old result is one of zri usage
  const [missing, setMissing] = useState<string | null>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const result = running?.result ?? null;
  const canUseRunning = result !== null && !ofUsage;
  const needsFile = usesFile || !canUseRunning;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const limits = Object.fromEntries(
      (ofUsage ? ["percent", "bytes", "cpu"] : ["percent", "ms"]).map((name) => [`limit_${name}`, Number(form.get(name))]),
    );
    try {
      const request = {
        old: await read(form, "old"),
        new: needsFile ? await read(form, "new") : result,
        ...limits,
      };
      const answer = ofUsage
        ? { usages: await post<UsageComparison>("compare-usage", request) }
        : { boots: await post<Comparison>("compare", request) };
      setShown(answer);
      setMissing(null);
    } catch (error) {
      setShown(null);
      setMissing((error as Error).message);
    }
  };
  const problem = missing ?? (shown && ("boots" in shown ? shown.boots : shown.usages).missing);

  return (
    <section className="card" aria-label="Compare">
      <h2>{ofUsage ? "What uses more?" : "What got slower?"}</h2>
      <form onSubmit={submit}>
        <label>
          Old result{" "}
          <input
            type="file"
            name="old"
            accept=".json"
            onChange={async (event) => setOfUsage(await isUsage(event.target.files?.[0]))}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={!needsFile}
            disabled={!canUseRunning}
            onChange={(event) => setUsesFile(!event.target.checked)}
          />{" "}
          Compare it with the running firmware
        </label>
        {needsFile && (
          <label>
            New result <input type="file" name="new" accept=".json" />
          </label>
        )}
        <label>
          Allow {ofUsage ? "memory" : "a time"} to grow by{" "}
          <input type="number" name="percent" min="0" step="any" defaultValue="10" required />% or
        </label>
        {ofUsage ? (
          <>
            <label>
              <input type="number" name="bytes" aria-label="Allowed bytes" min="0" step="any" defaultValue="128" required />{" "}
              bytes, and
            </label>
            <label>
              CPU use by <input type="number" name="cpu" min="0" step="any" defaultValue="1" required /> points
            </label>
          </>
        ) : (
          <label>
            <input type="number" name="ms" aria-label="Allowed ms" min="0" step="any" defaultValue="1" required /> ms
          </label>
        )}
        <button type="submit">Compare</button>
      </form>
      {ofUsage && (
        <p className="note">This is a result of zri usage. To compare it, choose a second one as the new result.</p>
      )}
      {problem && <p role="alert">Cannot compare: {problem}</p>}
      {shown && "boots" in shown && shown.boots.data && <ComparisonView comparison={shown.boots.data} />}
      {shown && "usages" in shown && shown.usages.data && <UsageView comparison={shown.usages.data} />}
    </section>
  );
}

export function ComparisonView({ comparison }: { comparison: Comparison }) {
  const { old, new: now, changed, reached, not_comparable, added, removed, results, same_time } = comparison;
  const slower = [...changed, ...reached].filter((change) => change.slower);
  return (
    <div className="comparison">
      <Verdict bad={comparison.worse}>
        {comparison.no_longer_ready
          ? "Not ready: the new result was saved before zri_app_ready() was called, or it is never called."
          : slower.length > 0
            ? `Slower: ${slower.map((change) => change.name).join(", ")}`
            : "Nothing got slower by more than allowed."}
      </Verdict>
      <Origins
        {...{ old, now, warnings: comparison.warnings }}
        simulator="A simulator took at least one of them. Its times do not represent the performance of real hardware."
      />
      <Changes title="Steps with another time" changes={changed} />
      <Changes title="Reached after" changes={reached} />
      <Changes title="Cannot be compared" changes={not_comparable} />
      <Names title="Added" names={added.map(timeOf)} />
      <Names title="Removed" names={removed.map(timeOf)} />
      {results.length > 0 && (
        <>
          <h3>Another result</h3>
          <ul>
            {results.map((result, i) => (
              <li key={i}>
                {result.name}: {result.old} → {result.new} {result.new !== 0 && result.old === 0 && <strong>newly failed</strong>}
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="note">Steps with the same time: {same_time}</p>
    </div>
  );
}

const timeOf = (step: Step) => `${nameOf(step)}: ${ms(step.ms)}`;

function Changes({ title, changes }: { title: string; changes: TimeChange[] }) {
  const time = (value: number | null) => (value === null ? UNKNOWN : ms(value));
  const rows = changes.map((change) => ({
    name: change.name,
    old: time(change.old_ms),
    now: time(change.new_ms),
    difference: difference(change),
    mark: change.slower && "Slower",
  }));
  return <ChangeTable title={title} rows={rows} />;
}

function difference({ old_ms, increase_ms }: TimeChange): string {
  if (increase_ms === null) return UNKNOWN;
  const sign = increase_ms > 0 ? "+" : "";
  const share = old_ms ? ` (${sign}${number(Number(((increase_ms * 100) / old_ms).toFixed(1)))}%)` : "";
  return `${sign}${ms(increase_ms)}${share}`;
}
