# Protocol between the host and the firmware

[日本語](../ja/interfaces/protocol.md) | [Interfaces](README.md)

What the agent in the firmware (the target) and `zri` on the computer (the host) send to each other. It is enough to write a host of your own, or to see why a connection fails. This describes protocol version **7**, the `proto` of [`hello`](#hello).

To connect the two, see [Board side](../board.md#connect-it-to-the-network) and [Host side](../host.md).

## Connection

- TCP over IPv4. The target listens, and the host connects. The default port is 4243 ([`CONFIG_ZRI_AGENT_TCP_PORT`](target.md#agent)).
- **There is no authentication and no encryption.** Everybody who can reach the port can read the reports and start recordings. Use it only in development builds, on a network that you trust.
- The target serves one host at a time. Another host waits for its turn, and receives nothing until then.
- The target sends [`hello`](#hello) as soon as it has accepted the connection. The host does not send anything to begin.
- Either side ends the connection by closing it. The target then waits for the next one. `zri` closes with a TCP reset, because the TCP of Zephyr v4.5.1 otherwise may keep the connection for about 20 seconds, and it has only a few.
- `zri` gives up when it cannot connect, or hears nothing, for 10 seconds (`--timeout`).

## Format

- From the target, each message is one JSON object on one line, in UTF-8. The line ends with a line feed (`\n`) and, with it, is at most 4096 bytes long.
- The `type` field names the message. All other fields of a message are always there. Some can be `null`.
- The host ignores fields that it does not know.
- The only data that is not JSON follows the [`trace`](#trace) message.
- The only thing that the host sends is a [trace request](#trace-request), which is not JSON either.

## Messages

| Message | Direction | When | Followed by | Not sent when |
|---|---|---|---|---|
| [`hello`](#hello) | target → host | Once, first | - | - |
| [`boot`](#boot) | target → host | Once, after `hello` | `records` messages of `init` | `CONFIG_ZRI_BOOT` is off |
| [`init`](#init) | target → host | After `boot` | - | `CONFIG_ZRI_BOOT` is off |
| [`threads`](#threads) | target → host | Before the first beat, and after each beat | `records` messages of `thread` | `CONFIG_ZRI_THREADS` is off |
| [`thread`](#thread) | target → host | After `threads` | - | `CONFIG_ZRI_THREADS` is off |
| [`metrics`](#metrics) | target → host | As `threads`, and after it | `records` messages of `metric` | `CONFIG_ZRI_METRICS` is off |
| [`metric`](#metric) | target → host | After `metrics` | - | `CONFIG_ZRI_METRICS` is off |
| [`beat`](#beat) | target → host | At an interval | - | A trace is being recorded |
| [`trace`](#trace) | target → host | When a recording has ended | `bytes` bytes of data | `CONFIG_ZRI_TRACE` is off |
| [`trace` request](#trace-request) | host → target | When the host wants a recording | - | - |

## Order

1. `hello`
2. `boot` and its `init` messages
3. `threads` and its `thread` messages, then `metrics` and its `metric` messages
4. Again and again: `beat`, then what step 3 lists

A part that the firmware does not have is left out. Before the first beat, and between two beats, the host can ask for a trace. The target reads the request after it has sent what it is sending. It then records, and is silent. After the recording, it sends `trace` and the data, then a `beat` at once, and goes on with step 4. When another [request](#trace-request) has arrived during the recording, it records again before that `beat`.

`zri` treats a message that comes out of order as an error. After the records that a message announces, it accepts only these:

| After | What may come next |
|---|---|
| `hello` | `boot`, `threads`, `metrics`, `beat`, `trace` |
| `boot` | `threads`, `metrics`, `beat`, `trace` |
| `threads` | `metrics`, `beat`, `trace` |
| `metrics` | `beat`, `trace` |
| `beat` | `threads`, `metrics`, `beat`, `trace` |
| `trace` | `beat`, `trace` |

The interval between beats is [`CONFIG_ZRI_AGENT_BEAT_INTERVAL_MS`](target.md#agent), 1000 ms by default. It is counted from when the target has sent the previous beat and what follows it, so beats are a little further apart than the setting.

## Fields

**Type** is the type in JSON. `string[]` is a list of strings. A `?` means that the value can be `null`. An integer has no fraction and no exponent. **Range or values** is what `zri` accepts; `-` means that it does not check more than the type. `zri` also rejects a string that has characters that cannot be printed.

### hello

```json
{"type": "hello", "proto": 7, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1", "trace_buffer": 16384, "build": "24f544cc8e0c8f11fec2f0be214f471bcadd6535"}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `proto` | `integer` | `7` | Version of this protocol |
| `fw` | `string` | - | Version of the firmware, from the `VERSION` file of the application. `unversioned` without the file |
| `board` | `string` | - | Board that the firmware was built for |
| `zephyr` | `string` | - | Version of Zephyr that the firmware was built with |
| `trace_buffer` | `integer?` | `1–2^26` | Size of the trace buffer in bytes. `null`: the firmware cannot record a trace |
| `build` | `string` | 40 hex digits, lower case | Build ID that the linker gave to the firmware. It tells whether an ELF file is that of the running firmware |

### boot

What the firmware recorded while it booted. Times are cycles of a counter since the boot; `hz` of them are one second.

```json
{"type": "boot", "hz": 12000000, "records": 13, "lost": 0, "main": 339419, "ready": null}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `hz` | `integer` | `1–2^32-1` | Cycles in one second |
| `records` | `integer` | `0–2^32-1` | Number of `init` messages that follow |
| `lost` | `integer` | `0–2^32-1` | Initialization steps that did not fit into [`CONFIG_ZRI_BOOT_RECORDS`](target.md#boot-recorder) |
| `main` | `integer?` | `0–2^64-1` | When `main()` started. `null`: not reached yet, or the time cannot be trusted |
| `ready` | `integer?` | `0–2^64-1` | When [`zri_app_ready()`](target.md#zri_app_ready) was called. `null`: not called yet, or the time cannot be trusted |

### init

One initialization step. The steps come in the order in which they ran.

```json
{"type": "init", "level": "PRE_KERNEL_1", "fn": 8373, "dev": "uart@4000c000", "start": null, "end": null, "result": 0}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `level` | `string` | One of the levels below | Initialization level of Zephyr |
| `fn` | `integer` | `0–2^64-1` | Address of the initialization function |
| `dev` | `string?` | - | Name of the device, cut after 48 bytes, with [some bytes replaced](#names). `null`: the step is not that of a device |
| `start` | `integer?` | `0–2^64-1` | When the step started. `null`: the time cannot be trusted |
| `end` | `integer?` | `0–2^64-1` | When it ended. `null` exactly when `start` is `null` |
| `result` | `integer` | `-2^31–2^31-1` | What the function returned |

The levels are `EARLY`, `PRE_KERNEL_1`, `PRE_KERNEL_2`, `POST_KERNEL`, `APPLICATION`, and `SMP`.

The times count on past 32 bits. Firmware that was built before this was so sends a 32-bit counter, which starts again from 0. So when `end` is smaller than `start`, `zri` adds 2^32.

### threads

One look at all threads.

```json
{"type": "threads", "cycles": 200944347, "records": 9, "lost": 0}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `cycles` | `integer` | `0–2^64-1` | CPU cycles that all threads together have used, idle threads included |
| `records` | `integer` | `0–2^32-1` | Number of `thread` messages that follow |
| `lost` | `integer` | `0–2^32-1` | Threads beyond [`CONFIG_ZRI_THREADS_MAX`](target.md#thread-monitor) |

### thread

```json
{"type": "thread", "id": 1218700, "name": "main", "prio": 0, "cycles": 623925, "stack": 1024, "used": 684}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `id` | `integer` | `0–2^64-1` | Address of the thread |
| `name` | `string?` | - | Name of the thread. `null`: it has none |
| `prio` | `integer` | `-2^31–2^31-1` | Zephyr priority |
| `cycles` | `integer` | `0–2^64-1` | CPU cycles that the thread has used |
| `stack` | `integer` | `1–2^32-1` | Size of its stack in bytes |
| `used` | `integer?` | `0–stack` | Most bytes of the stack that have been used. `null`: it cannot be measured |

The CPU cycles add up from the boot. The load of a thread is the difference of its `cycles` between two looks, divided by that of the `cycles` of `threads`.

### metrics

One look at the metrics that Zephyr collects.

```json
{"type": "metrics", "sources": ["heap", "cpu", "stats"], "records": 3, "lost": 0, "heaps_full": false}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `sources` | `string[]` | Sources of the table below | What the firmware collects. A source that is here without a `metric` message has nothing to report |
| `records` | `integer` | `0–2^32-1` | Number of `metric` messages that follow |
| `lost` | `integer` | `0–2^32-1` | Memory slabs beyond [`CONFIG_ZRI_METRICS_SLABS_MAX`](target.md#metrics) |
| `heaps_full` | `boolean` | - | Zephyr's list of heaps (`CONFIG_SYS_HEAP_ARRAY_SIZE`) is full, so there may be more heaps. `false` without the source `heap` |

### metric

The values of one item, such as one heap.

```json
{"type": "metric", "source": "heap", "id": 1218700, "name": null, "values": {"free": 3816, "allocated": 200, "max": 512}}
{"type": "metric", "source": "stats", "id": 1220044, "name": "sensor", "values": {"reads": 42, "errors": 0}}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `source` | `string` | Sources of the table below | What kind of item this is |
| `id` | `integer` | `0–2^64-1` | Which item. See the table below |
| `name` | `string?` | - | Name of a STATS group or of a network interface. `null` for the others |
| `values` | `object` | Each value: `0–2^64-1` or `null` | The values by their names. `null`: not measured. A name can appear more than once |

A message holds at most 16 values of a STATS group. A group with more values takes several messages with the same `source` and `id`. A network interface always takes two messages, and one of them can have no values.

| `source` | `id` | Value names |
|---|---|---|
| `heap` | Address of the heap | `free`, `allocated`, `max` |
| `slab` | Address of the slab | `free`, `allocated`, `max` |
| `cpu` | Number of the CPU | `total`, `busy` |
| `stats` | Address of the group | The names that the application or the driver registered |
| `net` | Index of the interface | `bytes_sent`, `bytes_received`, `processing_errors`, `ip_header_errors`, `ip_length_high_errors`, `ip_length_low_errors`, `ip_fragment_errors`, `ip_checksum_errors`, `ip_protocol_errors`, `ipv4_sent`, `ipv4_received`, `ipv4_dropped`, `ipv6_sent`, `ipv6_received`, `ipv6_dropped`, `icmp_sent`, `icmp_received`, `icmp_dropped`, `udp_sent`, `udp_received`, `udp_dropped`, `udp_checksum_errors`, `tcp_bytes_sent`, `tcp_bytes_received`, `tcp_segments_sent`, `tcp_segments_received`, `tcp_segments_sent_again`, `tcp_segments_dropped`, `tcp_checksum_errors`, `tcp_connections_dropped` |

- `heap` and `slab`: `free`, `allocated`, and `max` (the most that was allocated) are bytes. `max` of a slab is `null` without `CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION`.
- `cpu`: `total` is all cycles of the CPU, and `busy` those that were not idle, both from the boot.
- `stats`: the values are what the group holds. Without `CONFIG_STATS_NAMES`, the names are `s0`, `s1`, and so on.
- `net`: the counters of Zephyr from the boot. The values of IPv4, IPv6, ICMP, UDP, and TCP are there only when the firmware collects them.

### beat

```json
{"type": "beat", "seq": 1, "uptime_ms": 1000}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `seq` | `integer` | - | 1 for the first beat of a connection, then one more each time |
| `uptime_ms` | `integer` | `0–2^64-1` | Milliseconds since the firmware booted |

### trace

A recording that the host asked for.

```json
{"type": "trace", "bytes": 16370, "lost": 538, "address": 20}
```

| Field | Type | Range or values | What it is |
|---|---|---|---|
| `bytes` | `integer` | `0–2^32-1` | Bytes of data that follow the line feed of this message. `zri` rejects more than `trace_buffer` |
| `lost` | `integer` | `0–2^32-1` | Events that were dropped after the buffer was full |
| `address` | `integer` | `1–255` | Bytes that a network address takes in the events |

The data is the CTF stream of Zephyr's tracing, sent as it is. The `metadata` file of the CTF format in the source tree of the same Zephyr version describes it, but its length of a network address has to be changed to `address`.

## Trace request

To record, the host sends one line with the time in milliseconds, from 1 to 600000:

```text
trace 1000
```

- The line is `trace`, one space, digits, and a line feed. A carriage return, a sign, or another space makes it invalid.
- With the line feed, the line is at most 32 bytes long.
- The target ignores a line that is not a valid request, without an answer. Firmware without `CONFIG_ZRI_TRACE` ignores every request.
- Before it records, the target waits up to 1 second until the host has confirmed the earlier messages. Then it records, also when a confirmation is still missing: if that arrives during the recording, the recording can include its reception. While it records, it sends nothing, so the host has to wait for the recording time and its usual limit.
- The target remembers a request that arrives during a recording and records again, so that a second `trace` message follows the first without a `beat`. A host can use this, but `zri` does not: it sends the next request only after the recording of the one before has ended. `zri serve` treats a `trace` that it did not ask for as an error.
- When the host closes the connection during a recording, the target stops it. When the host had sent another request before, the target notices only after the recording time.

## A version that does not match

The host reads `proto` of `hello` before anything else. When it is not the version that the host knows, the host reports both versions and reads no further. A command of `zri` exits with 1. `zri serve` shows the error and tries again. The firmware does not check the version of the host.

So the firmware and the host need the same `proto`. They can be of different releases when the `proto` is the same. A change that is not compatible raises it.

## What the host treats as an error

`zri` ends the connection when a line is too long or is not JSON, when a message is out of order, has an unknown `type`, or lacks a field, and when a value has the wrong type or is out of range.

## Names

In the names of devices (`dev`), threads, STATS groups, values, and network interfaces, the target replaces `"`, `\`, and every byte that is not printable ASCII with `?`. The names of devices are cut after 48 bytes, those of STATS groups, values, and interfaces after 64 characters, those of threads at `CONFIG_THREAD_MAX_NAME_LEN` minus 1. Firmware that was built before the names of devices were replaced sends them as they are.

## Limits

| Limit | Value |
|---|---|
| Default TCP port | 4243 |
| Longest line from the target, with the line feed, in bytes | 4096 |
| Longest request line, with the line feed, in bytes | 32 |
| Longest recording in milliseconds | 600000 |
