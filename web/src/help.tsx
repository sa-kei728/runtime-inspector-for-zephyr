// How to read each screen (docs/features/F21-help.md). It needs nothing from zri serve or from the network, and
// links only to screens of the dashboard. Its texts are in messages.ts.

import { useEffect, useState } from "react";
import { useLanguage, useText } from "./language.tsx";
import type { Help as HelpTexts, HelpScreen, Language } from "./messages.ts";
import places from "./pictures/places.json";

const SCREENS = [
  ["overview", "#/"],
  ["metrics", "#/metrics"],
  ["threads", "#/threads"],
  ["history", "#/history"],
  ["boot", "#/boot"],
  ["trace", "#/trace"],
] as const;

type ScreenName = keyof HelpTexts["screens"];

/** A picture of a screen. marks: where a word of the screen begins, in percent of the width and the height. */
interface Picture {
  width: number;
  height: number;
  marks: Record<string, [x: number, y: number]>;
}

// npm run screenshots writes the pictures and the places.
const PICTURES = places as unknown as Record<ScreenName, Record<Language, Picture>>;
const FILES = import.meta.glob<string>("./pictures/*.webp", { eager: true, query: "?url", import: "default" });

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
          <Screen name={name}>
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

/** The number in the picture and at the explanation. A reader who does not see the picture needs none. */
const Mark = ({ number, at }: { number: number; at?: [x: number, y: number] }) => (
  <span className="mark" aria-hidden="true" style={at && { left: `${at[0]}%`, top: `${at[1]}%` }}>
    {number}
  </span>
);

function PictureOf({ name, screen, onMissing }: { name: ScreenName; screen: HelpScreen; onMissing: () => void }) {
  const t = useText();
  const language = useLanguage();
  const { alt, caption } = t.help(t).picture;
  const { width, height, marks } = PICTURES[name][language];
  return (
    <figure className="picture">
      <div className="scroll-x">
        <div style={{ maxWidth: width }}>
          <img src={FILES[`./pictures/${name}.${language}.webp`]} width={width} height={height} alt={alt(t.nav[name])} onError={onMissing} />
          {numbered(screen, marks).map((word, index) => (
            <Mark key={word} number={index + 1} at={marks[word]} />
          ))}
        </div>
      </div>
      <figcaption>{caption}</figcaption>
    </figure>
  );
}

/** The words that have a number, in the order of the numbers. */
const numbered = (screen: HelpScreen, marks: Picture["marks"]) =>
  screen.values.map(([word]) => word).filter((word) => word in marks);

function Screen({ name, children }: { name: ScreenName; children: React.ReactNode }) {
  const t = useText();
  const language = useLanguage();
  // The texts stay without zri serve, but the pictures of a language come from there when they are first shown.
  const [missing, setMissing] = useState<Language | null>(null);
  const isMissing = missing === language;
  const { headings, screens } = t.help(t);
  const screen = screens[name];
  const words = isMissing ? [] : numbered(screen, PICTURES[name][language].marks);
  return (
    <>
      {!isMissing && <PictureOf name={name} screen={screen} onMissing={() => setMissing(language)} />}
      {children}
      <h3>{headings.values}</h3>
      <dl>
        {screen.values.map(([word, meaning]) => (
          <div key={word}>
            <dt>
              {words.includes(word) && <Mark number={words.indexOf(word) + 1} />}
              {word}
            </dt>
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
