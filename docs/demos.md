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

**Terminal 2: the host side.** This needs the dashboard, which you [build once](../web/README.md) in a clone. Without it, use the commands `metrics` and `threads`:

```sh
cd <repository>/host
python3 -m zri serve 127.0.0.1 --elf ~/zri-try/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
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
| Overview | After about a minute, a warning that the stack of `reader_thread` is nearly full. `messages_heap` becomes the fullest memory |
| Metrics, History | The free bytes of `messages_heap` only fall, and it is full after about three minutes. From then on, `messages: no_memory` grows, and `messages: handled` stands still |
| Threads | `reader_thread` uses more and more of its stack, but nearly no CPU time |

**What it tells you:** a leak looks like a line that never goes up again, not like one low value. It also shows how much time is left before the firmware fails, and that the CPU load says nothing about it.

**Without the mistakes:** build it with `-DCONFIG_LEAK_FIXED=y` at the end of the first command. `messages_heap` then stays empty between two messages, the warning does not come, and `messages: too_deep` counts the messages that it refuses.
