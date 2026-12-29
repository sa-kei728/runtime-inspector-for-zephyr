# Documentation site

Builds <https://sa-kei728.github.io/runtime-inspector-for-zephyr/> from the documents of this repository, with [Docusaurus](https://docusaurus.io/). Its [specification](../docs/features/F15-site.md) is in Japanese.

The documents stay where they are, and GitHub shows the same files. Nothing is copied or rewritten by hand. Each change of `main` is published by [site.yml](../.github/workflows/site.yml), and a pull request is only built and tested.

## Look at it

This needs [Node.js](https://nodejs.org/) 22.12 or later. Run the commands in this folder.

```sh
npm ci
npm start                  # shows changes at once, in English
npm start -- --locale ja   # in Japanese
```

## Languages

The site exists twice, in English and in Japanese, and both have the same addresses: `docs/ja/board.md` is `/ja/docs/board`. The menu of languages leads to the same page in the other one. A document that exists in one language only, such as the architecture, is in both, and the menu says so. [languages.js](languages.js) decides which file belongs where.

## What is not in it

The site is for people who use the tool. Of the specifications, it shows only the [architecture](../docs/architecture.md). Links to the requirements, the feature specifications, the decisions, the test plan, the rules, and the status lead to GitHub. The test fails when one of them gets into the site.

## Version

Each page names the newest release, which is the newest tag of Git that has notes in `docs/releases/`, and says when `host/`, `target/`, or `web/src/` has changed since. So the build needs the tags: in a clone without them, run `git fetch --tags --unshallow`. After a release, the site shows the new version with the next change of `main`.

## Check it

```sh
npm run build   # fails when a link in the documents is broken
npm test        # the built site in a real browser
```

Before the first `npm test`, install the browser with `npx playwright install chromium --only-shell`.

## Change it

- **A new document** in `docs/guide/`, `docs/ja/guide/`, `docs/interfaces/`, `docs/ja/interfaces/`, `docs/releases/`, or `docs/ja/releases/` appears in its menu by itself. Add any other to [languages.js](languages.js) and to the menus in [sidebars/](sidebars/). The test fails when a document is in no menu. If a new one is only for the development, add it to `INTERNAL` in [the test](tests/built.spec.js) instead.
- **A link to a file that is not in the site**, such as source code, leads to GitHub.
- **A package without a license text** stops the build. Take the text from the source of the package, and add it to [licenses/](licenses/) with a line that says where it is from.

## Versions with fixed vulnerabilities

Docusaurus 3.10.2 asks for old versions of some packages that have known vulnerabilities. `overrides` in [package.json](package.json) replaces them, and `npm audit` found none on 2026-12-27. When you update Docusaurus, remove `overrides`, run `npm audit`, and put back only what is still needed.

**If you use this folder for a site with a blog:** the feed of the blog does not work with these versions, because no version of `cheerio` fits `domutils` 4 yet. This site has no blog.
