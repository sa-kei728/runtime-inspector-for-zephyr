import { useEffect, useState } from "react";
import { isLive, useDashboard, type Dashboard } from "./dashboard.ts";
import { clock } from "./format.ts";
import { BootScreen } from "./boot.tsx";
import { Help } from "./help.tsx";
import { isSimulator } from "./simulator.ts";
import { HistoryScreen } from "./past.tsx";
import { LanguageProvider, LanguageSwitch, useText } from "./language.tsx";
import { say } from "./messages.ts";
import { TargetLine } from "./target.tsx";
import { TraceScreen } from "./trace.tsx";
import { MetricsScreen, Overview, ThreadsScreen } from "./screens.tsx";

// Old values of the target are dimmed on the screens that show those of now.
const SCREENS = [
  { path: "#/", name: "overview", Screen: Overview, showsNow: true },
  { path: "#/metrics", name: "metrics", Screen: MetricsScreen, showsNow: true },
  { path: "#/threads", name: "threads", Screen: ThreadsScreen, showsNow: true },
  { path: "#/history", name: "history", Screen: HistoryScreen, showsNow: false },
  { path: "#/boot", name: "boot", Screen: BootScreen, showsNow: false },
  { path: "#/trace", name: "trace", Screen: TraceScreen, showsNow: false },
] as const;

// The help is not one of the screens that it explains. Its address can name one of them: #/help/metrics
const HELP = "#/help";

export function App() {
  return (
    <LanguageProvider>
      <FollowingPage />
    </LanguageProvider>
  );
}

function FollowingPage() {
  return <Page dashboard={useDashboard()} />;
}

export function Page({ dashboard }: { dashboard: Dashboard }) {
  const t = useText();
  const path = usePath();
  const isHelp = path === HELP || path.startsWith(`${HELP}/`);
  const current = isHelp ? null : (SCREENS.find((screen) => screen.path === path) ?? SCREENS[0]);
  const { target } = dashboard;
  const firmware = target?.firmware;
  const isOther = dashboard.backend === "other version";
  return (
    <>
      <header>
        <h1>Runtime Inspector for Zephyr</h1>
        <nav>
          {SCREENS.map((screen) => (
            <a key={screen.path} href={screen.path} aria-current={screen === current ? "page" : undefined}>
              {t.nav[screen.name]}
            </a>
          ))}
          <a href={HELP} aria-current={isHelp ? "page" : undefined}>
            {t.nav.help}
          </a>
        </nav>
        <Status dashboard={dashboard} />
        <LanguageSwitch />
      </header>
      {firmware && isSimulator(firmware.board) && (
        <p className="banner">
          {t.banner}
        </p>
      )}
      <main>
        {isOther && (
          <p className="stale-note" role="alert">
            {t.page.otherVersion}{" "}
            <button type="button" onClick={() => window.location.reload()}>
              {t.reload}
            </button>
          </p>
        )}
        {!isOther && target && <TargetLine target={target} />}
        {/* The help shows no values of the target, so it can be read in every state. */}
        {!current && <Help topic={path.slice(HELP.length + 1)} />}
        {!isOther && current && (
          <>
            <Staleness dashboard={dashboard} />
            <p className="help-link">
              <a href={`${HELP}/${current.name}`}>{t.helpLink}</a>
            </p>
            <div className={current.showsNow && !isLive(dashboard) && target?.address ? "stale" : undefined}>
              {/* A new key, so that a screen keeps nothing of the target before. */}
              <current.Screen key={dashboard.changes} dashboard={dashboard} />
            </div>
          </>
        )}
      </main>
    </>
  );
}

const STATE_KINDS = { connected: "good", recording: "neutral", disconnected: "critical", no_target: "neutral" };

function Status({ dashboard: { backend, target } }: { dashboard: Dashboard }) {
  const t = useText();
  const [kind, text] =
    backend === "silent"
      ? ["critical", t.status.silent]
      : backend === "other version"
        ? ["critical", t.status.otherVersion]
        : !target
          ? ["neutral", t.status.starting]
          : [STATE_KINDS[target.state], t.status[target.state]];
  return (
    <span className={`badge ${kind}`} role="status">
      {text}
    </span>
  );
}

/** Say so when the values on the page are not those of now, and why. */
function Staleness({ dashboard }: { dashboard: Dashboard }) {
  const t = useText();
  const { backend, target } = dashboard;
  if (isLive(dashboard) || backend === "starting" || (backend === "answering" && !target?.address)) return null;
  const reason =
    backend === "silent"
      ? t.stale.silent
      : target?.state === "recording"
        ? t.stale.recording
        : t.stale.noConnection(target?.error ? say(t, target.error, target.error_reason) : null);
  return (
    <p className={backend === "answering" && target?.state === "recording" ? "stale-note expected" : "stale-note"}>
      {reason} {target?.updated && t.stale.from(clock(target.updated))}
    </p>
  );
}

function usePath(): string {
  const [path, setPath] = useState(window.location.hash);
  useEffect(() => {
    const follow = () => setPath(window.location.hash);
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  return path;
}
