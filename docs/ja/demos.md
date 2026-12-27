# デモ

[English](../demos.md) | [READMEに戻る](../../README.ja.md)

ボードがなくてもツールを試せるように、値が変わる小さなアプリを用意しています。どれも毎回同じように動くので、ここに書いてあるとおりの様子を見られます。

デモは普通のZephyrアプリで、このツールのためのコードは1行も入っていません。Agentは、[自分のアプリに加えるとき](board.md#アプリを変えずに試す)と同じように、ビルドコマンドで加えます。

## デモを動かす

[Board側](board.md)に書いたZephyrの環境と、このリポジトリのcloneが必要です。`<リポジトリ>`は、そのフォルダーに読み替えてください。どのデモもポート4243を使うので、1つずつ動かします。

**端末1: Board側。** `<デモ>`をデモの名前に読み替えてください。QEMUを終えるときは、Ctrl+Aに続けてXを押します。

```sh
cd ~/zephyrproject && source .venv/bin/activate
west build -p -S zri -b qemu_x86 -d ~/zri-try <リポジトリ>/target/samples/<デモ> -- -DEXTRA_ZEPHYR_MODULES=<リポジトリ>/target
west build -d ~/zri-try -t run
```

**端末2: Host側。** 先に、Hostを[入れて](host.md#用意する)おきます。

```sh
zri serve 127.0.0.1 --elf ~/zri-try/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

その後、<http://127.0.0.1:8243/>を開きます。

デモは`qemu_x86`用です。`native_sim`では、CPUの負荷とスレッドを見られません。実機では、まだ誰も動かしていません。QEMUでの時間と負荷は、実機の性能を表しません。

## pipeline: 増えたり減ったりする負荷

3つのスレッドがデータを受け渡します。1つ目が1秒に100回測り、2つ目が処理し、3つ目が送ります。仕事の量は15秒ごとに、少ない、普通、多いの順に変わり、また最初に戻ります。

| 見るところ | 様子 |
|---|---|
| Overview | CPUの負荷が段階的に上がり(私たちが動かしたときは約11%、36%、66%)、元に戻る。`results_heap`と`samples_slab`も、一緒に増減する |
| Threads | 仕事が少ない間は、`process_thread`と`send_thread`がほぼ同じ。多い間は、`process_thread`が最も使う |
| Metrics、History | `pipeline: phase`は0、1、2のどれか。`pipeline: sent_bytes`は段階が進むほど速く増えるが、`pipeline: measured`はいつも1秒に約100ずつ増える |

**分かること:** どの値が一緒に動くかです。負荷、メモリ、送ったバイト数は同時に増えますが、測った回数は変わりません。つまり、回数が増えたのではなく、1回あたりの仕事が重くなっています。

## leak: 戻ってこないメモリ

1つのスレッドが1秒に約9個のメッセージを扱い、2つの間違いをします。5個に1個は、使ったメモリを返しません。また、入れ子になったメッセージを、深さを制限せずに読みます。メッセージは、5秒ごとに1段ずつ深くなります。

| 見るところ | 様子 |
|---|---|
| Overview | 約1分後に、`reader_thread`のスタックの残りが少ないという警告が出る。`messages_heap`が、使用率の最も高いメモリになる。約100秒後に、`messages_heap`が減り続けているという2つ目の警告が、使い切るまでの時間の目安と一緒に出る |
| Metrics、History | `messages_heap`の空きが減る一方で、約3分で使い切る。その後は`messages: no_memory`が増え、`messages: handled`は止まる。警告が出た後は、Historyの**Memory that kept falling**にも`messages_heap`が並ぶ |
| Threads | `reader_thread`が、CPUはほとんど使わないのに、スタックをだんだん深く使う |

**分かること:** メモリの返し忘れは、値が一度低くなることではなく、線が上に戻らないことに表れます。ダッシュボードは、このような線を自動で見つけ、FWが動けなくなるまでの時間の目安を示します。CPUの負荷を見ても、気づけません。

**間違いを直すと:** 最初のコマンドの末尾に`-DCONFIG_LEAK_FIXED=y`を付けてビルドします。`messages_heap`はメッセージを扱うたびに空に戻り、どちらの警告も出ません。断った深いメッセージの数が`messages: too_deep`に出ます。

## late: 待たされるスレッド

`control_thread`は、10 msごとにモーターを制御します。`save_thread`は、100 msごとに記録を保存し、1回に15 msかかります。間違いは、`save_thread`の優先度のほうが高いことです。そのため、モーターの制御が待たされます。

| 見るところ | 様子 |
|---|---|
| Threads | 優先度は、`save_thread`が4、`control_thread`が5。数の小さいほうが先に動く |
| Metrics、History | `motor: missed`が1秒に約10ずつ増える。`save_thread`が動くたびに、周期を1回逃している |
| Trace | 300 ms記録する(1秒ではバッファーに入りきらない)。`trace.json`を開くと、`control_thread`が動くはずのところで`save_thread`が3回動いている |

原因は、`intervals`コマンドが名前で示します。Targetは一度に1つの相手としかつながらないので、先に`serve`をCtrl+Cで終えてください。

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

**分かること:** スレッドが遅れたこと、遅れの長さ、その間にCPUを使っていたスレッドです。負荷は約25%しかないので、CPUの速さは足りていて、動く順番だけが間違っています。

**間違いを直すと:** 最初のコマンドの末尾に`-DCONFIG_LATE_FIXED=y`を付けてビルドします。`save_thread`の優先度が6になり、`motor: missed`は増えず、`control_thread`が待つのは1 ms未満になります。ただし、計算機が混雑しているとQEMU自体がときどき遅れるので、周期を逃すことがあります。

## slow_boot: 遅くなった初期化処理

`main()`の前に、3つの処理がアプリの準備をします。ある設定を付けると、そのうちの`check_storage`が、1ブロックだけでなく保存領域の全体を調べるようになります。

1. 上の手順でデモを動かし、Boot画面で**Save this result**を選びます。
2. QEMUを終えます。最初のコマンドの末尾に`-DCONFIG_SLOW_BOOT_CHECK_ALL=y`を付けてビルドし直し、動かします。画面は自動でつなぎ直します。
3. Boot画面の **What got slower?** で、保存したファイルを選び、**Compare**を選びます。

| 見るところ | 様子 |
|---|---|
| Boot(**Slowest first**を選ぶ) | 変える前の`check_storage`は、数msかかるいくつかの処理の1つ。変えた後は約40 msで、一番上に来る |
| Bootの**What got slower?** | 約4 msだった`check_storage`に、遅くなった印が付く。その後に始まる`main()`にも付く。`load_settings`と`calibrate_sensor`は変わらない |

**分かること:** 起動が遅くなったことだけでなく、どの処理が遅くしたかです。CIでは、[`compare`](host.md#遅くなった処理)コマンドで同じことを確かめられます。

計算機が混雑していると、`net_init`など、ほかの処理も遅く見えることがあります。もう一度比べると、毎回遅いのは`check_storage`だけです。
