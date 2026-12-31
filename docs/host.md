# Host side

[日本語](ja/host.md) | [Back to the README](../README.md)

What to do on the computer that looks at the firmware. The firmware needs the agent: see the [board side](board.md).

The commands below are for the demo in QEMU, whose address is `127.0.0.1`. For a board, use the address that its console shows.

## Install

You need Python 3.12 or later, and no other packages. There are three ways, and one more for only [the window on Windows](#the-window-without-python):

- **The package for Ubuntu 24.04, Ubuntu 26.04, and Debian 13.** See [below](#the-package).
- **The archive of a release**, for any system. Download it from [Releases](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases), and unpack it. It contains the dashboard. Run the commands in the unpacked folder.
- **A clone of this repository.** Run the commands in its folder `host`. For the dashboard, build the page once with Node.js 22 or later, as [web/README.md](../web/README.md) says.

Use the same version on both sides: build the firmware from the tag of the release, such as `v0.10.0`, or from the same clone.

The commands in these documents start with `zri`, as with the package. With the archive or a clone, type `python3 -m zri` instead, in the folder named above. On Windows, that is `py -m zri` or `python -m zri`, depending on how you installed Python.

### The package

Download the file that ends with `.deb` from [Releases](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases), and install it:

```sh
sudo apt install ./zri_*_all.deb
```

- `zri` works in any folder. It uses the Python of the system, also while a virtual environment is active.
- `zri --version` shows the version, to build the firmware from the same one.
- In bash and zsh, the Tab key completes commands, options, and file names. Open a new terminal after the installation. bash needs the package `bash-completion`, which Ubuntu has from the start.
- To update, install the file of the newer release. To remove it, run `sudo apt remove zri`. The [history](#history) stays until you delete its file.

## Dashboard

```sh
zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

Open the address that it prints, `http://127.0.0.1:8243/`. The page is updated every second. If you replace zri with another version while a page is open, the page may ask you to reload it.

The page is in English or Japanese: choose **English** or **日本語** at the top. At first, it follows the language of your browser, and your choice is kept in the browser. Names, settings, commands, files, and units stay as they are, and so do errors of your operating system. Of the other commands, only [`top`](#the-target-at-a-glance) and [`window`](#the-same-in-a-window) are in Japanese too.

You can also start `serve` without an address, and enter it on the page. The history and the comparison of saved boots work without a target. To look at another target, select **Change target** at the top of any screen:

- All open pages change to it, and forget the values of the target before. Its metrics and threads stay in the [history](#history). Save a trace or a boot that you still need first.
- `--elf` stays the same. If the other target runs another build, you see addresses instead of names. Then start `serve` again with its file.

- With `--elf`, functions, heaps, and slabs are shown by name. Give it `zephyr.elf` from the build that runs on the target. For `native_sim`, that is `zephyr.exe`. With a file from another build, you see addresses instead of wrong names.
- To record traces, `--zephyr` or `ZEPHYR_BASE` must name the source tree of the Zephyr version that the firmware was built with.
- [`zri serve`](interfaces/cli.md#zri-serve) lists every argument, such as another port for the page.

| Screen | What it shows |
|---|---|
| Overview | Warnings, the CPU load, the fullest memory, and the busiest threads |
| Metrics | What Zephyr itself collects: heaps, memory slabs, CPU load, statistics, and network |
| Threads | The CPU, the priority, and the stack use of each thread |
| History | How the metrics and the threads changed, also in earlier runs of the target |
| Boot | The time of each initialization step, and what got slower, or [uses more](#what-uses-more), than in a saved result |
| Trace | Records what the threads and interrupts do |

To learn how to read a screen, choose **How to read this screen** on it, or **Help** in the menu. The page has a picture of each screen, and says what each value means, what may be behind what you see, and what to check next. It needs no target and no internet.

Each heading of the Metrics screen, such as **Heaps**, has a `?` mark. To see what the values are and when to watch out, put the mouse over the heading, or press the mark. With the keyboard, move to the mark, and press Esc to close. The explanations need no target data, so they also work for a kind that the firmware does not collect.

When the free memory of a heap or a memory slab keeps falling and does not come back, Overview and Metrics warn you, and estimate when it will be used up. The warning needs at least 100 seconds of values, and more when the memory falls slowly. It starts over when the target or `zri serve` starts again. Memory that goes up and down over hours can also cause a warning, while it falls for the first time. The demo [leak](demos.md#leak-memory-that-does-not-come-back) shows the warning.

![The Threads screen: CPU, priority, and stack use of each thread](images/dashboard-threads.png)

![The Boot screen: the time of each initialization step, the slowest first](images/dashboard-boot.png)

- The lines on the Overview, Metrics, and Threads screens cover the last ten minutes. The page forgets them when you reload it, but the History screen does not.
- `serve` keeps one connection to the target, however many pages are open, and connects again when the target restarts.
- Only this computer can open the page.

### History

`serve` keeps the metrics and the threads in a file, so that you can look back later. The History screen shows each run of the target, from one start to the next, with the times without data. It also lists each heap and memory slab whose free memory kept falling, and since when. For a run of several weeks, this list can take some time to appear.

![The History screen: the runs of the target, and one value over time](images/dashboard-history.png)

The file is `~/.local/share/zri/history.sqlite`, or `%LOCALAPPDATA%\zri\history.sqlite` on Windows. It grows up to 1 GB, which is about 30 days of the demo, and then the oldest data is deleted. Change this with `--history` and `--history-limit`, or turn it off with `--no-history`.

A newer version of zri can use the history and the saved boots of an older one, but an older one may refuse those of a newer one. [Files that the host saves](interfaces/files.md) lists every file and what is in it.

## Commands

Without a browser, `top` shows the overview of the target in the terminal, `window` shows it in a window, and each of the other commands shows one thing. The target serves one host at a time, so stop `serve` first. The outputs below are from the demo [`pipeline`](demos.md#pipeline-a-load-that-comes-and-goes) in QEMU, with a light load. **They do not represent the performance of real hardware.**

| Command | What it does |
|---|---|
| [`top`](#the-target-at-a-glance) | Shows the CPU load, the threads, the memory, and the warnings on one screen |
| [`window`](#the-same-in-a-window) | Shows the same in a window |
| [`boot`](#boot-time) | Shows how long each boot step took |
| [`usage`](#what-uses-more) | Measures the CPU, stack, and heap use for some time |
| [`compare`](#what-got-slower) | Shows what got slower, or [uses more](#what-uses-more), between two saved results |
| [`threads`](#threads) | Shows the CPU and stack use of each thread |
| [`metrics`](#metrics) | Shows what Zephyr itself collects |
| [`trace`, `intervals`](#why-a-thread-runs-late) | Record what the threads do, and show why one runs late |
| `watch` | Checks the connection by showing a message every second |

`--help` after a command lists its options, and [Commands of `zri`](interfaces/cli.md) describes all of them, with the exit codes and environment variables. A command that connects gives up when the target is silent for 10 seconds, while `serve`, `top`, and `window` connect again. Change this time with `--timeout`.

### The target at a glance

```sh
zri top 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

```text
zri top  127.0.0.1:4243  Connected
Firmware 0.1.0 on qemu_x86, Zephyr 4.5.1, running for 12 min 12 s
Simulator: these times and loads do not represent the performance of real
hardware.
Load of CPU 0: 10.8% (last 10 minutes)
100% ⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
     ⡇⠀⣀⣠⠋⢹⠀⢀⣀⡸⠉⡇⠀⣀⣀⡏⠙⡄⠀⣀⣸⠉⢹⠀⢀⣀⡏⠉⡇⠀⣀⣸⠉⢹⠀⢀⣀⡜⠉⡇⠀⣀⣀⡏⢹⠀⢀⣀⣸⠉⡇⠀⣀⣀⡏⠉⡇⠀⣀⣸⠉⢹⠀⢀⣀⡎⠉⡇⠀⣀⣠⠋⢹⠀⠀
  0% ⠧⠤⠇⠀⠀⠸⠤⠼⠀⠀⠀⠣⠤⠇⠀⠀⠀⠧⠼⠀⠀⠀⠸⠤⠇⠀⠀⠀⠧⠴⠁⠀⠀⠸⠤⠼⠀⠀⠀⠣⠤⠇⠀⠀⠈⠦⠼⠀⠀⠀⠸⠤⠇⠀⠀⠀⠧⠴⠁⠀⠀⠸⠤⠜⠀⠀⠀⠧⠤⠇⠀⠀⠈⠦⠄
Busiest threads (6 of 9)
                 CPU             Stack                 Used / size
idle           89.2% █████████▊· 42.5% ████▋······     272 / 640 B
process_thread  5.2% ▋·········· 52.7% █████▊·····   540 / 1,024 B
send_thread     5.1% ▋·········· 45.7% █████······   468 / 1,024 B
zri_agent       0.2% ··········· 69.3% ███████▋··· 1,596 / 2,304 B
rx_q[0]         0.2% ··········· 76.5% ████████▍·· 1,148 / 1,500 B
measure_thread  0.1% ··········· 43.4% ████▊······   444 / 1,024 B
Fullest memory (5 of 7)
                                          Used / size
tcp_conns_slab slab 33.3% ███▋······· 1,360 / 4,080 B
samples_slab   slab 10.0% █▏·········   128 / 1,280 B
results_heap   heap  7.2% ▊··········   576 / 8,040 B
_system_heap   heap  0.0% ···········       0 / 284 B
z_malloc_heap  heap  0.0% ···········    0 / 16,300 B
L: 日本語  q: quit
```

It fills the terminal, and is updated every second. It shows up to seven threads and five memories, and fewer in a small terminal. The graph covers the last ten minutes. When the target restarts or the connection is lost, `top` says why, keeps the last values with their time, and connects again. Press `L` to change between English and Japanese, and `q` to leave.

`top` opens no port on your computer, and saves nothing. For the history, traces, and a comparison of two versions, use the [dashboard](#dashboard) or the other commands.

### The same in a window

```sh
zri window
```

The window shows what `top` shows. Enter the address of the target at the top, and choose **Connect**. You can also give the address and `--elf` in the command, as with `top`. Choose the language at the top right. To end the command, close the window.

- The window uses `tkinter`, which comes with Python on Windows. Ubuntu and Debian have it in a package of its own: `sudo apt install python3-tk`.
- Screen readers cannot read the window. Use the dashboard or the other commands with them.
- Like `top`, it opens no port on your computer, and saves nothing.

#### The window without Python

For Windows 11 on a PC with an x64 processor, there is an archive that needs no Python. It has only the window: no dashboard, and no other commands.

1. Download the file that starts with `zri-window-` from [Releases](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases). Releases up to `v0.10.0` do not have it.
2. Unpack all of it, and open `zri-window.exe` in the unpacked folder.

- `zri-window.exe` takes the same arguments as `zri window`. Start with the address: `.\zri-window.exe 192.0.2.1 --elf zephyr.elf`. If an option comes first, the program ends without a message.
- An error appears in a dialog.
- `zri-window.exe` is Python under another name, so its signature is that of the Python Software Foundation. This project does not sign its own files.
- It installs nothing. To remove it, delete the folder.

Tested with archives that were made and unpacked on a development PC and in GitHub Actions, not yet with one downloaded from a release.

### Boot time

```sh
zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --by-time
```

```text
firmware 0.1.0 on qemu_x86
  #  LEVEL                   TIME  FUNCTION
 13  APPLICATION        10.337 ms  tracing_init
 11  POST_KERNEL        10.135 ms  net_init
 10  POST_KERNEL         1.367 ms  e1000_probe (eth0)
 ...
  1  PRE_KERNEL_1  not measurable  statics_init
 ...
main(): 23.552 ms
ready:  zri_app_ready() has not been called
Counted from the start of step 9 (malloc_prepare), not from power-on.
```

Without `--by-time`, the steps are in the order in which they ran. Steps that ran before the clock could be trusted show `not measurable`.

### What got slower

Save the boot of each firmware, and compare the two files:

```sh
# With the old firmware running
zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/old.json
# After you rebuild and start the new firmware
zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/new.json
zri compare ~/old.json ~/new.json
```

The largest slowdown comes first. `compare` exits with 3 when a time grew by more than both 10% and 1 ms, so a CI job can fail on it. Change the limits with `--limit-percent` and `--limit-ms`.

It also exits with 3 when the old firmware called `zri_app_ready()` and the new one had not called it by the time you saved its boot. Wait until the application is ready before you run `boot --save`.

The times of `main()` and `ready` are counted from the first step that has a time. When this is another step in the new firmware, `compare` warns you. Then look at the steps, and do not rely on the difference of these two times.

### What uses more

A boot does not show that a thread needs more of its stack, or that a heap fills up. Measure each firmware for some time instead, and compare the two files:

```sh
# With the old firmware running
zri usage 127.0.0.1 --from 10 --seconds 30 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/old-usage.json
# After you rebuild and start the new firmware
zri usage 127.0.0.1 --from 10 --seconds 30 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/new-usage.json
zri compare ~/old-usage.json ~/new-usage.json
```

This is the demo [`leak`](demos.md#leak-memory-that-does-not-come-back), without its mistakes as the old firmware and with them as the new one:

```text
 ...
           OLD             NEW  DIFFERENCE  CPU
                                            about the same: 8

           OLD             NEW  DIFFERENCE  STACK MOST USED, BYTES
           552            1152        +600  reader_thread  MORE
                                            about the same: 6

           OLD             NEW  DIFFERENCE  HEAP MOST USED, BYTES
            44            3256       +3212  messages_heap  MORE
                                            about the same: 2

USES MORE than allowed (CPU: 1 points, memory: 10% and 128 bytes): stack of reader_thread, messages_heap
```

- `compare` exits with 3 when the most used bytes of a stack or a heap grew by more than both 10% and 128 bytes, or when the CPU use of a thread, or of all but idle together, grew by more than 1 point. Change the limits with `--limit-percent`, `--limit-bytes`, and `--limit-cpu`. The defaults are provisional until they have been checked on real hardware.
- `--from 10` begins when the firmware has been up for 10 seconds. Use the same `--from` and `--seconds` for both, because the values depend on what the firmware does in that time. `compare` warns when they differ.
- When the old result has threads or heaps and the new one has none, `compare` exits with 1. A changed setting then cannot make a check pass.
- The dashboard shows the same: on the Boot screen, choose the two files under **What got slower?**, and select **Compare**.

### Threads

```sh
zri threads 127.0.0.1
```

```text
firmware 0.1.0 on qemu_x86
    CPU  PRIORITY        STACK USED  STACK SIZE  NAME
  89.3%        15       272 (42.5%)         640  idle
   5.2%         5       540 (52.7%)        1024  process_thread
   5.1%         6       468 (45.7%)        1024  send_thread
   0.2%        14      1596 (69.3%)        2304  zri_agent
 ...
```

The table is updated every second, with the thread that used the CPU most at the top. On a terminal that is too low for all threads, those that used the CPU least are left out, and a line below the table says how many. The warnings still name them. Output to a file or a pipe has every thread. `STACK LOW` marks a thread that has used more than 80% of its stack. Change the limit with `--stack-limit`.

### Metrics

```sh
zri metrics 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

```text
            CPU LOAD  CPU
               11.1%  0

     HEAP BYTES USED          FREE       MOST USED  NAME
          576 (7.2%)          7464             612  results_heap
 ...
     SLAB BYTES USED          FREE       MOST USED  NAME
        1360 (33.3%)          2720            1360  tcp_conns_slab
 ...
               STATS        CHANGE  NAME
                 471          +101  pipeline: measured
 ...
             NETWORK        CHANGE  NAME
               28176         +4553  eth0: bytes_sent
 ...
```

`CHANGE` is the difference from one second before. When a group of `STATS` has several values of the same name, they are numbered, such as `reads (1)` and `reads (2)`. For whatever the firmware does not collect, the command names the settings that it needs. On a terminal that is too low for all rows, the longest tables are cut, and a line below them says how many rows of each are missing. Output to a file or a pipe has every row. The network statistics include the connection of this tool itself, about 3 KB per second in this demo.

### Why a thread runs late

```sh
zri trace 127.0.0.1 --save ~/trace --zephyr ~/zephyrproject/zephyr
zri intervals ~/trace measure_thread --zephyr ~/zephyrproject/zephyr
```

```text
measure_thread: started 16 times in 155.316 ms
Interval: shortest 9.945 ms, average 9.997 ms, longest 10.027 ms
The longest ended at 34.751 ms. The thread was ready at 34.717 ms, and waited 0.034 ms for the CPU while these ran:
     0.020 ms  interrupts
     0.012 ms  idle
```

`trace` records for one second (change this with `--ms`) and saves a folder. Open `trace.json` from it at [ui.perfetto.dev](https://ui.perfetto.dev) to see every thread and interrupt on a timeline. `intervals` shows the time between the starts of a thread, and what ran while the thread waited for the longest one. The demo's `measure_thread` wakes up every 10 ms. Here the buffer of the firmware was full after 155 ms, and `trace` says so.

On a slow network, a recording can include network activity that `zri` itself caused. Before it records, the target waits up to 1 second for the confirmation of what it sent. A later confirmation arrives during the recording, and receiving it takes CPU time.

To record for longer, see [the board side](board.md#if-a-trace-is-cut-off).

## Use it from your own programs

While `serve` runs, your programs can get the same data in JSON, also without the page:

```sh
curl http://127.0.0.1:8243/api/metrics
```

`/api/target`, `/api/boot`, `/api/threads`, and `/api/metrics` return the latest data, and `/api/history` what was saved. [HTTP API of `zri serve`](interfaces/http-api.md) lists every request and answer, including how to change the target, compare two boots, and record a trace.

## When nothing is shown

| What you see | What to check |
|---|---|
| The connection is refused, there is no answer, or there is no address for the name | The message says what to check. The [board side](board.md#connect-it-to-the-network) says which address to use |
| The target has sent nothing for 10 s | Does another command or `serve` use the target? It serves one host at a time. Or does [a thread never pause](board.md#if-a-thread-never-pauses)? |
| The target uses another protocol | The firmware and the host have different versions. [Use the same](#install). The [protocol](interfaces/protocol.md) says what the two send |
| Addresses instead of names, and a warning about the ELF file | The file is not from the build that runs. After each build, flash or start the new firmware, and give `--elf` its file |
| The firmware does not report something | The message names the setting. See [what to report](board.md#choose-what-to-report) |
| The page says that this copy has no dashboard | You use a clone. Build the page, or use a release |
