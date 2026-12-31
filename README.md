# Runtime Inspector for Zephyr

[日本語](README.ja.md)

> Boot-time breakdown, firmware-to-firmware performance comparison, and network-based runtime monitoring for Zephyr® RTOS, plus a beginner-friendly guide to existing Zephyr tracing and profiling tools. Unofficial, work in progress.

**Status:** early development. Everything below works on Zephyr's simulators, `native_sim` and QEMU. It has not run on real hardware yet.

![The Overview screen of the dashboard: the load of the CPU over the last minute, the fullest memory, and the busiest threads](docs/images/dashboard-overview.png)

*The demo [`pipeline`](docs/demos.md) in QEMU. Values from a simulator do not represent the performance of real hardware.*

## Quick Start

See the demo in your browser, without any hardware. You need Ubuntu 24.04, Ubuntu 26.04, or Debian 13, also in WSL2, and [Zephyr v4.5.1 with its SDK](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html) in `~/zephyrproject`.

**Terminal 1: the board side.** Build the demo [`pipeline`](docs/demos.md#pipeline-a-load-that-comes-and-goes) with the agent in it, and run it in QEMU:

```sh
git clone --branch v0.10.0 https://github.com/sa-kei728/runtime-inspector-for-zephyr.git ~/zri-quickstart
cd ~/zephyrproject && source .venv/bin/activate
west build -p -S zri -b qemu_x86 -d ~/zri-qemu ~/zri-quickstart/target/samples/pipeline -- -DEXTRA_ZEPHYR_MODULES=$HOME/zri-quickstart/target
west build -d ~/zri-qemu -t run
```

**Terminal 2: the host side.** Install the host, and start the dashboard:

```sh
cd ~/zri-quickstart
curl -LO https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases/download/v0.10.0/zri_0.10.0_all.deb
sudo apt install ./zri_0.10.0_all.deb
zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

Open <http://127.0.0.1:8243/>. With WSL2, a browser on Windows works too. The load of the CPU changes every 15 seconds: it goes up in two steps, and falls back.

To stop, press Ctrl+C in terminal 2, and Ctrl+A and then X in terminal 1. To remove the host, run `sudo apt remove zri`. On other systems, [use the archive](docs/host.md#install) instead of the package.

## What it does

| Feature | Question it answers | Screen | Command |
|---|---|---|---|
| Overview without a browser | Is my device fine right now, seen in the terminal or in a window? | - | `top`, `window` |
| Boot-time breakdown | Which initialization step makes my device slow to start? | Boot | `boot` |
| Firmware comparison | What got slower, or uses more CPU or memory, after this update? | Boot | `compare`, `usage` |
| Thread monitoring | How much CPU and stack does each thread use, on a device without a debug probe? | Threads | `threads` |
| Zephyr's own metrics | How do memory, CPU load, network statistics, and my own counters change? | Metrics | `metrics` |
| Memory warning | Is a heap running out, because something does not give memory back? | Overview, Metrics, History | `serve` |
| Scheduling analysis | Why does my periodic thread run late? | Trace | `trace`, `intervals` |
| History | How did the metrics change before I looked? | History | `serve` |
| Japanese and English | Can I read the dashboard in my language? | All | `serve` |
| Help | What does a value mean, and what do I check next? | Help | `serve` |

| Threads | Boot | History |
|---|---|---|
| [![The Threads screen: CPU, priority, and stack use of each thread](docs/images/dashboard-threads.png)](docs/images/dashboard-threads.png) | [![The Boot screen: the time of each initialization step, the slowest first](docs/images/dashboard-boot.png)](docs/images/dashboard-boot.png) | [![The History screen: the runs of the target, and one value over time](docs/images/dashboard-history.png)](docs/images/dashboard-history.png) |

There is no photo of a real board yet, because none has run this. The [host side](docs/host.md) shows the output of the commands too.

Zephyr already has good tools for many of these questions, and this project does not try to replace them. The [guide to existing tools](docs/guide/README.md) helps you pick one. For example, if you have a debug probe and want to watch threads, use [ZView](docs/guide/zview.md).

## Two sides

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph host["Host side: your computer"]
    browser["Browser"] -- "HTTP, this computer only" --> zri["zri<br>(Python)"]
  end
  subgraph board["Board side: your firmware"]
    agent["ZRI agent<br>(Zephyr module, C)"] --- app["Your application"]
  end
  zri -- "TCP port 4243" --> agent
```

| | Board side | Host side |
|---|---|---|
| What it is | The firmware, on a board or in a simulator | The computer that you look at it with |
| What you need | Linux or WSL2, Zephyr v4.5.1 and its SDK | Python 3.12 or later, and a browser or only a terminal |
| What you do | 1. Build your application with the agent in it: two more options of `west build`<br>2. Give the firmware an IP address<br>3. Run it | 1. [Install](docs/host.md#install) a [release](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases)<br>2. Run `zri serve ADDRESS`<br>3. Open the page |
| Details | **[Board side](docs/board.md)** | **[Host side](docs/host.md)** |

The connection has no authentication and no encryption. Enable the agent only in development builds, on a network you trust.

## Supported environments

*Tested* means that a test or a person ran it. *Builds only* means that nobody has run it yet.

**Board side.** Zephyr v4.5.1 with SDK 1.0.1, on Ubuntu 24.04 (also in WSL2). The connection is TCP over IPv4.

| Board | State | Boot, comparison | Threads | Metrics | Trace |
|---|---|---|---|---|---|
| `qemu_x86` | Tested | Yes | Yes | Yes | Yes |
| `native_sim` | Tested | Yes, but code takes 0 ms | No | No CPU load, network counters stay 0 | Yes |
| `qemu_cortex_m3` | Tested with the apps in `tests/`, not with the demo | Yes | Yes | Not tested | Not tested |
| `frdm_mcxn947/mcxn947/cpu0` | Builds only | - | - | - | - |
| Other boards | Not tested | - | - | - | - |

Not supported: recording a trace on firmware that uses several CPUs (`CONFIG_SMP`).

**Host side.**

| Item | Tested | Not tested |
|---|---|---|
| Operating system | Ubuntu 24.04 (also in WSL2), Ubuntu 26.04 and Debian 13 (in containers), Windows 11, Windows Server 2025 | macOS, other Linux distributions |
| Python | 3.12, 3.13, 3.14. No other packages are needed | Later versions |
| Browser | Chromium | Firefox, Safari |
| Terminal, only for `top` | Terminal of Linux (Ubuntu 24.04), Windows Terminal and the console window of Windows 11 | Over SSH, macOS |
| Desktop, only for `window` | Windows 11, Ubuntu 24.04 in WSL2 | macOS, other desktops |
| Node.js, only to build the page yourself | 26 | 22 to 25, which should work |

## Development

The checks need Python 3.12 or later and no other packages. Tests that run the demo app also need Zephyr as above, and are skipped without it.

```sh
python3 scripts/check_docs.py          # requirements, features, tests, and links agree
python3 -m unittest discover tests     # tests
```

The dashboard and the documentation site have their own checks, which need Node.js. See [web/README.md](web/README.md) and [site/README.md](site/README.md). GitHub Actions runs them for every pull request, and leaves out those that the change cannot affect. The tests that need no Zephyr run on Windows too.

## Documentation

Easier to read as a [website](https://sa-kei728.github.io/runtime-inspector-for-zephyr/).

- [Board side](docs/board.md) and [host side](docs/host.md): how to use this tool
- [Demos](docs/demos.md): applications whose values change, to try it without a board
- [Guide to existing tools](docs/guide/README.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [AGENTS.md](AGENTS.md): instructions for coding agents
- [SECURITY.md](SECURITY.md): how to report a vulnerability

The working documents are in Japanese only: [status](docs/STATUS.md), [requirements](docs/requirements.md), [architecture](docs/architecture.md), [feature specifications](docs/features/), [decisions](docs/decisions.md), and [rules](docs/rules.md). Of these, the website shows only the architecture.

## License

[Apache License 2.0](LICENSE)

This is an unofficial project. It is not affiliated with or endorsed by the Zephyr Project or The Linux Foundation. Zephyr is a registered trademark of The Linux Foundation.
