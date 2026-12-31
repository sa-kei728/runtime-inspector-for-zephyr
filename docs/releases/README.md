# Releases

Each release has its notes in two files: in English here, such as [v0.1.0.md](v0.1.0.md), and in Japanese in `docs/ja/releases/`, such as [v0.1.0.md](../ja/releases/v0.1.0.md). `scripts/release_notes.py` puts both into one text, the English notes first, and adds the list of changes from the history of Git. It asks no server, so the same version always gives the same notes, whoever runs it and whenever.

## Release

The user decides once whether to release a version. After that, an agent does all the steps up to the published release without asking again. The [rules](../rules.md#リリースの決定は1回) (Japanese) say what to propose before the decision, and when to stop and ask.

1. Make an issue from the [checklist](../../.github/release-checklist.md), or take the open one, and tick its items along the way. The [rules](../rules.md#リリース前のチェックリスト) (Japanese) say more.
2. Choose the version. Until 1.0, a new feature or an incompatible change raises the middle number, and only corrections raise the last one. The [rules](../rules.md#バージョン番号) (Japanese) say more. Then read the [plan of the end-to-end tests](../e2e.md) (Japanese), and add an item for what is new.
3. Run them on `main`, in the project folder or on GitHub. They take the archive, real firmware in QEMU, and a browser:

   ```sh
   gh workflow run e2e.yml --ref main
   ```

   The page of the run shows what has passed, and what nobody has checked. Then ask the user for the items that a person has to do, all in one message, together with the decision to release if it is still open.
4. Write `docs/releases/VERSION.md` with the results of those items, and the same in Japanese in `docs/ja/releases/VERSION.md`. Merge both into `main`. The version looks like `v1.2.3`. Until it has run on real hardware, say so in the first paragraph. You can start from the files of the last release.
5. Tag that commit on `main`, and push the tag:

   ```sh
   git tag v1.2.3
   git push origin v1.2.3
   ```

6. GitHub Actions runs every test and the end-to-end tests again. If all pass, it makes a draft of the release with the notes, the archives and the package that were tested, and the results. The agent checks the draft on GitHub, and publishes it there as a normal release, not as a pre-release, so that GitHub shows it as the latest one. If something fails, do not move the tag. Correct it on `main`, rename both files of the notes to the next version, and start again with that version. The same decision covers it. The documentation site leaves out a tag without notes.
7. Change the version in the Quick Start of `README.md` and `README.ja.md`, for the firmware and for the host, and run its commands.

## A release with a serious problem

Do not delete the release, and do not move its tag. Write the problem, the versions that have it, and what to do instead at the top of both files of its notes. [Make its notes again](#make-the-notes-again), and publish a corrected version. If it is a vulnerability, publish the corrected version first. The [rules](../rules.md#公開したバージョンに重大な問題が見つかったとき) (Japanese) say more.

## Release by hand

These commands do what GitHub Actions does. They need Linux with Zephyr as on the [board side](../board.md), Node.js 22 or later with the browser of [web/README.md](../../web/README.md), Python 3.12 or later, Docker to install the package in fresh systems, and [GitHub CLI](https://cli.github.com/). Run them in the repository, with the tag checked out and nothing changed:

```sh
git switch --detach v1.2.3
npm --prefix web ci
ZRI_VERSION=v1.2.3 npm --prefix web run e2e:release
python3 scripts/make_deb.py build/zri-v1.2.3.zip
ZRI_DEB=build/zri_1.2.3_all.deb python3 -m unittest discover tests -p test_f17_package.py
python3 scripts/release_notes.py v1.2.3 build/notes.md
gh release create v1.2.3 build/zri-v1.2.3.zip build/zri-window-v1.2.3-win-amd64.zip build/zri_1.2.3_all.deb build/e2e-v1.2.3.md --title v1.2.3 --notes-file build/notes.md --verify-tag --draft
```

The archive with `zri-window.exe` needs Windows, with Python from [python.org](https://www.python.org/downloads/windows/). Make and test it there, in PowerShell, from the archive that the third command made, and copy it to `build` before the last command:

```powershell
python scripts/make_windows.py build/zri-v1.2.3.zip
$env:ZRI_WINDOW = "build/zri-window-v1.2.3-win-amd64.zip"; python -m unittest discover tests -p test_f24_package.py
```

## Make the notes again

For a release that exists already, for example one that somebody made on the GitHub page, or after a correction of its files:

```sh
git fetch --tags
python3 scripts/release_notes.py v1.2.3 build/notes.md
gh release edit v1.2.3 --notes-file build/notes.md
```

Run them on `main`. The tags up to `v0.10.0` are older than the Japanese notes, and `v0.1.0` is also older than the script.
