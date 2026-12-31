// Every text of the dashboard, in English and Japanese (docs/features/F20-language.md).
// ja has the type of en, so that the type check fails when a text is in only one of them.
// What zri serve says why is in English there, and in reasons.ts in Japanese.

import type { PastValue, Why } from "./api.ts";
import { about, number, roughly } from "./format.ts";
import { KEPT_MS } from "./history.ts";
import { COMPARE_LIMITS, FALLING, STACK_LIMIT } from "./limits.ts";
import { japaneseReason } from "./reasons.ts";

export type Language = "en" | "ja";

/** A row of a table of the help: what is on the screen, what it may mean, and what to check next. */
export type HelpRow = [sees: string, means: string, next: string];

/** A value of a screen, by the word that the screen writes, and its meaning. */
export type HelpValue = [word: string, meaning: string];

export interface HelpScreen {
  shows: string;
  values: HelpValue[];
  reading: string[];
  table: HelpRow[];
}

export interface Help {
  title: string;
  intro: string[];
  contents: string;
  open: (screen: string) => string;
  picture: { alt: (screen: string) => string; caption: string };
  headings: { values: string; reading: string; table: string; sees: string; means: string; next: string };
  screens: Record<"overview" | "metrics" | "threads" | "history" | "boot" | "trace", HelpScreen>;
  /** More about each kind of metrics, after its short texts in about. */
  sources: Record<"cpu" | "heap" | "slab" | "stats" | "net", string[]>;
}

const KEPT_MINUTES = KEPT_MS / 60_000;

const times = (count: number) => (count === 1 ? "once" : `${count} times`);

