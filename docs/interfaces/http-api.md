# HTTP API of `zri serve`

[日本語](../ja/interfaces/http-api.md) | [Interfaces](README.md)

While [`zri serve`](cli.md#zri-serve) runs, the dashboard and your own programs get its data over HTTP, in JSON. How to start it is in [Host side](../host.md#use-it-from-your-own-programs).

```sh
curl http://127.0.0.1:8243/api/metrics
curl -H "Content-Type: application/json" -d '{"ms": 1000}' http://127.0.0.1:8243/api/trace
```

## Rules of every request

- **Address.** `http://127.0.0.1:8243`, or the port of `--http-port`. `zri serve` listens on 127.0.0.1 only, so other computers cannot reach it. It has no authentication: every program on this computer can read the data and change the target.
- **`Host` and `Origin`.** The `Host` header must be `127.0.0.1:PORT` or `localhost:PORT`. An `Origin` header, when there is one, must be `http://` and one of these (without `http://` it is accepted too). So the pages of other web sites in your browser are refused.
- **`POST`.** The body is one JSON object, with `Content-Type: application/json` and a `Content-Length`. It can have 16777216 bytes at most (16 MiB). Fields that are not listed here are ignored.
- **`GET` with parameters.** They are in the query of the URL, percent-encoded. A `+` means a space, so write a `+` of a name as `%2B`. Parameters that are not listed here are ignored, and so is the query of a `GET` without parameters. Give a `POST` no query: it makes another path.
- **Answers.** One JSON object. Every one has `format`, the number of the format, which is **1**, also when the request is refused. Only the file of [`/api/trace/file`](#endpoints) has none. New fields can appear without a new number, so ignore those that you do not know. The number goes up when an older program would read the answers wrongly.
- **Waiting and asking.** `zri serve` does not push anything. Ask again for newer data. The dashboard asks once a second. Every answer says `Cache-Control: no-store`.
- **Other methods**, such as `PUT` or `HEAD`, get status 501 with a page in HTML, not in JSON.

## Endpoints

| Method | Path | Request | Answer |
|---|---|---|---|
| `GET` | `/api/target` | - | [`Target`](#target): the target, its firmware, and the connection |
| `POST` | `/api/target` | [Body](#post-apitarget) | [`Target`](#target), after the target has been changed |
| `GET` | `/api/boot` | - | [`Boot`](#boot): the boot time |
| `GET` | `/api/threads` | - | [`Threads`](#threads): the threads |
| `GET` | `/api/metrics` | - | [`Metrics`](#metrics): CPU, memory, and statistics |
| `GET` | `/api/trace` | - | [`Trace`](#trace): the state of the recording |
| `POST` | `/api/trace` | [Body](#post-apitrace) | [`Trace`](#trace), after a recording has been asked for |
| `GET` | `/api/trace/file` | - | `file`: the last recording for [Perfetto](https://ui.perfetto.dev), as `application/json`. It is the `trace.json` of a [trace folder](files.md#trace-folder) |
| `POST` | `/api/compare` | [Body](#post-apicompare) | [`Comparison`](#comparison): two boot results |
| `POST` | `/api/compare-usage` | [Body](#post-apicompare-usage) | [`UsageComparison`](#usagecomparison): two usage results |
| `GET` | `/api/history` | - | [`Kept`](#kept): the saved runs |
| `GET` | `/api/history/run` | [Query](#get-apihistoryrun) | [`PastRunDetails`](#pastrundetails): one run |
| `GET` | `/api/history/falls` | [Query](#get-apihistoryfalls) | [`PastFalls`](#pastfalls): memory of a run that kept falling |
| `GET` | `/api/history/points` | [Query](#get-apihistorypoints) | [`PastPoints`](#pastpoints): one value of a run over time |

The other paths of a `GET` are the files of the dashboard, such as `/` and `/index.html`.

## Requests

A parameter that is not needed takes its default when it is left out.

### `POST /api/target`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `host` | `string` | yes | - | `1–253` characters | Name or IPv4 address of the target, without the port. No spaces, control characters, `:`, or `/` |
| `port` | `integer` | no | `4243` | `1–65535` | TCP port of the target |

The answer does not wait for the connection: ask `GET /api/target` for it. When the target is the one of now, nothing changes. Otherwise the data and the gaps of the target before are gone, its finished recording too, and a recording that goes on becomes `failed`.

### `POST /api/trace`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `ms` | `integer` | yes | - | `1–600000` | How long to record, in ms |

`zri serve` sends the request to the target after the next message from it, and keeps only the last recording. Ask `GET /api/trace` until `state` is `ready` or `failed`. Recording needs `--zephyr` or `ZEPHYR_BASE`, as [`zri serve`](cli.md#zri-serve) says, and a firmware that can record.

### `POST /api/compare`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `old` | `object` | yes | - | - | A [boot result](files.md#boot-result), such as the `result` of `GET /api/boot` |
| `new` | `object` | yes | - | - | The boot result to compare with it |
| `limit_percent` | `number` | no | `10` | `0–` | A time is slower when it grew by more than this percentage, and by more than `limit_ms` |
| `limit_ms` | `number` | no | `1` | `0–` | See `limit_percent` |

### `POST /api/compare-usage`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `old` | `object` | yes | - | - | A [usage result](files.md#usage-result) |
| `new` | `object` | yes | - | - | The usage result to compare with it |
| `limit_percent` | `number` | no | `10` | `0–` | Memory use is worse when it grew by more than this percentage, and by more than `limit_bytes` |
| `limit_bytes` | `number` | no | `128` | `0–` | See `limit_percent` |
| `limit_cpu` | `number` | no | `1` | `0–` | CPU use is worse when it grew by more than this many percentage points |

### `GET /api/history/run`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `run` | `integer` | yes | - | `0–9223372036854775807` | Number of a run, from `GET /api/history` |

### `GET /api/history/falls`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `run` | `integer` | yes | - | `0–9223372036854775807` | Number of a run |

For a long run, this takes some time.

### `GET /api/history/points`

| Name | Type | Needed | Default | Range | Meaning |
|---|---|---|---|---|---|
| `run` | `integer` | yes | - | `0–9223372036854775807` | Number of a run |
| `source` | `string` | yes | - | - | `source`, `id`, `name`, and `field` together are one of the `values` of `GET /api/history/run`. Other ones, and a time without the value, give no points |
| `id` | `string` | yes | - | - | See `source` |
| `name` | `string` | yes | - | - | See `source` |
| `field` | `string` | yes | - | - | See `source` |
| `from_ms` | `integer` | yes | - | `0–9223372036854775807` | Start of the time, in ms since 1970. Not after `to_ms` |
| `to_ms` | `integer` | yes | - | `0–9223372036854775807` | End of the time, in ms since 1970 |
| `points` | `integer` | no | `500` | `1–5000` | Most points in the answer |
| `show` | `string` | no | `value` | `value`, `change` | The value, or how much it changed since the look before |

The time is cut into at most `points` parts of the same length. Each part with a value gives one point.

## Answers

In the tables below:

- `| null` after a type: the value can be `null`, which mostly means not measured, or not known yet.
- `?` after a name: the field can be left out.
- `[]` after a type: an array.
- Times that are strings are in ISO 8601 and in UTC, such as `2026-12-26T10:00:00.123456+00:00`. A name that ends in `_ms` is in milliseconds. Memory is in bytes.
- Addresses, such as `id`, are strings in hexadecimal, such as `0x20000430`. Other numbers can be larger than 2^53, which JavaScript cannot hold exactly.

`GET /api/boot`, `/api/threads`, and `/api/metrics` give the latest data that the target has sent, also after the connection has ended: `updated` of `Threads` and `Metrics`, and `time` of `Boot`, say how old it is. After a new connection, the data of the one before is gone.

### `Target`

| Field | Type | Meaning |
|---|---|---|
| `address` | `string \| null` | `host:port` of the target. `null`: none has been chosen |
| `state` | `"no_target" \| "disconnected" \| "connected" \| "recording"` | `no_target`: none has been chosen. `disconnected`: `zri serve` connects again every second. `recording`: a recording has been asked for, or the target records, and sends nothing meanwhile |
| `error` | `string \| null` | Why there is no connection |
| `error_reason?` | `Why` | [`error` as a kind](#reasons) |
| `elf_error` | `string \| null` | Why there are no names from the ELF file of `--elf`. Addresses are shown instead |
| `elf_error_reason?` | `Why` | `elf_error` as a kind |
| `firmware` | `Firmware \| null` | What runs on the target. `null`: not connected yet |
| `updated` | `string \| null` | When something came last |
| `uptime_ms` | `number \| null` | Time since the boot of the target, at its last beat |
| `gaps` | `Gap[]` | Times without a connection, the oldest first, the newest 100 at most |

### `Firmware`

| Field | Type | Meaning |
|---|---|---|
| `fw` | `string` | Version of the firmware |
| `board` | `string` | Board |
| `zephyr` | `string` | Version of Zephyr |
| `can_trace` | `boolean` | Whether the firmware can record a trace |

### `Gap`

| Field | Type | Meaning |
|---|---|---|
| `start` | `string` | When the last data before it came |
| `end` | `string \| null` | When the connection came back. `null`: not yet |
| `restarted` | `boolean \| null` | Whether the target has started again meanwhile. `null`: not known yet |

### `Boot`

| Field | Type | Meaning |
|---|---|---|
| `time` | `string` | When the boot report came |
| `fw` | `string` | Version of the firmware |
| `board` | `string` | Board |
| `zephyr` | `string` | Version of Zephyr |
| `lost` | `number` | Steps that the firmware could not record |
| `main_ms` | `number \| null` | When `main()` was reached |
| `ready_ms` | `number \| null` | When the application called `zri_app_ready()` |
| `counted_from_step` | `number \| null` | The step that `main_ms` and `ready_ms` are counted from. The first step is 1 |
| `steps` | `Step[]` | The initialization steps, in the order in which they ran |
| `result` | `object \| null` | The [boot result](files.md#boot-result) that `zri boot --save` writes. `null`: there are no names from an ELF file |

### `Step`

| Field | Type | Meaning |
|---|---|---|
| `level` | `string` | Initialization level, such as `POST_KERNEL` |
| `function` | `string` | Name of the initialization function, or else its address |
| `device` | `string \| null` | Name of the device. `null`: not a device |
| `ms` | `number \| null` | How long it took. `null`: not measurable |
| `result` | `number` | What the function returned. 0 is success |

### `Threads`

| Field | Type | Meaning |
|---|---|---|
| `updated` | `string` | When these values came |
| `lost` | `number` | Threads that the firmware could not record |
| `threads` | `Thread[]` | The one that used the CPU most comes first |

### `Thread`

| Field | Type | Meaning |
|---|---|---|
| `id` | `string` | Address of the thread |
| `name` | `string` | Name of the thread, or else its address |
| `priority` | `number` | Priority in Zephyr |
| `cpu_percent` | `number \| null` | Share of the time since the look before that it ran, in percent. `null`: there is no look before yet |
| `stack_size` | `number` | Size of its stack |
| `stack_used` | `number \| null` | Most of the stack used since the boot |

### `Metrics`

| Field | Type | Meaning |
|---|---|---|
| `updated` | `string` | When these values came |
| `lost_slabs` | `number` | Memory slabs that the firmware could not record |
| `heaps_full` | `boolean` | The list of heaps of Zephyr is full, so that there may be more |
| `sources` | `Sources` | The metrics by their source |

### `Sources`

| Field | Type | Meaning |
|---|---|---|
| `cpu` | `Source<Load>` | Load of each CPU |
| `heap` | `Source<Memory>` | Heaps |
| `slab` | `Source<Memory>` | Memory slabs |
| `stats` | `Source<Group>` | Zephyr STATS |
| `net` | `Source<Group>` | Network statistics |

### `Source<Item>`

| Field | Type | Meaning |
|---|---|---|
| `collected` | `boolean` | Whether the firmware collects this source |
| `needs` | `string \| null` | The settings that turn it on. `null` when it is collected |
| `needs_reason?` | `Why` | `needs` as a kind, where it is more than the names of settings |
| `items` | `Item[]` | Empty when not collected |

### `Load`

| Field | Type | Meaning |
|---|---|---|
| `cpu` | `number` | Number of the CPU, from 0 |
| `percent` | `number \| null` | Load since the look before. `null`: there is no look before yet |

### `Memory`

| Field | Type | Meaning |
|---|---|---|
| `id` | `string` | Address of the heap or slab |
| `name` | `string` | Name of its variable, or else its address |
| `used` | `number \| null` | Used bytes |
| `free` | `number \| null` | Free bytes |
| `most_used` | `number \| null` | Most bytes used since the boot |
| `falling` | `Falling \| null` | Set when the free memory [keeps falling](../host.md#dashboard). `null`: it does not |

### `Falling`

| Field | Type | Meaning |
|---|---|---|
| `since` | `string` | When the fall began |
| `left_ms` | `number \| null` | Estimate of the time until the memory is used up. `null`: the fall has stopped, but the memory is nearly used up and has not come back |

### `Group`

| Field | Type | Meaning |
|---|---|---|
| `id` | `string` | Address of the STATS group, or number of the network interface |
| `name` | `string` | Name of the group or interface |
| `values` | `Counter[]` | Its counters |

### `Counter`

| Field | Type | Meaning |
|---|---|---|
| `name` | `string` | Name of the counter. Names that come twice are numbered, such as `reads (1)` |
| `value` | `number \| null` | Value of the counter |
| `change` | `number \| null` | How much it changed since the look before |

### `Trace`

| Field | Type | Meaning |
|---|---|---|
| `state` | `"none" \| "requested" \| "recording" \| "converting" \| "ready" \| "failed"` | `none`: nothing has been asked for, and only `cannot_start` follows. `ready`: get `/api/trace/file` |
| `cannot_start` | `string \| null` | Why no recording can be started now. `null`: one can |
| `cannot_start_reason?` | `Why` | `cannot_start` as a kind |
| `ms?` | `number` | Length that was asked for |
| `events?` | `number` | Events in the recording, from `ready` on. 0 before |
| `lost?` | `number` | Events that the firmware could not keep, from `converting` on. 0 before |
| `error?` | `string \| null` | Why the recording `failed` |
| `error_reason?` | `Why` | `error` as a kind |

### `Comparison`

| Field | Type | Meaning |
|---|---|---|
| `old` | `Origin` | Where `old` is from |
| `new` | `Origin` | Where `new` is from |
| `warnings` | `string[]` | Why the comparison may mislead |
| `warning_reasons` | `(Why \| null)[]` | The kind of each of the `warnings`, in the same order. `null`: it has no kind |
| `worse` | `boolean` | Something is slower, or ready is no longer reached |
| `no_longer_ready` | `boolean` | `old` reached ready, but `new` did not |
| `reached` | `TimeChange[]` | The times until `main()` and ready |
| `changed` | `TimeChange[]` | Steps whose time changed, the largest slowdown first |
| `not_comparable` | `TimeChange[]` | Steps whose time is not known in one of the two |
| `same_time` | `number` | Number of steps that took the same time |
| `added` | `Step[]` | Steps that only `new` has |
| `removed` | `Step[]` | Steps that only `old` has |
| `results` | `ResultChange[]` | Steps whose function returned something else |

### `Origin`

| Field | Type | Meaning |
|---|---|---|
| `time` | `string` | When it was measured |
| `fw` | `string` | Version of the firmware |
| `board` | `string` | Board |
| `zephyr` | `string` | Version of Zephyr |

### `TimeChange`

| Field | Type | Meaning |
|---|---|---|
| `name` | `string` | Step, or `main()` or ready |
| `old_ms` | `number \| null` | Time in `old` |
| `new_ms` | `number \| null` | Time in `new` |
| `increase_ms` | `number \| null` | `new_ms` - `old_ms` |
| `slower` | `boolean` | It grew by more than both limits |

### `ResultChange`

| Field | Type | Meaning |
|---|---|---|
| `name` | `string` | Step |
| `old` | `number` | What the function returned in `old` |
| `new` | `number` | What it returned in `new` |

### `UsageComparison`

| Field | Type | Meaning |
|---|---|---|
| `old` | `UsageOrigin` | Where `old` is from |
| `new` | `UsageOrigin` | Where `new` is from |
| `warnings` | `string[]` | Why the comparison may mislead |
| `warning_reasons` | `(Why \| null)[]` | The kind of each of the `warnings`, in the same order. `null`: it has no kind |
| `worse` | `boolean` | Something uses more than the limits allow |
| `lacking` | `string[]` | `threads` or `heaps`: only `old` has them, so that nothing can be said about them |
| `cpu` | `UsageChange[]` | CPU use of each thread and of all together, in percent |
| `stacks` | `UsageChange[]` | Most of each stack used, in bytes |
| `heaps` | `UsageChange[]` | Most of each heap used, in bytes |
| `stack_sizes` | `UsageChange[]` | Stacks whose size changed |
| `added` | `string[]` | Threads and heaps that only `new` has, such as `thread work` |
| `removed` | `string[]` | Threads and heaps that only `old` has |

### `UsageOrigin`

| Field | Type | Meaning |
|---|---|---|
| `time` | `string` | When the measurement ended |
| `fw` | `string` | Version of the firmware |
| `board` | `string` | Board |
| `zephyr` | `string` | Version of Zephyr |
| `start_ms` | `number` | Uptime when the measurement began |
| `end_ms` | `number` | Uptime when it ended |

### `UsageChange`

| Field | Type | Meaning |
|---|---|---|
| `name` | `string` | Thread or heap |
| `old` | `number \| null` | Use in `old` |
| `new` | `number \| null` | Use in `new` |
| `increase` | `number \| null` | `new` - `old` |
| `worse` | `boolean` | It grew by more than the limits allow |

### `Kept`

| Field | Type | Meaning |
|---|---|---|
| `file` | `string` | The [file of the history](files.md#history) |
| `size_bytes` | `number` | Size in use |
| `limit_bytes` | `number` | Limit of `--history-limit` |
| `error` | `string \| null` | Why nothing can be saved now |
| `error_reason?` | `Why` | `error` as a kind. An error of SQLite has none |
| `runs` | `PastRun[]` | The latest first |

### `PastRun`

| Field | Type | Meaning |
|---|---|---|
| `run` | `number` | Number of the run |
| `address` | `string` | Target, as `host:port` |
| `fw` | `string` | Version of the firmware |
| `board` | `string` | Board |
| `zephyr` | `string` | Version of Zephyr |
| `start` | `string` | Time of its first look |
| `end` | `string` | Time of its last look |
| `goes_on` | `boolean` | Whether `zri serve` still adds to it |

### `PastRunDetails`

| Field | Type | Meaning |
|---|---|---|
| `run` | `number` | Number of the run |
| `address` | `string` | Target, as `host:port` |
| `fw` | `string` | Version of the firmware |
| `board` | `string` | Board |
| `zephyr` | `string` | Version of Zephyr |
| `start` | `string` | Time of its first look |
| `end` | `string` | Time of its last look |
| `goes_on` | `boolean` | Whether `zri serve` still adds to it |
| `interval_ms` | `number \| null` | Usual time between two looks: the median of the last ones. `null`: not enough looks to tell |
| `gaps` | `PastGap[]` | Times without data, the oldest first |
| `values` | `PastValue[]` | What was saved |

### `PastGap`

| Field | Type | Meaning |
|---|---|---|
| `start` | `string` | Time of the last look before it |
| `end` | `string` | Time of the first look after it |
| `reason` | `string` | [Why the looks are missing](files.md#why-looks-are-missing) |

### `PastValue`

| Field | Type | Meaning |
|---|---|---|
| `source` | `"threads" \| "cpu" \| "heap" \| "slab" \| "stats" \| "net"` | What it is from |
| `id` | `string` | Which one. See [names of values](files.md#names-of-values) |
| `name` | `string` | Its name |
| `field` | `string` | Which number of it |

### `PastFalls`

| Field | Type | Meaning |
|---|---|---|
| `falls` | `PastFall[]` | The one that began first comes first |

### `PastFall`

| Field | Type | Meaning |
|---|---|---|
| `source` | `"heap" \| "slab"` | Kind of memory |
| `id` | `string` | Address of the heap or slab |
| `name` | `string` | Name of its variable, or else its address |
| `since` | `string` | When the fall began |
| `until` | `string` | The last look with a warning |
| `goes_on` | `boolean` | The warning stayed until the last look of the run |
| `free` | `number` | Free bytes at `until` |

### `PastPoints`

| Field | Type | Meaning |
|---|---|---|
| `points` | `PastPoint[]` | In the order of their time |

### `PastPoint`

| Field | Type | Meaning |
|---|---|---|
| `time_ms` | `number` | Time of the first value of the part, in ms since 1970 |
| `average` | `number` | Average of the values of the part |
| `low` | `number` | Smallest value |
| `high` | `number` | Largest value |
| `starts_segment` | `boolean` | Data is missing before this point or in its part. Do not draw a line from the point before |

### `Refusal`

What comes instead of the answer, with a status of [Errors](#errors).

| Field | Type | Meaning |
|---|---|---|
| `error` | `string` | Why, in English |
| `error_reason?` | `Why` | `error` as a kind |

### `Why`

| Field | Type | Meaning |
|---|---|---|
| `kind` | `string` | One of the [reasons](#reasons) |
| `values` | `Record<string, string \| number>` | The values in the sentence, by their names |

## Errors

A refused request gets the status, and a [`Refusal`](#refusal). The connection is then closed. `error` is for people and can change. To tell errors apart in a program, use the status and `error_reason.kind`.

In the table, `*` means every request, and `none` that there is no `error_reason`. `<…>` stands for a part that differs.

| Status | `error_reason.kind` | Requests | `error` | When |
|---|---|---|---|---|
| `400` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request is not JSON` | The body cannot be read as JSON |
| `400` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `expected a JSON object` | The body is another JSON value |
| `400` | `host_invalid` | `POST /api/target` | `host must be a name or an IPv4 address, without the port` | `host` is wrong or missing |
| `400` | `port_invalid` | `POST /api/target` | `port must be a whole number from 1 to 65535` | `port` is wrong |
| `400` | `none` | `POST /api/trace` | `ms must be a whole number from 1 to 600000` | `ms` is wrong or missing |
| `400` | `limit_invalid` | `POST /api/compare`, `POST /api/compare-usage` | `<key> must be a number of at least 0` | A limit is wrong |
| `400` | `result_format`, `result_time_format`, `result_time_zone`, `result_not_object`, `result_damaged`, `result_wrong_command` | `POST /api/compare`, `POST /api/compare-usage` | `<old or new>: <why>` | `old` or `new` is not a result that this request can compare |
| `400` | `none` | `GET /api/history/points` | `<name> is missing` | `source`, `id`, `name`, or `field` is missing |
| `400` | `none` | `GET /api/history/points` | `show must be value or change` | `show` is wrong |
| `400` | `none` | `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `<key> must be a whole number` | A number is wrong or missing |
| `400` | `none` | `GET /api/history/points` | `from_ms must be before to_ms, and points from 1 to 5000` | `from_ms` is after `to_ms`, or `points` is out of range |
| `400` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the length of the request must not be negative` | `Content-Length` is negative. The body is not read |
| `403` | `none` | `*` | `the request is for another host` | Wrong `Host` |
| `403` | `none` | `*` | `the request comes from another web site` | Wrong `Origin` |
| `404` | `none` | `GET <other>`, `POST <other>` | `there is no <method> <path>` | There is no such path, or not for this method |
| `404` | `none` | `GET /` | `this copy of the Host has no dashboard. Build it as web/README.md says. The API works without it.` | The dashboard has not been built |
| `404` | `lacks_option` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics`, `POST /api/trace` | `the firmware does not report this. Build it with <option>.` | The firmware lacks this function |
| `404` | `no_finished_trace` | `GET /api/trace/file` | `there is no finished trace` | `state` is not `ready` |
| `404` | `no_history` | `GET /api/history`, `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `zri serve runs with --no-history` | There is no history |
| `404` | `no_such_run` | `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `there is no such run. It may have been deleted for newer ones` | There is no run with this number |
| `409` | `no_target_chosen`, `not_connected`, `trace_needs_zephyr`, `trace_unfinished`, `zephyr_version` | `POST /api/trace` | `<why>` | No recording can be started now |
| `411` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request must tell its length` | No `Content-Length` |
| `413` | `request_too_large` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request is larger than 16777216 bytes` | The body is too large |
| `415` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request must be application/json` | Another `Content-Type` |
| `500` | `history_unreadable` | `GET /api/history`, `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `cannot read the history in <file>: <detail>` | The file of the history cannot be read |
| `503` | `no_target_chosen` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics` | `no target has been chosen` | Choose one with `POST /api/target` |
| `503` | `not_sent_yet` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics` | `the Target has not sent this yet` | Ask again later |
| `503` | `connection_refused`, `no_address`, `no_answer`, `target_silent`, `target_closed`, `unsupported_protocol`, `bad_message`, `none` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics` | `<why>` | Nothing has come yet, and there is no connection. An error of the operating system has no kind |

## Reasons

Some texts come with a kind, so that a program can tell them apart, or say them in another language: `error_reason`, `elf_error_reason`, `cannot_start_reason`, `needs_reason`, and `warning_reasons`. Each is a [`Why`](#why). A text without a kind has no such field. A reason about one of the two results of a comparison also has `side` in its `values`: `old` or `new`.

In the table, "Connection" stands for the `error` of [`Target`](#target), for status 503, and for the `error` of [`Trace`](#trace) when the connection ends before the recording has arrived.

| `kind` | `values` | Where |
|---|---|---|
| `connection_refused` | `host`, `port`, `detail` | Connection |
| `no_address` | `host`, `detail` | Connection |
| `no_answer` | `host`, `detail` | Connection |
| `target_silent` | `seconds` | Connection |
| `target_closed` | - | Connection |
| `unsupported_protocol` | `got`, `supported` | Connection |
| `bad_message` | `detail` | Connection |
| `elf_other_build` | - | `elf_error` |
| `elf_no_functions` | - | `elf_error` |
| `elf_no_variables` | - | `elf_error` |
| `elf_not_elf` | - | `elf_error` |
| `elf_unsupported_layout` | - | `elf_error` |
| `elf_damaged` | - | `elf_error` |
| `elf_not_linked` | - | `elf_error` |
| `trace_needs_zephyr` | - | `cannot_start`, status 409 |
| `not_connected` | - | `cannot_start`, status 409 |
| `trace_unfinished` | - | `cannot_start`, status 409 |
| `another_target_chosen` | - | `error` of `Trace` |
| `zephyr_version` | `expected`, `root`, `version` | `cannot_start`, status 409 |
| `trace_not_decoded` | `path`, `detail` | `error` of `Trace` |
| `trace_partly_decoded` | `decoded`, `size` | `error` of `Trace` |
| `trace_not_converted` | `detail` | `error` of `Trace` |
| `no_finished_trace` | - | Status 404 |
| `lacks_option` | `option` | Status 404, `cannot_start` |
| `no_target_chosen` | - | Status 409 and 503 |
| `not_sent_yet` | - | Status 503 |
| `host_invalid` | - | Status 400 |
| `port_invalid` | - | Status 400 |
| `request_too_large` | `bytes` | Status 413 |
| `limit_invalid` | `key` | Status 400 |
| `result_not_json` | - | A result file that is not JSON. This API does not send it: the body is read first |
| `result_format` | `version`, `supported` | Status 400 |
| `result_time_format` | `time` | Status 400 |
| `result_time_zone` | `time` | Status 400 |
| `result_not_object` | `got` | Status 400 |
| `result_damaged` | `detail` | Status 400 |
| `result_wrong_command` | `command` | Status 400 |
| `no_history` | - | Status 404 |
| `history_unreadable` | `file`, `detail` | Status 500 |
| `no_such_run` | - | Status 404 |
| `boards_differ` | `old`, `new` | `warnings` |
| `steps_lost` | `title`, `count` | `warnings` |
| `origins_differ` | `old_step`, `old_name`, `new_step`, `new_name` | `warnings` |
| `periods_differ` | `old_seconds`, `old_start`, `new_seconds`, `new_start` | `warnings` |
| `threads_lost` | `title`, `count` | `warnings` |
| `heaps_lacking` | `title` | `warnings` |
| `needs_cpu` | - | `needs` |
| `needs_heap` | - | `needs` |
| `needs_net` | - | `needs` |

`detail` is a text of the operating system or of a library, in English.
