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

**端末2: Host側。** cloneでは、ダッシュボードの画面を[一度ビルド](../../web/README.md)しておく必要があります。画面がなければ、`metrics`と`threads`のコマンドを使ってください。

```sh
cd <リポジトリ>/host
python3 -m zri serve 127.0.0.1 --elf ~/zri-try/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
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
| Overview | 約1分後に、`reader_thread`のスタックの残りが少ないという警告が出る。`messages_heap`が、使用率の最も高いメモリになる |
| Metrics、History | `messages_heap`の空きが減る一方で、約3分で使い切る。その後は`messages: no_memory`が増え、`messages: handled`は止まる |
| Threads | `reader_thread`が、CPUはほとんど使わないのに、スタックをだんだん深く使う |

**分かること:** メモリの返し忘れは、値が一度低くなることではなく、線が上に戻らないことに表れます。FWが動けなくなるまでの残り時間も読み取れます。CPUの負荷を見ても、気づけません。

**間違いを直すと:** 最初のコマンドの末尾に`-DCONFIG_LEAK_FIXED=y`を付けてビルドします。`messages_heap`はメッセージを扱うたびに空に戻り、警告は出ません。断った深いメッセージの数が`messages: too_deep`に出ます。
