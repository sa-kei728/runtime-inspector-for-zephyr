// What zri serve answers. docs/features/F08-backend.md describes it.

import { en, pageSays } from "./messages.ts";

const FORMAT = 1; // of these answers. The same number is in host/zri/server.py.

export const OTHER_VERSION = en.page.otherVersion;

/** Why something failed or may mislead, so that the page can say it in its language (D-143). */
export interface Why {
  kind: string;
  values: Record<string, string | number>;
}

/** What zri serve answers instead of the data, with an error status. */
export interface Refusal {
  error: string;
  error_reason?: Why;
}

/** The answers are of another version than this page. It may misread them. */
export class OtherVersion extends Error {
  override message = OTHER_VERSION;
}

export interface Gap {
  start: string;
  end: string | null; // null: not over yet
  restarted: boolean | null; // null: not known yet
}

export interface Target {
  address: string | null; // null: none has been chosen
  state: "no_target" | "disconnected" | "connected" | "recording";
  error: string | null;
  error_reason?: Why;
  elf_error: string | null;
  elf_error_reason?: Why;
  firmware: { fw: string; board: string; zephyr: string; can_trace: boolean } | null;
  updated: string | null;
  uptime_ms: number | null;
  gaps: Gap[];
}

export interface Thread {
  id: string;
  name: string;
  priority: number;
  cpu_percent: number | null;
  stack_size: number;
  stack_used: number | null;
}

export interface Threads {
  updated: string;
  lost: number;
  threads: Thread[];
}

export interface Load {
  cpu: number;
  percent: number | null;
}

export interface Memory {
  id: string;
  name: string;
  used: number | null;
  free: number | null;
  most_used: number | null;
  falling: Falling | null;
}

/** The free memory keeps falling. */
export interface Falling {
  since: string;
  left_ms: number | null; // null: it has stopped, but the memory is nearly used up and has not come back
}

export interface Counter {
  name: string;
  value: number | null;
  change: number | null;
}

export interface Group {
  id: string;
  name: string;
  values: Counter[];
}

export interface Source<Item> {
  collected: boolean;
  needs: string | null; // the options that turn it on
  needs_reason?: Why;
  items: Item[];
}

export interface Metrics {
  updated: string;
  lost_slabs: number;
  heaps_full: boolean;
  sources: {
    cpu: Source<Load>;
    heap: Source<Memory>;
    slab: Source<Memory>;
    stats: Source<Group>;
    net: Source<Group>;
  };
}

// Either the data, or why there is none.
export type Answer<Data> = { data: Data; missing: null; why?: undefined } | { data: null; missing: string; why?: Why };

export interface Answers {
  target: Target;
  threads: Answer<Threads>;
  metrics: Answer<Metrics>;
}

export interface Step {
  level: string;
  function: string;
  device: string | null;
  ms: number | null; // null: not measurable
  result: number; // 0: success
}

export interface Origin {
  time: string;
  fw: string;
  board: string;
  zephyr: string;
}

export interface Boot extends Origin {
  lost: number;
  main_ms: number | null;
  ready_ms: number | null;
  counted_from_step: number | null; // starts at 1
  steps: Step[];
  result: object | null; // what boot --save writes. null: zri serve has no ELF file
}

export interface TimeChange {
  name: string;
  old_ms: number | null;
  new_ms: number | null;
  increase_ms: number | null;
  slower: boolean;
}

export interface Comparison {
  old: Origin;
  new: Origin;
  warnings: string[];
  warning_reasons?: (Why | null)[];
  worse: boolean;
  no_longer_ready: boolean;
  reached: TimeChange[];
  changed: TimeChange[];
  not_comparable: TimeChange[];
  same_time: number;
  added: Step[];
  removed: Step[];
  results: { name: string; old: number; new: number }[];
}

/** The use of one thread or heap in both firmwares. The CPU use is a percentage, and memory is in bytes. */
export interface UsageChange {
  name: string;
  old: number | null;
  new: number | null;
  increase: number | null;
  worse: boolean;
}

type UsageOrigin = Origin & { start_ms: number; end_ms: number };

export interface UsageComparison {
  old: UsageOrigin;
  new: UsageOrigin;
  warnings: string[];
  warning_reasons?: (Why | null)[];
  worse: boolean;
  lacking: string[]; // "threads" or "heaps", when only the old result has them
  cpu: UsageChange[];
  stacks: UsageChange[];
  heaps: UsageChange[];
  stack_sizes: UsageChange[];
  added: string[];
  removed: string[];
}

export interface Trace {
  state: "none" | "requested" | "recording" | "converting" | "ready" | "failed";
  cannot_start: string | null; // why no trace can be recorded now
  cannot_start_reason?: Why;
  ms?: number;
  events?: number;
  lost?: number;
  error?: string | null;
  error_reason?: Why;
}

// What zri serve has kept. docs/features/F10-history.md describes it.

export interface PastRun {
  run: number;
  address: string;
  fw: string;
  board: string;
  zephyr: string;
  start: string;
  end: string;
  goes_on: boolean;
}

export interface Kept {
  file: string;
  size_bytes: number;
  limit_bytes: number;
  error: string | null; // why nothing can be saved now
  error_reason?: Why;
  runs: PastRun[]; // the latest first
}

export interface PastValue {
  source: "threads" | "cpu" | "heap" | "slab" | "stats" | "net";
  id: string;
  name: string;
  field: string;
}

export interface PastRunDetails extends PastRun {
  interval_ms: number | null;
  gaps: { start: string; end: string; reason: string }[];
  values: PastValue[];
}

export interface PastFalls {
  falls: {
    source: "heap" | "slab";
    id: string;
    name: string;
    since: string;
    until: string; // the last look with a warning
    goes_on: boolean; // until the last look of the run
    free: number; // bytes at that time
  }[];
}

export interface PastPoints {
  points: { time_ms: number; average: number; low: number; high: number; starts_segment: boolean }[];
}

export const TRACE_FILE = "/api/trace/file";

async function request<Data>(name: string, options: RequestInit): Promise<Answer<Data>> {
  const response = await fetch(`/api/${name}`, options);
  const answer = await response.json();
  if (answer.format !== FORMAT) throw new OtherVersion();
  if (response.ok) return { data: answer, missing: null };
  const { error, error_reason } = answer as Refusal;
  return { data: null, missing: error, why: error_reason };
}

export function get<Data>(name: string, signal: AbortSignal): Promise<Answer<Data>> {
  return request(name, { signal });
}

export async function post<Data>(name: string, body: object): Promise<Answer<Data>> {
  try {
    return await request(name, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (error) {
    return pageSays(error instanceof OtherVersion ? "otherVersion" : "silent");
  }
}

/** Ask for everything that the page follows. Throws when zri serve does not answer, or is another version. */
export async function ask(signal: AbortSignal): Promise<Answers> {
  // First the target, so that its name never stands over values of the one before.
  const target = await get<Target>("target", signal);
  if (target.data === null) throw new Error(target.missing);
  const [threads, metrics] = await Promise.all([get<Threads>("threads", signal), get<Metrics>("metrics", signal)]);
  return { target: target.data, threads, metrics };
}
