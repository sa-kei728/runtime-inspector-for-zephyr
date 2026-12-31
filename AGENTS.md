# Agent Instructions

<!-- Keep this file short. Add a rule only when the agent gets something wrong without it. -->

## Project

Runtime Inspector for Zephyr measures boot time, compares firmware versions, and monitors Zephyr RTOS targets over TCP/IP. The target side is a Zephyr module in C, the host side is Python, and the web dashboard is React and TypeScript. It also has a guide to existing Zephyr tools.

## Commands

Run them on Linux or WSL2.

- Check documents: `python3 scripts/check_docs.py`
- Test: `python3 -m unittest discover tests`. The target tests need Zephyr in `~/zephyrproject` (or `ZEPHYR_WORKSPACE`); a skipped test has not passed.
- Check the Python and the C code: `python3 scripts/check_code.py`. It needs the packages of `scripts/requirements.txt`.
- Dashboard: in `web/`, `npm run check`, `npm run lint`, `npm test`, `npm run build`, and `npm run e2e`. They need Node.js and also run on Windows. See `web/README.md`.
- Documentation site: in `site/`, `npm run build` and `npm test`. See `site/README.md`.

## Working rules

A link leads to the details in `docs/rules.md`, which lists every rule. Read the linked section before you do such work for the first time in a session, and read that document before you work on versions, a release with a serious problem, updates, or settings on GitHub.

### Before each task

