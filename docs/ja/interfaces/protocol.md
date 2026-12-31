# HostとFWの間の通信

[English](../../interfaces/protocol.md) | [インターフェイスの仕様](README.md)

FWのAgent(Target)と、パソコンの`zri`(Host)が送り合うものです。自分でHostを作るときや、接続できない理由を調べるときは、この文書だけで足ります。説明するのはプロトコルのバージョン**7**([`hello`](#hello)の`proto`)です。

2つをつなぐ方法は、[Board側](../board.md#ネットワークにつなぐ)と[Host側](../host.md)の文書にあります。

## 接続

- IPv4のTCPです。Targetが待ち受け、Hostが接続します。ポートの既定は4243です([`CONFIG_ZRI_AGENT_TCP_PORT`](target.md#agent))。
- **認証も暗号化もありません。** ポートに届く相手は、誰でもデータを読み、記録を始められます。開発用のビルドを、信頼できるネットワークで使ってください。
- Targetが同時に扱うHostは1つです。ほかのHostは順番を待ち、それまで何も受け取りません。
- Targetは、接続を受け付けるとすぐに[`hello`](#hello)を送ります。始めるためにHostが送るものはありません。
- どちらからも、切断すれば接続が終わります。Targetは次の接続を待ちます。`zri`はTCPのリセットで切断します。Zephyr v4.5.1のTCPは、そうしないと接続を約20秒残すことがあり、接続の数は少ないためです。
- `zri`は、10秒間(`--timeout`)接続できないか、何も届かないと、あきらめます。

## 形式

- Targetからのメッセージは、1行に1つのJSONオブジェクトで、UTF-8です。行は改行(`\n`)で終わり、改行を含めて4096バイトまでです。
- `type`がメッセージの種類です。各メッセージのほかの項目は、必ずあります。`null`になる項目があります。
- Hostは、知らない項目を無視します。
- JSONでないデータは、[`trace`](#trace)のメッセージに続くものだけです。
- Hostが送るのは、[記録の依頼](#記録の依頼)だけです。これもJSONではありません。

## メッセージ

| メッセージ | 向き | いつ | 続くもの | 送らない場合 |
|---|---|---|---|---|
| [`hello`](#hello) | Target → Host | 初めに1回 | - | - |
| [`boot`](#boot) | Target → Host | `hello`の後に1回 | `init`が`records`件 | `CONFIG_ZRI_BOOT`が無効 |
| [`init`](#init) | Target → Host | `boot`の後 | - | `CONFIG_ZRI_BOOT`が無効 |
| [`threads`](#threads) | Target → Host | 最初の`beat`の前と、`beat`のたび | `thread`が`records`件 | `CONFIG_ZRI_THREADS`が無効 |
| [`thread`](#thread) | Target → Host | `threads`の後 | - | `CONFIG_ZRI_THREADS`が無効 |
| [`metrics`](#metrics) | Target → Host | `threads`と同じで、その後 | `metric`が`records`件 | `CONFIG_ZRI_METRICS`が無効 |
| [`metric`](#metric) | Target → Host | `metrics`の後 | - | `CONFIG_ZRI_METRICS`が無効 |
| [`beat`](#beat) | Target → Host | 一定の間隔 | - | トレースの記録中 |
| [`trace`](#trace) | Target → Host | 記録が終わったとき | データが`bytes`バイト | `CONFIG_ZRI_TRACE`が無効 |
| [`trace`の依頼](#記録の依頼) | Host → Target | Hostが記録したいとき | - | - |

## 順番

1. `hello`
2. `boot`と、その`init`
3. `threads`と、その`thread`。続けて`metrics`と、その`metric`
4. 繰り返し: `beat`と、その後に手順3のもの

FWにない部分は送りません。最初の`beat`の前と、`beat`と`beat`の間に、Hostはトレースを頼めます。Targetは、送っているものを送り終えてから依頼を読みます。その後は記録し、何も送りません。記録が終わると`trace`とデータを送り、すぐに`beat`を送って、手順4を続けます。記録中に次の[依頼](#記録の依頼)が届いていれば、その`beat`の前にもう一度記録します。

`zri`は、順番の違うメッセージをエラーにします。メッセージが予告した件数の後に受け付けるのは、次のものだけです。

| 直前 | 次に来てよいもの |
|---|---|
| `hello` | `boot`、`threads`、`metrics`、`beat`、`trace` |
| `boot` | `threads`、`metrics`、`beat`、`trace` |
| `threads` | `metrics`、`beat`、`trace` |
| `metrics` | `beat`、`trace` |
| `beat` | `threads`、`metrics`、`beat`、`trace` |
| `trace` | `beat`、`trace` |

`beat`の間隔は[`CONFIG_ZRI_AGENT_BEAT_INTERVAL_MS`](target.md#agent)で、既定は1000 msです。前の`beat`と、それに続くものを送り終えてから数えるので、設定値より少し長くなります。

## 項目

**型**はJSONの型です。`string[]`は文字列の配列です。`?`は、値が`null`になることを表します。整数(`integer`)には、小数部も指数もありません。**範囲と値**は`zri`が受け付けるもので、`-`は型のほかは調べないことを表します。`zri`は、表示できない文字を含む文字列も受け付けません。

### hello

```json
{"type": "hello", "proto": 7, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1", "trace_buffer": 16384, "build": "24f544cc8e0c8f11fec2f0be214f471bcadd6535"}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `proto` | `integer` | `7` | この通信のバージョン |
| `fw` | `string` | - | アプリの`VERSION`ファイルが示すFWのバージョン。ファイルがなければ`unversioned` |
| `board` | `string` | - | FWをビルドしたボード |
| `zephyr` | `string` | - | ビルドに使ったZephyrのバージョン |
| `trace_buffer` | `integer?` | `1–2^26` | トレースのバッファのバイト数。`null`はトレースを記録できないFW |
| `build` | `string` | 16進数の小文字40桁 | リンカーがFWに付けたビルドID。ELFファイルが動作中のFWのものかが分かる |

### boot

起動中にFWが記録したものです。時刻は起動からのカウンターのサイクル数で、`hz`サイクルが1秒です。

```json
{"type": "boot", "hz": 12000000, "records": 13, "lost": 0, "main": 339419, "ready": null}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `hz` | `integer` | `1–2^32-1` | 1秒あたりのサイクル数 |
| `records` | `integer` | `0–2^32-1` | 続く`init`の件数 |
| `lost` | `integer` | `0–2^32-1` | [`CONFIG_ZRI_BOOT_RECORDS`](target.md#起動の記録)に入りきらなかった初期化処理の件数 |
| `main` | `integer?` | `0–2^64-1` | `main()`が始まった時刻。`null`は、まだ到達していないか、時刻を信頼できない |
| `ready` | `integer?` | `0–2^64-1` | [`zri_app_ready()`](target.md#zri_app_ready)が呼ばれた時刻。`null`は、まだ呼ばれていないか、時刻を信頼できない |

### init

初期化処理1つです。実行した順に届きます。

```json
{"type": "init", "level": "PRE_KERNEL_1", "fn": 8373, "dev": "uart@4000c000", "start": null, "end": null, "result": 0}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `level` | `string` | 下のレベルのどれか | Zephyrの初期化のレベル |
| `fn` | `integer` | `0–2^64-1` | 初期化関数のアドレス |
| `dev` | `string?` | - | デバイス名。48バイトで切り詰め、[一部のバイトは置き換える](#名前)。`null`はデバイス以外の初期化 |
| `start` | `integer?` | `0–2^64-1` | 始まった時刻。`null`は時刻を信頼できない |
| `end` | `integer?` | `0–2^64-1` | 終わった時刻。`start`が`null`のときだけ`null` |
| `result` | `integer` | `-2^31–2^31-1` | 関数の戻り値 |

レベルは`EARLY`、`PRE_KERNEL_1`、`PRE_KERNEL_2`、`POST_KERNEL`、`APPLICATION`、`SMP`です。

時刻は32ビットを超えても数え続けます。そうなる前にビルドしたFWは32ビットのカウンターを送り、値は0に戻ります。そのため、`end`が`start`より小さいとき、`zri`は2^32を足します。

### threads

ある時点の全スレッドです。

```json
{"type": "threads", "cycles": 200944347, "records": 9, "lost": 0}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `cycles` | `integer` | `0–2^64-1` | アイドルを含む全スレッドが使ったCPUのサイクル数 |
| `records` | `integer` | `0–2^32-1` | 続く`thread`の件数 |
| `lost` | `integer` | `0–2^32-1` | [`CONFIG_ZRI_THREADS_MAX`](target.md#スレッドの監視)を超えたスレッドの数 |

### thread

```json
{"type": "thread", "id": 1218700, "name": "main", "prio": 0, "cycles": 623925, "stack": 1024, "used": 684}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `id` | `integer` | `0–2^64-1` | スレッドのアドレス |
| `name` | `string?` | - | スレッドの名前。`null`は名前がない |
| `prio` | `integer` | `-2^31–2^31-1` | Zephyrの優先度 |
| `cycles` | `integer` | `0–2^64-1` | このスレッドが使ったCPUのサイクル数 |
| `stack` | `integer` | `1–2^32-1` | スタックのバイト数 |
| `used` | `integer?` | `0–stack` | スタックを使った最大のバイト数。`null`は測れない |

CPUのサイクル数は起動からの累計です。スレッドの使用率は、2回分の`cycles`の差を、`threads`の`cycles`の差で割って求めます。

### metrics

ある時点の、Zephyrが集めているメトリクスです。

```json
{"type": "metrics", "sources": ["heap", "cpu", "stats"], "records": 3, "lost": 0, "heaps_full": false}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `sources` | `string[]` | 下の表の種類 | FWが集めている種類。ここにあって`metric`がない種類は、対象が1つもない |
| `records` | `integer` | `0–2^32-1` | 続く`metric`の件数 |
| `lost` | `integer` | `0–2^32-1` | [`CONFIG_ZRI_METRICS_SLABS_MAX`](target.md#メトリクス)を超えたメモリスラブの数 |
| `heaps_full` | `boolean` | - | Zephyrのヒープの一覧(`CONFIG_SYS_HEAP_ARRAY_SIZE`)が埋まっていて、ほかにもヒープがあるかもしれない。種類`heap`がなければ`false` |

### metric

ヒープ1つのような、1つの対象の値です。

```json
{"type": "metric", "source": "heap", "id": 1218700, "name": null, "values": {"free": 3816, "allocated": 200, "max": 512}}
{"type": "metric", "source": "stats", "id": 1220044, "name": "sensor", "values": {"reads": 42, "errors": 0}}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `source` | `string` | 下の表の種類 | 対象の種類 |
| `id` | `integer` | `0–2^64-1` | どの対象か。下の表を参照 |
| `name` | `string?` | - | STATSのグループか、ネットワークインターフェースの名前。ほかは`null` |
| `values` | `object` | 各値は`0–2^64-1`か`null` | 名前ごとの値。`null`は測っていない。同じ名前が2回以上現れることがある |

STATSのグループは、1件に16個まで値を入れます。それより多いグループは、同じ`source`と`id`の複数のメッセージに分けます。ネットワークインターフェースは必ず2件で、片方に値がないことがあります。

| `source` | `id` | 値の名前 |
|---|---|---|
| `heap` | ヒープのアドレス | `free`、`allocated`、`max` |
| `slab` | スラブのアドレス | `free`、`allocated`、`max` |
| `cpu` | CPUの番号 | `total`、`busy` |
| `stats` | グループのアドレス | アプリかドライバーが登録した名前 |
| `net` | インターフェースの番号 | `bytes_sent`、`bytes_received`、`processing_errors`、`ip_header_errors`、`ip_length_high_errors`、`ip_length_low_errors`、`ip_fragment_errors`、`ip_checksum_errors`、`ip_protocol_errors`、`ipv4_sent`、`ipv4_received`、`ipv4_dropped`、`ipv6_sent`、`ipv6_received`、`ipv6_dropped`、`icmp_sent`、`icmp_received`、`icmp_dropped`、`udp_sent`、`udp_received`、`udp_dropped`、`udp_checksum_errors`、`tcp_bytes_sent`、`tcp_bytes_received`、`tcp_segments_sent`、`tcp_segments_received`、`tcp_segments_sent_again`、`tcp_segments_dropped`、`tcp_checksum_errors`、`tcp_connections_dropped` |

- `heap`と`slab`: `free`、`allocated`、`max`(確保した量の最大)はバイト数です。`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION`がなければ、スラブの`max`は`null`です。
- `cpu`: `total`はCPUの全サイクル、`busy`はアイドルでなかったサイクルで、どちらも起動からの累計です。
- `stats`: 値はグループが持つものです。`CONFIG_STATS_NAMES`がなければ、名前は`s0`、`s1`のようになります。
- `net`: 起動からのZephyrのカウンターです。IPv4、IPv6、ICMP、UDP、TCPの値は、FWが集めているときだけあります。

### beat

```json
{"type": "beat", "seq": 1, "uptime_ms": 1000}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `seq` | `integer` | - | 接続の最初の`beat`が1で、1ずつ増える |
| `uptime_ms` | `integer` | `0–2^64-1` | FWが起動してからのミリ秒 |

### trace

Hostが頼んだ記録です。

```json
{"type": "trace", "bytes": 16370, "lost": 538, "address": 20}
```

| 項目 | 型 | 範囲と値 | 内容 |
|---|---|---|---|
| `bytes` | `integer` | `0–2^32-1` | このメッセージの改行に続くデータのバイト数。`zri`は`trace_buffer`を超える値を受け付けない |
| `lost` | `integer` | `0–2^32-1` | バッファが満杯になった後に捨てたイベントの件数 |
| `address` | `integer` | `1–255` | イベントに入るネットワークアドレスのバイト数 |

データはZephyrのトレースのCTFストリームで、そのまま送ります。同じバージョンのZephyrのソースにあるCTFの`metadata`ファイルが形式を説明します。ただし、ネットワークアドレスの長さは`address`に直す必要があります。

## 記録の依頼

記録するとき、Hostは、時間をミリ秒(1から600000まで)で書いた1行を送ります。

```text
trace 1000
```

- 行は、`trace`、空白1つ、数字、改行です。復帰(CR)、符号、余分な空白があると、正しくありません。
- 行は、改行を含めて32バイトまでです。
- Targetは、正しくない行を、返事をせずに無視します。`CONFIG_ZRI_TRACE`のないFWは、どの依頼も無視します。
- 記録の前に、Targetは、送ったメッセージの受信確認を最大1秒待ちます。1秒を過ぎると、確認が届いていなくても記録を始めます。その確認が記録中に届くと、受信の処理が記録に混ざることがあります。記録中は何も送らないので、Hostは、記録の時間にいつもの制限時間を足して待つ必要があります。
- Targetは、記録中に届いた依頼を覚えていてもう一度記録するので、`beat`をはさまずに2つ目の`trace`が続きます。自分で作るHostはこれを使えますが、`zri`は使いません。次の依頼は、前の依頼の記録が終わってから送ります。`zri serve`は、依頼していない`trace`をエラーにします。
- 記録中にHostが切断すると、Targetは記録をやめます。その前にHostが次の依頼を送っていた場合、Targetは記録の時間が終わるまで切断に気づきません。

## バージョンが違うとき

Hostは、何よりも先に`hello`の`proto`を読みます。知っているバージョンでなければ、両方のバージョンを示し、それ以上は読みません。`zri`のコマンドは1で終了します。`zri serve`はエラーを表示して、接続し直します。FWはHostのバージョンを調べません。

そのため、FWとHostは同じ`proto`である必要があります。`proto`が同じなら、別のリリースでもかまいません。互換性のない変更では`proto`を上げます。

## Hostがエラーにするもの

`zri`は、行が長すぎるかJSONでないとき、メッセージの順番が違うか、`type`を知らないか、項目が足りないとき、値の型が違うか範囲外のときに、接続を終えます。

## 名前

デバイス(`dev`)、スレッド、STATSのグループ、値、ネットワークインターフェースの名前では、Targetは`"`、`\`、ASCIIの表示できる文字でないバイトを`?`に置き換えます。デバイス名は48バイトで、STATSのグループ、値、インターフェースの名前は64文字で、スレッドの名前は`CONFIG_THREAD_MAX_NAME_LEN`から1引いた長さで切り詰めます。デバイス名を置き換えるようにする前にビルドしたFWは、デバイス名をそのまま送ります。

## 大きさの上限

| 上限 | 値 |
|---|---|
| TCPポートの既定 | 4243 |
| Targetからの1行の最大の長さ(改行を含むバイト数) | 4096 |
| 依頼の行の最大の長さ(改行を含むバイト数) | 32 |
| 記録できる最長の時間(ミリ秒) | 600000 |
