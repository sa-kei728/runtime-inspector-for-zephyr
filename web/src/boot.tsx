import { useState, type FormEvent } from "react";
import { post, type Answer, type Boot, type Comparison, type Step, type TimeChange, type UsageComparison } from "./api.ts";
import { Meter } from "./charts.tsx";
import { ChangeTable, Names, Origins, Verdict } from "./comparison.tsx";
import { useAnswer } from "./dashboard.ts";
import { FileField } from "./file.tsx";
import { ms, number, UNKNOWN } from "./format.ts";
import { useText } from "./language.tsx";
import { COMPARE_LIMITS } from "./limits.ts";
import { say, type Messages } from "./messages.ts";
import { Missing } from "./screens.tsx";
import { isUsage, UsageView } from "./usage.tsx";

export function BootScreen() {
  const t = useText();
  const boot = useAnswer<Boot>("boot");
  return (
    <>
      {boot.data ? <BootCard boot={boot.data} /> : <Missing title={t.boot.title} reason={boot.missing} why={boot.why} />}
      <CompareCard running={boot.data} />
    </>
  );
}

const nameOf = (step: Step) => (step.device ? `${step.function} (${step.device})` : step.function);

export function BootCard({ boot }: { boot: Boot }) {
  const t = useText();
  const [byTime, setByTime] = useState(false);
  const numbered = boot.steps.map((step, i) => ({ step, position: i + 1 }));
  const rows = byTime ? numbered.toSorted((a, b) => (b.step.ms ?? -1) - (a.step.ms ?? -1)) : numbered;
  const longest = Math.max(...boot.steps.map((step) => step.ms ?? 0));
  const from = boot.counted_from_step;
  const reached = (time: number | null, otherwise: string) =>
    time !== null ? ms(time) : from === null ? t.boot.unknown : otherwise;

  return (
    <section className="card" aria-label={t.boot.title}>
      <h2>{t.boot.running}</h2>
      <dl>
        <dt>{t.boot.main}</dt>
        <dd>{reached(boot.main_ms, t.boot.notReached)}</dd>
        <dt>{t.boot.ready}</dt>
        <dd>{reached(boot.ready_ms, t.boot.notCalled)}</dd>
      </dl>
      {from !== null && (
        <p className="note">
          {t.boot.countedFrom(from, boot.steps[from - 1]!.function)}
        </p>
      )}
      <p className="controls">
        <label>
          <input type="checkbox" checked={byTime} onChange={(event) => setByTime(event.target.checked)} />{" "}
          {t.boot.slowestFirst}
        </label>
        <button type="button" disabled={!boot.result} onClick={() => save(boot)}>
          {t.boot.save}
        </button>
        {!boot.result && (
          <span className="note">
            {t.boot.needsElf}
          </span>
        )}
      </p>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th className="number">#</th>
              <th>{t.boot.level}</th>
              <th className="number">{t.boot.time}</th>
              <th />
              <th>{t.boot.function}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ step, position }) => (
              <tr key={position}>
                <td className="number">{position}</td>
                <td>{step.level}</td>
                <td className="number">{ms(step.ms, t.notMeasurable)}</td>
                <td>
                  <Meter share={step.ms === null || longest === 0 ? null : (step.ms * 100) / longest} />
                </td>
                <th scope="row">{nameOf(step)}</th>
                <td>{step.result !== 0 && <span className="badge critical">{t.boot.failed(step.result)}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {boot.lost > 0 && (
        <p className="note">{t.boot.lost(boot.lost)}</p>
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

/** Why the page itself does not send a comparison. */
class Refusal extends Error {
  constructor(readonly why: (t: Messages) => string) {
    super();
  }
}

async function read(form: FormData, field: "old" | "new"): Promise<object> {
  const file = form.get(field) as File;
  if (!file.name) throw new Refusal((t) => t.compare.chooseResult(field));
  try {
    return JSON.parse(await file.text());
  } catch {
    throw new Refusal((t) => t.compare.notJson(file.name));
  }
}

// What to say is kept as a function, so that it follows the language.
type Outcome =
  | { boots: Answer<Comparison> }
  | { usages: Answer<UsageComparison> }
  | { refused: (t: Messages) => string };

export function CompareCard({ running }: { running: Boot | null }) {
  const t = useText();
  const [usesFile, setUsesFile] = useState(false);
  const [ofUsage, setOfUsage] = useState(false); // whether the old result is one of zri usage
  const [outcome, setOutcome] = useState<Outcome | null>(null);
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
      setOutcome(answer);
    } catch (error) {
      setOutcome({ refused: error instanceof Refusal ? error.why : () => (error as Error).message });
    }
  };

  return (
    <section className="card" aria-label={t.compare.title}>
      <h2>{ofUsage ? t.compare.more : t.compare.slower}</h2>
      <form onSubmit={submit}>
        <FileField
          label={t.compare.old}
          name="old"
          onChange={async (event) => setOfUsage(await isUsage(event.target.files?.[0]))}
        />
        <label>
          <input
            type="checkbox"
            checked={!needsFile}
            disabled={!canUseRunning}
            onChange={(event) => setUsesFile(!event.target.checked)}
          />{" "}
          {t.compare.withRunning}
        </label>
        {needsFile && <FileField label={t.compare.new} name="new" />}
        <LimitFields ofUsage={ofUsage} />
        <button type="submit">{t.compare.compare}</button>
      </form>
      {ofUsage && (
        <p className="note">{t.compare.usageNote}</p>
      )}
      {outcome && <OutcomeView outcome={outcome} />}
    </section>
  );
}

function LimitFields({ ofUsage }: { ofUsage: boolean }) {
  const t = useText();
  return (
    <>
      <label>
        {ofUsage ? t.compare.allowMemory : t.compare.allowTime}{" "}
        <input type="number" name="percent" min="0" step="any" defaultValue={COMPARE_LIMITS.percent} required />
        {t.compare.or}
      </label>
      {ofUsage ? (
        <>
          <label>
            <input type="number" name="bytes" aria-label={t.compare.bytes} min="0" step="any" defaultValue={COMPARE_LIMITS.bytes} required />{" "}
            {t.compare.bytesAnd}
          </label>
          <label>
            {t.compare.cpuBy} <input type="number" name="cpu" min="0" step="any" defaultValue={COMPARE_LIMITS.cpu} required />{" "}
            {t.compare.points}
          </label>
        </>
      ) : (
        <label>
          <input type="number" name="ms" aria-label={t.compare.ms} min="0" step="any" defaultValue={COMPARE_LIMITS.ms} required /> ms
        </label>
      )}
    </>
  );
}

function OutcomeView({ outcome }: { outcome: Outcome }) {
  const t = useText();
  const cannot = (problem: string) => <p role="alert">{t.compare.cannot(problem)}</p>;
  if ("refused" in outcome) return cannot(outcome.refused(t));
  const { missing, why } = "boots" in outcome ? outcome.boots : outcome.usages;
  if (missing !== null) return cannot(say(t, missing, why));
  if ("boots" in outcome) return outcome.boots.data && <ComparisonView comparison={outcome.boots.data} />;
  return outcome.usages.data && <UsageView comparison={outcome.usages.data} />;
}

export function ComparisonView({ comparison }: { comparison: Comparison }) {
  const t = useText();
  const { old, new: now, changed, not_comparable, added, removed, results, same_time } = comparison;
  const reached = comparison.reached.map((change) =>
    change.name === "ready" ? { ...change, name: t.comparison.ready } : change,
  );
  const slower = [...changed, ...reached].filter((change) => change.slower);
  return (
    <div className="comparison">
      <Verdict bad={comparison.worse}>
        {comparison.no_longer_ready
          ? t.comparison.notReady
          : slower.length > 0
            ? t.comparison.slower(slower.map((change) => change.name).join(", "))
            : t.comparison.nothingSlower}
      </Verdict>
      <Origins
        {...{ old, now, warnings: comparison.warnings, reasons: comparison.warning_reasons }}
        simulator={t.comparison.simulatorTimes}
      />
      <Changes title={t.comparison.changed} changes={changed} />
      <Changes title={t.comparison.reached} changes={reached} />
      <Changes title={t.comparison.notComparable} changes={not_comparable} />
      <Names title={t.comparison.added} names={added.map((step) => timeOf(step, t))} />
      <Names title={t.comparison.removed} names={removed.map((step) => timeOf(step, t))} />
      {results.length > 0 && (
        <>
          <h3>{t.comparison.anotherResult}</h3>
          <ul>
            {results.map((result, i) => (
              <li key={i}>
                {result.name}: {result.old} → {result.new} {result.new !== 0 && result.old === 0 && <strong>{t.comparison.newlyFailed}</strong>}
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="note">{t.comparison.sameTime(same_time)}</p>
    </div>
  );
}

const timeOf = (step: Step, t: Messages) => `${nameOf(step)}: ${ms(step.ms, t.notMeasurable)}`;

function Changes({ title, changes }: { title: string; changes: TimeChange[] }) {
  const t = useText();
  const time = (value: number | null) => (value === null ? UNKNOWN : ms(value));
  const rows = changes.map((change) => ({
    name: change.name,
    old: time(change.old_ms),
    now: time(change.new_ms),
    difference: difference(change),
    mark: change.slower && t.comparison.slowerMark,
  }));
  return <ChangeTable title={title} rows={rows} />;
}

function difference({ old_ms, increase_ms }: TimeChange): string {
  if (increase_ms === null) return UNKNOWN;
  const sign = increase_ms > 0 ? "+" : "";
  const share = old_ms ? ` (${sign}${number(Number(((increase_ms * 100) / old_ms).toFixed(1)))}%)` : "";
  return `${sign}${ms(increase_ms)}${share}`;
}
