# Commands of `zri`

[日本語](../ja/interfaces/cli.md) | [Interfaces](README.md)

Every command of `zri`, with its arguments, defaults, exit codes, and environment variables. [Host side](../host.md) shows how to use them for a task.

With the package, type `zri`. With the archive of a release or a clone, type `python3 -m zri` instead, or `py -m zri` on Windows, as [Host side](../host.md#install) says. A value can follow its option after a space or `=`. A long option can be shortened as long as only one begins that way, but write it in full in scripts, because a later version may add one.

## Commands

| Command | What it does |
|---|---|
| [`watch`](#zri-watch) | shows the beats of the target |
| [`boot`](#zri-boot) | shows how long each boot step took |
| [`threads`](#zri-threads) | shows the CPU and stack use of each thread |
| [`metrics`](#zri-metrics) | shows what Zephyr itself collects |
| [`usage`](#zri-usage) | measures the CPU, stack, and heap use for some time |
| [`trace`](#zri-trace) | records what the threads do, and saves it |
| [`serve`](#zri-serve) | shows the data in a browser |
| [`top`](#zri-top) | shows an overview that keeps changing, in the terminal |
| [`window`](#zri-window) | shows the same overview in a window of the desktop |
| [`intervals`](#zri-intervals) | shows how regularly a thread runs |
| [`compare`](#zri-compare) | shows what got slower, or uses more |
| [`completion`](#zri-completion) | writes the completion of a shell |

No command prints JSON. `boot --save` and `usage --save` write JSON files, which [Files that the host saves](files.md#result-files) describes.

## Options of every command

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `-h`, `--help` | no | - | - | Show the help of `zri`, or of the command before it, and exit |
| `--version` | no | - | - | Show the version of the release, such as `zri 1.2.3`, and exit. A clone shows `zri (not a release)`. Only before a command |

## Connection options

The commands that connect to a target take these too: `watch`, `boot`, `threads`, `metrics`, `usage`, `trace`, `serve`, `top`, and `window`.

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `--port PORT` | no | `4243` | integer, 0 to 65535 | TCP port of the target, its [`CONFIG_ZRI_AGENT_TCP_PORT`](target.md#agent) |
| `--timeout S` | no | `10` | number above 0, up to 86400 | Give up when the target cannot be reached, or is silent, for S seconds. It has to be longer than the interval between two beats of the firmware |

## Each command

### `zri watch`

Shows each beat that the target sends, to check the connection.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--count N` | no | - | integer, 1 or more | Exit after N beats. Without it, go on until Ctrl+C |

### `zri boot`

Shows how long each boot step took, and when `main()` and the ready application were reached. The firmware needs [`CONFIG_ZRI_BOOT`](target.md#boot-recorder).

Without `--save`, a file of `--elf` from another build gives a warning, and addresses instead of names. With `--save`, it is an error, and nothing is saved. When the file of `--save` already exists, the report is shown, and then the command fails without changing the file.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--elf FILE` | no | - | file | `zephyr.elf` of the build that runs (`zephyr.exe` for `native_sim`), to show function names |
| `--by-time` | no | - | - | Show the slowest steps first, instead of the order in which they ran |
| `--save FILE` | no | - | new file | Also save the result, for [`compare`](#zri-compare). Needs `--elf` |

### `zri threads`

Shows the CPU and stack use of each thread, again after each beat. On a terminal, each table takes the place of the one before. The firmware needs [`CONFIG_ZRI_THREADS`](target.md#thread-monitor). [Host side](../host.md#threads) shows how to read the table.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--count N` | no | - | integer, 1 or more | Exit after N tables. Without it, go on until Ctrl+C |
| `--stack-limit P` | no | `80` | number, 0 or more | Warn when a thread has used more than P% of its stack |

### `zri metrics`

Shows the heaps, memory slabs, CPU load, statistics, and network statistics of Zephyr, again after each beat. The firmware needs [`CONFIG_ZRI_METRICS`](target.md#metrics). A file of `--elf` from another build gives a warning, and addresses instead of names.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--count N` | no | - | integer, 1 or more | Exit after N looks. Without it, go on until Ctrl+C |
| `--elf FILE` | no | - | file | Firmware file of the build that runs, to show the names of heaps and slabs |

### `zri usage`

Measures the CPU, stack, and heap use for some time, shows it once, and can save it. The firmware needs [`CONFIG_ZRI_THREADS`](target.md#thread-monitor), or the heaps of [`CONFIG_ZRI_METRICS`](target.md#metrics). When the firmware has already been up longer than `--from`, or the connection ends before the time is over, it fails without saving.

`--elf` and `--save` work as for [`boot`](#zri-boot), but a file of `--save` that already exists is found before the measurement.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--seconds S` | no | `10` | number above 0, up to 86400 | Measure for S seconds of the uptime of the target |
| `--from S` | no | - | number above 0, up to 86400 | Begin when the firmware has been up for S seconds. Without it, begin at once |
| `--elf FILE` | no | - | file | Firmware file of the build that runs, to show the names of heaps, and of threads without a name |
| `--save FILE` | no | - | new file | Also save the result, for [`compare`](#zri-compare). Needs `--elf` |

### `zri trace`

Records what the threads and interrupts do, and saves it in a new [trace folder](files.md#trace-folder), with a file that [ui.perfetto.dev](https://ui.perfetto.dev) opens. The firmware needs [`CONFIG_ZRI_TRACE`](target.md#trace-recorder).

The Zephyr of `--zephyr` or `ZEPHYR_BASE` is needed, and its version has to be that of the firmware. The command waits for the trace for the time of `--ms` plus that of `--timeout`.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--save FOLDER` | yes | - | new folder | Where to save the recording |
| `--ms N` | no | `1000` | integer, 1 to 600000 | Record for N milliseconds |
| `--zephyr FOLDER` | no | `ZEPHYR_BASE` | folder | Source tree of the Zephyr version that the firmware was built with. Without it, the [environment variable](#environment-variables) is used |

### `zri serve`

Stays connected to one target, and shows its data in a browser on this computer, and in the [HTTP API](http-api.md), until Ctrl+C. It prints the address of the page. When the connection is lost or `--timeout` passes, it does not exit: it connects again.

Without `--zephyr` and `ZEPHYR_BASE`, everything but recording a trace works. A wrong folder or file of `--zephyr`, `--elf`, or `--history`, and a port of `--http-port` that is in use, end the command at once. A file of `--elf` from another build gives addresses instead of names, and the page says why.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | no | - | name or address | Address of the target. Without it, choose one on the page. `--port` is used only with it |
| `--zephyr FOLDER` | no | `ZEPHYR_BASE` | folder | Source tree of the Zephyr version that the firmware was built with. Without it, the [environment variable](#environment-variables) is used |
| `--elf FILE` | no | - | file | Firmware file of the build that runs, to show names |
| `--http-port N` | no | `8243` | integer, 0 to 65535 | Port of the page on `127.0.0.1`. 0 takes any free port |
| `--history FILE` | no | `~/.local/share/zri/history.sqlite`. Windows: `%LOCALAPPDATA%\zri\history.sqlite` | file | Keep the metrics and the threads in this [history file](files.md#history). See the [environment variables](#environment-variables) |
| `--history-limit MB` | no | `1000` | integer, 1 to 1000000 | Delete the oldest data when the history gets larger than this many megabytes |
| `--no-history` | no | - | - | Do not keep a history |

### `zri top`

Shows the state of the connection, the load of the CPUs over the last 10 minutes, the busiest threads, the fullest memory, and the warnings in the whole terminal, until `q` or Ctrl+C. It needs neither a browser nor a port on this computer that listens. When the connection is lost or `--timeout` passes, it does not exit: it connects again.

`L` changes the language while it runs. Without a terminal as its standard input, it reads no keys. A standard output that is not a terminal is an error, and so is a file of `--elf` that cannot be read. A file of `--elf` from another build gives addresses instead of names, and a warning. A target serves one connection at a time, so `serve`, `top`, and `window` cannot use the same target together.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | yes | - | name or address | Address of the target |
| `--elf FILE` | no | - | file | Firmware file of the build that runs, to show names |
| `--lang LANGUAGE` | no | language of this computer | `en`, `ja` | Language of the screen. Without it, Japanese on a computer that is set to Japanese, and English on any other |

### `zri window`

Shows the same as [`zri top`](#zri-top) in a window of the desktop, until the window is closed. The target and the language can be changed in the window. It needs neither a browser nor a port on this computer that listens. When the connection is lost or `--timeout` passes, it does not exit: it connects again.

It needs `tkinter`, which is a part of Python, but a package of its own on some systems: `sudo apt install python3-tk` installs it on Debian and Ubuntu. Without it, without a desktop, or when the file of `--elf` cannot be read, the command ends with an error. A file of `--elf` from another build gives addresses instead of names, and a warning.

It also takes the [connection options](#connection-options).

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `host` | no | - | address | Address of the target. Without it, choose one in the window |
| `--elf FILE` | no | - | file | Firmware file of the build that runs, to show names |
| `--lang LANGUAGE` | no | language of this computer | `en`, `ja` | Language of the screen. Without it, Japanese on a computer that is set to Japanese, and English on any other |

### `zri intervals`

Shows the shortest, average, and longest time between the starts of a thread in a saved trace, and what ran while it waited before the longest one. It needs no target, but the Zephyr of `--zephyr` or `ZEPHYR_BASE`. It does not check the version of this Zephyr. A name that two threads have, or that no thread has, is an error that lists the threads.

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `FOLDER` | yes | - | folder | Folder that `trace --save` made |
| `THREAD` | yes | - | name, or ID | Name of the thread, or its ID, which starts with `0x`, such as `0x20000430` |
| `--zephyr FOLDER` | no | `ZEPHYR_BASE` | folder | Source tree of the Zephyr version that the firmware was built with. Without it, the [environment variable](#environment-variables) is used |

### `zri compare`

Shows what got slower, or uses more, between two saved results. It needs no target. Both files have to be made by the same command. [Files that the host saves](files.md#result-files) says which files it can read.

A time, or the use of memory, is worse when it grew by more than **both** of its limits, and the use of the CPU when it grew by more than its limit. A boot is also worse when the old firmware was ready and the new one was not. Warnings, such as two different boards, do not change the [exit code](#exit-codes). A thread or a heap that only one of two usage results has is listed as added or removed, and does not change the exit code. The exit code is 1, also when something else is worse, only when the new result has no thread data at all, or no heap data at all, though the old one has it: [`threads` or `heaps`](files.md#usage) is `null`.

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `OLD` | yes | - | file | Result of `boot --save` or `usage --save` before the change |
| `NEW` | yes | - | file | Result of the same command after the change |
| `--limit-percent P` | no | `10` | number, 0 or more | Allow P% more time or memory |
| `--limit-ms M` | no | `1` | number, 0 or more | Allow M milliseconds more time. Only for boot results |
| `--limit-bytes B` | no | `128` | number, 0 or more | Allow B bytes more memory. Only for usage results |
| `--limit-cpu C` | no | `1` | number, 0 or more | Allow C points more of the CPU. Only for usage results |

### `zri completion`

Writes to the standard output what bash or zsh needs to complete the command `zri` with the Tab key. The [package](../host.md#the-package) already has it.

| Argument | Required | Default | Values | What it is |
|---|---|---|---|---|
| `shell` | yes | - | `bash`, `zsh` | Shell to write the script for |

## Exit codes

| Code | When |
|---|---|
| 0 | The command did what it was asked. `compare` found nothing worse. Or Ctrl+C ended `watch`, `threads`, `metrics`, or `serve` (Linux), or `q` or Ctrl+C ended `top`, or the window of `window` was closed |
| 1 | An error, with its reason on the standard error: the target cannot be reached or is silent, a file cannot be read or written, the firmware does not report what was asked for, and so on. Also when `compare` cannot judge, and when `serve` stops because of a fault of its own, which also holds for `top` and `window` |
| 2 | The command line is wrong: an unknown command or option, a missing argument, a value out of its range, or `--save` of `boot` or `usage` without `--elf` |
| 3 | `compare` found something worse than the limits allow |
| 130 | Ctrl+C ended another command, such as `boot`, `usage`, or `trace`, before it was done (Linux) |
| 141 | The program that reads the standard output or the standard error from a pipe, such as `head`, closed it before `zri` wrote to it. `zri` adds no message and no exception |

Warnings and errors go to the standard error.

141 is the same on Linux and Windows, and takes the place of the code that the command would have ended with, such as 3 of `compare`. A shell with `set -o pipefail` takes it as a failure. `zri` finds a closed pipe only when it writes, so `serve`, which seldom writes, goes on until then. A connection to the target that breaks, and another failure to write the output, such as a full disk, are errors: 1. The same is true for the standard error, and for both in one pipe (`2>&1`): a command ends with 141 as soon as it writes a warning, an error, or a message about a wrong command line (instead of 2) to a closed pipe. A command that writes nothing there ends with its usual code, also when the standard error is closed. When a shell closes the standard error before the start (`2>&-`), `zri` throws away what it would write there: warnings, errors, and the message about a wrong command line. They go neither to the standard output nor to another file, `zri` shows no exception, and it ends with the same code as with `2>/dev/null`.

On Linux, Ctrl+C is the normal way to end `watch`, `threads`, `metrics`, `serve`, `top`, and `window`: they end with 0, also when `--count` was not reached. Every other command ends with 130 when Ctrl+C stops it before it is done, without showing an exception. A script cannot take its result as complete then; `trace`, for example, can leave the folder of `--save` with only a part of its files. On Windows, Ctrl+C ends `top` with 0 too, and every other command at once, with the status that Windows gives such a program, not with 0 or 130.

## Environment variables

| Name | Read by | What it does |
|---|---|---|
| `ZEPHYR_BASE` | `trace`, `intervals`, `serve` | Source tree of Zephyr, when `--zephyr` is not given |
| `XDG_DATA_HOME` | `serve` | Linux: the history is `zri/history.sqlite` in this folder, not in `~/.local/share`, when `--history` is not given |
| `LOCALAPPDATA` | `serve` | Windows: the folder of the history, when `--history` is not given. Windows sets it. Without it, `AppData\Local` in the home folder |
| `LC_ALL`, `LC_MESSAGES`, `LANG` | `top`, `window` | Linux: the language of this computer, when `--lang` is not given. The first one that is set counts |
| `COLUMNS` | `threads`, `metrics`, `top` | Width of the terminal, instead of the one that the terminal reports |
| `LINES` | `threads`, `metrics`, `top` | Height of the terminal, instead of the one that the terminal reports |