function helpEn(t: Messages): Help {
  return {
    title: "How to read the screens",
    intro: [
      "Each screen is explained here: what it shows, what its values mean, and how to read them.",
      "The tables say what may be behind something that you see. It can have other causes too, so check before you decide.",
      "Times and loads of a simulator (native_sim and QEMU) do not represent the performance of real hardware.",
    ],
    contents: "Screens",
    open: (screen) => `Open the ${screen} screen`,
    picture: {
      alt: (screen) => `The ${screen} screen with the values of a demo`,
      caption:
        "The demo “pipeline” in the simulator QEMU, not the performance of real hardware. The numbers are those under “Values”. What has no number did not come up in this demo.",
    },
    headings: {
      values: "Values",
      reading: "How to read them",
      table: "What you see, and what to do",
      sees: "What you see",
      means: "What it may mean",
      next: "What to check next",
    },
    screens: {
      overview: {
        shows: "The state of the target at a glance: what needs attention, how busy it is, and how much memory is used.",
        values: [
          [t.status.connected, `zri serve gets data from the target. With “${t.status.disconnected}”, the values are old.`],
          [t.warnings.title, "What the dashboard has noticed. This part is there only when there is something."],
          [t.overview.load(0), t.about.cpu.what],
          [t.overview.fullest, "The heaps and memory slabs with the highest share in use."],
          [t.overview.busiest, "The threads that used the CPU most since the report before. The thread idle runs when no other thread does, so a high share of idle means time to spare."],
        ],
        reading: [
          "Look at the warnings first, and then at the screen of the value that they are about.",
          `A trend covers the last ${KEPT_MINUTES} minutes, and is gone when you load the page again. The ${t.nav.history} screen keeps it.`,
          "Values that are faded are not those of now. The text above them says why, and when they are from.",
        ],
        table: [
          [
            t.warnings.stack("‹name›", "‹share›", "‹used›", "‹size›"),
            `The thread has used more than ${STACK_LIMIT}% of its stack at some time, and may overflow it.`,
            `On the ${t.nav.threads} screen, see how much is left. Raise the stack size of the thread, or make its large local variables smaller.`,
          ],
          [
            t.warnings.runningOut("‹name›", "‹time›", 300_000),
            "The application may not give some memory back. It may also be filling a buffer, or memory that goes down slowly and comes back later.",
            `On the ${t.nav.history} screen, see since when it falls and what the application did then. Check that what it allocates is freed. The time is only an estimate.`,
          ],
          [
            t.warnings.nearlyFull("‹name›", "‹time›", "‹bytes›"),
            `The memory has stopped falling, but less than ${FALLING.nearlyUsedUpPercent}% of it is free, and it has not come back.`,
            "Check which code still holds the memory. If it is meant to, give the memory more room.",
          ],
          [
            t.warnings.restarted(1, "‹time›", "‹time›"),
            "The target may have restarted after a fault or by a watchdog. It may also have been switched off and on, reset, or flashed.",
            `Look for messages of a fault on the console of the target. On the ${t.nav.history} screen, see the values at the end of the run before.`,
          ],
          [
            t.warnings.noNames("‹reason›"),
            "The file given with --elf may be from another build, or cannot be read.",
            "Start zri serve again with the zephyr.elf of the build that runs on the target.",
          ],
          [
            t.status.disconnected,
            "The target may have stopped, or the network may be down. Another program may hold its one connection. A thread that never waits may keep the agent, which has the lowest priority by default, from running.",
            "Check the power, the cable, the address, and the console of the target. Stop other zri commands. For a busy thread, raise CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE and CONFIG_ZRI_AGENT_PRIORITY.",
          ],
        ],
      },
      metrics: {
        shows: "What Zephyr itself collects about the CPU, memory, the application, and the network. Choose a name to see its trend.",
        values: [
          [t.metrics.used, "Bytes in use, and their share of used and free together."],
          [t.metrics.free, "Bytes that are free."],
          [t.metrics.mostUsed, `The most bytes in use at any time since the target started. “${t.notMeasured}” is not 0.`],
          [t.metrics.value, "The value as the firmware holds it now."],
          [t.metrics.change, "The difference from the report before. It is not a rate per second."],
        ],
        reading: [
          "A kind that the firmware does not collect says which settings it needs. That is not the same as 0.",
          `A warning of falling memory needs at least ${FALLING.secondsAtLeast} seconds of values, and a fall of at least ${FALLING.leastPercent}% of the memory. Memory that goes up and down over hours may cause one while it falls for the first time.`,
        ],
        table: [
          [
            `${t.sources.cpu} stays near 100%`,
            "There is no time to spare. Threads of low priority may run late, or not at all.",
            `On the ${t.nav.threads} screen, see which thread uses the CPU and its priority. Record a trace to see the order in which they run.`,
          ],
          [
            `${t.metrics.fullIn(300_000)}, ${t.metrics.nearlyUsedUp}`,
            "The free memory of a heap or slab has been falling. It may not be given back.",
            `See its trend here, and since when on the ${t.nav.history} screen. Check that what is allocated is freed.`,
          ],
          [
            `${t.sources.slab}: ${t.metrics.used} 100%`,
            "No block is free. The next allocation fails, or waits until a block is given back.",
            "Check whether blocks are given back. If so many are needed, define more blocks.",
          ],
          [
            `A count of errors in ${t.sources.stats} grows`,
            "A driver or the application may be failing at something. What it is depends on the code that counts it.",
            "Find that name in the code, and see when it adds to the count.",
          ],
          [
            `Errors or drops in ${t.sources.net} grow`,
            "The link may be bad, the network buffers too few, or the other side may send what the target does not accept.",
            "Check the cable and the link, the numbers of network buffers, and what sends to the target.",
          ],
          [
            t.metrics.notCollected("‹settings›"),
            "The firmware was built without these settings.",
            "Add them to the settings of the firmware, and build and start it again.",
          ],
        ],
      },
      threads: {
        shows: "Each thread of the firmware, with the CPU that it uses and its stack.",
        values: [
          [t.threads.cpu, "The share of the time since the report before, among all threads, also idle."],
          [t.threads.priority, "A lower number is a higher priority. A thread with a negative number is cooperative: it keeps the CPU until it waits or gives it up, except for MetaIRQ threads. idle has the lowest priority."],
          [t.threads.stackUsed, `The most of its stack that the thread has used at any time, so it does not go down. “${t.notMeasured}” is not 0.`],
          [t.threads.stackSize, "The bytes that the stack of the thread has."],
          [t.threads.stackLow, `The thread has used more than ${STACK_LIMIT}% of its stack at some time.`],
        ],
        reading: [
          "A part of the code that has not run yet may use more stack than what is shown. Let the firmware do all its work before you judge.",
          "The CPU is an average since the report before. It does not show a short peak.",
        ],
        table: [
          [
            t.threads.stackLow,
            "The stack may overflow, which can stop the firmware or damage other memory.",
            "Raise the stack size where the thread is defined, or make its large local variables smaller. Then run the same work again.",
          ],
          [
            "The CPU of one thread stays high",
            "It may loop without waiting, or have more work than you expect.",
            "See its trend, and record a trace to see when it runs and what it waits for.",
          ],
          [
            "idle stays near 0%",
            "There is no time to spare. Threads of low priority may run late.",
            "See which threads use the CPU, and whether their priorities are what you want.",
          ],
          [
            "A thread that should work stays at 0%",
            "It may wait for something that does not come, or threads of a higher priority may keep the CPU. It may also run too briefly to show.",
            "Record a trace, and check what the thread waits for.",
          ],
        ],
      },
      history: {
        shows: "The metrics and the threads that zri serve has saved. A run lasts from one start of the target to the next.",
        values: [
          [t.history.runs, "The saved runs, with their times, firmware, board, and address. Choose one by its start."],
          [t.history.value, "Which value the chart shows. Where one point stands for several reports, it has their average, and a band from the lowest to the highest."],
          [t.history.falls, "The heaps and memory slabs that would have had a warning, with since when and until when, and the free memory then."],
          [t.history.gaps, "When nothing was saved, and why."],
        ],
        reading: [
          `Look at the “${t.history.whole}” first, and then drag over the part that you want to see closer.`,
          "A change that returns again and again is easier to tell from a fall over a long time than over a short one.",
        ],
        table: [
          [
            "A run ends, and a new one begins",
            "The target may have restarted after a fault, or been switched off, reset, or flashed.",
            "See the values at the end of the run, and the console of the target.",
          ],
          [
            t.history.falls,
            "Memory listed there may not have been given back at that time.",
            "Zoom to the time when it began, and check what the application did then.",
          ],
          [
            t.history.reasons.disconnected!,
            "The target may have stopped, or the network may be down.",
            "Compare the time with what happened to the target and the network.",
          ],
          [
            t.history.notSaving("‹reason›"),
            "The disk may be full, or the file may not be writable or be damaged.",
            "Read the reason. Free some space, or start zri serve with another file with --history.",
          ],
        ],
      },
      boot: {
        shows: "How long each initialization step took when the firmware started, and a comparison with a saved result.",
        values: [
          [t.boot.main, "The time until main() was reached."],
          [t.boot.ready, "The time until the application called zri_app_ready()."],
          [t.boot.level, "The initialization level of Zephyr, in the order EARLY, PRE_KERNEL_1, PRE_KERNEL_2, POST_KERNEL, APPLICATION, SMP."],
          [t.boot.time, `How long the step took. “${t.notMeasurable}” means that the clock could not be trusted then. It is not 0.`],
          [t.boot.failed(-5), "The initialization returned an error, here with the number -5."],
          [t.comparison.slowerMark, `A time grew by more than both ${COMPARE_LIMITS.percent}% and ${COMPARE_LIMITS.ms} ms. You can change these limits.`],
          [t.usage.moreMark, `In results of zri usage: memory grew by more than both ${COMPARE_LIMITS.percent}% and ${COMPARE_LIMITS.bytes} bytes, or the CPU use by more than ${COMPARE_LIMITS.cpu} points.`],
        ],
        reading: [
          "The times are counted from the first step that has a time, not from power-on.",
          `Choose “${t.boot.slowestFirst}” to find the steps that take the most.`,
        ],
        table: [
          [
            "A step takes longer than in the saved result",
            "A change of the firmware may have made it slower. It may also wait for a device for a different time at each boot.",
            "Start the target a few times and compare again. Then look at what changed in that step.",
          ],
          [
            "One step takes much of the whole time",
            "It may wait for hardware, or do long work before the application can run.",
            "Check the code of that driver or function. See whether the work can be done later, in a thread.",
          ],
          [
            t.boot.failed(-5),
            "The device or part that the step sets up may not work.",
            "Look up the error number, and read the console of the target.",
          ],
          [
            t.boot.notCalled,
            "The application may not call zri_app_ready(), or may not have come that far.",
            "Call it once from a thread when the application can do its work. Check the console of the target.",
          ],
        ],
      },
      trace: {
        shows: "A record of when each thread and interrupt ran, for a short time that you choose.",
        values: [
          [t.trace.recordFor, "How long to record, in milliseconds. The buffer of the target may be full before that."],
          [t.trace.save, "The record. Open the file in Perfetto, which shows the events along the time."],
        ],
        reading: [
          "Use it to find why something is late, which a share of the CPU cannot show.",
          "While the target records, it sends nothing else, so the other screens do not change.",
        ],
        table: [
          [
            t.trace.full("‹count›"),
            "There were more events than the buffer holds. Only the first part of the time is there.",
            "Record for a shorter time, or raise CONFIG_ZRI_TRACE_BUFFER_SIZE.",
          ],
          [
            t.trace.cannot("‹reason›"),
            "The firmware may have no trace, or zri serve may not have the source of Zephyr.",
            "Read the reason. It names what is needed.",
          ],
          [
            "In the trace, a periodic thread starts late",
            "Another thread or an interrupt may have had the CPU, or the thread may have waited for data or a lock.",
            "See what ran just before it started. On a command line, zri trace with --save and then zri intervals show this for the longest interval.",
          ],
        ],
      },
    },
    sources: {
      cpu: [
        "It is the average between the last two reports, so a short peak does not show.",
        "Waiting means that Zephyr runs its idle thread.",
        `The ${t.nav.threads} screen shows which threads had the time. native_sim cannot measure it.`,
      ],
      heap: [
        "What is used includes the bookkeeping of the heap, so it grows by a little more than what was asked for.",
        "The free bytes may be in many small pieces. A large allocation can then fail although enough bytes are free in total.",
      ],
      slab: [
        "All blocks have the same size, so free memory cannot be in pieces that are too small.",
        `“${t.metrics.mostUsed}” is measured only with CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION.`,
      ],
      stats: ["Some values only count up, and others go up and down. Zephyr does not say which."],
      net: [
        "Because the traffic of this tool is counted, the numbers grow even when the application sends nothing.",
        "Values that are 0 are hidden until you choose to show them.",
      ],
    },
  };
}

