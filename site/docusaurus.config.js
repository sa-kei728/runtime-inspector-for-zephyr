import path from "node:path";
import licenses from "./licenses.js";
import { addressOf, DOCUMENTS } from "./languages.js";
import links from "./links.js";
import version from "./version.js";

const REPOSITORY = "https://github.com/sa-kei728/runtime-inspector-for-zephyr";
const ROOT = path.resolve(__dirname, "..");
const BASE = "/runtime-inspector-for-zephyr/";

const { release, hasChanged } = version(ROOT);

const TEXTS = {
  en: {
    menus: { guide: "Guide", releases: "Releases", specification: "Architecture (Japanese)" },
    version: hasChanged ? `${release} + unreleased` : release,
    about: hasChanged
      ? `These documents describe ${release} and later changes that are not released yet.`
      : `These documents describe ${release}.`,
    licenses: "Licenses of the software in this site",
    notice:
      "This is an unofficial project. It is not affiliated with or endorsed by the Zephyr Project or The Linux Foundation. Zephyr is a registered trademark of The Linux Foundation.",
  },
  ja: {
    menus: { guide: "使い方", specification: "全体仕様", releases: "リリースノート" },
    version: hasChanged ? `${release} + 未公開の変更` : release,
    about: hasChanged
      ? `この文書は、${release}と、その後のまだ公開していない変更について説明しています。`
      : `この文書は、${release}について説明しています。`,
    licenses: "このサイトに含まれるソフトウェアのライセンス",
    notice:
      "これは非公式のプロジェクトです。Zephyr ProjectおよびThe Linux Foundationとは関係がなく、承認も受けていません。ZephyrはThe Linux Foundationの登録商標です。",
  },
};

// Docusaurus builds the languages one after another, and reads this again for each.
const language = process.env.DOCUSAURUS_CURRENT_LOCALE === "ja" ? "ja" : "en";
const texts = TEXTS[language];

// By number, so that v0.10.0 comes before v0.9.0.
const byNewest = (one, other) => other.id.localeCompare(one.id, "en", { numeric: true });

// What GitHub shows is the source. Nothing is copied or rewritten for the site.
export default {
  title: "Runtime Inspector for Zephyr",
  url: "https://sa-kei728.github.io",
  baseUrl: BASE,
  i18n: {
    defaultLocale: "en",
    locales: ["en", "ja"],
    localeConfigs: { en: { label: "English" }, ja: { label: "日本語" } },
  },
  // "npm test" can see from this which commit is public.
  headTags: [{ tagName: "meta", attributes: { name: "commit", content: process.env.GITHUB_SHA ?? "unknown" } }],
  onBrokenLinks: "throw",
  onBrokenAnchors: "throw",
  markdown: {
    format: "detect",
    mermaid: true,
    parseFrontMatter: async ({ defaultParseFrontMatter, ...file }) => {
      const parsed = await defaultParseFrontMatter(file);
      const name = path.relative(ROOT, file.filePath).replaceAll(path.sep, "/");
      return { ...parsed, frontMatter: { ...parsed.frontMatter, slug: addressOf(name) } };
    },
    hooks: { onBrokenMarkdownLinks: "throw", onBrokenMarkdownImages: "throw" },
  },
  // Webpack would need elkjs (EPL-2.0), which no diagram uses. The HTML minimizer has no build for Windows.
  future: {
    faster: { swcJsLoader: true, swcJsMinimizer: true, lightningCssMinimizer: true, rspackBundler: true },
  },
  themes: [["@docusaurus/theme-classic", { customCss: "./src/style.css" }], "@docusaurus/theme-mermaid"],
  plugins: [
    [
      "@docusaurus/plugin-content-docs",
      {
        path: ROOT,
        routeBasePath: "/",
        include: DOCUMENTS[language],
        sidebarPath: `./sidebars/${language}.js`,
        sidebarItemsGenerator: async ({ defaultSidebarItemsGenerator, ...folder }) => {
          const items = await defaultSidebarItemsGenerator(folder);
          return /^docs\/(ja\/)?releases$/.test(folder.item.dirName) ? items.sort(byNewest) : items;
        },
        beforeDefaultRemarkPlugins: [[links, { root: ROOT, repository: REPOSITORY, language, siteUrl: BASE }]],
      },
    ],
    "@docusaurus/plugin-sitemap",
    licenses,
  ],
  themeConfig: {
    colorMode: { respectPrefersColorScheme: true },
    navbar: {
      title: "Runtime Inspector for Zephyr",
      items: [
        ...Object.entries(texts.menus).map(([sidebarId, label]) => ({ type: "docSidebar", sidebarId, label, position: "left" })),
        { to: `/docs/releases/${release}`, label: texts.version, position: "right" },
        { type: "localeDropdown", position: "right" },
        { href: REPOSITORY, label: "GitHub", position: "right" },
      ],
    },
    footer: {
      links: [{ label: texts.licenses, href: "pathname:///licenses.txt" }],
      copyright: `${texts.about}<br>${texts.notice}`,
    },
  },
};
