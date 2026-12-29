import { useState, type ReactNode } from "react";
import type { Counter, Falling, Gap, Group, Memory, Metrics, Source, Thread, Why } from "./api.ts";
import { Meter, Sparkline, Trend } from "./charts.tsx";
import type { Dashboard } from "./dashboard.ts";
import { HintedHeading, type MetricKind } from "./hint.tsx";
import { bytes, change, clock, moment, number, percent, shareOf, sizeOf } from "./format.ts";
import { keyOf, pointsOf } from "./history.ts";
import { useText } from "./language.tsx";
import { STACK_LIMIT } from "./limits.ts";
import { en, say, type Messages } from "./messages.ts";
import type { Range } from "./plot.ts";

const PERCENT: Range = [0, 100];

export function Overview({ dashboard }: { dashboard: Dashboard }) {
  const t = useText();
  const { target, threads, metrics, history, answeredAt } = dashboard;
  const cpus = metrics.data?.sources.cpu.items ?? [];
  const memories = (["heap", "slab"] as const).flatMap((source) =>
    (metrics.data?.sources[source].items ?? []).map((memory) => ({ source, memory })),
  );
  const fullest = memories
    .toSorted((a, b) => (shareOf(b.memory.used, sizeOf(b.memory)) ?? -1) - (shareOf(a.memory.used, sizeOf(a.memory)) ?? -1))
    .slice(0, 3);
  const busiest = threads.data?.threads.slice(0, 5) ?? [];
  const warnings = warningsOf(dashboard, t);

  return (
    <>
      {warnings.length > 0 && (
        <section aria-label={t.warnings.title} className="card">
          <h2>{t.warnings.title}</h2>
          <ul className="warnings">
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </section>
      )}
      {target && metrics.missing && <Missing title={t.nav.metrics} reason={metrics.missing} why={metrics.why} />}
      {cpus.map(({ cpu }) => (
        <section className="card" key={cpu}>
          <Trend
            title={t.overview.load(cpu)}
            points={pointsOf(history, keyOf.load(cpu))}
            now={answeredAt}
            show={percent}
            range={PERCENT}
          />
        </section>
      ))}
      <div className="columns">
        <ShareTable
          title={t.overview.fullest}
          rows={fullest.map(({ source, memory }) => ({
            key: source + memory.id,
            name: (
              <>
                {memory.name} <small>{t.memory[source]}</small>
              </>
            ),
            share: shareOf(memory.used, sizeOf(memory)),
          }))}
        />
        <ShareTable
          title={t.overview.busiest}
          rows={busiest.map(({ id, name, cpu_percent }) => ({ key: id + name, name, share: cpu_percent }))}
        />
      </div>
      {target && threads.missing && <Missing title={t.nav.threads} reason={threads.missing} why={threads.why} />}
    </>
  );
}

interface ShareTableProps {
  title: string;
  rows: Array<{ key: string; name: ReactNode; share: number | null }>;
}

