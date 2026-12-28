import { useState, type FormEvent } from "react";
import { post, TRACE_FILE, type Trace, type Why } from "./api.ts";
import { useAnswer } from "./dashboard.ts";
import { number } from "./format.ts";
import { useText } from "./language.tsx";
import { say } from "./messages.ts";
import { Missing } from "./screens.tsx";

const LONGEST_MS = 600_000;

export function TraceScreen() {
  const t = useText();
  const trace = useAnswer<Trace>("trace");
  return trace.data ? <TraceCard trace={trace.data} /> : <Missing title={t.trace.title} reason={trace.missing} why={trace.why} />;
}

export function TraceCard({ trace }: { trace: Trace }) {
  const t = useText();
  const [refused, setRefused] = useState<{ missing: string; why?: Why } | null>(null);
  const isGoingOn = ["requested", "recording", "converting"].includes(trace.state);

  const start = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const ms = Number(new FormData(event.currentTarget).get("ms"));
    const { missing, why } = await post<Trace>("trace", { ms });
    setRefused(missing === null ? null : { missing, why });
  };

  return (
    <section className="card" aria-label={t.trace.title}>
      <h2>{t.trace.heading}</h2>
      <form onSubmit={start}>
        <label>
          {t.trace.recordFor} <input type="number" name="ms" min="1" max={LONGEST_MS} step="1" defaultValue="1000" required /> ms
        </label>
        <button type="submit" disabled={trace.cannot_start !== null}>
          {t.trace.start}
        </button>
      </form>
      {trace.cannot_start && !isGoingOn && (
        <p>{t.trace.cannot(say(t, trace.cannot_start, trace.cannot_start_reason))}</p>
      )}
      {refused && <p role="alert">{t.trace.notStarted(say(t, refused.missing, refused.why))}</p>}
      <p className="note">
        {t.trace.note}
      </p>
      <div role="status">
        <Progress trace={trace} />
      </div>
    </section>
  );
}

function Progress({ trace }: { trace: Trace }) {
  const t = useText();
  switch (trace.state) {
    case "none":
      return null;
    case "requested":
    case "recording":
      return <p className="badge neutral">{t.trace.recording(number(trace.ms))}</p>;
    case "converting":
      return <p className="badge neutral">{t.trace.converting}</p>;
    case "failed":
      return <p className="badge critical">{t.trace.failed(say(t, trace.error ?? "", trace.error_reason))}</p>;
    case "ready":
      return (
        <>
          <p className="badge good">
            {t.trace.events(number(trace.events), number(trace.ms))}
          </p>
          {Boolean(trace.lost) && (
            <p>
              {t.trace.full(number(trace.lost))}
            </p>
          )}
          <p>
            <a href={TRACE_FILE} download="trace.json">
              {t.trace.save}
            </a>
            {t.trace.openAt}
            <a href="https://ui.perfetto.dev" target="_blank" rel="noreferrer">
              ui.perfetto.dev
            </a>
            {t.trace.opened}
          </p>
        </>
      );
  }
}