export const en = {
  language: "Language",
  nav: { overview: "Overview", metrics: "Metrics", threads: "Threads", history: "History", boot: "Boot", trace: "Trace", help: "Help" },
  helpLink: "How to read this screen",
  banner: "Simulator: these times and loads do not represent the performance of real hardware.",
  reload: "Reload",
  status: {
    silent: "zri serve does not answer",
    otherVersion: "Another version",
    starting: "Starting",
    connected: "Connected",
    recording: "Recording a trace",
    disconnected: "Disconnected",
    no_target: "No target",
  },
  stale: {
    silent: "zri serve does not answer. Check that it is still running.",
    recording: "The target sends nothing while it records a trace.",
    noConnection: (why: string | null) => `No connection to the target: ${why ?? "not connected yet"}`,
    from: (time: string) => `The values below are from ${time}.`,
  },
  // What the page itself says where zri serve says why in other cases.
  page: {
    waiting: "Waiting for the first data.",
    loading: "Loading.",
    silent: "zri serve does not answer",
    silentSentence: "zri serve does not answer.",
    otherVersion: "zri serve is now another version. Reload this page.",
    noValues: "the target reported no values",
  },
  /** Say a reason of zri serve in this language. null: show its English text. */
  reason: (_why: Why): string | null => null,

  target: {
    title: "Target",
    none: "No target yet. Enter its address to connect. The history and saved results also work without one.",
    firmware: (fw: string, board: string, zephyr: string) => `Firmware ${fw} on ${board}, Zephyr ${zephyr}`,
    noFirmware: "No firmware yet",
    at: (firmware: string, address: string) => `${firmware} at ${address}`,
    runningFor: (time: string) => `, running for ${time}`,
    change: "Change target",
    address: "Address of the target",
    connect: "Connect",
    withoutPort: "Without a port, it is 4243.",
    wrongAddress: "write a name or an IPv4 address, such as 192.0.2.1 or 192.0.2.1:4243.",
    notChanged: (why: string) => `Not changed: ${why}`,
  },

  noData: (why: string) => `No data: ${why}`,
  notMeasured: "not measured",
  notMeasurable: "not measurable",
  memory: { heap: "heap", slab: "slab" },
  warnings: {
    title: "Warnings",
    stack: (name: string, share: string, used: string, size: string) =>
      `${name} has used ${share} of its stack (${used} of ${size}).`,
    restarted: (count: number, from: string, to: string | null) =>
      `The target has started again ${times(count)}. Last time, there was no data from ${from} to ${to ?? "now"}.`,
    noNames: (why: string) => `Names are not shown, because of the ELF file: ${why}`,
    nearlyFull: (name: string, since: string, free: string) =>
      `${name} is nearly used up: its free memory has been falling since ${since}, and does not come back. ${free} are free.`,
    runningOut: (name: string, since: string, leftMs: number) =>
      `${name} is running out: its free memory has been falling since ${since}. At this rate, it will be used up in ${about(leftMs)}.`,
  },
  overview: { load: (cpu: number) => `Load of CPU ${cpu}`, fullest: "Fullest memory", busiest: "Busiest threads" },
  sources: {
    cpu: "CPU load",
    threads: "Threads",
    heap: "Heaps",
    slab: "Memory slabs",
    stats: "Statistics of the application and drivers",
    net: "Network",
  },
  // What each kind of metrics is, when to watch out, and what the words of its table say. The headings of the metrics
  // show these to beginners (docs/features/F22-metric-hints.md), so a term is explained where it is used.
  about: {
    cpu: {
      what: "The share of the time that a CPU was working, not waiting for something to do.",
      watch: "Watch out when it stays near 100%: work of low priority (the rank that says what runs first) may then run late, or not at all.",
      columns: "“Load” is this share, for each CPU.",
    },
    heap: {
      what: "Memory that a program borrows while it runs, as much as it needs each time, and gives back afterwards.",
      watch: "Watch out when the free memory keeps falling and does not come back: something may not be given back. Close to 0, the next request may fail.",
      columns: "“Used” is what is borrowed now, “Free” is what is left, and “Most used” is the most that was used at one time since the start.",
    },
    slab: {
      what: "Memory cut in advance into blocks (pieces) of one size, which a program borrows and gives back one at a time.",
      watch: "Watch out when the use reaches 100%: the next request for a block then fails, or waits until a block is given back.",
      columns: "“Used” is what is borrowed now, “Free” is what is left, and “Most used” is the most that was used at one time since the start.",
    },
    stats: {
      what: "Counts and amounts that the application and the drivers (programs that run devices, such as sensors) register with STATS, a list of such numbers in Zephyr. The program that registers one decides what it means.",
      watch: "Watch out when a count of errors grows, or a count of work stands still although there is work.",
      columns: "“Change” is the difference from the report before, that is, from the values that the target sent last time.",
    },
    net: {
      what: "How much each network interface (a connection to a network, such as Ethernet) sent and received, and how many errors it had. The traffic of this tool is counted too.",
      watch: "Watch out when the errors, the data thrown away (dropped), or the data sent again keep growing.",
      columns: "“Change” is the difference from the report before, that is, from the values that the target sent last time.",
    },
  },
  hint: (title: string) => `About ${title}`,
  help: helpEn,
  metrics: {
    trend: "Trend",
    name: "Name",
    cpu: "CPU",
    load: "Load",
    used: "Used",
    free: "Free",
    mostUsed: "Most used",
    value: "Value",
    change: "Change",
    moreHeaps: "There may be more heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE until this note is gone.",
    moreSlabs: (count: number) =>
      `Not recorded: ${count} more slabs. Raise CONFIG_ZRI_METRICS_SLABS_MAX to record them.`,
    nearlyUsedUp: "Nearly used up",
    fullIn: (leftMs: number) => `Full in ${about(leftMs)}`,
    usedIn: (name: string) => `Used in ${name}`,
    changeSince: "Change since the report before",
    choose: "Choose a value below to see how it changes.",
    notCollected: (needs: string) => `Not collected. The firmware needs ${needs}.`,
    none: "The firmware has none.",
    showZeros: (count: number) => `Show the ${count} values that are 0`,
  },
  threads: {
    title: "Threads",
    name: "Name",
    cpu: "CPU",
    priority: "Priority",
    stackUsed: "Stack used",
    stackSize: "Stack size",
    stackLow: "Stack low",
    stackLowNote: (limit: number) => `Stack low: the thread has used more than ${limit}% of its stack at some time.`,
    lost: (count: number) => `Not recorded: ${count} more. Raise CONFIG_ZRI_THREADS_MAX to record them.`,
  },
  chart: {
    noData: "no data",
    range: (low: string, high: string) => `${low} to ${high}`,
    average: (low: string, high: string, average: string) => `${low} to ${high}, ${average} on average`,
    label: (title: string) => `${title} over time. Use the left and right arrow keys to read the values.`,
    table: "Show as a table",
    time: "Time",
  },

  boot: {
    title: "Boot",
    running: "Boot of the running firmware",
    main: "main() reached after",
    ready: "Ready after",
    unknown: "unknown",
    notReached: "not reached yet",
    notCalled: "zri_app_ready() has not been called",
    countedFrom: (step: number, name: string) => `Counted from the start of step ${step} (${name}), not from power-on.`,
    slowestFirst: "Slowest first",
    save: "Save this result",
    needsElf: "To save and compare it, start zri serve with --elf and the file from the build that is running.",
    level: "Level",
    time: "Time",
    function: "Function",
    failed: (result: number) => `Failed (${result})`,
    lost: (count: number) => `Not recorded: ${count} more. Raise CONFIG_ZRI_BOOT_RECORDS to record them.`,
  },
  compare: {
    title: "Compare",
    slower: "What got slower?",
    more: "What uses more?",
    old: "Old result",
    new: "New result",
    chooseFile: "Choose File",
    noFile: "No file chosen",
    withRunning: "Compare it with the running firmware",
    allowMemory: "Allow memory to grow by",
    allowTime: "Allow a time to grow by",
    or: "% or",
    bytes: "Allowed bytes",
    bytesAnd: "bytes, and",
    cpuBy: "CPU use by",
    points: "points",
    ms: "Allowed ms",
    compare: "Compare",
    usageNote: "This is a result of zri usage. To compare it, choose a second one as the new result.",
    cannot: (why: string) => `Cannot compare: ${why}`,
    chooseResult: (which: "old" | "new") => `Choose the ${which} result.`,
    notJson: (file: string) => `${file} is not a saved result: it is not JSON.`,
  },
  comparison: {
    notReady: "Not ready: the new result was saved before zri_app_ready() was called, or it is never called.",
    slower: (names: string) => `Slower: ${names}`,
    nothingSlower: "Nothing got slower by more than allowed.",
    simulatorTimes:
      "A simulator took at least one of them. Its times do not represent the performance of real hardware.",
    changed: "Steps with another time",
    reached: "Reached after",
    notComparable: "Cannot be compared",
    added: "Added",
    removed: "Removed",
    anotherResult: "Another result",
    newlyFailed: "newly failed",
    sameTime: (count: number) => `Steps with the same time: ${count}`,
    slowerMark: "Slower",
    name: "Name",
    old: "Old",
    new: "New",
    difference: "Difference",
    oldOrigin: (origin: string) => `Old: ${origin}`,
    newOrigin: (origin: string) => `New: ${origin}`,
    origin: (fw: string, board: string, zephyr: string, time: string) =>
      `firmware ${fw} on ${board}, Zephyr ${zephyr}, taken ${time}`,
    ready: "ready",
  },
  usage: {
    lacking: (kinds: string[]) =>
      `Cannot judge everything: the new result has no ${kinds.join(" and ")}, but the old one has. Build both with the same settings.`,
    kinds: { threads: "threads", heaps: "heaps" } as Record<string, string>,
    usesMore: (names: string) => `Uses more: ${names}`,
    cpuOf: (name: string) => `CPU of ${name}`,
    stackOf: (name: string) => `stack of ${name}`,
    nothingMore: "Nothing uses more than allowed.",
    simulatorCpu:
      "A simulator took at least one of them. Its CPU use does not represent the performance of real hardware.",
    measured: (old: string, now: string) => `Measured: old ${old}, new ${now}`,
    period: (length: string, start: string) => `for ${length}, from ${start} after the boot`,
    cpu: "CPU",
    stacks: "Stack, most used",
    heaps: "Heap, most used",
    stackSizes: "Another size of the stack",
    allButIdle: "(all but idle)",
    /** A name of the lists of what was added or removed, such as "thread main". */
    item: (_kind: "thread" | "heap", name: string) => `${_kind} ${name}`,
    points: (value: string) => `${value} points`,
    moreMark: "More",
  },
  trace: {
    title: "Trace",
    heading: "Record what the threads and interrupts do",
    recordFor: "Record for",
    start: "Start",
    cannot: (why: string) => `Cannot record now: ${why}`,
    notStarted: (why: string) => `Not started: ${why}`,
    note: "The target sends nothing else while it records. Only the last trace is kept, so save it before you start another or change the target.",
    recording: (ms: string) => `Recording for ${ms} ms`,
    converting: "Converting the trace",
    failed: (why: string) => `The last recording failed: ${why}`,
    events: (events: string, ms: string) => `${events} events in ${ms} ms`,
    full: (lost: string) =>
      `The buffer was full, and ${lost} later events were not recorded. Record for a shorter time, or raise CONFIG_ZRI_TRACE_BUFFER_SIZE.`,
    // Around the two links: save it, and open it at ui.perfetto.dev.
    save: "Save trace.json",
    openAt: " and open it at ",
    opened: ".",
  },
  history: {
    title: "History",
    run: "Run",
    runs: "Runs",
    heading: "Runs of the target",
    notSaving: (why: string) => `Nothing is saved at the moment: ${why}`,
    empty: "Nothing has been saved yet. The first data of a target starts a run.",
    note: (used: string, limit: string, file: string) =>
      `A run lasts until the target starts again. ${used} of ${limit} are used in ${file}. Beyond that, the oldest data is deleted.`,
    start: "Start",
    end: "End",
    length: "Length",
    firmware: "Firmware",
    board: "Board",
    address: "Address",
    goesOn: "goes on",
    heading2: (fw: string, board: string) => `Firmware ${fw} on ${board}`,
    at: (zephyr: string, address: string) => `Zephyr ${zephyr} at ${address}`,
    interval: (ms: string) => `, a report about every ${ms} ms`,
    simulator: "A simulator took these values. They do not represent the performance of real hardware.",
    value: "Value",
    whole: "Whole run",
    day: "Last day",
    hour: "Last hour",
    latest: "Load the latest data",
    from: "From",
    to: "To",
    drag: "Or drag over the chart to zoom in.",
    falls: "Memory that kept falling",
    looking: "Looking through the run.",
    noFalls: "No free memory kept falling in this run.",
    name: "Name",
    since: "Falling since",
    until: "Warned until",
    freeThen: "Free then",
    endOfRun: "the end of the run",
    noGaps: "No data is missing in this run.",
    gaps: "Times without data",
    why: "Why",
    reasons: {
      disconnected: "There was no connection to the target.",
      stopped: "zri serve was not running.",
      recording: "The target recorded a trace.",
      not_saved: "The history could not be saved.",
    } as Record<string, string>,
    /** The names of the fields of a value. The names of statistics are shown as they are. */
    fields: {
      percent: "load",
      cpu_percent: "CPU",
      stack_used: "stack used",
      stack_size: "stack size",
      most_used: "most used",
      used: "used",
      free: "free",
      priority: "priority",
    } as Record<string, string>,
    label: (source: PastValue["source"], name: string, field: string) =>
      `${source === "cpu" ? "CPU " : ""}${name}: ${field}`,
  },
};

