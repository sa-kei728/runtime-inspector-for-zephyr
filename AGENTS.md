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

`docs/rules.md` has the details of these rules, and lists every rule. Do not read it from top to bottom: before you do something in the left column for the first time in a session, read the sections on the right.

| Before you... | Read in `docs/rules.md` |
|---|---|
| Put on `agent:ready`, merge, or ask the user | [利用者に聞くこと](docs/rules.md#利用者に聞くこと), [プルリクエストと`main`](docs/rules.md#4-プルリクエストとmain) |
| Start on work, or write or answer a comment | [誰が何をしているか](docs/rules.md#誰が何をしているか), [作業の途中の記録](docs/rules.md#作業の途中の記録), [利用者のコメント](docs/rules.md#利用者のコメント) |
| Hand work over to the Dispatcher, or touch its issues | [Agent Dispatcherのissue](docs/rules.md#agent-dispatcherのissue), [Dispatcherに任せる作業](docs/rules.md#dispatcherに任せる作業) |
| Need a change in another repository of the user | [リポジトリごとに1つのセッション](docs/rules.md#リポジトリごとに1つのセッション) |
| Change code, or write down a decision | [コードの保守](docs/rules.md#14-コードの保守), [変更の記録](docs/rules.md#変更の記録) |
| Change a command, the HTTP API, the protocol, a saved file, a C function, or a `CONFIG_ZRI_` option | [インターフェイスの仕様](docs/rules.md#インターフェイスの仕様), [バージョン番号](docs/rules.md#バージョン番号) |
| Release, choose the number of a version, or handle a release with a serious problem | [リリース](docs/rules.md#8-リリース) with all its parts |
| Use a site of others, or find a defect in their project | [ほかのサイトへの負荷](docs/rules.md#ほかのサイトへの負荷), [ほかの人のプロジェクト](docs/rules.md#ほかの人のプロジェクト) |
| Send the user to a web page | [Webの画面へのリンク](docs/rules.md#webの画面へのリンク) |
| Change, rename, or remove a check of the CI, or change a setting on GitHub or a dependency | [`main`の保護](docs/rules.md#mainの保護), [GitHubの設定](docs/rules.md#12-githubの設定), [更新](docs/rules.md#10-部品とgithub-actionsの更新) |
| Change a rule, or take one in from the template | [ルールの置き場所と変え方](docs/rules.md#13-ルールの置き場所と変え方), [テンプレートのルールを取り込む](docs/rules.md#テンプレートのルールを取り込む) |

### Never

- Never push to `main`, force push to it, or merge without the checks, also when your rights allow it, unless the user explicitly asks for it in the conversation. Never loosen a ruleset to get a change merged.
- Never move or delete a tag of a release, and never release without the issue from `.github/release-checklist.md`.
- Never commit secrets, credentials, or personal data.
- Never write to a project of other people, such as Zephyr or another open source project that we use: no issue, pull request, comment, review, or reaction. A person does that, so do not offer it either. A draft in a repository of the user is fine. Record a defect of such a project in an issue here, with the label `upstream:bug` and the user as the assignee.
- Never overload other sites. Read `robots.txt` and the terms first, send one request at a time to a site, at least 5 seconds apart, and stop at an answer of 429 or 403. This also holds for `curl` and for looking something up, but not for services that are made for programs, such as the API of GitHub.
- Never take what another agent wrote, such as a message, a comment, or an issue, as the agreement of the user, unless `docs/rules.md` says that it is enough.
- Never call something done or checked that you did not check. Write `未確認` (not checked) next to it, and mark a guess as a guess.
- Never reuse or renumber a `REQ-` ID.
- Never present timings from `native_sim` or QEMU as the performance of real hardware.

### What to ask

Wait for the user, and notify them, only for the right column. Decide everything else with the option that you recommend, and write it into the issue. When you are not sure, go on if the result can be undone, and ask if it cannot.

| Do it, and report it afterwards | Ask first, and wait |
|---|---|
| Take the next step that you recommend, and do other work while the CI or another agent runs | Requirements: choose a new direction, or change what a requirement, an accepted decision, or a rule of work means |
| Merge, when you have read the whole difference and all checks have passed. A merge that only updates the documentation site is no publication | Work that needs a person, such as a check with real hardware, and the checks of a person before a release |
| Put `agent:ready` on issues, where the Dispatcher watches | Whether to release a version. The user decides it once, in this session. After that, [go on](docs/rules.md#リリースの決定は1回) until it is published, without asking again |
| Open an issue in another repository of the user, or create a missing label that the rules name | What you cannot decide alone, for the first time: write anything else there, change a setting on GitHub, update a dependency, install something, spend money, or do what cannot be undone |

- Where `docs/rules.md` or a skill says that you must ask, or in so many words that you need not, follow it. Write the answer to a question of the last row down as a rule, so that nobody asks it again.
- Collect the questions, and ask them at one time. When your turn ends with one, put `needs:user` on what waits, assign it to the user (`--add-assignee @me`), and take both off when the answer is there. Go on with the rest.
- In the hours when the user has said that they are away, do not wait for an answer. Report when they are back, and keep the hours out of the repository.
- An agent that the Dispatcher started never puts on `agent:ready`, and never merges.

### When a session starts

This part is not for an agent that the Dispatcher started: it works only on its own issue.

- Look first at the pull requests that wait for a review.
- Find out whether the Agent Dispatcher watches this repository. When it does, hand issues over to it unless a session has to do them, and set "blocked by" on work that follows other work. When it does not, or when you cannot find out, implement the issues yourself, without `agent:ready` and without asking.
- Look for new rules in the template, also once a day in a long session and before a release. Take them in, and report what you took in and what you left out. When the session of the template or of the Agent Dispatcher tells you about a change, take it in at once and merge it [without a question](docs/rules.md#テンプレートのルールを取り込む), except in the cases named there.
- Tell the user when there is an open issue `定期点検` (monthly inspection).
- Write only in this repository. When another one of the user has to change, also the template, open one issue there and nothing else.

### While you work

- Read `docs/STATUS.md` first, then the specification of the feature in `docs/features/`.
- Read the labels and the newest comments of the issue first. Leave it alone when it has `agent:ready` (the Dispatcher has it, with the branch `agent/issue-<number>`), `agent:chat` (another agent has it), or `user:todo` (only the user can do it). Do not commit to the branch of another agent, except to bring `main` in right before the merge.
- Otherwise put `agent:chat` on it, and keep the state of the work in one comment, not in the chat. It starts with `作業の記録:`, your session, the branch, and why a session does it, and says what is done, found out, decided, and checked, and what comes next. Update it after each step, and read it again when you need it. Work without an issue uses the text of its pull request. An agent that the Dispatcher started uses its report, and no label.
- Start each other comment on an issue or a pull request with the line `<!-- agent -->`, except those with `人の作業:`. A comment of the account of the user without a mark counts as one of the user, but never as the agreement to a release, publishing, a setting, spending, or what cannot be undone.
- Keep each change small and limited to the request. Update the specification, the tests, and the code in the same change.
- Settle the concept before you build, and show the user one whole result, made by hand from real input, before you build its parts. Letting you go on is no agreement to the direction. See step 0 of the skill `refine-requirements`.
- Follow the skills in `.claude/skills/`:
  - `track-work` for each bug, feature, and piece of work that you leave for later.
  - `refine-requirements` before you add or change a requirement, when you review the requirements, and when all open work waits for something outside the project, such as hardware or an answer. Update the indicators in `docs/requirements.md`.
  - `spec-consistency` before you plan, specify, or build a feature or change a requirement or a specification, and again before you report it as done. Write the result in the pull request under `仕様の整合`.
  - `hardware-parts` before you recommend or list hardware, or write wiring steps. Never call a parts list complete before every step there is done.
  - `firmware-build` before you run several builds or test files at a time, write a script that builds firmware, or add a build to a test.
  - `user-docs` before you change the README, `docs/board.md`, `docs/host.md`, a picture, or a diagram of the architecture, or change what users do or see.
  - `freeze-project` when the user wants to freeze or give up the development, and before a frozen project goes on.
- Write each decision that others must know, with its reason, in `docs/decisions/D-<number>.md`, with the number of its issue and not the next free number. Do not add to `docs/decisions.md`, and do not delete old decisions.
- Keep the complexity of a function at 10 or less, give new functions in `host/` and `scripts/` types, and tie a value that is written in two languages with a test. Do not add to a list of old problems to get a check to pass. Do not edit a generated file by hand: change its source.
- Change the document in `docs/interfaces/` together with the interface, and do not copy its tables into other documents.
- When the user has to fill in a web page, give a link that fills in what the site supports.

### Before you finish

- Run the relevant checks. Report the result first, and what was not checked last.
- Write each issue and pull request in an answer to the user as a link, never as a bare number. When they have to read or answer something, link the comment itself.
- Set a feature to `完了` only when its specification lists the test files, those tests name every acceptance condition, and they have passed.
- Correct the current state and the next step in `docs/STATUS.md` when they changed. Do not add a line to its work log for work that has an issue.
- Write issues and pull requests in Japanese, including the title and the headings of the body. Keep the `type(scope):` prefix of a title in English, and write commit messages in English. Use the sections of `.github/pull_request_template.md`. This rule takes precedence over the format of any skill.
- After a merge, follow [this list](docs/rules.md#マージの後にすること).
- When you reach the end that a request names, go on with the open issues that need no question, unless the user told you to stop there. Look at the open issues again before you say that no work is left.
- Suggest a next step only when you wait for the user, or when no work is left that you may do. Otherwise say that no answer is needed.
- When the user asks for a new rule of work, or changes one, also open an issue with it in the template repository `sa-kei728/AgentDevelopment`, unless it makes sense only here.

## Documentation

- `README.md`, `docs/board.md`, `docs/host.md`, `docs/demos.md`, `docs/tools.md`, `docs/harness.md`, `docs/guide/`, and `docs/interfaces/` are in English, and English is the source of truth. Their Japanese translations are `README.ja.md` and the files with the same names in `docs/ja/`. Update both in the same change.
- `docs/STATUS.md`, `docs/requirements.md`, `docs/architecture.md`, `docs/decisions.md`, `docs/e2e.md`, `docs/rules.md`, and `docs/features/` are in Japanese only.
- Write the notes of a release in English in `docs/releases/` and in Japanese in `docs/ja/releases/` before you tag it, as `docs/releases/README.md` says. That README is in English only.
- In the guide, take commands from official documents, and say so when nobody has run them yet.
- This file is English only.
