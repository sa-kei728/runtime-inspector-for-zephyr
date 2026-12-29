// The values of the last minutes. They are only in this page: zri serve knows only the latest ones.

import type { Gap, Metrics, Threads } from "./api.ts";

export const KEPT_MS = 10 * 60 * 1000;

export interface Sample {
  time: number; // ms since 1970
  startsSegment: boolean; // data is missing between the sample before and this one
  values: ReadonlyMap<string, number>;
}

export interface Point {
  time: number;
  value: number;
  extent?: readonly [low: number, high: number]; // when the value is the average of a short time
  startsSegment: boolean;
}

export const keyOf = {
  load: (cpu: number) => `cpu/${cpu}`,
  used: (source: "heap" | "slab", id: string) => `${source}/${id}`,
  value: (source: "stats" | "net", id: string, name: string, counter: string) =>
    JSON.stringify([source, id, name, counter]),
  change: (source: "stats" | "net", id: string, name: string, counter: string) =>
    JSON.stringify([source, id, name, counter, "change"]),
  thread: (id: string, name: string) => JSON.stringify(["thread", id, name]),
};

type Add = (key: string, value: number | null) => void;

export function valuesOf(metrics: Metrics | null, threads: Threads | null): Map<string, number> {
  const values = new Map<string, number>();
  const add: Add = (key, value) => {
    if (value !== null) values.set(key, value);
  };
  if (metrics) addMetrics(metrics, add);
  for (const { id, name, cpu_percent } of threads?.threads ?? []) add(keyOf.thread(id, name), cpu_percent);
  return values;
}

function addMetrics({ sources }: Metrics, add: Add) {
  for (const { cpu, percent } of sources.cpu.items) add(keyOf.load(cpu), percent);
  for (const source of ["heap", "slab"] as const) {
    for (const { id, used } of sources[source].items) add(keyOf.used(source, id), used);
  }
  for (const source of ["stats", "net"] as const) {
    for (const group of sources[source].items) {
      for (const { name, value, change } of group.values) {
        add(keyOf.value(source, group.id, group.name, name), value);
        add(keyOf.change(source, group.id, group.name, name), change);
      }
    }
  }
}

/** Add a sample, unless it is not newer than the last one, and forget what is too old. */
export function addSample(
  history: readonly Sample[],
  time: number,
  values: ReadonlyMap<string, number>,
  interrupted: boolean,
  gaps: readonly Gap[],
): readonly Sample[] {
  const last = history.at(-1);
  if (last && time <= last.time) return history;
  const missed = last !== undefined && gaps.some(({ start }) => Date.parse(start) >= last.time && Date.parse(start) < time);
  return [
    ...history.filter((sample) => sample.time >= time - KEPT_MS),
    { time, startsSegment: interrupted || missed, values },
  ];
}

/** Return one value over time. Where it was missing, a new segment starts. */
export function pointsOf(history: readonly Sample[], key: string): Point[] {
  const points: Point[] = [];
  let startsSegment = true;
  for (const sample of history) {
    const value = sample.values.get(key);
    startsSegment ||= sample.startsSegment;
    if (value === undefined) {
      startsSegment = true;
    } else {
      points.push({ time: sample.time, value, startsSegment });
      startsSegment = false;
    }
  }
  return points;
}
