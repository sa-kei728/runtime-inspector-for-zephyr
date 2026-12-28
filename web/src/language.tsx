// Which language the page is in, and the choice of the other one.

import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from "react";
import { en, MESSAGES, type Language, type Messages } from "./messages.ts";

const KEY = "zri.language";

/** The one chosen before, or else that of the browser. */
export function firstLanguage(): Language {
  try {
    const kept = window.localStorage.getItem(KEY);
    if (kept === "en" || kept === "ja") return kept;
  } catch {
    // The browser may forbid its storage. Then nothing is kept.
  }
  return /^ja\b/i.test(window.navigator.language) ? "ja" : "en";
}

function keep(language: Language) {
  try {
    window.localStorage.setItem(KEY, language);
  } catch {
    // The page then still changes its language, only not for the next time.
  }
}

const Context = createContext<{ language: Language; t: Messages; choose: (language: Language) => void }>({
  language: "en",
  t: en,
  choose: () => {},
});

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState(firstLanguage);
  useLayoutEffect(() => {
    document.documentElement.lang = language;
  }, [language]);
  const choose = (chosen: Language) => {
    keep(chosen);
    setLanguage(chosen);
  };
  return <Context value={{ language, t: MESSAGES[language], choose }}>{children}</Context>;
}

export const useLanguage = () => useContext(Context).language;

/** The texts in the language of the page. */
export const useText = () => useContext(Context).t;

// Each name is in its own language, so that it can be found from the other one.
const NAMES: Record<Language, string> = { en: "English", ja: "日本語" };

export function LanguageSwitch() {
  const { language, t, choose } = useContext(Context);
  return (
    <span className="language" role="group" aria-label={t.language}>
      {(["en", "ja"] as const).map((other) => (
        <button key={other} type="button" lang={other} aria-pressed={other === language} onClick={() => choose(other)}>
          {NAMES[other]}
        </button>
      ))}
    </span>
  );
}
