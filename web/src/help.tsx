// How to read each screen (docs/features/F21-help.md). It needs nothing from zri serve or from the network, and
// links only to screens of the dashboard. Its texts are in messages.ts.

import { useEffect } from "react";
import { useText } from "./language.tsx";
import type { HelpScreen } from "./messages.ts";

const SCREENS = [
  ["overview", "#/"],
  ["metrics", "#/metrics"],
  ["threads", "#/threads"],
  ["history", "#/history"],
  ["boot", "#/boot"],
  ["trace", "#/trace"],
] as const;

const SOURCES = ["cpu", "heap", "slab", "stats", "net"] as const;

const idOf = (topic: string) => `help-${topic}`;

// jsdom has no scrollIntoView. A new browser returns a promise from it, which must not leave this function: React
// calls what an effect returns as its cleanup.
const show = (id: string): void => {
  document.getElementById(id)?.scrollIntoView?.();
};

/** topic: the screen to scroll to, such as "metrics". Another one shows the top. */
export function Help({ topic }: { topic: string }) {
  const t = useText();
  const help = t.help(t);
  useEffect(() => {
    show(SCREENS.some(([name]) => name === topic) ? idOf(topic) : "help");
  }, [topic]);

  return (
    <div className="help" id="help">
      <section className="card" aria-label={help.title}>
        <h2>{help.title}</h2>
        {help.intro.map((text) => (
          <p key={text}>{text}</p>
        ))}
        <nav aria-label={help.contents}>
          {SCREENS.map(([name]) => (
            // Also scroll when the address has this topic already.
            <a key={name} href={`#/help/${name}`} onClick={() => show(idOf(name))}>
              {t.nav[name]}
            </a>
          ))}
        </nav>
      </section>
      {SCREENS.map(([name, path]) => (
        <section className="card" key={name} id={idOf(name)} aria-labelledby={`${idOf(name)}-title`}>
          <h2 id={`${idOf(name)}-title`}>{t.nav[name]}</h2>
          <p>{help.screens[name].shows}</p>
          <p>
            <a href={path}>{help.open(t.nav[name])}</a>
          </p>
          <Screen screen={help.screens[name]}>
            {name === "metrics" &&
              SOURCES.map((source) => (
                <div key={source}>
                  <h3>{t.sources[source]}</h3>
                  {[t.about[source].what, t.about[source].watch, t.about[source].columns, ...help.sources[source]].map((text) => (
                    <p key={text}>{text}</p>
                  ))}
                </div>
              ))}
          </Screen>
        </section>
      ))}
    </div>
  );
}

function Screen({ screen, children }: { screen: HelpScreen; children: React.ReactNode }) {
  const t = useText();
  const { headings } = t.help(t);
  return (
    <>
      {children}
      <h3>{headings.values}</h3>
      <dl>
        {screen.values.map(([word, meaning]) => (
          <div key={word}>
            <dt>{word}</dt>
            <dd>{meaning}</dd>
          </div>
        ))}
      </dl>
      <h3>{headings.reading}</h3>
      {screen.reading.map((text) => (
        <p key={text}>{text}</p>
      ))}
      <h3>{headings.table}</h3>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>{headings.sees}</th>
              <th>{headings.means}</th>
              <th>{headings.next}</th>
            </tr>
          </thead>
          <tbody>
            {screen.table.map(([sees, means, next]) => (
              <tr key={sees}>
                <th scope="row">{sees}</th>
                <td>{means}</td>
                <td>{next}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
