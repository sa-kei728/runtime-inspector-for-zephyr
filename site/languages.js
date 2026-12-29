// Which documents each language of the site has, and at which address. Both have the same addresses, so that the
// menu of languages leads to the same page in the other one.

const ONLY_ENGLISH = ["docs/releases/README.md", "web/README.md", "site/README.md"];
// Of the specifications, only the overall one: the site is for people who use the tool.
const ONLY_JAPANESE = ["docs/architecture.md"];

/** The files of each language. A document that exists in one language only is in both, with that in its menu. */
export const DOCUMENTS = {
  en: ["README.md", "docs/{board,host,demos,tools,harness}.md", "docs/{guide,interfaces}/*.md", "docs/releases/v*.md", ...ONLY_ENGLISH, ...ONLY_JAPANESE],
  ja: ["README.ja.md", "docs/ja/**/*.md", ...ONLY_ENGLISH, ...ONLY_JAPANESE],
};

/** Return the address of a document in its site, such as /docs/board for docs/ja/board.md. */
export const addressOf = (file) =>
  `/${file.replace("README.ja.md", "README.md").replace("docs/ja/", "docs/").replace(/(README)?\.md$/, "")}`;

export const isIn = (language, file, matches) => DOCUMENTS[language].some((pattern) => matches(file, pattern));

/** Return the language of a text, which is not always that of the site around it. */
export const languageOf = (file) =>
  file === "README.ja.md" || file.startsWith("docs/ja/") || ONLY_JAPANESE.includes(file) ? "ja" : "en";
