# Files that the host saves

[日本語](../ja/interfaces/files.md) | [Interfaces](README.md)

What `zri` writes to your computer, and what it reads back. It is enough to read these files with your own programs, or to write a result file that `zri compare` accepts. How to use them is in [Host side](../host.md).

| What | Written by | Read by | Format number |
|---|---|---|---|
| [Boot result](#boot-result) | `zri boot --save`, and the dashboard | `zri compare`, and the dashboard | `format` **1** |
| [Usage result](#usage-result) | `zri usage --save` | `zri compare`, and the dashboard | `format` **2** |
| [Trace folder](#trace-folder) | `zri trace --save` | `zri intervals`, and [Perfetto](https://ui.perfetto.dev) | None |
| [History](#history) | `zri serve` | `zri serve` | `user_version` **1** |

## Result files

A result file is one JSON object in UTF-8. `zri` writes it indented by two spaces, with `\n` line ends, and with characters outside ASCII as `\uXXXX`.

- **Name.** You choose it with `--save`. An existing file is not overwritten: it is an error. The folder must exist. `--save` needs `--elf`, and the file must be from the build that runs.
- **From the dashboard.** The Boot screen saves the same content as `boot-<fw>-<time>.json`, where characters other than ASCII letters, digits, `_`, `.`, `+`, and `-` become `-`. It offers this only when it has the names from an ELF file. Characters outside ASCII are written as they are. The browser rounds numbers above 2^53.

### Reading

- All fields in the tables below are needed. Those with a `?` after their type can be `null`, but cannot be left out.
- `zri` ignores fields that it does not know.
- `integer` is a JSON number without a fraction or an exponent: `1.0` is refused. Numbers can be larger than 2^53, which some JSON libraries cannot hold exactly.
- A `string` has no control characters or other characters that cannot be printed. `time` is in ISO 8601 and in UTC, such as `2026-12-25T10:00:00+00:00`. It can have a fraction of a second.
- A newer `zri` reads the result files of an older one, and does not change them. When a format changes, it gets a new number.
- A file with another number is refused: `the file has format 3, but this Host supports only 1 and 2`. A `zri` before v0.6.0 knows only format 1, and refuses a usage result in this way.
- Boot results with cycles above 2^32-1 are refused as out of range by a `zri` from before it could count them.
- `zri compare` exits with 1 when it cannot read a file, or when one file is a boot result and the other a usage result.

## Boot result

```json
{
  "format": 1,
  "time": "2026-12-25T13:41:41+00:00",
  "fw": "0.1.0",
  "board": "native_sim",
  "zephyr": "4.5.1",
  "hz": 1000000,
  "lost": 0,
  "main": 15000,
  "ready": 22000,
  "steps": [
    {"level": "EARLY", "function": "step_early", "device": null, "start": 0, "end": 1000, "result": 0}
  ]
}
```

Times are in cycles since the boot, as the firmware [reports them](protocol.md#boot). `zri` turns them into milliseconds with `hz`, and counts `main` and `ready` from the `start` of the first step that has one.

### `boot`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `format` | `integer` | `1` | Format of the file |
| `time` | `string` | - | When it was measured |
| `fw` | `string` | - | Version of the firmware |
| `board` | `string` | - | Board |
| `zephyr` | `string` | - | Version of Zephyr |
| `hz` | `integer` | `1–2^32-1` | Cycles in a second |
| `lost` | `integer` | `0–2^32-1` | Steps that the firmware could not record |
| `main` | `integer?` | `0–2^64-1` | When `main()` was reached. `null`: not yet |
| `ready` | `integer?` | `0–2^64-1` | When the application called `zri_app_ready()`. `null`: not yet |
| `steps` | `array` | - | The initialization steps, in the order in which they ran. Each is one of [`steps[]`](#steps) |

### `steps[]`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `level` | `string` | - | `EARLY`, `PRE_KERNEL_1`, `PRE_KERNEL_2`, `POST_KERNEL`, `APPLICATION`, or `SMP` |
| `function` | `string` | - | Name of the initialization function. Its address, such as `0x2185`, when the ELF file has no name for it |
| `device` | `string?` | - | Name of the device. `null`: not a device |
| `start` | `integer?` | `0–2^64-1` | Cycles when it started. `null`: not measurable |
| `end` | `integer?` | `0–2^64-1` | Cycles when it ended. `null` when `start` is, and only then |
| `result` | `integer` | `-2^31–2^31-1` | What the function returned. 0 is success |

An `end` below its `start` is from an older firmware, whose 32-bit counter started again from 0. `zri` then adds 2^32.

## Usage result

```json
{
  "format": 2,
  "time": "2026-12-27T12:50:32+00:00",
  "fw": "0.1.0",
  "board": "qemu_x86",
  "zephyr": "4.5.1",
  "start_ms": 5000,
  "end_ms": 15000,
  "threads": {
    "cycles": 10000,
    "lost": 0,
    "items": [{"name": "work", "cycles": 1500, "stack": 1000, "used": 400}]
  },
  "heaps": {"full": false, "items": [{"name": "demo_heap", "most_used": 1000, "size": 4000}]}
}
```

### `usage`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `format` | `integer` | `2` | Format of the file |
| `time` | `string` | - | When the measurement ended |
| `fw` | `string` | - | Version of the firmware |
| `board` | `string` | - | Board |
| `zephyr` | `string` | - | Version of Zephyr |
| `start_ms` | `integer` | `0–2^64-1` | Uptime of the firmware when the measurement began, in ms |
| `end_ms` | `integer` | `start_ms–2^64-1` | Uptime when it ended, in ms |
| `threads` | `object?` | - | See [`threads`](#threads). `null`: the firmware does not report them |
| `heaps` | `object?` | - | See [`heaps`](#heaps). `null`: the firmware does not report them |

### `threads`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `cycles` | `integer` | `0–2^64-1` | Cycles of all threads together in the measured time, idle ones included |
| `lost` | `integer` | `0–2^32-1` | Threads that the firmware could not record |
| `items` | `array` | - | Each is one of [`threads.items[]`](#threadsitems) |

### `threads.items[]`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `name` | `string` | - | Name of the thread, or of its variable in the ELF file, or else its address |
| `cycles` | `integer` | `0–2^64-1` | Cycles of this thread in the measured time |
| `stack` | `integer` | `1–2^32-1` | Size of its stack in bytes |
| `used` | `integer?` | `0–stack` | Most bytes of the stack used since the boot. `null`: not measurable |

The CPU use of a thread in percent is its `cycles` × 100 / the `cycles` of [`threads`](#threads).

### `heaps`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `full` | `boolean` | - | The list of heaps of Zephyr is full, so that there may be more |
| `items` | `array` | - | Each is one of [`heaps.items[]`](#heapsitems) |

### `heaps.items[]`

| Field | Type | Range | Meaning |
|---|---|---|---|
| `name` | `string` | - | Name of the variable of the heap, or else its address |
| `most_used` | `integer?` | `0–2^64-1` | Most bytes used since the boot. `null`: not measured |
| `size` | `integer?` | `0–2^64-1` | Used and free bytes together. `null`: not measured |

## Trace folder

`zri trace --save FOLDER` makes a new folder, with its parents. An existing folder is an error.

| Name | Content |
|---|---|
| `channel0_0` | The trace in [CTF](https://docs.zephyrproject.org/latest/services/tracing/index.html), byte for byte as the firmware [sent it](protocol.md#trace) |
| `metadata` | The description of the format: the file `subsys/tracing/ctf/tsdl/metadata` of your Zephyr, with the length of network addresses set to that of the firmware |
| `trace.json` | The same events for [Perfetto](https://ui.perfetto.dev), converted by the script `scripts/tracing/ctf2perfetto.py` of your Zephyr |

- When the data cannot be decoded or converted, `zri` reports an error, and keeps `channel0_0` and `metadata`. `trace.json` may then be missing.
- `zri intervals` reads `channel0_0` and `metadata`.
- **There is no format number.** The three files have the formats of the Zephyr version that the firmware was built with. A newer `zri` reads an older folder. Give `intervals` the Zephyr of the same version with `--zephyr`: it cannot check this, and fails when it cannot decode all of the data.
- The dashboard saves only `trace.json`, under this name.

### Temporary files of `serve`

`zri serve` keeps the last trace only in memory. To convert it, it writes these three files into a new folder, such as `tmp1a2b3c4d/trace`, in the temporary folder of the system (`TMPDIR`, or else `/tmp` on Linux), and removes the folder when the conversion ends. On Linux, Ctrl+C, SIGTERM, and SIGHUP (the terminal was closed) during a conversion also remove it, and end the conversion. When whoever started `serve` has told it to ignore SIGHUP, as `nohup` does, `serve` goes on, and so does the conversion. While `serve` removes the folder and ends the conversion, it ignores further Ctrl+C, SIGTERM, and SIGHUP, and then ends as what started this says.

A program cannot clean up after SIGKILL, or after Ctrl+C on Windows. `zri` also does not clean up after SIGQUIT (Ctrl+\ in a terminal), which is there to end a program as it is, to look into it. Then the folder, with the data of the trace, can stay, and the conversion can go on until it ends by itself. `zri` does not remove such a folder later: delete it by hand.

## History

`zri serve` keeps the metrics and threads that it receives in one [SQLite](https://www.sqlite.org) file. Choose it with `--history FILE`, or turn it off with `--no-history`. Without `--history`, it is here:

| System | Variable | File when the variable is set | File otherwise |
|---|---|---|---|
| Windows | `LOCALAPPDATA` | `%LOCALAPPDATA%\zri\history.sqlite` | `~\AppData\Local\zri\history.sqlite` |
| Others | `XDG_DATA_HOME` | `$XDG_DATA_HOME/zri/history.sqlite` | `~/.local/share/zri/history.sqlite` |

`zri` makes the folder when it is missing. While the file is in use, SQLite keeps more files next to it, named after it:

| Suffix | Content |
|---|---|
| `-wal` | Changes that are not in the file yet |
| `-shm` | Shared memory of those who have the file open |

Do not copy or delete the file without them while `zri serve` runs.

- **Shared folders.** On Windows, the file can have a UNC path, such as `\\server\share\history.sqlite`. The history uses the [write-ahead log (WAL)](https://www.sqlite.org/wal.html) of SQLite, and SQLite says that WAL does not work over a network filesystem. So when the folder is on another computer, do not use the file from several computers at the same time, neither to write nor to read. This also holds for a drive letter that stands for such a folder. The tests use only a shared folder of the same computer (`\\localhost\C$\...`). A folder on another computer has not been tried, not even with one computer at a time.
- **Size.** The file grows up to 1000 MB (10^6 bytes each), or what `--history-limit` says. Then the oldest looks of all runs are deleted. The files above do not count.
- **Format.** The `user_version` of the database is **1**. When the format changes, it gets a new number, and a newer `zri` converts an older file when it opens it. An older `zri` cannot open it after that. There is no number before 1.
- **Other files.** `zri serve` does not start, and exits with 1, when the file is not a database, has another number, has tables but no number, or has the number 1 but not all the tables and columns below. It changes no byte of such a file, and not its journal mode. When a `-wal` file is next to it, SQLite may make or change the `-shm` file to read it. It also does not start when a program that was stopped while writing has left a `-journal` file that is needed to undo what is half written, because that would change the file. Open the file once with the program that made it, or give another file to `--history`.
- **Your programs** can read the file while `zri serve` writes to it. Do not write to it. All times are in milliseconds since 1970 in UTC, by the clock of the computer.

A **run** is the time from one start of a target to the next. A **look** is what the target reported at one time: either its threads or its metrics. A **layout** names the numbers of looks.

### `runs`

| Column | Type | Meaning |
|---|---|---|
| `id` | `INTEGER` | Number of the run |
| `address` | `TEXT` | Target, as `host:port` |
| `fw` | `TEXT` | Version of the firmware |
| `board` | `TEXT` | Board |
| `zephyr` | `TEXT` | Version of Zephyr |
| `beat_time` | `INTEGER` | Time of the last saved [beat](protocol.md#beat) |
| `uptime_ms` | `REAL` | Uptime of the target at that beat, in ms |

A run has no columns for its start and end: they are the first and last `time` of its looks.

### `layouts`

| Column | Type | Meaning |
|---|---|---|
| `id` | `INTEGER` | Number of the layout |
| `run` | `INTEGER` | `id` of the run |
| `kind` | `TEXT` | `threads` or `metrics` |
| `names` | `TEXT` | JSON array of names, each an array of four strings: `source`, `id`, `name`, `field` |

### `looks`

| Column | Type | Meaning |
|---|---|---|
| `id` | `INTEGER` | Number of the look. A later look has a larger one |
| `layout` | `INTEGER` | `id` of the layout |
| `time` | `INTEGER` | When it arrived |
| `data` | `TEXT` | JSON array with one number or `null` for each name of the layout, in the same order. `null`: not measured, or not known |
| `missing_since` | `INTEGER?` | Set when looks are missing before this one: the time of the look of the same kind before. Otherwise `null` |
| `missing_because` | `TEXT?` | Why they are missing. `null` when `missing_since` is |

### Names of values

| `source` | `kind` | `id` | `name` | `field` |
|---|---|---|---|---|
| `threads` | `threads` | Address of the thread, such as `0x20000430` | Name of the thread, or else its address | `cpu_percent`, `stack_used`, `stack_size`, `priority` |
| `cpu` | `metrics` | Number of the CPU, such as `0` | The same number | `percent` |
| `heap` | `metrics` | Address of the heap | Name of its variable, or else its address | `used`, `free`, `most_used` |
| `slab` | `metrics` | Address of the memory slab | Name of its variable, or else its address | `used`, `free`, `most_used` |
| `stats` | `metrics` | ID of the group | Name of the group | Name of a [value](protocol.md#metric) |
| `net` | `metrics` | ID of the network interface | Name of the interface | Name of a [value](protocol.md#metric) |

- Percentages have at most two decimals. Memory is in bytes.
- `stats` and `net` have the values as the target sent them, not the difference from the look before. When a group has a name twice, they are numbered, such as `reads (1)`.

### Why looks are missing

| `missing_because` | Meaning |
|---|---|
| `disconnected` | The connection to the target was lost |
| `stopped` | `zri serve` was not running |
| `recording` | A trace was being recorded |
| `not_saved` | The looks could not be saved |
