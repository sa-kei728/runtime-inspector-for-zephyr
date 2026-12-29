// What zri serve has kept, also of the runs before this one.

import { useState } from "react";
import type { Answer, Kept, PastFalls, PastPoints, PastRun, PastRunDetails, PastValue } from "./api.ts";
import { Trend } from "./charts.tsx";
import { useAnswer, useLoaded } from "./dashboard.ts";
import { bytes, change, megabytes, moment, number, percent, uptime } from "./format.ts";
import type { Point } from "./history.ts";
import { useText } from "./language.tsx";
import { en, say, type Messages } from "./messages.ts";
import type { Range } from "./plot.ts";
import { Missing } from "./screens.tsx";
import { isSimulator } from "./simulator.ts";

const HOUR_MS = 3_600_000;
const POINTS = 600; // about one for each pixel of a line

const SOURCES = ["cpu", "threads", "heap", "slab", "stats", "net"] as const; // in the order of the choice

export function HistoryScreen() {
  const t = useText();
  const kept = useAnswer<Kept>("history");
  return kept.data ? (
    <HistoryView kept={kept.data} />
  ) : (
    <Missing title={t.history.title} reason={kept.missing} why={kept.why} />
  );
}

export function HistoryView({ kept }: { kept: Kept }) {
  const t = useText();
  const [chosen, setChosen] = useState<number | null>(null);
  const run = kept.runs.find((run) => run.run === chosen) ?? kept.runs[0];
  return (
    <>
      <section className="card" aria-label={t.history.runs}>
        <h2>{t.history.heading}</h2>
        {kept.error && <p role="alert">{t.history.notSaving(say(t, kept.error, kept.error_reason))}</p>}
        {run ? (
          <RunTable runs={kept.runs} chosen={run} choose={setChosen} />
        ) : (
          <p>{t.history.empty}</p>
        )}
        <p className="note">
          {t.history.note(megabytes(kept.size_bytes), megabytes(kept.limit_bytes), kept.file)}
        </p>
      </section>
      {run && <RunView run={run} choose={setChosen} />}
    </>
  );
}

interface RunTableProps {
  runs: PastRun[];
  chosen: PastRun;
  choose: (run: number) => void;
}