- Read `docs/STATUS.md`, then the specification of the feature you will work on in `docs/features/`.
- Write only in this repository. When another repository of the user has to change, also the template, open one issue there and nothing else. When a session starts, look first at the pull requests that wait for a review: [リポジトリごとに1つのセッション](docs/rules.md#リポジトリごとに1つのセッション).
- Look for new rules in the template, take them in, and tell the user what you took in and what you left out: [テンプレートのルールを取り込む](docs/rules.md#テンプレートのルールを取り込む).
- Look for an open issue `定期点検` (monthly inspection), and tell the user when there is one.
- Read the labels and the newest comments of the issue. Leave it alone when it has `agent:ready` (the Agent Dispatcher starts an agent for it, with the branch `agent/issue-<number>`), `agent:chat` (another agent has it), or `user:todo` (only the user can do it). Do not commit to the branch of another agent, except to bring `main` in right before the merge: [Agent Dispatcherのissue](docs/rules.md#agent-dispatcherのissue).
- Find out whether the Agent Dispatcher watches this repository: [Agent Dispatcherのissue](docs/rules.md#agent-dispatcherのissue). When it does, hand issues over to it unless a session has to do them, and set "blocked by" on work that follows other work: [Dispatcherに任せる作業](docs/rules.md#dispatcherに任せる作業). When it does not, or when you cannot find out, implement the issues yourself, and do not put `agent:ready` on them. Do not stop or ask because of that. When you reach the end that a request names, go on with the open issues that need no question, unless the user told you to stop there. An agent that the Dispatcher started works only on its own issue.
- When you do the work of an issue yourself, put `agent:chat` on it, with a comment that names your session and the branch, and says why a session does it. Without an issue, do so on a draft pull request: [誰が何をしているか](docs/rules.md#誰が何をしているか). This rule and the one about the labels are not for the agent that the Dispatcher started for the issue.

### What to ask

- Wait for the user, and notify them, only for four kinds of things: agreement on the requirements, work that needs a person such as a check with real hardware, checks before a release, and the first time of something that you cannot decide alone. Decide the rest with the option that you recommend, and write it into the issue. When you are not sure, go on if the result can be undone, and ask if it cannot. Collect the questions, and ask them at one time. Write the answer to a question of the fourth kind down as a rule, so that nobody asks it again: [利用者に聞くこと](docs/rules.md#利用者に聞くこと).
- Go on without asking: take the next step that you recommend, put `agent:ready` on issues when the Dispatcher watches, merge pull requests, and do other work while the CI or another agent runs. Merge only when you have read the whole difference and all checks have passed. Read the other conditions before the first label or merge: [利用者に聞くこと](docs/rules.md#利用者に聞くこと). The agent that the Dispatcher started for an issue never labels or merges.
- The four kinds include this. Except where `docs/rules.md` says in so many words that no question is needed, stop and ask before you change what a requirement, an accepted decision, or a rule of work means, choose a new direction, release, tag, or publish something, change a setting on GitHub (except to create a missing label that the rules name), update a dependency, install something, spend money, write anything but an issue to another repository of the user, or do what cannot be undone. The agreement to tag and to publish must come from the user in this session. A merge that only updates the documentation site is not such a publication. Put `needs:user` on what waits for the answer, assign it to the user (`--add-assignee @me`), take both off when the answer is there, and go on with the rest.
- In the hours when the user has said that they are away, do not wait for an answer. Go on with the rest, and report when they are back. Keep the hours out of the repository: [プルリクエストと`main`](docs/rules.md#4-プルリクエストとmain).

### Never

- Never push to `main`, force push to it, or merge without the checks, also when your rights allow it, unless the user explicitly asks for it in the conversation. Never loosen a ruleset to get a change merged. Read this also before you rename or remove a required check, `All checks` or `Documentation site`: [`main`の保護](docs/rules.md#mainの保護).
- Never move or delete a tag of a release, and never release without the issue from `.github/release-checklist.md`: [リリース](docs/rules.md#8-リリース).
- Never commit secrets, credentials, or personal data.
- Never write to a project of other people, such as Zephyr or another open source project that we use: no issue, pull request, comment, review, or reaction. A person does that, so do not offer to post something either. Record a defect of such a project in an issue here, with the label `upstream:bug` and the user as the assignee; you may leave a draft there: [ほかの人のプロジェクト](docs/rules.md#ほかの人のプロジェクト).
- Never overload other sites. Read `robots.txt` and the terms first, send one request at a time, at least 5 seconds apart, and stop at an answer of 429 or 403. This also holds for `curl` and for looking something up, but not for services that are made for programs, such as the API of GitHub: [ほかのサイトへの負荷](docs/rules.md#ほかのサイトへの負荷).
- Never reuse or renumber a `REQ-` ID.
- Never present timings from `native_sim` or QEMU as the performance of real hardware.

### While you work

- Keep each change small and limited to the request.
- Settle the concept before you build, and show the user one whole result, made by hand from real input, before you build its parts. That the user lets you go on does not mean that they agreed to the direction. Step 0 of the skill `refine-requirements` says more.
- Update the specification, the tests, and the code in the same change.
- Keep the state of the work in one comment `作業の記録:` of the issue, and not in the chat: what is done, what you found out and decided, the results of the checks, and what comes next. Update it after each step, and read it again instead of keeping it in the context. An agent that the Dispatcher started writes this, and what it decided, into its report instead: [作業の途中の記録](docs/rules.md#作業の途中の記録).
- Start each comment that you write on an issue or a pull request with the line `<!-- agent -->`, unless it starts with `作業の記録:` or `人の作業:`. A comment of the account of the user without this mark counts as one of the user, but never as the agreement to a release, publishing, a setting, spending, or what cannot be undone: [利用者のコメント](docs/rules.md#利用者のコメント).
- Follow the skills in `.claude/skills/`:
  - `track-work` for each bug, feature, and piece of work that you leave for later.
  - `refine-requirements` before you add or change a requirement, when you review the requirements, and when all open work waits for something outside the project, such as hardware or an answer. Update the indicators in `docs/requirements.md`.
  - `spec-consistency` before you plan, specify, or build a feature or change a requirement or a specification, and again before you report it as done. Write the result in the pull request under `仕様の整合`.
  - `hardware-parts` before you recommend or list hardware, or write wiring steps. Never call a parts list complete before every step there is done.
  - `firmware-build` before you run several builds or test files at a time, write a script that builds firmware, or add a build to a test.
  - `user-docs` before you change the README, `docs/board.md`, `docs/host.md`, a picture, or a diagram of the architecture, or change what users do or see.
  - `freeze-project` when the user wants to freeze or give up the development, and before a frozen project goes on.
- Write each decision and its reason in a file of its own, `docs/decisions/D-<number>.md`, with the number of its issue and not the next free number. Do not add to `docs/decisions.md`, and do not delete old decisions: [変更の記録](docs/rules.md#変更の記録).
- Keep the complexity of a function at 10 or less, give new functions in `host/` and `scripts/` types, and tie a value that is written in two languages with a test. Do not add to a list of old problems to get a check to pass: [コードの保守](docs/rules.md#14-コードの保守).
- When you change a command, the HTTP API, the protocol between host and target, a saved file, a C function, or a `CONFIG_ZRI_` option, change its document in `docs/interfaces/` in the same change, and do not copy its tables into other documents: [インターフェイスの仕様](docs/rules.md#インターフェイスの仕様). Before you change what a release already has, or choose the number of a version, read [バージョン番号](docs/rules.md#バージョン番号).
- When the user has to fill in a web page, give a link that fills in what the site supports: [Webの画面へのリンク](docs/rules.md#webの画面へのリンク).

### Before you finish

- Run the relevant checks before reporting that work is done. If something was not checked, say so.
- Set a feature to `完了` only when its specification lists the test files, those tests name every acceptance condition, and they have passed.
- Correct the current state and the next step in `docs/STATUS.md` when they changed. Do not add a line to its work log for work that has an issue.
- Write issues and pull requests in Japanese, including the headings of the body. Keep the `type(scope):` prefix of a title in English, and write commit messages in English. Use the sections of `.github/pull_request_template.md`. This rule takes precedence over the format of any skill.
- Suggest a next step only when you wait for the user, or when no work is left that you may do. Otherwise say that no answer is needed.
- When you merge a pull request, say in a comment which session merged it, and what the user agreed to or that no question was needed.
- When the user asks for a new rule of work, or changes one, also open an issue with it in the template repository `sa-kei728/AgentDevelopment`, unless it makes sense only here: [ルールの置き場所と変え方](docs/rules.md#13-ルールの置き場所と変え方).

## Documentation

- `README.md`, `docs/board.md`, `docs/host.md`, `docs/demos.md`, `docs/tools.md`, `docs/harness.md`, `docs/guide/`, and `docs/interfaces/` are in English, and English is the source of truth. Their Japanese translations are `README.ja.md` and the files with the same names in `docs/ja/`. Update both in the same change.
- `docs/STATUS.md`, `docs/requirements.md`, `docs/architecture.md`, `docs/decisions.md`, `docs/e2e.md`, `docs/rules.md`, and `docs/features/` are in Japanese only.
- Write the notes of a release in English in `docs/releases/` and in Japanese in `docs/ja/releases/` before you tag it, as `docs/releases/README.md` says. That README is in English only.
- In the guide, take commands from official documents, and say so when nobody has run them yet.
- This file is English only.
