import path from "node:path";
import licenses from "./licenses.js";
import linksToGitHub from "./links-to-github.js";

const REPOSITORY = "https://github.com/sa-kei728/runtime-inspector-for-zephyr";
const ROOT = path.resolve(__dirname, "..");
// What GitHub shows is the source. Nothing is copied or rewritten for the site.
const DOCUMENTS = ["README.md", "README.ja.md", "docs/**/*.md", "web/README.md", "site/README.md"];

const menu = (sidebarId, label) => ({ type: "docSidebar", sidebarId, label, position: "left" });

export default {
  title: "Runtime Inspector for Zephyr",
  url: "https://sa-kei728.github.io",
  baseUrl: "/runtime-inspector-for-zephyr/",
  // "npm test" can see from this which commit is public.
  headTags: [{ tagName: "meta", attributes: { name: "commit", content: process.env.GITHUB_SHA ?? "unknown" } }],
  onBrokenLinks: "throw",
  onBrokenAnchors: "throw",
  markdown: {
    format: "detect",
    mermaid: true,
    hooks: { onBrokenMarkdownLinks: "throw", onBrokenMarkdownImages: "throw" },
  },
  // Webpack would need elkjs (EPL-2.0), which no diagram uses. The HTML minimizer has no build for Windows.
  future: {
    faster: { swcJsLoader: true, swcJsMinimizer: true, lightningCssMinimizer: true, rspackBundler: true },
  },
  themes: ["@docusaurus/theme-classic", "@docusaurus/theme-mermaid"],
  plugins: [
    [
      "@docusaurus/plugin-content-docs",
      {
        path: ROOT,
        routeBasePath: "/",
        include: DOCUMENTS,
        sidebarPath: "./sidebars.js",
        sidebarItemsGenerator: async ({ defaultSidebarItemsGenerator, ...folder }) => {
          const items = await defaultSidebarItemsGenerator(folder);
          return folder.item.dirName === "docs/releases" ? items.reverse() : items; // the newest first
        },
        beforeDefaultRemarkPlugins: [[linksToGitHub, { root: ROOT, repository: REPOSITORY, documents: DOCUMENTS }]],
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
        menu("english", "Guide"),
        menu("japanese", "使い方"),
        menu("specification", "仕様"),
        menu("releases", "Releases"),
        { href: REPOSITORY, label: "GitHub", position: "right" },
      ],
    },
    footer: {
      links: [{ label: "Licenses of the software in this site", href: "pathname:///licenses.txt" }],
      copyright:
        "This is an unofficial project. It is not affiliated with or endorsed by the Zephyr Project or The Linux Foundation. Zephyr is a registered trademark of The Linux Foundation.",
    },
  },
};
