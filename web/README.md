# Dashboard

The web page that `zri serve` shows, in React and TypeScript. Its [specification](../docs/features/F09-dashboard.md) is in Japanese. It uses the [HTTP API of `zri serve`](../docs/interfaces/http-api.md).

## Build

This needs [Node.js](https://nodejs.org/) 22 or later. Run the commands in this folder.

```sh
npm ci
npm run build   # writes the page to host/zri/web, where zri serve looks for it
```

Restart `zri serve` after each build, because it reads the files only once.

## Develop

`npm run dev` shows changes at once. It passes the requests of the page on to a `zri serve` on its default port, 8243.

```sh
npm run check   # types
npm run lint    # rules for the code
npm test        # parts of the page, without a browser
npm run e2e     # the built page in a real browser, with zri serve
```

`npm run lint` runs ESLint, which needs TypeScript 6. The types are checked with TypeScript 7, so `package.json` has both, under the [names that Microsoft suggests](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/). `eslint-suppressions.json` has the problems from before there was this check. When you fix one of them, run `npm run lint -- --prune-suppressions`. Do not add new ones.

`npm run e2e` takes about two minutes. Most of it is the test of a firmware with many values, which runs alone after the others because it measures times. After you change how the page draws or updates values, run that test with the real limits. It takes about 12 minutes, and nothing else should run on the computer:

```sh
ZRI_LARGE_MINUTES=10 npx playwright test --project=large --no-deps
```

Before the first `npm run e2e`, install the browser with `npx playwright install chromium --only-shell`. These tests need Python 3.12 or later, but no firmware. To test an unpacked release instead of `host/`, name its folder in `ZRI_HOST_DIR`. If Python is not `python3`, or only in WSL2, name the command in `ZRI_PYTHON`:

```powershell
$env:ZRI_PYTHON = "wsl -d Ubuntu-24.04 -- python3"
npm run e2e
```

## Before a release

`npm run e2e:release` tests what a user does, from the archive to the browser, with real firmware. The [plan](../docs/e2e.md) (Japanese) has the items. It takes about two minutes and writes the result of each item to `build/e2e-v0.0.0.md`.

It needs Zephyr in `~/zephyrproject`, as on the [board side](../docs/board.md), and the browser from above. On Windows, Python and Zephyr can be in WSL2, with `ZRI_PYTHON` as above. It builds the page and the archive first. To test an archive that exists, name it in `ZRI_ZIP`, and run `npx playwright test --config=playwright.release.config.ts`.

## Pictures of the documents and of the help

`npm run screenshots` takes the pictures in `docs/images/` and those of the help in `src/pictures/` again. Do so after you change a screen. It takes about a minute and a half. It needs the browser of `npm run e2e`, Pillow, and the demo `pipeline` in QEMU, as [demos.md](../docs/demos.md#run-a-demo) says. Start `zri serve` from the clone in the folder `host`, with a new file for the history, so that the pictures show no folder of yours:

```sh
python3 -m zri serve 127.0.0.1 --elf ~/zri-try/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr --history /tmp/zri-demo.sqlite
```

Pillow is in the Python environment of Zephyr. Name that Python in `ZRI_PYTHON`, such as `~/zephyrproject/.venv/bin/python`, with `wsl -d Ubuntu-24.04 --` before it on Windows.

The page puts the numbers on the pictures of the help. The command writes their places to `src/pictures/places.json`, and prints which words of the help are not on a picture. Look at the pictures before you commit them, and at the help.

## Release

The archive has the Host and the built page, and needs only Python. To see what is in it, run `python3 scripts/make_release.py v0.0.0` in the repository after a build. It writes `build/zri-v0.0.0.zip`. On Debian and Ubuntu, `python3 scripts/make_deb.py build/zri-v0.0.0.zip` makes the package from it. On Windows, `python scripts/make_windows.py build/zri-v0.0.0.zip` makes the archive with `zri-window.exe`.

[docs/releases/README.md](../docs/releases/README.md) says how to release it, and how to make the notes of a release.