export type Messages = typeof en;

function duration(leftMs: number): string {
  const found = roughly(leftMs);
  if (!found) return "1分未満";
  const [value, unit] = found;
  return `約${number(value)}${{ minute: "分", hour: "時間", day: "日" }[unit]}`;
}

function helpJa(t: Messages): Help {
  return {
    title: "画面の見方",
    intro: [
      "画面ごとに、何を示すか、値の意味、値の見方を説明します。",
      "表は、画面に現れることの裏で起きているかもしれないことです。ほかの原因もあるので、確認してから判断してください。",
      "シミュレーター(native_simとQEMU)の時間と負荷は、実機の性能ではありません。",
    ],
    contents: "画面の一覧",
    open: (screen) => `${screen}の画面を開く`,
    picture: {
      alt: (screen) => `デモの値を表示した、${screen}の画面`,
      caption:
        "シミュレーターのQEMUで動かしたデモ「pipeline」の画面です。実機の性能ではありません。番号は、下の「値の意味」の番号です。番号のない項目は、このデモでは起きなかったものです。",
    },
    headings: {
      values: "値の意味",
      reading: "値の見方",
      table: "現れることと、次にすること",
      sees: "画面に現れること",
      means: "考えられる状態",
      next: "次に確認すること",
    },
    screens: {
      overview: {
        shows: "Targetの状態をまとめて見る画面です。注意することと、忙しさと、メモリの使用量が分かります。",
        values: [
          [t.status.connected, `zri serveがTargetからデータを受け取っています。「${t.status.disconnected}」のとき、値は古いものです。`],
          [t.warnings.title, "画面が気づいたことです。あるときだけ表示します。"],
          [t.overview.load(0), t.about.cpu.what],
          [t.overview.fullest, "使用率の高いヒープとメモリスラブです。"],
          [t.overview.busiest, "1つ前の報告からCPUを多く使ったスレッドです。idleは、ほかに動くスレッドがないときに動くので、idleの割合が高ければ、CPUに余裕があります。"],
        ],
        reading: [
          "まず警告を見て、次に、警告の対象の値がある画面を見ます。",
          `推移は直近の${KEPT_MINUTES}分で、ページを再読み込みすると消えます。${t.nav.history}の画面には残ります。`,
          "薄く表示された値は、今の値ではありません。上の文に、理由と、いつの値かを表示します。",
        ],
        table: [
          [
            t.warnings.stack("‹名前›", "‹割合›", "‹使用量›", "‹サイズ›"),
            `スレッドが、これまでにスタックの${STACK_LIMIT}%を超えて使いました。あふれるかもしれません。`,
            `${t.nav.threads}の画面で、残りを確認します。スレッドのスタックサイズを増やすか、大きなローカル変数を減らします。`,
          ],
          [
            t.warnings.runningOut("‹名前›", "‹時刻›", 300_000),
            "アプリがメモリを返していないかもしれません。バッファーがたまる途中や、ゆっくり減って後で戻るメモリのこともあります。",
            `${t.nav.history}の画面で、いつから減ったかと、そのころのアプリの動きを確認します。確保したメモリを解放しているか確認します。時間は目安です。`,
          ],
          [
            t.warnings.nearlyFull("‹名前›", "‹時刻›", "‹バイト数›"),
            `減るのは止まりましたが、空きが${FALLING.nearlyUsedUpPercent}%より少ないまま戻っていません。`,
            "どのコードがメモリを持ち続けているかを確認します。意図したものなら、メモリを大きくします。",
          ],
          [
            t.warnings.restarted(1, "‹時刻›", "‹時刻›"),
            "異常やウォッチドッグで再起動したかもしれません。電源の入れ直し、リセット、書き込みのこともあります。",
            `Targetのコンソールに、異常の表示がないか確認します。${t.nav.history}の画面で、前の記録の最後の値を確認します。`,
          ],
          [
            t.warnings.noNames("‹理由›"),
            "--elfで指定したファイルが別のビルドのものか、読めないのかもしれません。",
            "Targetで動いているビルドのzephyr.elfを指定して、zri serveを起動し直します。",
          ],
          [
            t.status.disconnected,
            "Targetが止まったか、ネットワークが切れたかもしれません。ほかのプログラムが1本だけの接続を使っていることもあります。待たずに動き続けるスレッドが、既定で優先度が最も低いAgentを動けなくしていることもあります。",
            "電源、ケーブル、アドレス、Targetのコンソールを確認します。ほかのzriコマンドを止めます。忙しいスレッドがあるときは、CONFIG_ZRI_AGENT_PRIORITY_OVERRIDEとCONFIG_ZRI_AGENT_PRIORITYで優先度を上げます。",
          ],
        ],
      },
      metrics: {
        shows: "Zephyr自身が集めている、CPU、メモリ、アプリ、ネットワークの値です。名前を選ぶと、推移が見られます。",
        values: [
          [t.metrics.used, "使っているバイト数と、使用中と空きの合計に対する割合です。"],
          [t.metrics.free, "空いているバイト数です。"],
          [t.metrics.mostUsed, `Targetの起動から、最も多く使ったときのバイト数です。「${t.notMeasured}」は0ではありません。`],
          [t.metrics.value, "FWが今持っている値です。"],
          [t.metrics.change, "1つ前の報告との差です。1秒あたりの値ではありません。"],
        ],
        reading: [
          "FWが集めていない種類には、必要な設定名を表示します。0とは違います。",
          `メモリが減り続けている警告には、少なくとも${FALLING.secondsAtLeast}秒分の値と、大きさの${FALLING.leastPercent}%以上の減少が必要です。何時間もかけて増減するメモリでは、初めて減っている間に警告が出ることがあります。`,
        ],
        table: [
          [
            `${t.sources.cpu}が100%近くから下がらない`,
            "CPUに空きがありません。優先度の低いスレッドが遅れているか、動けていないかもしれません。",
            `${t.nav.threads}の画面で、CPUを使っているスレッドと優先度を確認します。トレースを記録すると、動く順番が分かります。`,
          ],
          [
            `${t.metrics.fullIn(300_000)}、${t.metrics.nearlyUsedUp}`,
            "ヒープかメモリスラブの空きが減り続けていました。メモリを返していないかもしれません。",
            `ここで推移を、${t.nav.history}の画面でいつから減ったかを確認します。確保したメモリを解放しているか確認します。`,
          ],
          [
            `${t.sources.slab}の${t.metrics.used}が100%`,
            "ブロックに空きがありません。次の確保は失敗するか、ブロックが返るまで待ちます。",
            "ブロックを返しているか確認します。その数が必要なら、ブロックの数を増やします。",
          ],
          [
            `${t.sources.stats}のエラーの件数が増える`,
            "ドライバーかアプリで、何かが失敗しているかもしれません。内容は、数えているコードによります。",
            "その名前をコードで探し、どんなときに増やしているかを確認します。",
          ],
          [
            `${t.sources.net}のエラーや破棄が増える`,
            "回線が悪い、ネットワークのバッファーが足りない、相手がTargetの受け付けないものを送っている、などが考えられます。",
            "ケーブルとリンク、ネットワークのバッファーの数、Targetに送っているものを確認します。",
          ],
          [
            t.metrics.notCollected("‹設定名›"),
            "この設定がないFWです。",
            "FWの設定に加えて、ビルドして起動し直します。",
          ],
        ],
      },
      threads: {
        shows: "FWのスレッドごとの、CPUの使用率とスタックです。",
        values: [
          [t.threads.cpu, "1つ前の報告からの時間のうち、そのスレッドが使った割合です。idleを含むすべてのスレッドの中の割合です。"],
          [t.threads.priority, "数が小さいほど、優先度が高くなります。負の数のスレッドは協調スレッドで、自分が待つか譲るまでCPUを手放しません(MetaIRQスレッドは例外です)。idleは優先度が最も低いスレッドです。"],
          [t.threads.stackUsed, `これまでにスタックを最も多く使ったときの量なので、減りません。「${t.notMeasured}」は0ではありません。`],
          [t.threads.stackSize, "スレッドのスタックのバイト数です。"],
          [t.threads.stackLow, `これまでにスタックの${STACK_LIMIT}%を超えて使いました。`],
        ],
        reading: [
          "まだ動いていない処理は、表示より多くスタックを使うかもしれません。FWにすべての仕事をさせてから判断してください。",
          "CPUは、1つ前の報告からの平均です。短い間の山は見えません。",
        ],
        table: [
          [
            t.threads.stackLow,
            "スタックがあふれて、FWが止まるか、ほかのメモリを壊すおそれがあります。",
            "スレッドを定義した場所でスタックサイズを増やすか、大きなローカル変数を減らします。その後、同じ仕事をもう一度させます。",
          ],
          [
            "1つのスレッドのCPUが高いまま",
            "待たずに繰り返しているか、思ったより仕事が多いのかもしれません。",
            "推移を見て、トレースを記録し、いつ動き、何を待つかを確認します。",
          ],
          [
            "idleが0%近くのまま",
            "CPUに空きがありません。優先度の低いスレッドが遅れるかもしれません。",
            "CPUを使っているスレッドと、優先度が意図どおりかを確認します。",
          ],
          [
            "動くはずのスレッドが0%のまま",
            "来ないものを待っているか、優先度の高いスレッドがCPUを使い続けているかもしれません。動く時間が短すぎて表れないこともあります。",
            "トレースを記録し、そのスレッドが何を待つかを確認します。",
          ],
        ],
      },
      history: {
        shows: "zri serveが保存した、メトリクスとスレッドの状態です。1つの記録は、Targetの起動から次の起動までです。",
        values: [
          [t.history.runs, "保存した記録と、その時刻、FW、ボード、アドレスです。開始の時刻で選びます。"],
          [t.history.value, "グラフに表示する値です。1つの点が複数の報告をまとめるときは、平均の線と、最小から最大までの帯になります。"],
          [t.history.falls, "警告の対象になったヒープとメモリスラブと、いつからいつまでか、そのときの空きです。"],
          [t.history.gaps, "保存できなかった期間と、その理由です。"],
        ],
        reading: [
          `まず「${t.history.whole}」を見て、詳しく見たいところをドラッグします。`,
          "繰り返し戻る変化と、減り続ける変化は、短い期間より長い期間で見分けやすくなります。",
        ],
        table: [
          [
            "記録が終わり、新しい記録が始まる",
            "異常で再起動したかもしれません。電源の入れ直し、リセット、書き込みのこともあります。",
            "記録の最後の値と、Targetのコンソールを確認します。",
          ],
          [
            t.history.falls,
            "一覧にあるメモリは、そのころ返されていなかったかもしれません。",
            "減り始めた時刻を拡大し、そのころアプリが何をしたかを確認します。",
          ],
          [
            t.history.reasons.disconnected!,
            "Targetが止まったか、ネットワークが切れたかもしれません。",
            "その時刻に、Targetとネットワークで何があったかを確認します。",
          ],
          [
            t.history.notSaving("‹理由›"),
            "ディスクがいっぱいか、ファイルに書けないか、壊れているかもしれません。",
            "理由を読みます。空きを作るか、--historyで別のファイルを指定してzri serveを起動します。",
          ],
        ],
      },
      boot: {
        shows: "FWの起動で、初期化処理ごとにかかった時間です。保存した結果との比較もできます。",
        values: [
          [t.boot.main, "main()に到達するまでの時間です。"],
          [t.boot.ready, "アプリがzri_app_ready()を呼ぶまでの時間です。"],
          [t.boot.level, "Zephyrの初期化の段階です。EARLY、PRE_KERNEL_1、PRE_KERNEL_2、POST_KERNEL、APPLICATION、SMPの順に進みます。"],
          [t.boot.time, `その処理にかかった時間です。「${t.notMeasurable}」は、そのとき時計を信頼できなかったことを表し、0ではありません。`],
          [t.boot.failed(-5), "初期化処理がエラーを返しました。この例の番号は-5です。"],
          [t.comparison.slowerMark, `時間の増加が、${COMPARE_LIMITS.percent}%と${COMPARE_LIMITS.ms} msの両方を超えました。この範囲は変えられます。`],
          [t.usage.moreMark, `zri usageの結果では、メモリの増加が${COMPARE_LIMITS.percent}%と${COMPARE_LIMITS.bytes} bytesの両方を超えたか、CPU使用率の増加が${COMPARE_LIMITS.cpu} pointsを超えました。`],
        ],
        reading: [
          "時間は、電源投入からではなく、時間のある最初の処理から数えます。",
          `「${t.boot.slowestFirst}」を選ぶと、時間のかかる処理が分かります。`,
        ],
        table: [
          [
            "保存した結果より、処理の時間が長い",
            "FWの変更で、その処理が遅くなったかもしれません。デバイスを待つ時間が、起動のたびに違うこともあります。",
            "何回か起動して比べ直します。その後、その処理の変更を確認します。",
          ],
          [
            "1つの処理が全体の時間の多くを占める",
            "ハードウェアを待っているか、アプリが動く前に長い仕事をしているかもしれません。",
            "そのドライバーや関数のコードを確認します。後でスレッドで行えないかを検討します。",
          ],
          [
            t.boot.failed(-5),
            "その処理が用意するデバイスや部品が、使えないかもしれません。",
            "エラー番号を調べ、Targetのコンソールを読みます。",
          ],
          [
            t.boot.notCalled,
            "アプリがzri_app_ready()を呼んでいないか、そこまで進んでいないかもしれません。",
            "仕事を始められるところで、スレッドから1回呼びます。Targetのコンソールを確認します。",
          ],
        ],
      },
      trace: {
        shows: "選んだ短い時間に、スレッドと割り込みがいつ動いたかを記録します。",
        values: [
          [t.trace.recordFor, "記録する長さ(ミリ秒)です。その前にTargetのバッファーがいっぱいになることがあります。"],
          [t.trace.save, "記録したファイルです。Perfettoで開くと、イベントが時刻順に見られます。"],
        ],
        reading: [
          "CPUの使用率では分からない、処理が遅れた原因を調べるときに使います。",
          "記録中、Targetはほかに何も送らないので、ほかの画面の値は変わりません。",
        ],
        table: [
          [
            t.trace.full("‹件数›"),
            "イベントがバッファーに入りきりませんでした。記録した時間の初めの部分しかありません。",
            "記録する長さを短くするか、CONFIG_ZRI_TRACE_BUFFER_SIZEを大きくします。",
          ],
          [
            t.trace.cannot("‹理由›"),
            "FWにトレースの機能がないか、zri serveがZephyrのソースを持っていないのかもしれません。",
            "理由を読みます。必要なものが書いてあります。",
          ],
          [
            "トレースで、周期スレッドの動き始めが遅れている",
            "ほかのスレッドか割り込みがCPUを使っていたか、データやロックを待っていたかもしれません。",
            "動き始める直前に何が動いていたかを確認します。コマンドなら、--saveを付けたzri traceで保存してzri intervalsを使うと、最も長い間隔についてこれが分かります。",
          ],
        ],
      },
    },
    sources: {
      cpu: [
        "直近の2回の報告の間の平均なので、短い間の山は見えません。",
        "処理を待っている間、Zephyrはアイドルスレッドを動かします。",
        `時間を使ったスレッドは、${t.nav.threads}の画面で分かります。native_simでは測れません。`,
      ],
      heap: [
        "使用中にはヒープの管理領域も含まれるので、確保した量より少し多く増えます。",
        "空きは細かく分かれていることがあります。合計では足りていても、大きな確保が失敗することがあります。",
      ],
      slab: [
        "ブロックは同じ大きさなので、空きが細かすぎて使えなくなることはありません。",
        `「${t.metrics.mostUsed}」は、CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATIONがあるときだけ測ります。`,
      ],
      stats: ["増え続ける値と、増減する値があります。Zephyrは、どちらかを区別しません。"],
      net: [
        "このツールの通信も数えるので、アプリが何も送らなくても値が増えます。",
        "0の値は、表示を選ぶまで隠します。",
      ],
    },
  };
}