function RunTable({ runs, chosen, choose }: RunTableProps) {
  const t = useText();
  return (
    <div className="scroll scroll-x">
      <table>
        <thead>
          <tr>
            <th>{t.history.start}</th>
            <th>{t.history.end}</th>
            <th className="number">{t.history.length}</th>
            <th>{t.history.firmware}</th>
            <th>{t.history.board}</th>
            <th>{t.history.address}</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.run} className={run === chosen ? "chosen" : undefined}>
              <th scope="row" className="when">
                <button type="button" aria-pressed={run === chosen} onClick={() => choose(run.run)}>
                  {moment(run.start)}
                </button>
              </th>
              <td className="when">{run.goes_on ? t.history.goesOn : moment(run.end)}</td>
              <td className="number">{uptime(Date.parse(run.end) - Date.parse(run.start))}</td>
              <td>{run.fw}</td>
              <td>{run.board}</td>
              <td>{run.address}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Follow the choices of the user from run to run, where possible. */
function RunView({ run, choose }: { run: PastRun; choose: (run: number) => void }) {
  const t = useText();
  const [looks, setLooks] = useState(0);
  const { answer, isLoading } = useLoaded<PastRunDetails>(`history/run?run=${run.run}`, looks);
  const [value, setValue] = useState<PastValue | null>(null);
  const [zoom, setZoom] = useState<{ run: number; span: Range } | null>(null);
  const details = answer.data;
  if (!details) return <Missing title={t.history.run} reason={answer.missing} why={answer.why} />;

  const whole: Range = [Date.parse(details.start), Date.parse(details.end)];
  const span = zoom?.run === details.run ? zoom.span : whole;
  const setSpan = (span: Range) => setZoom({ run: details.run, span });
  const shown = findSame(details.values, value) ?? details.values[0];
  if (!shown) return <Missing title={t.history.run} reason={t.page.noValues} />;
  const last = (length: number): Range => [Math.max(whole[0], whole[1] - length), whole[1]];
  return (
    <section className="card" aria-label={t.history.run}>
      <RunHeading details={details} />
      <p className="controls">
        <label>
          {t.history.value} <ValueChoice values={details.values} chosen={shown} choose={setValue} />
        </label>
        <button type="button" onClick={() => setZoom(null)}>
          {t.history.whole}
        </button>
        <button type="button" onClick={() => setSpan(last(24 * HOUR_MS))}>
          {t.history.day}
        </button>
        <button type="button" onClick={() => setSpan(last(HOUR_MS))}>
          {t.history.hour}
        </button>
        {run.goes_on && (
          <button
            type="button"
            onClick={() => {
              choose(run.run); // a newer run would take its place otherwise
              setLooks(looks + 1);
            }}
          >
            {t.history.latest}
          </button>
        )}
      </p>
      <p className="controls">
        <TimeField label={t.history.from} time={span[0]} change={(time) => time < span[1] && setSpan([time, span[1]])} />
        <TimeField label={t.history.to} time={span[1]} change={(time) => time > span[0] && setSpan([span[0], time])} />
        <span className="note">{t.history.drag}</span>
      </p>
      <div className={isLoading ? "past stale" : "past"}>
        <PastTrends run={details.run} value={shown} span={span} zoom={setSpan} />
      </div>
      {details.values.some(isOfMemory) && <FallTable run={run} looks={looks} />}
      <GapTable details={details} />
    </section>
  );
}

function RunHeading({ details: { fw, board, zephyr, address, interval_ms } }: { details: PastRunDetails }) {
  const t = useText();
  return (
    <>
      <h2>{t.history.heading2(fw, board)}</h2>
      <p className="note">
        {t.history.at(zephyr, address)}
        {interval_ms !== null && t.history.interval(number(Math.round(interval_ms)))}
      </p>
      {isSimulator(board) && <p>{t.history.simulator}</p>}
    </>
  );
}

/** Find this value in another run, where another build may have given it another address. */
export function findSame(values: PastValue[], wanted: PastValue | null): PastValue | undefined {
  if (!wanted) return undefined;
  const same = values.filter(
    ({ source, name, field }) => source === wanted.source && name === wanted.name && field === wanted.field,
  );
  return same.find(({ id }) => id === wanted.id) ?? same[0];
}

export function labelOf({ source, name, field }: PastValue, t: Messages = en): string {
  return t.history.label(source, name, source === "stats" || source === "net" ? field : (t.history.fields[field] ?? field));
}

interface ValueChoiceProps {
  values: PastValue[];
  chosen: PastValue;
  choose: (value: PastValue) => void;
}

function ValueChoice({ values, chosen, choose }: ValueChoiceProps) {
  const t = useText();
  const labels = values.map((value) => labelOf(value, t));
  const isShared = (label: string) => labels.indexOf(label) !== labels.lastIndexOf(label);
  return (
    <select value={values.indexOf(chosen)} onChange={(event) => choose(values[Number(event.target.value)]!)}>
      {SOURCES.map((source) => {
        const options = values.flatMap((value, i) => (value.source === source ? [{ value, i, label: labels[i]! }] : []));
        return (
          options.length > 0 && (
            <optgroup key={source} label={t.sources[source]}>
              {options.map(({ value, i, label }) => (
                <option key={i} value={i}>
                  {isShared(label) ? `${label} (${value.id})` : label}
                </option>
              ))}
            </optgroup>
          )
        );
      })}
    </select>
  );
}

function TimeField({ label, time, change }: { label: string; time: number; change: (time: number) => void }) {
  // Until somebody has finished typing, because each digit of a year makes another valid time.
  const [draft, setDraft] = useState<string | null>(null);
  const finish = () => {
    const chosen = draft === null ? NaN : Date.parse(draft); // local time, as shown
    if (!Number.isNaN(chosen)) change(chosen);
    setDraft(null);
  };
  return (
    <label>
      {label}{" "}
      <input
        type="datetime-local"
        step="1"
        value={draft ?? moment(time).replace(" ", "T")}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={finish}
        onKeyDown={(event) => event.key === "Enter" && finish()}
      />
    </label>
  );
}

interface PastTrendsProps {
  run: number;
  value: PastValue;
  span: Range;
  zoom: (span: Range) => void;
}

function PastTrends({ run, value, span, zoom }: PastTrendsProps) {
  const t = useText();
  const isCounter = value.source === "stats" || value.source === "net";
  const isPercent = value.field === "percent" || value.field === "cpu_percent";
  const isMemory = !isCounter && !isPercent && value.field !== "priority";
  const props = { run, value, span, zoom };
  if (isPercent) return <PastTrend {...props} title={labelOf(value, t)} show={percent} range={[0, 100]} />;
  if (!isCounter) return <PastTrend {...props} title={labelOf(value, t)} show={isMemory ? bytes : number} />;
  return (
    <div className="columns">
      <PastTrend {...props} title={labelOf(value, t)} show={number} />
      <PastTrend {...props} title={t.metrics.changeSince} show={change} showsChange />
    </div>
  );
}

interface PastTrendProps extends PastTrendsProps {
  title: string;
  show: (value: number) => string;
  range?: Range;
  showsChange?: boolean;
}

function PastTrend({ run, value, span, zoom, title, show, range, showsChange = false }: PastTrendProps) {
  const t = useText();
  const query = new URLSearchParams({
    run: String(run),
    source: value.source,
    id: value.id,
    name: value.name,
    field: value.field,
    from_ms: String(span[0]),
    to_ms: String(span[1]),
    points: String(POINTS),
    show: showsChange ? "change" : "value",
  });
  const { answer, isLoading } = useLoaded<PastPoints>(`history/points?${query}`);
  if (!answer.data) return <p>{say(t, answer.missing, answer.why)}</p>;
  return (
    <div className={isLoading ? "stale" : undefined} aria-busy={isLoading}>
      <Trend title={title} points={pastPoints(answer.data)} show={show} range={range} past={{ span, zoom }} />
    </div>
  );
}

export function pastPoints({ points }: PastPoints): Point[] {
  return points.map(({ time_ms, average, low, high, starts_segment }) => ({
    time: time_ms,
    value: average,
    extent: [low, high],
    startsSegment: starts_segment,
  }));
}

function isOfMemory({ source }: PastValue): boolean {
  return source === "heap" || source === "slab";
}

/** It loads on its own, because the server goes through all values of the run, which takes seconds for some weeks. */
function FallTable({ run, looks }: { run: PastRun; looks: number }) {
  const t = useText();
  const { answer, isLoading } = useLoaded<PastFalls>(`history/falls?run=${run.run}`, looks);
  return (
    <div aria-busy={isLoading}>
      <h3>{t.history.falls}</h3>
      {isLoading ? <p className="note">{t.history.looking}</p> : <Falls answer={answer} run={run} />}
    </div>
  );
}

function Falls({ answer: { data, missing, why }, run }: { answer: Answer<PastFalls>; run: PastRun }) {
  const t = useText();
  if (!data) return <p>{say(t, missing, why)}</p>;
  if (data.falls.length === 0) return <p className="note">{t.history.noFalls}</p>;
  return (
    <div className="scroll scroll-x">
      <table>
        <thead>
          <tr>
            <th>{t.history.name}</th>
            <th>{t.history.since}</th>
            <th>{t.history.until}</th>
            <th className="number">{t.history.freeThen}</th>
          </tr>
        </thead>
        <tbody>
          {data.falls.map(({ source, id, name, since, until, goes_on, free }) => (
            <tr key={`${source} ${id} ${since}`}>
              <th scope="row">{name}</th>
              <td className="when">{moment(since)}</td>
              <td className="when">{!goes_on ? moment(until) : run.goes_on ? t.history.goesOn : t.history.endOfRun}</td>
              <td className="number">{bytes(free)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function GapTable({ details: { gaps } }: { details: PastRunDetails }) {
  const t = useText();
  if (gaps.length === 0) return <p className="note">{t.history.noGaps}</p>;
  return (
    <>
      <h3>{t.history.gaps}</h3>
      <div className="scroll scroll-x">
        <table>
          <thead>
            <tr>
              <th>{t.history.from}</th>
              <th>{t.history.to}</th>
              <th className="number">{t.history.length}</th>
              <th>{t.history.why}</th>
            </tr>
          </thead>
          <tbody>
            {gaps.map(({ start, end, reason }) => (
              <tr key={start}>
                <td className="when">{moment(start)}</td>
                <td className="when">{moment(end)}</td>
                <td className="number">{uptime(Date.parse(end) - Date.parse(start))}</td>
                <td>{t.history.reasons[reason] ?? reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
