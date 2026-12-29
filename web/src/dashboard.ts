// What the page knows, and how each answer of zri serve changes it.

import { useEffect, useState } from "react";
import { ask, get, OtherVersion, type Answer, type Answers, type Metrics, type Target, type Threads } from "./api.ts";
import { addSample, valuesOf, type Sample } from "./history.ts";
import { pageSays } from "./messages.ts";

const INTERVAL_MS = 1000;
const TIMEOUT_MS = 5000;
// Browsers slow down pages that nobody looks at. After a longer pause than this, data may be missing.
const LONGEST_PAUSE_MS = 5000;

export interface Dashboard {
  backend: "starting" | "answering" | "silent" | "other version";
  answeredAt: number; // ms since 1970
  target: Target | null;
  threads: Answer<Threads>;
  metrics: Answer<Metrics>;
  history: readonly Sample[];
  interrupted: boolean; // data may be missing since the last sample
  changes: number; // how often another target was chosen
}

const NOTHING_YET = pageSays("waiting");

export const START: Dashboard = {
  backend: "starting",
  answeredAt: 0,
  target: null,
  threads: NOTHING_YET,
  metrics: NOTHING_YET,
  history: [],
  interrupted: false,
  changes: 0,
};

export function receive(last: Dashboard, answers: Answers, now: number): Dashboard {
  const { target } = answers;
  const isOther = last.target !== null && last.target.address !== target.address;
  const before = isOther ? { ...START, changes: last.changes + 1 } : last;
  const isFlowing = target.state === "connected";
  const paused = before.answeredAt > 0 && now - before.answeredAt > LONGEST_PAUSE_MS;
  const interrupted = before.interrupted || paused;
  const history = addAnswers(before.history, answers, interrupted);
  return {
    backend: "answering",
    answeredAt: now,
    ...answers,
    history,
    // A report that comes in the same answer as the end of the connection is still from before the end.
    interrupted: !isFlowing || (history === before.history && interrupted),
    changes: before.changes,
  };
}

function addAnswers(history: readonly Sample[], { target, threads, metrics }: Answers, interrupted: boolean) {
  const updated = metrics.data?.updated ?? threads.data?.updated;
  if (!updated) return history;
  return addSample(history, Date.parse(updated), valuesOf(metrics.data, threads.data), interrupted, target.gaps);
}

export function hearNothing(before: Dashboard, error?: unknown): Dashboard {
  // Forget the values too: they are not from the zri serve that runs now.
  if (error instanceof OtherVersion) return { ...START, backend: "other version", changes: before.changes };
  return { ...before, backend: "silent", interrupted: true };
}

/** Whether the values on the page are those of now. */
export function isLive({ backend, target }: Dashboard): boolean {
  return backend === "answering" && target?.state === "connected";
}

/** Ask again every second, until the returned function is called. */
function poll<Data>(
  ask: (signal: AbortSignal) => Promise<Data>,
  take: (data: Data) => void,
  fail: (error: unknown) => void,
) {
  const closed = new AbortController();
  let timer: number | undefined;
  const next = async () => {
    const started = Date.now();
    try {
      const data = await ask(AbortSignal.any([closed.signal, AbortSignal.timeout(TIMEOUT_MS)]));
      if (!closed.signal.aborted) take(data);
    } catch (error) {
      if (!closed.signal.aborted) fail(error);
    }
    if (!closed.signal.aborted) timer = window.setTimeout(next, INTERVAL_MS - (Date.now() - started));
  };
  void next();
  return () => {
    closed.abort();
    window.clearTimeout(timer);
  };
}

/** Follow the target as long as the page is open. */
export function useDashboard(): Dashboard {
  const [dashboard, setDashboard] = useState(START);
  useEffect(
    () =>
      poll(
        ask,
        (answers) => setDashboard((before) => receive(before, answers, Date.now())),
        (error) => setDashboard((before) => hearNothing(before, error)),
      ),
    [],
  );
  return dashboard;
}

/** Load something once, and again when the name or the number of looks changes. Until then, the last answer stays. */
export function useLoaded<Data>(name: string, looks = 0): { answer: Answer<Data>; isLoading: boolean } {
  const [answer, setAnswer] = useState<Answer<Data>>(pageSays("loading"));
  const [loaded, setLoaded] = useState<string | null>(null);
  const wanted = `${looks} ${name}`;
  useEffect(() => {
    const closed = new AbortController();
    const take = (answer: Answer<Data>) => {
      if (closed.signal.aborted) return;
      setAnswer(answer);
      setLoaded(wanted);
    };
    const fail = (error: unknown) =>
      take(pageSays(error instanceof OtherVersion ? "otherVersion" : "silentSentence"));
    get<Data>(name, closed.signal).then(take, fail);
    return () => closed.abort();
  }, [name, wanted]);
  return { answer, isLoading: loaded !== wanted };
}

/** Follow what only one screen shows. While zri serve does not answer, the last answer stays. */
export function useAnswer<Data>(name: string): Answer<Data> {
  const [answer, setAnswer] = useState<Answer<Data>>(NOTHING_YET);
  useEffect(
    () =>
      poll(
        (signal) => get<Data>(name, signal),
        setAnswer,
        () => {},
      ),
    [name],
  );
  return answer;
}
