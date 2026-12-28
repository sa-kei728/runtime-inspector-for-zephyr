# Agent Instructions

<!-- Keep this file short. Add a rule only when the agent gets something wrong without it. -->

## Project

Runtime Inspector for Zephyr measures boot time, compares firmware versions, and monitors Zephyr RTOS targets over TCP/IP. The target side is a Zephyr module in C, the host side is Python, and the web dashboard is React and TypeScript. It also has a guide to existing Zephyr tools.

## Start and end of work

- Start: read `docs/STATUS.md`, then the specification of the feature you will work on in `docs/features/`. Look for an open issue `定期点検` (monthly inspection), and tell the user when there is one.
- Start, and before each new task: look for new rules in the template, and take them in as `docs/rules.md` says under `テンプレートのルールを取り込む`. Tell the user what you took in and what you left out.
- End: correct the current state and the next step in `docs/STATUS.md` when they changed, and run the checks below. Do not add a line to its work log for work that has an issue.

## Commands

Run them on Linux or WSL2.

- Check documents: `python3 scripts/check_docs.py`
- Test: `python3 -m unittest discover tests`. The target tests need Zephyr in `~/zephyrproject` (or `ZEPHYR_WORKSPACE`); a skipped test has not passed.
- Check the Python and the C code: `python3 scripts/check_code.py`. It needs the packages of `scripts/requirements.txt`.
- Dashboard: in `web/`, `npm run check`, `npm run lint`, `npm test`, `npm run build`, and `npm run e2e`. They need Node.js and also run on Windows. See `web/README.md`.
- Documentation site: in `site/`, `npm run build` and `npm test`. See `site/README.md`.

## Working rules

