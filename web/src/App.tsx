import { useEffect, useRef, useState } from "react";
import { isLive, useDashboard, type Dashboard } from "./dashboard.ts";
import { clock } from "./format.ts";
import { BootScreen } from "./boot.tsx";
import { Help } from "./help.tsx";
import { isSimulator } from "./simulator.ts";
import { HistoryScreen } from "./past.tsx";
import { LanguageProvider, LanguageSwitch, useText } from "./language.tsx";
import { followMenu } from "./menu.ts";
import { say, type Messages } from "./messages.ts";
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

/** Return null for the help. */
function screenAt(path: string): (typeof SCREENS)[number] | null {
  if (path === HELP || path.startsWith(`${HELP}/`)) return null;
  return SCREENS.find((screen) => screen.path === path) ?? SCREENS[0];
}

export function Page({ dashboard }: { dashboard: Dashboard }) {
  const t = useText();
  const path = usePath();
  const current = screenAt(path);
  const { target } = dashboard;
  const firmware = target?.firmware;
  const isOther = dashboard.backend === "other version";
  const header = useRef<HTMLElement>(null);
  useEffect(() => followMenu(header.current!), []);
  return (
    <>
      <header ref={header}>
        <h1>Runtime Inspector for Zephyr</h1>
        <Navigation current={current} />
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
        {!isOther && current && <CurrentScreen current={current} dashboard={dashboard} />}
      </main>
    </>
  );
}

function Navigation({ current }: { current: (typeof SCREENS)[number] | null }) {
  const t = useText();
  return (
    <nav>
      {SCREENS.map((screen) => (
        <a key={screen.path} href={screen.path} aria-current={screen === current ? "page" : undefined}>
          {t.nav[screen.name]}
        </a>
      ))}
      <a href={HELP} aria-current={!current ? "page" : undefined}>
        {t.nav.help}
      </a>
    </nav>
  );
}

function CurrentScreen({ current, dashboard }: { current: (typeof SCREENS)[number]; dashboard: Dashboard }) {
  const t = useText();
  const isOld = current.showsNow && !isLive(dashboard) && dashboard.target?.address;
  return (
    <>
      <Staleness dashboard={dashboard} />
      <p className="help-link">
        <a href={`${HELP}/${current.name}`}>{t.helpLink}</a>
      </p>
      <div className={isOld ? "stale" : undefined}>
        {/* A new key, so that a screen keeps nothing of the target before. */}
        <current.Screen key={dashboard.changes} dashboard={dashboard} />
      </div>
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
  if (!isStale(dashboard)) return null;
  return (
    <p className={backend === "answering" && target?.state === "recording" ? "stale-note expected" : "stale-note"}>
      {staleReason(dashboard, t)} {target?.updated && t.stale.from(clock(target.updated))}
    </p>
  );
}

function isStale(dashboard: Dashboard): boolean {
  const { backend, target } = dashboard;
  if (isLive(dashboard) || backend === "starting") return false;
  return backend !== "answering" || Boolean(target?.address); // without an address, there are no values
}

function staleReason({ backend, target }: Dashboard, t: Messages): string {
  if (backend === "silent") return t.stale.silent;
  if (target?.state === "recording") return t.stale.recording;
  return t.stale.noConnection(target?.error ? say(t, target.error, target.error_reason) : null);
}

function usePath(): string {
  const [path, setPath] = useState(window.location.hash);
  useEffect(() => {
    const follow = () => {
      document.documentElement.scrollTop = 0; // The menu can be pressed from anywhere in the screen before.
      setPath(window.location.hash);
    };
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  return path;
}
