# Demos

[日本語](ja/demos.md) | [Back to the README](../README.md)

Small applications whose values change, to try the tool without a board. Each behaves in the same way every time, so that you see what is written here.

They are ordinary Zephyr applications, without a line for this tool. The build command adds the agent, as it would [to yours](board.md#try-it-without-changing-your-application).

## Run a demo

You need Zephyr as on the [board side](board.md), and a clone of this repository. `<repository>` stands for its folder. Run one demo at a time, because all of them use port 4243.

**Terminal 1: the board side.** Take the name of the demo for `<demo>`. Leave QEMU with Ctrl+A, and then X:

```sh
cd ~/zephyrproject && source .venv/bin/activate
west build -p -S zri -b qemu_x86 -d ~/zri-try <repository>/target/samples/<demo> -- -DEXTRA_ZEPHYR_MODULES=<repository>/target
west build -d ~/zri-try -t run
```

**Terminal 2: the host side.** [Install](host.md#install) the host first:

```sh
zri serve 127.0.0.1 --elf ~/zri-try/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

Then open <http://127.0.0.1:8243/>.

The demos are for `qemu_x86`. `native_sim` shows neither the CPU load nor the threads. Nobody has run them on a real board yet. Times and loads in QEMU do not represent the performance of real hardware.

## pipeline: a load that comes and goes

Three threads hand data on: one measures 100 times in a second, one processes, and one sends. Every 15 seconds the amount of work changes, from light to normal to heavy, and then from the start.

| Look at | What you see |
|---|---|
| Overview | The load of the CPU goes up in steps, about 11%, 36%, and 66% in our run, and falls back. `results_heap` and `samples_slab` go up and down with it |
| Threads | In the light phase, `process_thread` and `send_thread` need about the same. In the heavy one, `process_thread` needs most |
| Metrics, History | `pipeline: phase` is 0, 1, or 2. `pipeline: sent_bytes` grows faster in each phase, while `pipeline: measured` always grows by about 100 in a second |

**What it tells you:** which values belong together. The load, the memory, and the bytes sent rise at the same moment, and the number of measurements does not. So each measurement costs more, and there are not more of them.

## leak: memory that does not come back

A thread handles about nine messages in a second, and makes two mistakes. It does not give the memory of every fifth message back, and it reads nested messages without a limit for the depth. The messages get deeper every 5 seconds.

| Look at | What you see |
|---|---|
| Overview | After about a minute, a warning that the stack of `reader_thread` is nearly full. `messages_heap` becomes the fullest memory. After about 100 seconds, a second warning says that `messages_heap` is running out, and how long it will last |
| Metrics, History | The free bytes of `messages_heap` only fall, and it is full after about three minutes. From then on, `messages: no_memory` grows, and `messages: handled` stands still. After the warning, History also lists `messages_heap` under **Memory that kept falling** |
| Threads | `reader_thread` uses more and more of its stack, but nearly no CPU time |

**What it tells you:** a leak looks like a line that never goes up again, not like one low value. The dashboard looks for such lines by itself, and estimates how much time is left before the firmware fails. The CPU load says nothing about it.

**Without the mistakes:** build it with `-DCONFIG_LEAK_FIXED=y` at the end of the first command. `messages_heap` then stays empty between two messages, neither warning comes, and `messages: too_deep` counts the messages that it refuses.

## late: a thread that has to wait

`control_thread` controls a motor every 10 ms. `save_thread` saves a record every 100 ms, which takes 15 ms. The mistake is that `save_thread` has the higher priority, so the motor has to wait for it.

| Look at | What you see |
|---|---|
| Threads | `save_thread` has priority 4, and `control_thread` has 5. The lower number goes first |
| Metrics, History | `motor: missed` grows by about 10 in a second: one missed period each time `save_thread` works |
| Trace | Record for 300 ms, because a whole second does not fit into the buffer. In `trace.json`, `save_thread` runs three times where `control_thread` should |

The command `intervals` names the reason. The target serves one host at a time, so end `serve` with Ctrl+C first:

```sh
zri trace 127.0.0.1 --ms 300 --save ~/late --zephyr ~/zephyrproject/zephyr
zri intervals ~/late control_thread --zephyr ~/zephyrproject/zephyr
```

```text
control_thread: started 28 times in 304.762 ms
Interval: shortest 4.893 ms, average 11.114 ms, longest 25.111 ms
The longest ended at 128.785 ms. The thread was ready at 113.658 ms, and waited 15.127 ms for the CPU while these ran:
    15.069 ms  save_thread
     0.040 ms  interrupts
     0.011 ms  idle
```

**What it tells you:** that a thread was late, by how much, and which thread had the CPU instead. The load is only about 25%, so the CPU is fast enough, and only the order is wrong.

**Without the mistake:** build it with `-DCONFIG_LATE_FIXED=y` at the end of the first command. `save_thread` then has priority 6. `motor: missed` stands still, and `control_thread` waits for less than 1 ms. On a busy computer QEMU itself is late now and then, and a period can still be missed.

## slow_boot: a step that got slower

Three steps prepare the application before `main()`. A setting makes one of them, `check_storage`, look at the whole storage instead of one block.

1. Run the demo as above. On the Boot screen, select **Save this result**.
2. Leave QEMU. Build again with `-DCONFIG_SLOW_BOOT_CHECK_ALL=y` at the end of the first command, and run it. The page connects again by itself.
3. On the Boot screen, choose the saved file under **What got slower?**, and select **Compare**.

| Look at | What you see |
|---|---|
| Boot, with **Slowest first** | Before, `check_storage` is one of several steps of a few ms. Now it is at the top, with about 40 ms |
| Boot, **What got slower?** | `check_storage` took about 4 ms before, and is marked as slower. So is `main()`, because it comes after it. `load_settings` and `calibrate_sensor` stay the same |

**What it tells you:** which step makes the boot slower, not only that it is slower. The command [`compare`](host.md#what-got-slower) finds the same in a CI job.

On a busy computer, another step such as `net_init` can seem slower too. Compare a second time: only `check_storage` is slower each time.