export const ja: Messages = {
  language: "言語",
  nav: { overview: "概要", metrics: "メトリクス", threads: "スレッド", history: "履歴", boot: "起動", trace: "トレース", help: "ヘルプ" },
  helpLink: "この画面の見方",
  banner: "シミュレーター: ここに表示する時間と負荷は、実機の性能ではありません。",
  reload: "再読み込み",
  status: {
    silent: "zri serveが応答しません",
    otherVersion: "別のバージョンです",
    starting: "開始しています",
    connected: "接続中",
    recording: "トレースを記録中",
    disconnected: "切断",
    no_target: "接続先なし",
  },
  stale: {
    silent: "zri serveが応答しません。動いていることを確認してください。",
    recording: "Targetは、トレースの記録中は何も送りません。",
    noConnection: (why) => `Targetに接続できません: ${why ?? "まだ接続していません"}`,
    from: (time) => `下の値は${time}のものです。`,
  },
  page: {
    waiting: "最初のデータを待っています。",
    loading: "読み込んでいます。",
    silent: "zri serveが応答しません",
    silentSentence: "zri serveが応答しません。",
    otherVersion: "zri serveが別のバージョンになりました。このページを再読み込みしてください。",
    noValues: "Targetから値が届いていません",
  },
  reason: japaneseReason,

  target: {
    title: "接続先",
    none: "接続先がまだありません。Targetのアドレスを入力すると接続します。履歴と、保存した結果の比較は、接続先がなくても使えます。",
    firmware: (fw, board, zephyr) => `FW ${fw}、ボード ${board}、Zephyr ${zephyr}`,
    noFirmware: "FWの情報はまだありません",
    at: (firmware, address) => `${firmware}、接続先 ${address}`,
    runningFor: (time) => `、起動から${time}`,
    change: "接続先を変える",
    address: "Targetのアドレス",
    connect: "接続",
    withoutPort: "ポートを省くと4243です。",
    wrongAddress: "名前かIPv4アドレスを入力してください。例: 192.0.2.1、192.0.2.1:4243",
    notChanged: (why) => `変えていません: ${why}`,
  },

  noData: (why) => `データがありません: ${why}`,
  notMeasured: "未計測",
  notMeasurable: "計測不可",
  memory: { heap: "ヒープ", slab: "メモリスラブ" },
  warnings: {
    title: "警告",
    stack: (name, share, used, size) => `${name}は、スタックの${share}を使いました(${size}のうち${used})。`,
    restarted: (count, from, to) =>
      `Targetが${count}回再起動しました。直近では、${from}から${to ?? "現在"}までのデータがありません。`,
    noNames: (why) => `ELFファイルに問題があるため、名前を表示しません: ${why}`,
    nearlyFull: (name, since, free) =>
      `${name}は使い切りそうです。空きが${since}から減り続け、戻りません。空きは${free}です。`,
    runningOut: (name, since, leftMs) =>
      `${name}の空きが${since}から減り続けています。このままだと、${duration(leftMs)}で使い切ります。`,
  },
  overview: { load: (cpu) => `CPU ${cpu}の負荷`, fullest: "使用率の高いメモリ", busiest: "CPUを使っているスレッド" },
  sources: {
    cpu: "CPU負荷",
    threads: "スレッド",
    heap: "ヒープ",
    slab: "メモリスラブ",
    stats: "アプリとドライバーの統計",
    net: "ネットワーク",
  },
  about: {
    cpu: {
      what: "CPUが、することを待たずに、処理をしていた時間の割合です。",
      watch: "100%近くが続くときは注意してください。優先度(どれを先に動かすかの順位)の低い処理が遅れるか、動けなくなるかもしれません。",
      columns: "「負荷」は、CPUごとのこの割合です。",
    },
    heap: {
      what: "プログラムが、動作中に必要な大きさだけ借りて、使い終わったら返すメモリです。",
      watch: "空きが減り続けて戻らないときは、返し忘れを疑ってください。0に近いときは、次に借りようとして失敗するかもしれません。",
      columns: "「使用中」は今借りている量、「空き」は残りの量、「最大使用量」は起動してから一度に使った量のうち、最も多いものです。",
    },
    slab: {
      what: "前もって同じ大きさのブロック(区切り)に分けておき、プログラムが1個ずつ借りて返すメモリです。",
      watch: "使用率が100%のときは注意してください。次にブロックを借りようとすると、失敗するか、返されるまで待ちます。",
      columns: "「使用中」は今借りている量、「空き」は残りの量、「最大使用量」は起動してから一度に使った量のうち、最も多いものです。",
    },
    stats: {
      what: "アプリやドライバー(センサーなどの機器を動かすプログラム)が、STATS(Zephyrが持つ、そのような数の一覧)に登録した回数や量です。何を表すかは、登録したプログラムが決めます。",
      watch: "エラーの件数が増えるときや、仕事があるのに処理の件数が増えないときは注意してください。",
      columns: "「変化」は、1つ前の報告(Targetが前回送った値)からの差です。",
    },
    net: {
      what: "ネットワークインターフェース(イーサネットなど、ネットワークへの出入り口)ごとの、送受信した量とエラーの数です。このツール自身の通信も含みます。",
      watch: "エラー、捨てたデータ、送り直したデータの数が増え続けるときは注意してください。",
      columns: "「変化」は、1つ前の報告(Targetが前回送った値)からの差です。",
    },
  },
  hint: (title) => `${title}の説明`,
  help: helpJa,
  metrics: {
    trend: "推移",
    name: "名前",
    cpu: "CPU",
    load: "負荷",
    used: "使用中",
    free: "空き",
    mostUsed: "最大使用量",
    value: "値",
    change: "変化",
    moreHeaps: "ほかにもヒープがあるかもしれません。この注意が消えるまで、CONFIG_SYS_HEAP_ARRAY_SIZEを大きくしてください。",
    moreSlabs: (count) =>
      `ほかの${count}個のメモリスラブは記録していません。記録するには、CONFIG_ZRI_METRICS_SLABS_MAXを大きくしてください。`,
    nearlyUsedUp: "使い切りそう",
    fullIn: (leftMs) => `${duration(leftMs)}で使い切り`,
    usedIn: (name) => `${name}の使用量`,
    changeSince: "1つ前の報告からの変化",
    choose: "推移を見るには、下の値を選んでください。",
    notCollected: (needs) => `集めていません。FWに必要な設定: ${needs}`,
    none: "FWにはありません。",
    showZeros: (count) => `値が0の${count}個も表示する`,
  },
  threads: {
    title: "スレッド",
    name: "名前",
    cpu: "CPU",
    priority: "優先度",
    stackUsed: "スタック使用量",
    stackSize: "スタックサイズ",
    stackLow: "スタック残りわずか",
    stackLowNote: (limit) => `スタック残りわずか: スレッドが、これまでにスタックの${limit}%を超えて使いました。`,
    lost: (count) =>
      `ほかの${count}本のスレッドは記録していません。記録するには、CONFIG_ZRI_THREADS_MAXを大きくしてください。`,
  },
  chart: {
    noData: "データなし",
    range: (low, high) => `${low}から${high}`,
    average: (low, high, average) => `${low}から${high}、平均${average}`,
    label: (title) => `${title}の推移。左右の矢印キーで値を読めます。`,
    table: "表で表示する",
    time: "時刻",
  },

  boot: {
    title: "起動",
    running: "動作中のFWの起動",
    main: "main()に到達するまで",
    ready: "利用可能になるまで",
    unknown: "不明",
    notReached: "まだ到達していません",
    notCalled: "zri_app_ready()が呼ばれていません",
    countedFrom: (step, name) => `電源投入からではなく、${step}番目の処理(${name})の開始から数えています。`,
    slowestFirst: "遅い順に並べる",
    save: "この結果を保存",
    needsElf: "保存と比較をするには、--elfで動作中のビルドのファイルを指定して、zri serveを起動してください。",
    level: "レベル",
    time: "時間",
    function: "関数",
    failed: (result) => `失敗 (${result})`,
    lost: (count) =>
      `ほかの${count}件の処理は記録していません。記録するには、CONFIG_ZRI_BOOT_RECORDSを大きくしてください。`,
  },
  compare: {
    title: "比較",
    slower: "何が遅くなったか",
    more: "何の使用量が増えたか",
    old: "前の結果",
    new: "後の結果",
    chooseFile: "ファイルを選択",
    noFile: "選択されていません",
    withRunning: "動作中のFWと比べる",
    allowMemory: "メモリの増加の許容範囲:",
    allowTime: "時間の増加の許容範囲:",
    or: "%または",
    bytes: "許容するバイト数",
    bytesAnd: "bytes、",
    cpuBy: "CPU使用率の増加の許容範囲:",
    points: "points",
    ms: "許容するms",
    compare: "比較する",
    usageNote: "これはzri usageの結果です。比べるには、後の結果として2つ目のファイルを選んでください。",
    cannot: (why) => `比較できません: ${why}`,
    chooseResult: (which) => `${which === "old" ? "前" : "後"}の結果を選んでください。`,
    notJson: (file) => `${file}は保存した結果ではありません。JSONではありません。`,
  },
  comparison: {
    notReady: "利用可能になりません: 後の結果は、zri_app_ready()が呼ばれる前に保存されたか、呼ばれないFWのものです。",
    slower: (names) => `遅くなりました: ${names}`,
    nothingSlower: "許容範囲を超えて遅くなった処理はありません。",
    simulatorTimes: "少なくとも一方はシミュレーターの結果です。その時間は、実機の性能ではありません。",
    changed: "時間が変わった処理",
    reached: "到達するまでの時間",
    notComparable: "比べられない項目",
    added: "追加",
    removed: "削除",
    anotherResult: "戻り値が変わった処理",
    newlyFailed: "新たに失敗",
    sameTime: (count) => `時間が同じ処理: ${count}`,
    slowerMark: "遅くなった",
    name: "名前",
    old: "前",
    new: "後",
    difference: "差",
    oldOrigin: (origin) => `前: ${origin}`,
    newOrigin: (origin) => `後: ${origin}`,
    origin: (fw, board, zephyr, time) => `FW ${fw}、ボード ${board}、Zephyr ${zephyr}、取得 ${time}`,
    ready: "利用可能",
  },
  usage: {
    lacking: (kinds) =>
      `すべては判定できません: 前の結果にある${kinds.join("と")}の使用量が、後の結果にありません。同じ設定で両方をビルドしてください。`,
    kinds: { threads: "スレッド", heaps: "ヒープ" },
    usesMore: (names) => `使用量が増えました: ${names}`,
    cpuOf: (name) => `${name}のCPU`,
    stackOf: (name) => `${name}のスタック`,
    nothingMore: "許容範囲を超えて使用量が増えたものはありません。",
    simulatorCpu: "少なくとも一方はシミュレーターの結果です。そのCPU使用率は、実機の性能ではありません。",
    measured: (old, now) => `測った期間: 前は${old}、後は${now}`,
    period: (length, start) => `起動の${start}後から${length}間`,
    cpu: "CPU",
    stacks: "スタックの最大使用量",
    heaps: "ヒープの最大使用量",
    stackSizes: "スタックサイズの変更",
    allButIdle: "(アイドル以外の全体)",
    item: (kind, name) => `${kind === "thread" ? "スレッド" : "ヒープ"} ${name}`,
    points: (value) => `${value} points`,
    moreMark: "増えた",
  },
  trace: {
    title: "トレース",
    heading: "スレッドと割り込みの動きを記録する",
    recordFor: "記録する長さ",
    start: "記録開始",
    cannot: (why) => `今は記録できません: ${why}`,
    notStarted: (why) => `開始していません: ${why}`,
    note: "Targetは、記録中はほかに何も送りません。残るのは最後のトレースだけなので、次の記録を始める前や接続先を変える前に保存してください。",
    recording: (ms) => `${ms} ms間、記録中`,
    converting: "トレースを変換中",
    failed: (why) => `前回の記録は失敗しました: ${why}`,
    events: (events, ms) => `${ms} msで${events}件のイベント`,
    full: (lost) =>
      `バッファーがいっぱいになり、その後の${lost}件のイベントは記録されていません。記録する長さを短くするか、CONFIG_ZRI_TRACE_BUFFER_SIZEを大きくしてください。`,
    save: "trace.jsonを保存",
    openAt: "して、",
    opened: "で開いてください。",
  },
  history: {
    title: "履歴",
    run: "記録",
    runs: "記録の一覧",
    heading: "Targetの記録",
    notSaving: (why) => `今は保存できていません: ${why}`,
    empty: "まだ何も保存していません。Targetの最初のデータから記録が始まります。",
    note: (used, limit, file) =>
      `1つの記録は、Targetが再起動するまでです。${file}の使用量は${limit}のうち${used}です。上限を超えると、古いデータから消します。`,
    start: "開始",
    end: "終了",
    length: "長さ",
    firmware: "FW",
    board: "ボード",
    address: "アドレス",
    goesOn: "継続中",
    heading2: (fw, board) => `FW ${fw}、ボード ${board}`,
    at: (zephyr, address) => `Zephyr ${zephyr}、接続先 ${address}`,
    interval: (ms) => `、約${ms} msごとに報告`,
    simulator: "これはシミュレーターの値です。実機の性能ではありません。",
    value: "値",
    whole: "記録全体",
    day: "直近の1日",
    hour: "直近の1時間",
    latest: "最新のデータを読み込む",
    from: "開始",
    to: "終了",
    drag: "グラフ上をドラッグしても拡大できます。",
    falls: "空きが減り続けたメモリ",
    looking: "記録を調べています。",
    noFalls: "この記録には、空きが減り続けたメモリはありません。",
    name: "名前",
    since: "減り始め",
    until: "警告の終わり",
    freeThen: "そのときの空き",
    endOfRun: "記録の最後",
    noGaps: "この記録に、データが途切れた期間はありません。",
    gaps: "データが途切れた期間",
    why: "理由",
    reasons: {
      disconnected: "Targetに接続していませんでした。",
      stopped: "zri serveが動いていませんでした。",
      recording: "Targetがトレースを記録していました。",
      not_saved: "履歴を保存できませんでした。",
    },
    fields: {
      percent: "負荷",
      cpu_percent: "CPU",
      stack_used: "スタック使用量",
      stack_size: "スタックサイズ",
      most_used: "最大使用量",
      used: "使用中",
      free: "空き",
      priority: "優先度",
    },
    label: (source, name, field) => `${source === "cpu" ? "CPU " : ""}${name}: ${field}`,
  },
};

export const MESSAGES: Record<Language, Messages> = { en, ja };

/** Say why, in the language of these messages. Without a kind that they know, it is the English text. */
export function say(t: Messages, text: string, why?: Why | null): string {
  if (!why) return text;
  const own = why.kind.startsWith("page_") ? (t.page as Record<string, string>)[why.kind.slice(5)] : null;
  return own ?? t.reason(why) ?? text;
}

/** What the page says by itself, as an answer that has no data. */
export const pageSays = (name: keyof Messages["page"]) => ({
  data: null,
  missing: en.page[name],
  why: { kind: `page_${name}`, values: {} },
});