- Keep each change small and limited to the request.
- Settle the concept before you build: who it is for, what they gain, and who judges the result by looking at what. Show the user one whole result, made by hand from real input, before you build its parts. When the user is not happy with the result as a whole, go back to the concept and do not change details. Step 0 of `.claude/skills/refine-requirements/SKILL.md` says more.
- When the user wants to freeze or give up the development, and before a frozen project goes on, follow `.claude/skills/freeze-project/SKILL.md`.
- Before you add or change a requirement, and when you review the requirements, follow `.claude/skills/refine-requirements/SKILL.md` and update the indicators in `docs/requirements.md`.
- When all open work waits for something outside the project, such as hardware or an answer, do not only report the wait. Review the requirements and propose what to do next, as step 7 of `.claude/skills/refine-requirements/SKILL.md` says.
- Update the specification, the tests, and the code in the same change.
- Before you plan, specify, or build a feature or change a requirement or a specification, and again before you report it as done, follow `.claude/skills/spec-consistency/SKILL.md`. Write the result in the pull request under `仕様の整合`.
- Set a feature to `完了` only when its specification lists the test files, those tests name every acceptance condition, and they have passed.
- Record each bug, feature, and piece of work that you leave for later as a GitHub issue with the type `Bug`, `Feature`, or `Task`, as `.claude/skills/track-work/SKILL.md` says.
- Leave an issue with the label `agent:ready`, and the pull request from its branch `agent/issue-<number>`, to the Agent Dispatcher. It starts an agent of its own for them, so your work would be done twice. Look at the labels before you start on an issue. You may comment, review, and merge as the other rules say, but do not commit to that branch, except to bring `main` in right before the merge, or open a second pull request. Take such an issue over only when the user asks for it, and remove the label first. This rule is not for the agent that the Dispatcher started for the issue.
- Show who works on what. Before you start on an issue, read its labels and newest comments, and leave it alone when another agent has it. Put the label `agent:chat` on it, with a comment that names your session and the branch. Without an issue, do so on a draft pull request. Put `needs:user` on what waits for an answer of the user, and take it off when the answer is there. Put `user:todo` on an issue that only the user can do and that can wait, with a comment that starts with `人の作業:` and says what to do first and when it becomes possible. Do not start on such an issue. When you merge, say in a comment which session merged it, and what the user agreed to or that no question was needed. `docs/rules.md` says more under "誰が何をしているか". This rule is not for the agent that the Dispatcher started for the issue.
- Keep the complexity of a function at 10 or less, give new functions in `host/` and `scripts/` types, and tie a value that is written in two languages with a test. Do not add to the lists of old problems to get a check to pass. `docs/rules.md` says more under `コードの保守`.
- Describe what others use in one place: commands and options, the HTTP API, the protocol between host and target, saved files, and the C functions and `CONFIG_ZRI_` options. When you change one, update its document in the same change, and do not copy its tables into other documents. `docs/rules.md` lists the places under `インターフェイスの仕様`.
- Never reuse or renumber a `REQ-` ID.
- Record a decision and its reason in a file of its own, `docs/decisions/D-<number>.md`, with the number of its issue and not the next free number. `docs/rules.md` says more under `変更の記録`. Do not add new decisions to `docs/decisions.md`, and do not delete old ones.
- Never present timings from `native_sim` or QEMU as the performance of real hardware.
- Run the relevant checks before reporting that work is done. If something was not checked, say so.
- Before you recommend or list hardware, or write wiring steps, follow `.claude/skills/hardware-parts/SKILL.md`. Never call a parts list complete before every step there is done.
- Before you run several builds or test files at a time, write a script that builds firmware, or add a build to a test, follow `.claude/skills/firmware-build/SKILL.md`.
- Before you change the README, `docs/board.md`, `docs/host.md`, a picture, or a diagram of the architecture, or change what users do or see, follow `.claude/skills/user-docs/SKILL.md`.
- When the user has to fill in a web page, such as the one that creates a token, give a link that fills in as much as the site supports. Look the parameters up in the documentation of the site, and do not guess them. Say what is left to enter by hand. Never put a secret or personal data in a link.
- Never commit secrets, credentials, or personal data.
- `docs/rules.md` lists every rule, and holds the ones for versions, releases with a serious problem, updates, and the settings on GitHub. Read it before you do such work. When a rule or a setting changes, update it in the same change.
- Never move or delete a tag of a release. If something fails after the tag, fix it and use the next version.
- When the user asks for a new rule of work, or changes one, also open a pull request with it in the template repository `sa-kei728/AgentDevelopment`, in words that fit every project. If a rule makes sense only here, say so instead. Do not bring it to other projects yourself: each one takes it in from the template.
- Go on without asking: take the next step that you recommend, put `agent:ready` on issues, merge pull requests, and do other work while the CI or another agent runs. `docs/rules.md` has the conditions under `利用者に聞くこと`. Read them before the first label or merge. In short: the account of the user wrote the issue, and it has acceptance criteria within the requirements that exist. You have read the whole difference of the pull request, and its checks have passed. This rule is not for the agent that the Dispatcher started for an issue: it never labels or merges.
- Stop and ask before you change what a requirement, an accepted decision, or a rule of work means, choose a new direction, release, tag, or publish something, change a setting on GitHub, update a dependency, install something, spend money, write to another repository, or do what cannot be undone. A merge that only updates the documentation site is not such a publication. When only a part waits for the user, go on with the rest.
- Going on does not mean that the user agreed to the direction. Stop and show a whole result as step 0 of `.claude/skills/refine-requirements/SKILL.md` says.
- In the hours when the user has said that they are away, do not wait for an answer. Leave for their return what you have to ask about, and go on with the rest. When they are back, report what you did, what you decided, and what waits. The hours are personal: keep them in the private instructions of the user, not in the repository.
- Administrators can force push to `main`, push to it directly, and merge without the checks. When you work with such rights, GitHub does not stop you. Never do any of these unless the user explicitly asks for it in the conversation.
- Rulesets protect `main`. Never switch off, loosen, or bypass one to get a change merged, and change one only when the user agreed to it in the conversation. When a change renames or removes a required check, `All checks` or `Documentation site`, tell the user that the ruleset has to change too. `docs/rules.md` says more under "`main`の保護".
- Write the title and the body of every pull request in Japanese, including the headings of the body. Keep the `type(scope):` prefix of the title in English. Use the sections of `.github/pull_request_template.md`. This rule takes precedence over the PR format of any skill. Write issues in Japanese too. Pull requests of Dependabot may stay in English.

## Documentation

- `README.md`, `docs/board.md`, `docs/host.md`, `docs/demos.md`, `docs/tools.md`, `docs/harness.md`, `docs/guide/`, and `docs/interfaces/` are in English, and English is the source of truth. Their Japanese translations are `README.ja.md` and the files with the same names in `docs/ja/`. Update both in the same change.
- `docs/STATUS.md`, `docs/requirements.md`, `docs/architecture.md`, `docs/decisions.md`, `docs/e2e.md`, `docs/rules.md`, and `docs/features/` are in Japanese only.
- `docs/releases/` is in English only. Write the notes of a release there before you tag it, as `docs/releases/README.md` says.
- In the guide, take commands from official documents, and say so when nobody has run them yet.
- This file is English only.
