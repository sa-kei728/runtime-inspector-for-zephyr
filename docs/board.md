# Board side

[日本語](ja/board.md) | [Back to the README](../README.md)

What to do with the firmware, so that the [host side](host.md) can look at it. "Board" also means the simulators here.

You need Linux or WSL2 with Zephyr v4.5.1 and its SDK in `~/zephyrproject`. The [specification of the connection](features/F01-connection.md#作業手順) (Japanese) lists every command that sets this up on Ubuntu 24.04. Before you build, run this in each new terminal:

```sh
cd ~/zephyrproject && source .venv/bin/activate
```

`<repository>` stands for the folder of your clone of this repository.

## Run the demo

The demo in `target/app` has everything turned on, but does nearly nothing. The other [demos](demos.md) have a load and mistakes to find. Both simulators use port 4243, so run only one at a time.

**In QEMU**, which can show everything. Leave it with Ctrl+A, and then X:

```sh
west build -b qemu_x86 -d ~/zri-qemu <repository>/target/app
west build -d ~/zri-qemu -t run
```

**On `native_sim`**, which starts faster:

```sh
west build -b native_sim -d ~/zri-demo <repository>/target/app
~/zri-demo/zephyr/zephyr.exe
```

- Time does not advance there while normal code runs, so each boot step takes 0 ms and there is no CPU load.
- It cannot report threads, because they do not run on their Zephyr stacks there.
- Its network counters stay at 0, because it uses the sockets of Linux.
- Despite its name, `zephyr.exe` is a Linux executable (ELF). The `zephyr.elf` next to it is an intermediate file and cannot be run.

## Add it to your application

The agent is not an application of its own. It is a part that you build into yours, where it runs as one more thread. So you need the source of your firmware, and you flash it again. A board whose firmware you cannot build again cannot be looked at.

### Try it, without changing your application

Add two options to the build command that you use already:

```sh
west build -S zri -b <board> <application> -- -DEXTRA_ZEPHYR_MODULES=<repository>/target
```

This turns on every report that the board can give. `-S zri` names a [snippet](https://docs.zephyrproject.org/4.5.0/build/snippets/index.html), which is Zephyr's way to add settings to a build. Build without the two options, in a new folder or with `-p`, and nothing of the agent is left.

For example, this looks at a sample of Zephyr, in QEMU:

```sh
west build -S zri -b qemu_x86 -d ~/zri-try zephyr/samples/philosophers -- -DEXTRA_ZEPHYR_MODULES=<repository>/target
west build -d ~/zri-try -t run
```

- **The board needs a network and memory.** On `qemu_x86` and `native_sim`, the snippet sets up the network. On another board, your application must have a working IPv4 connection, or you add [its settings](#connect-it-to-the-network), in a file that you name with `-DEXTRA_CONF_FILE=<file>`. The network of Zephyr also needs a source of random numbers. See [what it costs](#what-it-costs) for the memory.
- **To leave something out,** set it to `n` in your `prj.conf`, such as `CONFIG_ZRI_THREADS=n`. For the trace, add `-DCONFIG_TRACING_USER=y` to the build command instead: [`=n` does not turn it off](interfaces/target.md#leave-a-part-out). The boot report stays. The Kconfig warning about `ZRI_TRACE` that the build then shows is expected.
- The snippet chooses the CTF format for Zephyr's tracing. If your application uses another one, such as SystemView, that one is off in this build.

### Tell it more

Both are optional, and both change your application:

- **A version.** Give your application a [`VERSION` file](https://docs.zephyrproject.org/4.5.0/build/version/index.html), such as [that of the demo](../target/app/VERSION). Without it, the firmware is shown as `unversioned`, and you cannot tell two builds apart in a comparison or in the history.
- **When your application can be used.** Call this from a thread at that moment. Without `CONFIG_ZRI_BOOT`, it does nothing. Without the module, the file does not exist, so call it only in builds that always have the module:

  ```c
  #include <zri/boot.h>

  zri_app_ready();
  ```

### Keep it in your application

1. Name the module in your `CMakeLists.txt`, before `find_package(Zephyr)`:

   ```cmake
   list(APPEND EXTRA_ZEPHYR_MODULES <repository>/target)
   ```

2. Turn on the network and the agent in `prj.conf`:

   ```
   CONFIG_NETWORKING=y
   CONFIG_NET_IPV4=y
   CONFIG_NET_TCP=y
   CONFIG_NET_SOCKETS=y
   CONFIG_ZRI_AGENT=y
   ```

3. Add [what you want to see](#choose-what-to-report), and [the network settings](#connect-it-to-the-network) of your board.

## Choose what to report

The snippet has all of this. Set it yourself when you want only a part. Each part works without the others. What you leave out is not compiled.

| What | Settings |
|---|---|
| Boot | `CONFIG_ZRI_BOOT=y`, `CONFIG_TRACING=y`, and, unless you also record traces, `CONFIG_TRACING_USER=y` |
| Threads | `CONFIG_ZRI_THREADS=y` |
| Metrics | `CONFIG_ZRI_METRICS=y`, and Zephyr's settings for each kind in the next table |
| Trace | `CONFIG_ZRI_TRACE=y`, `CONFIG_TRACING=y`, `CONFIG_TRACING_CTF=y`, `CONFIG_TRACING_SYNC=y` |

| Kind of metric | Zephyr's settings |
|---|---|
| Heaps | `CONFIG_SYS_HEAP_RUNTIME_STATS=y`, and `CONFIG_SYS_HEAP_ARRAY_SIZE` with the number of heaps |
| Memory slabs | `CONFIG_OBJ_CORE=y`, and `CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION=y` for the largest use |
| CPU load | `CONFIG_THREAD_RUNTIME_STATS=y` |
| Your own counters, and those of the drivers | `CONFIG_STATS=y`, and `CONFIG_STATS_NAMES=y` for their names. Register them with Zephyr's [statistics module](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/include/zephyr/stats/stats.h) |
| Network | `CONFIG_NET_STATISTICS=y`, `CONFIG_NET_STATISTICS_USER_API=y` |

The [prj.conf](../target/app/prj.conf) of the demo turns on everything, and [the list of settings](interfaces/target.md#settings) has every setting of the module, with its default and range.

### If a thread never pauses

The agent has the lowest priority, so that it disturbs your application least. When another thread never pauses, the agent cannot run, and the host shows nothing. Raise its priority with `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE=y` and `CONFIG_ZRI_AGENT_PRIORITY`.

### If a trace is cut off

A recording stays in RAM until it ends. Its length depends on `CONFIG_ZRI_TRACE_BUFFER_SIZE` (16 KB by default). If the buffer fills up too early, leave out events that you do not need, for example with `CONFIG_TRACING_SYSCALL=n`: every character that is logged to a UART makes two of them.

Each thread needs more stack while recording: on `qemu_x86`, up to 292 bytes more than in a build without the recorder. After a recording, check with the Threads screen that yours have room.

### What it costs

On FRDM-MCXN947, everything together adds 33,308 bytes of ROM and 26,344 bytes of RAM to the same app without it. 16,384 bytes of this RAM are the trace buffer. These are the sizes of a build. Nobody has measured the CPU time on real hardware yet. The [specification](features/F06-hardware.md) (Japanese) has the numbers of each part.

## Connect it to the network

The firmware waits for the host on TCP port 4243, over IPv4. Change the port with `CONFIG_ZRI_AGENT_TCP_PORT`. It serves one host at a time. The [protocol](interfaces/protocol.md) lists everything that is sent over this connection.

| Where it runs | Network | Address for the host |
|---|---|---|
| `native_sim` | The sockets of Linux. Copy the settings from [native_sim.conf](../target/app/boards/native_sim.conf) | `127.0.0.1` |
| `qemu_x86` | Zephyr's own TCP/IP. QEMU forwards the port. Copy the settings from [qemu_x86.conf](../target/app/boards/qemu_x86.conf) | `127.0.0.1` |
| FRDM-MCXN947 | Ethernet, with DHCP or the fixed address `192.168.10.2`. See [its settings](../target/app/boards/frdm_mcxn947_mcxn947_cpu0.conf) | The address that the console shows |

**There is no authentication and no encryption.** Anyone who can reach the port can read the reports and start recordings, so enable the agent only in development builds, on a network you trust.

## Real hardware

Nobody has run this on a real board yet. The demo builds for the FRDM-MCXN947 of NXP:

```sh
west build -b frdm_mcxn947/mcxn947/cpu0 -d ~/zri-frdm <repository>/target/app
```

The [specification](features/F06-hardware.md#ボードが届いたときの手順) (Japanese) has the steps to connect it, flash it, and look at it. They are untested after the build.
