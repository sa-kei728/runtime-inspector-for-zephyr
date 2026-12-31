# FWのインターフェイス: Cの関数と設定

[English](../../interfaces/target.md) | [インターフェイスの仕様](README.md)

`target/`のモジュールのうち、アプリとそのビルドから使えるものです。`target/include/zri/`のヘッダーにあるCの関数と、`CONFIG_ZRI_`で始まるKconfigの設定があります。`target/src/`の中はすべて内部のもので、いつでも変わることがあります。

アプリにモジュールを加える手順は、[Board側](../board.md#自分のアプリに加える)にあります。

## Cの関数

モジュールの関数は次のとおりです。公開しているマクロはありません。

| 関数 | ヘッダー |
|---|---|
| `zri_app_ready` | `zri/boot.h` |

### zri_app_ready

```c
#include <zri/boot.h>

void zri_app_ready(void);
```

アプリが利用可能になったことを、起動の記録に知らせます。この呼び出しまでの時間は、`ready`として表示されます。

- スレッドから呼びます。引数も戻り値もありません。
- 数えるのは最初の呼び出しだけです。2回目からは何もしません。
- `CONFIG_ZRI_BOOT`が無効なら中身のないインライン関数になるので、呼び出しはコードに残したままで構いません。
- Agentがなくても呼べます。ただし、時刻をHostに送るのはAgentだけです。
- ヘッダーは、モジュールを加えたビルドにだけあります。C++からもincludeできます。

## 設定

`prj.conf`に書くか、ビルドコマンドに`-DCONFIG_ZRI_THREADS_MAX=64`のように`-D`で指定します。

- **既定値**は、何も指定しないときの値です。`-S zri`のようなスニペットや`CONFIG_ZRI_ALL`が、有効にすることがあります。
- **必要なもの**は、その設定が現れて有効のまま残るために必要な指定です。足りないと、Kconfigは設定を無効のままにし、自分で指定していれば警告を出します。

### Agent

Agentは、Hostを待って報告を送る1つのスレッドです。認証と暗号化はありません。ポートに届く相手は、誰でも報告を読み、記録を始められます。開発用のビルドでだけ有効にし、信頼できるネットワークで使ってください。

| 設定 | 型 | 既定値 | 範囲 | 必要なもの | 内容 |
|---|---|---|---|---|---|
| `CONFIG_ZRI_AGENT` | bool | `n` | - | `CONFIG_NET_SOCKETS`、`CONFIG_NET_IPV4`、`CONFIG_NET_TCP` | AgentをFWに組み込む。リンカーがGNU ldやLLDのように`--build-id`に対応している必要がある。FWのバージョンは、アプリの`VERSION`ファイルから決まる |
| `CONFIG_ZRI_AGENT_TCP_PORT` | int | `4243` | 1–65535 | `CONFIG_ZRI_AGENT` | AgentがIPv4で待つTCPポート。同時につなげるHostは1つ。`qemu_x86`では、QEMUが転送するポート(`CONFIG_NET_QEMU_USER_EXTRA_ARGS`)も合わせて変える |
| `CONFIG_ZRI_AGENT_BEAT_INTERVAL_MS` | int | `1000` | 1–3600000 | `CONFIG_ZRI_AGENT` | beatの間隔(ミリ秒)。スレッドとメトリクスは、beatのたびに送る。Hostは10秒間何も届かないとあきらめるので、長くするときは`--timeout`で上限を上げる |
| `CONFIG_ZRI_AGENT_STACK_SIZE` | int | `2560 if RISCV && !64BIT; 2304 if X86 && !X86_64 && ZRI_TRACE; 2048` | - | `CONFIG_ZRI_AGENT` | Agentのスレッドのスタックの大きさ(バイト)。既定は、32ビットのRISC-Vでは2560、32ビットのx86で`CONFIG_ZRI_TRACE`が有効なら2304、ほかは2048。2048より、RAMをそれぞれ512バイト、256バイト多く使う |
| `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE` | bool | `n` | - | `CONFIG_ZRI_AGENT` | Agentのスレッドの優先度を自分で選ぶ。無効なら、アプリをなるべく妨げないように、アプリの中で最も低い優先度になる。その場合、休まないスレッドがあるとAgentが動けず、Hostに何も表示されない |
| `CONFIG_ZRI_AGENT_PRIORITY` | int | `0` | - | `CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE` | AgentのスレッドのZephyrの優先度。数が小さいほど高い |

### まとめて有効にする

| 設定 | 型 | 既定値 | 範囲 | 必要なもの | 内容 |
|---|---|---|---|---|---|
| `CONFIG_ZRI_ALL` | bool | `n` | - | `CONFIG_ZRI_AGENT` | トレース以外のすべての報告を有効にする。`CONFIG_ZRI_BOOT`、`CONFIG_ZRI_THREADS`、`CONFIG_ZRI_METRICS`と、メトリクスに使うZephyrの設定が対象。ボードでできないものと、アプリが無効にしたものは、無効のまま。`CONFIG_SYS_HEAP_ARRAY_SIZE`の既定値は8になる。`CONFIG_ZRI_BOOT`にはZephyrのトレース機能も必要だが、この設定では有効にならない |

スニペット`-S zri`は、`CONFIG_ZRI_AGENT`、`CONFIG_ZRI_ALL`、Agentに必要なネットワークの設定、CTF形式のZephyrのトレース機能、`CONFIG_ZRI_TRACE`を指定します。アプリの`prj.conf`より後に読まれ、そちらより優先されます。

### 起動の記録

| 設定 | 型 | 既定値 | 範囲 | 必要なもの | 内容 |
|---|---|---|---|---|---|
| `CONFIG_ZRI_BOOT` | bool | `n` | - | `CONFIG_TRACING_USER`か`CONFIG_TRACING_CTF`。`CONFIG_BOOTARGS`が無効 | 初期化処理ごとの時間と結果、`main()`が始まる時刻、[`zri_app_ready()`](#zri_app_ready)の時刻を記録する。リンカーがGNU ldやLLDのように`--wrap`に対応している必要がある |
| `CONFIG_ZRI_BOOT_RECORDS` | int | `64` | 1–1024 | `CONFIG_ZRI_BOOT` | 記録する初期化処理の数。超えた分は件数だけを数える。32ビットのTargetでは、1件につきRAMを32バイト使う |

### スレッドの監視

| 設定 | 型 | 既定値 | 範囲 | 必要なもの | 内容 |
|---|---|---|---|---|---|
| `CONFIG_ZRI_THREADS` | bool | `n` | - | `native_sim`などの`CONFIG_ARCH_POSIX`のボードではないこと | Hostが接続している間、スレッドごとの優先度、CPU時間、スタックの使用量を報告する。`CONFIG_INIT_STACKS`、`CONFIG_THREAD_MONITOR`、`CONFIG_THREAD_STACK_INFO`、`CONFIG_THREAD_RUNTIME_STATS`と、自分で無効にしなければ`CONFIG_THREAD_NAME`を有効にする。32ビットのTargetでは、スレッドごとにRAMが最大80バイト増える |
| `CONFIG_ZRI_THREADS_MAX` | int | `32` | 1–1024 | `CONFIG_ZRI_THREADS` | 報告するスレッドの数。超えた分は件数だけを数える。32ビットのTargetでは、1件につきRAMを24バイトと`CONFIG_THREAD_MAX_NAME_LEN`バイト使う |

カーネルのスレッドの一覧を読んでいる間にスレッドが終了し、そのメモリがすぐに再利用されると、一覧を読む処理が終わらないことがあります。スレッドの作成と終了を繰り返すアプリでは注意してください。

### メトリクス

モジュールは、Zephyr自身が集めた値を報告します。Zephyrの収集は有効にしません。種類ごとに、必要なものを指定すると現れます。

| 設定 | 型 | 既定値 | 範囲 | 必要なもの | 内容 |
|---|---|---|---|---|---|
| `CONFIG_ZRI_METRICS` | bool | `n` | - | - | Hostが接続している間、Zephyrのメトリクスを報告する |
| `CONFIG_ZRI_METRICS_HEAP` | bool | `y` | - | `CONFIG_ZRI_METRICS`、`CONFIG_SYS_HEAP_RUNTIME_STATS`、1以上の`CONFIG_SYS_HEAP_ARRAY_SIZE` | ヒープの使用量。分かるのは、最初の`CONFIG_SYS_HEAP_ARRAY_SIZE`個のヒープだけ。アプリがヒープのメモリを後で別の用途に戻す場合は無効にする。Zephyrの一覧にはそのヒープが残る |
| `CONFIG_ZRI_METRICS_SLAB` | bool | `y` | - | `CONFIG_ZRI_METRICS`、`CONFIG_OBJ_CORE_MEM_SLAB`(`CONFIG_OBJ_CORE`で有効になる) | メモリスラブの使用量。最大の使用量が分かるのは、`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION`が有効なときだけ |
| `CONFIG_ZRI_METRICS_SLABS_MAX` | int | `32` | 1–1024 | `CONFIG_ZRI_METRICS_SLAB` | 報告するメモリスラブの数。超えた分は件数だけを数える。32ビットのTargetでは、1件につきRAMを16バイト使う |
| `CONFIG_ZRI_METRICS_CPU` | bool | `y` | - | `CONFIG_ZRI_METRICS`、`CONFIG_SCHED_THREAD_USAGE_ALL`(`CONFIG_THREAD_RUNTIME_STATS`で有効になる)。`native_sim`などの`CONFIG_ARCH_POSIX`のボードではないこと | CPUごとの負荷 |
| `CONFIG_ZRI_METRICS_STATS` | bool | `y` | - | `CONFIG_ZRI_METRICS`、`CONFIG_STATS` | アプリとドライバーがZephyrに登録した統計。`CONFIG_STATS_NAMES`が無効なら、値の名前は`s0`、`s1`のようになる |
| `CONFIG_ZRI_METRICS_NET` | bool | `y` | - | `CONFIG_ZRI_METRICS`、`CONFIG_NET_STATISTICS_USER_API`、`CONFIG_NET_STATISTICS_PER_INTERFACE` | インターフェースごとのネットワーク統計。Agent自身の通信も含まれる |

### トレースの記録

トレースの記録は、Zephyrがトレースの出力先として用意している選択肢の1つです(choiceの`TRACING_BACKEND_CHOICE`)。1つのビルドで使えるのは、これか別の出力先のどちらかです。

| 設定 | 型 | 既定値 | 範囲 | 必要なもの | 内容 |
|---|---|---|---|---|---|
| `CONFIG_ZRI_TRACE` | bool | `n` | - | `CONFIG_TRACING_CTF`、`CONFIG_TRACING_CTF_TIMESTAMP`、`CONFIG_TRACING_SYNC`。`CONFIG_SMP`が無効 | Hostに頼まれたときに、カーネルの動きをRAMに記録し、記録が終わってから送る。`CONFIG_TRACING_HANDLE_HOST_CMD`を有効にするので、トレースは停止した状態で始まる。Hostには、FWと同じバージョンのZephyrのソースが必要 |
| `CONFIG_ZRI_TRACE_BUFFER_SIZE` | int | `16384` | 1024–67108864 | `CONFIG_ZRI_TRACE` | トレースのバッファの大きさ(バイト)。この分のRAMを常に使う。満杯になると、残りは件数だけを数える。スレッドの切り替え1回で68バイト使う |

記録中は、各スレッドがスタックを余分に使います(`qemu_x86`では、記録機能を入れないビルドより最大292バイト多い)。モジュールは、[Zephyrの2つのスタック](#モジュールがzephyrに指定するもの内部)の既定値を上げます。アプリのスタックには余裕を持たせてください。

## 一部を外す

`CONFIG_ZRI_THREADS=n`のように`n`にします。外したものはコンパイルされません。

`CONFIG_ZRI_TRACE=n`は、choiceの1つなので扱いが違います。`CONFIG_ZRI_TRACE=y`を指定しない自分のアプリでは、何もする必要はありません。スニペットか`.conf`ファイルが`y`を指定している場合は、後から`=n`を指定しても、ビルドコマンドであっても無効になりません。代わりに次のようにします。

- ビルドコマンドに`-DCONFIG_TRACING_USER=y`を加えます。起動の記録は残ります。この場合、Zephyrはイベントのたびに利用者の関数を呼びます。関数を書かなければ何もしないので、トレースがCPUの時間、RAMのバッファ、スタックを使うことはありません。ビルドのときに、`ZRI_TRACE`に`y`を指定したが別の選択肢が選ばれた、というKconfigの警告が出ます。想定どおりで、問題ありません。
- または`CONFIG_TRACING=n`にします。起動の記録はZephyrのトレース機能を使うので、一緒に無効になります。

### CTFのトレースを別の出力先に書くとき

`CONFIG_TRACING_BACKEND_RAM=y`などで、ZephyrのCTFのトレースを、自分の目的で別の出力先に書けます。これはトレースを外す方法ではありません。Zephyrは起動から常にトレースを書き、どのスレッドもスタックを余分に使います。`idle`(`CONFIG_IDLE_STACK_SIZE`)、ログ用スレッド(`CONFIG_LOG_PROCESS_THREAD_STACK_SIZE`)、アプリのスレッドのスタックを大きくしてください。Agentのスレッド(`CONFIG_ZRI_AGENT_STACK_SIZE`)も、足りなくなることがあります。モジュールが`idle`とログ用スレッドの既定値を上げるのは、`CONFIG_ZRI_TRACE`が有効なときだけです。スタックが足りないと、FWがHostに応答しなくなることがあります。

## モジュールがZephyrに指定するもの(内部)

これはモジュールの設定ではなく、ここで選ぶものはありません。モジュールの部品が動くように、Zephyrの既定値を変えています。どのバージョンでも変わることがあります。Zephyrがアプリからの指定を許すものは、アプリが指定した値が優先されます。

| Zephyrの設定 | いつ | モジュールが指定する内容 |
|---|---|---|
| `CONFIG_TRACING_BACKEND_NAME` | `CONFIG_ZRI_TRACE` | 記録機能の名前`zri_trace`。アプリからは指定できない |
| `CONFIG_SYS_HEAP_ARRAY_SIZE` | `CONFIG_ZRI_ALL` | 既定値8 |
| `CONFIG_IDLE_STACK_SIZE` | 32ビットのx86の`CONFIG_ZRI_TRACE`。カバレッジの計測がないとき | 既定値640 |
| `CONFIG_LOG_PROCESS_THREAD_STACK_SIZE` | 32ビットのx86かRISC-Vの`CONFIG_ZRI_TRACE`。カバレッジの計測、ファイルシステムやネットワークへのログ出力、最適化の無効化、アサーション、スピンロックの検査がないとき | 既定値1280 |

モジュールは、Zephyrのchoiceである`TRACING_BACKEND_CHOICE`にも、UART、USB、POSIX、RAMの順で既定値を与えます。出力先を選ばないビルドで、トレースの記録が選ばれないようにするためです。
