# Firmware interface: C functions and settings

[日本語](../ja/interfaces/target.md) | [Interfaces](README.md)

What an application and its build can use of the module in `target/`: the C functions in the headers of `target/include/zri/`, and the Kconfig settings that begin with `CONFIG_ZRI_`. Everything in `target/src/` is internal and may change at any time.

To add the module to an application, see [Board side](../board.md#add-it-to-your-application).

## C functions

The module has these functions, and no public macros.

| Function | Header |
|---|---|
| `zri_app_ready` | `zri/boot.h` |

### zri_app_ready

```c
#include <zri/boot.h>

void zri_app_ready(void);
```

Tells the boot recorder that the application can be used now. The time until this call is shown as `ready`.

- Call it from a thread. It has no arguments and returns nothing.
- Only the first call counts. Later calls do nothing.
- Without `CONFIG_ZRI_BOOT`, it is an empty inline function, so the call can stay in the code.
- It does not need the agent, but only the agent sends the time to the host.
- The header exists only in a build that has the module. It can be included from C++.

## Settings

Set them in `prj.conf`, or with `-D` in the build command, such as `-DCONFIG_ZRI_THREADS_MAX=64`.

- **Default** is the value when nothing sets it. A snippet, such as `-S zri`, or `CONFIG_ZRI_ALL` can turn a setting on.
- **Needs** says what has to be set for the setting to exist or to stay on. When that is missing, Kconfig leaves the setting off and warns when you have set it.

### Agent

The agent is one thread that waits for the host and sends the reports. There is no authentication and no encryption: everybody who can reach the port can read the reports and start recordings. Enable it only in development builds, on a network that you trust.

| Setting | Type | Default | Range | Needs | What it does |
|---|---|---|---|---|---|
| `CONFIG_ZRI_AGENT` | bool | `n` | - | `CONFIG_NET_SOCKETS`, `CONFIG_NET_IPV4`, `CONFIG_NET_TCP` | Builds the agent into the firmware. The linker must know `--build-id`, as GNU ld and LLD do. The `VERSION` file of the application gives the firmware version |
| `CONFIG_ZRI_AGENT_TCP_PORT` | int | `4243` | 1–65535 | `CONFIG_ZRI_AGENT` | TCP port that the agent listens on, over IPv4. It serves one host at a time. On `qemu_x86`, the port that QEMU forwards, in `CONFIG_NET_QEMU_USER_EXTRA_ARGS`, has to change too |
| `CONFIG_ZRI_AGENT_BEAT_INTERVAL_MS` | int | `1000` | 1–3600000 | `CONFIG_ZRI_AGENT` | Milliseconds between beats. Threads and metrics are sent after each beat. The host gives up when it hears nothing for 10 seconds, so for longer intervals, raise its limit with `--timeout` |
| `CONFIG_ZRI_AGENT_STACK_SIZE` | int | `2560 if RISCV && !64BIT; 2304 if X86 && !X86_64 && ZRI_TRACE; 2048` | - | `CONFIG_ZRI_AGENT` | Stack size of the agent thread in bytes. The default is 2560 on 32-bit RISC-V, 2304 on 32-bit x86 with `CONFIG_ZRI_TRACE`, and 2048 elsewhere. That is 512 and 256 bytes more RAM than 2048 |
| `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE` | bool | `n` | - | `CONFIG_ZRI_AGENT` | Lets you choose the priority of the agent thread. Without it, the agent has the lowest priority of an application, to disturb it least. Then a thread that never pauses keeps the agent from running, and the host shows nothing |
| `CONFIG_ZRI_AGENT_PRIORITY` | int | `0` | - | `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE` | Zephyr thread priority of the agent thread. A lower number is a higher priority |

### Everything at once

| Setting | Type | Default | Range | Needs | What it does |
|---|---|---|---|---|---|
| `CONFIG_ZRI_ALL` | bool | `n` | - | `CONFIG_ZRI_AGENT` | Turns on every report except the trace: `CONFIG_ZRI_BOOT`, `CONFIG_ZRI_THREADS`, `CONFIG_ZRI_METRICS`, and Zephyr's settings for the metrics. What the board cannot do stays off, and so does what the application turns off. The default of `CONFIG_SYS_HEAP_ARRAY_SIZE` becomes 8. `CONFIG_ZRI_BOOT` also needs Zephyr's tracing, which this setting does not turn on |

The snippet `-S zri` sets `CONFIG_ZRI_AGENT`, `CONFIG_ZRI_ALL`, the network settings that the agent needs, Zephyr's tracing in the CTF format, and `CONFIG_ZRI_TRACE`. It is read after the `prj.conf` of the application, and wins over it.

### Boot recorder

| Setting | Type | Default | Range | Needs | What it does |
|---|---|---|---|---|---|
| `CONFIG_ZRI_BOOT` | bool | `n` | - | `CONFIG_TRACING_USER` or `CONFIG_TRACING_CTF`, and no `CONFIG_BOOTARGS` | Records the time and the result of each initialization step, the time when `main()` starts, and the time of [`zri_app_ready()`](#zri_app_ready). The linker must know `--wrap`, as GNU ld and LLD do |
| `CONFIG_ZRI_BOOT_RECORDS` | int | `64` | 1–1024 | `CONFIG_ZRI_BOOT` | Number of initialization steps to record. The steps after these are only counted. On a 32-bit target, each record takes 32 bytes of RAM |

### Thread monitor

| Setting | Type | Default | Range | Needs | What it does |
|---|---|---|---|---|---|
| `CONFIG_ZRI_THREADS` | bool | `n` | - | Not `native_sim` or another `CONFIG_ARCH_POSIX` board | Reports the priority, the CPU time, and the stack use of each thread while the host is connected. Turns on `CONFIG_INIT_STACKS`, `CONFIG_THREAD_MONITOR`, `CONFIG_THREAD_STACK_INFO`, `CONFIG_THREAD_RUNTIME_STATS`, and, unless you turn it off, `CONFIG_THREAD_NAME`. On a 32-bit target, each thread takes up to 80 more bytes of RAM |
| `CONFIG_ZRI_THREADS_MAX` | int | `32` | 1–1024 | `CONFIG_ZRI_THREADS` | Number of threads to report. The threads after these are only counted. On a 32-bit target, each takes 24 bytes of RAM and `CONFIG_THREAD_MAX_NAME_LEN` more |

When a thread ends while the kernel's list of threads is being read, and its memory is used again at once, reading the list may never end. Beware of this when the application keeps creating and ending threads.

### Metrics

The module reports what Zephyr itself collects. It does not turn on Zephyr's collection: each kind appears once what it needs is set.

| Setting | Type | Default | Range | Needs | What it does |
|---|---|---|---|---|---|
| `CONFIG_ZRI_METRICS` | bool | `n` | - | - | Reports the metrics of Zephyr while the host is connected |
| `CONFIG_ZRI_METRICS_HEAP` | bool | `y` | - | `CONFIG_ZRI_METRICS`, `CONFIG_SYS_HEAP_RUNTIME_STATS`, and `CONFIG_SYS_HEAP_ARRAY_SIZE` above 0 | Use of the heaps. Only the first `CONFIG_SYS_HEAP_ARRAY_SIZE` heaps are known. Turn it off when the application takes the memory of a heap away again: Zephyr would still list that heap |
| `CONFIG_ZRI_METRICS_SLAB` | bool | `y` | - | `CONFIG_ZRI_METRICS`, `CONFIG_OBJ_CORE_MEM_SLAB` (on with `CONFIG_OBJ_CORE`) | Use of the memory slabs. The largest use is known only with `CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION` |
| `CONFIG_ZRI_METRICS_SLABS_MAX` | int | `32` | 1–1024 | `CONFIG_ZRI_METRICS_SLAB` | Number of memory slabs to report. The slabs after these are only counted. On a 32-bit target, each takes 16 bytes of RAM |
| `CONFIG_ZRI_METRICS_CPU` | bool | `y` | - | `CONFIG_ZRI_METRICS`, `CONFIG_SCHED_THREAD_USAGE_ALL` (on with `CONFIG_THREAD_RUNTIME_STATS`), and not `native_sim` or another `CONFIG_ARCH_POSIX` board | Load of each CPU |
| `CONFIG_ZRI_METRICS_STATS` | bool | `y` | - | `CONFIG_ZRI_METRICS`, `CONFIG_STATS` | Statistics that the application and the drivers register with Zephyr. Without `CONFIG_STATS_NAMES`, the values are called `s0`, `s1`, and so on |
| `CONFIG_ZRI_METRICS_NET` | bool | `y` | - | `CONFIG_ZRI_METRICS`, `CONFIG_NET_STATISTICS_USER_API`, `CONFIG_NET_STATISTICS_PER_INTERFACE` | Network statistics of each interface. The connection of the agent itself is in them too |

### Trace recorder

The trace recorder is one of the outputs that Zephyr offers for its traces (the choice `TRACING_BACKEND_CHOICE`), so a build has either this one or another one.

| Setting | Type | Default | Range | Needs | What it does |
|---|---|---|---|---|---|
| `CONFIG_ZRI_TRACE` | bool | `n` | - | `CONFIG_TRACING_CTF`, `CONFIG_TRACING_CTF_TIMESTAMP`, `CONFIG_TRACING_SYNC`, and no `CONFIG_SMP` | Records what the kernel does in RAM when the host asks for it, and sends the record after the recording has ended. Turns on `CONFIG_TRACING_HANDLE_HOST_CMD`, so tracing starts disabled. The host needs the source tree of the Zephyr version of the firmware |
| `CONFIG_ZRI_TRACE_BUFFER_SIZE` | int | `16384` | 1024–67108864 | `CONFIG_ZRI_TRACE` | Size of the trace buffer in bytes. It takes this much RAM all the time. When it is full, the rest of the recording is only counted. A switch from one thread to another takes 68 bytes |

While recording, each thread needs more of its stack: on `qemu_x86`, up to 292 bytes more than in a build without the recorder. The module raises the defaults of [two stacks of Zephyr](#what-the-module-sets-in-zephyr-internal). Leave room in the stacks of the application.

## Leave a part out

Set it to `n`, such as `CONFIG_ZRI_THREADS=n`. A part that is left out is not compiled.

`CONFIG_ZRI_TRACE=n` is different, because it is one entry of a choice. In an application of your own that does not set `CONFIG_ZRI_TRACE=y`, there is nothing to do. But when the snippet or a `.conf` file sets `y`, a later `=n`, also in the build command, does not turn it off. Instead:

- Add `-DCONFIG_TRACING_USER=y` to the build command. The boot recorder stays. Zephyr then calls functions of yours for its events, which do nothing unless you write them, so no trace takes CPU time, a RAM buffer, or stack. The build shows a Kconfig warning that `ZRI_TRACE` was set to `y`, but that another choice was selected. It is expected, and you can ignore it.
- Or set `CONFIG_TRACING=n`. The boot recorder is then off too, because it needs Zephyr's tracing.

### Your own output for CTF traces

You can send Zephyr's CTF traces to another output for your own use, such as with `CONFIG_TRACING_BACKEND_RAM=y`. This does not turn tracing off: from the start of the firmware, Zephyr writes every trace, and each thread needs more of its stack. Enlarge the stacks of `idle` (`CONFIG_IDLE_STACK_SIZE`), of logging (`CONFIG_LOG_PROCESS_THREAD_STACK_SIZE`), and of the threads of your application. The agent may need more too (`CONFIG_ZRI_AGENT_STACK_SIZE`). The larger defaults of the module for `idle` and logging apply only with `CONFIG_ZRI_TRACE`. With stacks that are too small, the firmware may stop answering the host.

## What the module sets in Zephyr (internal)

These are not settings of the module, and there is nothing to choose here. The module changes defaults of Zephyr so that its parts work. They may change in any version. A value that the application sets wins, where Zephyr lets an application set it.

| Setting of Zephyr | When | What the module sets |
|---|---|---|
| `CONFIG_TRACING_BACKEND_NAME` | `CONFIG_ZRI_TRACE` | `zri_trace`, the name of the recorder. An application cannot set it |
| `CONFIG_SYS_HEAP_ARRAY_SIZE` | `CONFIG_ZRI_ALL` | Default 8 |
| `CONFIG_IDLE_STACK_SIZE` | `CONFIG_ZRI_TRACE` on 32-bit x86, without coverage | Default 640 |
| `CONFIG_LOG_PROCESS_THREAD_STACK_SIZE` | `CONFIG_ZRI_TRACE` on 32-bit x86 or RISC-V, without coverage, a file system or network log backend, disabled optimization, assertions, or spinlock validation | Default 1280 |

The module also gives the choice `TRACING_BACKEND_CHOICE` of Zephyr the defaults UART, USB, POSIX, and RAM, in this order, so that a build that chooses no output does not get the trace recorder.