function ShareTable({ title, rows }: ShareTableProps) {
  if (rows.length === 0) return null;
  return (
    <section className="card">
      <h2>{title}</h2>
      <div className="scroll-x">
        <table>
          <tbody>
            {rows.map(({ key, name, share }) => (
              <tr key={key}>
                <th scope="row">{name}</th>
                <td className="number">{percent(share)}</td>
                <td>
                  <Meter share={share} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function warningsOf({ target, threads, metrics }: Dashboard, t: Messages = en): string[] {
  const warnings = [
    ...(threads.data ? stackWarnings(threads.data.threads, t) : []),
    ...(metrics.data ? memoryWarnings(metrics.data, t) : []),
    ...(target ? restartWarnings(target.gaps, t) : []),
  ];
  if (target?.elf_error) warnings.push(t.warnings.noNames(say(t, target.elf_error, target.elf_error_reason)));
  return warnings;
}

function stackWarnings(threads: Thread[], t: Messages): string[] {
  return threads
    .filter(isStackLow)
    .map(({ name, stack_used, stack_size }) =>
      t.warnings.stack(name, percent(shareOf(stack_used, stack_size)), number(stack_used), bytes(stack_size)),
    );
}

function memoryWarnings({ sources: { heap, slab } }: Metrics, t: Messages): string[] {
  return [...heap.items, ...slab.items].flatMap((memory) =>
    memory.falling ? [fallingText(memory, memory.falling, t)] : [],
  );
}

function restartWarnings(gaps: readonly Gap[], t: Messages): string[] {
  const restarts = gaps.filter((gap) => gap.restarted);
  const last = restarts.at(-1);
  if (!last) return [];
  return [t.warnings.restarted(restarts.length, clock(last.start), last.end ? clock(last.end) : null)];
}

function fallingText({ name, free }: Memory, { since, left_ms }: Falling, t: Messages): string {
  return left_ms === null
    ? t.warnings.nearlyFull(name, moment(since), bytes(free))
    : t.warnings.runningOut(name, moment(since), left_ms);
}

function isStackLow(thread: Thread): boolean {
  return (shareOf(thread.stack_used, thread.stack_size) ?? 0) > STACK_LIMIT;
}

export function MetricsScreen({ dashboard }: { dashboard: Dashboard }) {
  const t = useText();
  const { metrics, history, answeredAt } = dashboard;
  const [chosen, setChosen] = useState<string | null>(null);
  if (!metrics.data) return <Missing title={t.nav.metrics} reason={metrics.missing} why={metrics.why} />;
  const { sources, lost_slabs, heaps_full } = metrics.data;
  const key = chosen ?? firstKey(metrics.data);
  const choice = { key, choose: setChosen, history, now: answeredAt };

  return (
    <>
      <section className="card" aria-label={t.metrics.trend}>
        <ChosenTrend metrics={metrics.data} choice={choice} />
      </section>
      <SourceCard kind="cpu" source={sources.cpu} headings={[t.metrics.cpu, t.metrics.load]}>
        {(items) =>
          items.map(({ cpu, percent: load }) => (
            <Row key={cpu} name={`CPU ${cpu}`} trendKey={keyOf.load(cpu)} range={PERCENT} choice={choice}>
              <td className="number">{percent(load)}</td>
            </Row>
          ))
        }
      </SourceCard>
      {(["heap", "slab"] as const).map((source) => (
        <SourceCard
          key={source}
          kind={source}
          source={sources[source] as Source<Memory>}
          headings={[t.metrics.name, t.metrics.used, "", t.metrics.free, t.metrics.mostUsed, ""]}
          note={
            source === "heap"
              ? heaps_full && t.metrics.moreHeaps
              : lost_slabs > 0 && t.metrics.moreSlabs(lost_slabs)
          }
        >
          {(items) =>
            items.map((memory) => (
              <Row key={memory.id} name={memory.name} trendKey={keyOf.used(source, memory.id)} choice={choice}>
                <td className="number">
                  {bytes(memory.used)} ({percent(shareOf(memory.used, sizeOf(memory)))})
                </td>
                <td>
                  <Meter share={shareOf(memory.used, sizeOf(memory))} />
                </td>
                <td className="number">{bytes(memory.free)}</td>
                <td className="number">{memory.most_used === null ? t.notMeasured : bytes(memory.most_used)}</td>
                <td>
                  {memory.falling && (
                    <span className="badge warning">
                      {memory.falling.left_ms === null ? t.metrics.nearlyUsedUp : t.metrics.fullIn(memory.falling.left_ms)}
                    </span>
                  )}
                </td>
              </Row>
            ))
          }
        </SourceCard>
      ))}
      <CountersCard kind="stats" metrics={metrics.data} choice={choice} />
      <CountersCard kind="net" metrics={metrics.data} choice={choice} hidesZero />
    </>
  );
}

interface Choice {
  key: string | null;
  choose: (key: string) => void;
  history: Dashboard["history"];
  now: number;
}

function firstKey({ sources }: Metrics): string | null {
  const [cpu, heap, slab] = [sources.cpu.items[0], sources.heap.items[0], sources.slab.items[0]];
  if (cpu) return keyOf.load(cpu.cpu);
  if (heap) return keyOf.used("heap", heap.id);
  if (slab) return keyOf.used("slab", slab.id);
  return null;
}

function ChosenTrend({ metrics, choice }: { metrics: Metrics; choice: Choice }) {
  const t = useText();
  const { key, history, now } = choice;
  const draw = (title: string, trendKey: string, show: (value: number) => string, range?: Range) => (
    <Trend key={trendKey} title={title} points={pointsOf(history, trendKey)} now={now} show={show} range={range} />
  );
  const { sources } = metrics;
  for (const { cpu } of sources.cpu.items) {
    if (keyOf.load(cpu) === key) return draw(t.overview.load(cpu), key, percent, PERCENT);
  }
  for (const source of ["heap", "slab"] as const) {
    for (const memory of sources[source].items) {
      if (keyOf.used(source, memory.id) === key) {
        return draw(t.metrics.usedIn(memory.name), key, bytes, [0, sizeOf(memory) || 1]);
      }
    }
  }
  const counter = findCounter(metrics, key);
  if (!counter) return <p>{t.metrics.choose}</p>;
  const { source, group, name } = counter;
  return (
    <div className="columns">
      {draw(`${group.name}: ${name}`, keyOf.value(source, group.id, group.name, name), number)}
      {draw(t.metrics.changeSince, keyOf.change(source, group.id, group.name, name), change)}
    </div>
  );
}

function findCounter({ sources }: Metrics, key: string | null) {
  for (const source of ["stats", "net"] as const) {
    for (const group of sources[source].items) {
      for (const { name } of group.values) {
        if (keyOf.value(source, group.id, group.name, name) === key) return { source, group, name };
      }
    }
  }
  return null;
}

interface SourceCardProps<Item> {
  kind: MetricKind;
  source: Source<Item>;
  headings: string[];
  note?: ReactNode;
  children: (items: Item[]) => ReactNode;
}

function SourceCard<Item>({ kind, source, headings, note, children }: SourceCardProps<Item>) {
  const t = useText();
  const title = t.sources[kind];
  return (
    <section className="card" aria-label={title}>
      <HintedHeading kind={kind} />
      {!source.collected ? (
        <p>{t.metrics.notCollected(say(t, source.needs ?? "", source.needs_reason))}</p>
      ) : source.items.length === 0 ? (
        <p>{t.metrics.none}</p>
      ) : (
        <div className="scroll-x">
          <table>
            <thead>
              <tr>
                {headings.map((heading, i) => (
                  <th key={i} className={i > 0 ? "number" : undefined}>
                    {heading}
                  </th>
                ))}
                <th>{t.metrics.trend}</th>
              </tr>
            </thead>
            <tbody>{children(source.items)}</tbody>
          </table>
        </div>
      )}
      {note && <p className="note">{note}</p>}
    </section>
  );
}

interface RowProps {
  name: string;
  trendKey: string;
  range?: Range;
  choice: Choice;
  children: ReactNode;
}

function Row({ name, trendKey, range, choice, children }: RowProps) {
  const isChosen = choice.key === trendKey;
  return (
    <tr className={isChosen ? "chosen" : undefined}>
      <th scope="row">
        <button type="button" aria-pressed={isChosen} onClick={() => choice.choose(trendKey)}>
          {name}
        </button>
      </th>
      {children}
      <td>
        <Sparkline points={pointsOf(choice.history, trendKey)} now={choice.now} range={range} />
      </td>
    </tr>
  );
}

interface CountersCardProps {
  kind: "stats" | "net";
  metrics: Metrics;
  choice: Choice;
  hidesZero?: boolean;
}

function CountersCard({ kind, metrics, choice, hidesZero = false }: CountersCardProps) {
  const t = useText();
  const [showsAll, setShowsAll] = useState(!hidesZero);
  const source = metrics.sources[kind];
  const isShown = (counter: Counter) => showsAll || counter.value !== 0;
  const hidden = source.items.flatMap((group: Group) => group.values).filter((counter) => counter.value === 0).length;
  return (
    <SourceCard
      kind={kind}
      source={source}
      headings={[t.metrics.name, t.metrics.value, t.metrics.change]}
      note={
        hidesZero &&
        hidden > 0 && (
          <label>
            <input type="checkbox" checked={showsAll} onChange={(event) => setShowsAll(event.target.checked)} />{" "}
            {t.metrics.showZeros(hidden)}
          </label>
        )
      }
    >
      {(groups) =>
        groups.flatMap((group) =>
          group.values.filter(isShown).map((counter) => {
            const key = keyOf.value(kind, group.id, group.name, counter.name);
            return (
              <Row key={key} name={`${group.name}: ${counter.name}`} trendKey={key} choice={choice}>
                <td className="number">{number(counter.value)}</td>
                <td className="number">{change(counter.change)}</td>
              </Row>
            );
          }),
        )
      }
    </SourceCard>
  );
}

export function ThreadsScreen({ dashboard }: { dashboard: Dashboard }) {
  const t = useText();
  const { threads, history, answeredAt } = dashboard;
  if (!threads.data) return <Missing title={t.nav.threads} reason={threads.missing} why={threads.why} />;
  return (
    <section className="card" aria-label={t.threads.title}>
      <h2>{t.threads.title}</h2>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>{t.threads.name}</th>
              <th className="number">{t.threads.cpu}</th>
              <th>{t.metrics.trend}</th>
              <th className="number">{t.threads.priority}</th>
              <th className="number">{t.threads.stackUsed}</th>
              <th />
              <th className="number">{t.threads.stackSize}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {threads.data.threads.map((thread) => {
              const share = shareOf(thread.stack_used, thread.stack_size);
              return (
                <tr key={thread.id + thread.name}>
                  <th scope="row">{thread.name}</th>
                  <td className="number">{percent(thread.cpu_percent)}</td>
                  <td>
                    <Sparkline points={pointsOf(history, keyOf.thread(thread.id, thread.name))} now={answeredAt} range={PERCENT} />
                  </td>
                  <td className="number">{thread.priority}</td>
                  <td className="number">
                    {thread.stack_used === null ? t.notMeasured : `${bytes(thread.stack_used)} (${percent(share)})`}
                  </td>
                  <td>
                    <Meter share={share} isHigh={isStackLow(thread)} />
                  </td>
                  <td className="number">{bytes(thread.stack_size)}</td>
                  <td>{isStackLow(thread) && <span className="badge warning">{t.threads.stackLow}</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="note">{t.threads.stackLowNote(STACK_LIMIT)}</p>
      {threads.data.lost > 0 && (
        <p className="note">{t.threads.lost(threads.data.lost)}</p>
      )}
    </section>
  );
}

export function Missing({ title, reason, why }: { title: string; reason: string | null; why?: Why }) {
  const t = useText();
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <p>{t.noData(reason === null ? "" : say(t, reason, why))}</p>
    </section>
  );
}
