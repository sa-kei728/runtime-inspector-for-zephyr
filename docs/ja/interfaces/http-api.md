# `zri serve`のHTTP API

[English](../../interfaces/http-api.md) | [インターフェイスの仕様](README.md)

[`zri serve`](cli.md#zri-serve)の実行中は、ダッシュボードも自分のプログラムも、データをHTTPのJSONで受け取れます。起動の方法は[Host側](../host.md#自分のプログラムから使う)の文書にあります。

```sh
curl http://127.0.0.1:8243/api/metrics
curl -H "Content-Type: application/json" -d '{"ms": 1000}' http://127.0.0.1:8243/api/trace
```

## すべての要求の決まり

- **アドレス。** `http://127.0.0.1:8243`。ポートは`--http-port`で変えられます。`zri serve`は127.0.0.1だけで待ち受けるので、ほかのPCからは使えません。認証はないので、同じPCのどのプログラムからも、データを読み、接続先を変えられます。
- **`Host`と`Origin`。** `Host`ヘッダーは`127.0.0.1:番号`か`localhost:番号`でなければなりません。`Origin`ヘッダーがあるときは、`http://`にそのどちらかを続けたものです(`http://`がなくても受け付けます)。ブラウザーで開いているほかのWebサイトのページからの要求は、これで断ります。
- **`POST`。** 本文は1つのJSONオブジェクトで、`Content-Type: application/json`と`Content-Length`を付けます。大きさは16777216 バイト(16 MiB)までです。ここにない項目は無視します。
- **引数のある`GET`。** URLのクエリーに、パーセントエンコードして書きます。`+`は空白になるので、名前の`+`は`%2B`と書きます。ここにない引数は無視し、引数のない`GET`のクエリーも無視します。`POST`にはクエリーを付けません。付けると、別のパスになります。
- **応答。** 1つのJSONオブジェクトです。どれにも、形式の番号`format`が入り、今は**1**です。要求を断るときも入ります。[`/api/trace/file`](#パスとメソッド)のファイルにだけありません。番号を変えずに項目が増えることがあるので、知らない項目は無視してください。前のバージョンのプログラムが誤って読むような変更では、番号を上げます。
- **待ち方。** `zri serve`からは何も送りません。新しいデータは、もう一度要求して受け取ります。ダッシュボードは1秒に1回要求します。どの応答にも`Cache-Control: no-store`が付きます。
- **ほかのメソッド。** `PUT`や`HEAD`などには、JSONではなくHTMLのページを、番号501で返します。

## パスとメソッド

| メソッド | パス | 要求 | 応答 |
|---|---|---|---|
| `GET` | `/api/target` | - | [`Target`](#target): 接続先、FW、接続の状態 |
| `POST` | `/api/target` | [本文](#post-apitarget) | 接続先を変えた後の[`Target`](#target) |
| `GET` | `/api/boot` | - | [`Boot`](#boot): 起動時間 |
| `GET` | `/api/threads` | - | [`Threads`](#threads): スレッド |
| `GET` | `/api/metrics` | - | [`Metrics`](#metrics): CPU、メモリ、統計 |
| `GET` | `/api/trace` | - | [`Trace`](#trace): 記録の状態 |
| `POST` | `/api/trace` | [本文](#post-apitrace) | 記録を依頼した後の[`Trace`](#trace) |
| `GET` | `/api/trace/file` | - | `file`: 最後の記録の[Perfetto](https://ui.perfetto.dev)用のファイル。`application/json`で返す。[トレースのフォルダー](files.md#トレースのフォルダー)の`trace.json`と同じ |
| `POST` | `/api/compare` | [本文](#post-apicompare) | [`Comparison`](#comparison): 起動時間の2つの結果の比較 |
| `POST` | `/api/compare-usage` | [本文](#post-apicompare-usage) | [`UsageComparison`](#usagecomparison): 使用量の2つの結果の比較 |
| `GET` | `/api/history` | - | [`Kept`](#kept): 保存した記録 |
| `GET` | `/api/history/run` | [クエリー](#get-apihistoryrun) | [`PastRunDetails`](#pastrundetails): 1つの記録 |
| `GET` | `/api/history/falls` | [クエリー](#get-apihistoryfalls) | [`PastFalls`](#pastfalls): 記録の中で減り続けたメモリ |
| `GET` | `/api/history/points` | [クエリー](#get-apihistorypoints) | [`PastPoints`](#pastpoints): 記録の1つの値の推移 |

`GET`のほかのパスは、`/`や`/index.html`などのダッシュボードのファイルです。

## 要求

必須でない引数は、省くと既定値になります。

### `POST /api/target`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `host` | `string` | はい | - | `1–253` 文字 | Targetの名前かIPv4アドレス。ポートは付けない。空白、制御文字、`:`、`/`は使えない |
| `port` | `integer` | いいえ | `4243` | `1–65535` | TargetのTCPのポート |

つながるのを待たずに答えます。結果は`GET /api/target`で確認します。今と同じ接続先なら、何も変わりません。違う接続先なら、前の接続先のデータ、途切れた期間、終わった記録は消え、終わっていない記録は`failed`になります。

### `POST /api/trace`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `ms` | `integer` | はい | - | `1–600000` | 記録する長さ(ms) |

`zri serve`は、次にTargetから何かを受け取った後で、依頼をTargetに送ります。持っておくのは、最後の記録1つだけです。`state`が`ready`か`failed`になるまで、`GET /api/trace`で確認します。記録には、[`zri serve`](cli.md#zri-serve)の`--zephyr`か`ZEPHYR_BASE`と、記録に対応したFWが必要です。

### `POST /api/compare`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `old` | `object` | はい | - | - | [起動時間の結果](files.md#起動時間の結果)。`GET /api/boot`の`result`など |
| `new` | `object` | はい | - | - | 比べる起動時間の結果 |
| `limit_percent` | `number` | いいえ | `10` | `0–` | 時間が、この割合と`limit_ms`の両方を超えて増えたら、遅くなったとする |
| `limit_ms` | `number` | いいえ | `1` | `0–` | `limit_percent`を参照 |

### `POST /api/compare-usage`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `old` | `object` | はい | - | - | [使用量の結果](files.md#使用量の結果) |
| `new` | `object` | はい | - | - | 比べる使用量の結果 |
| `limit_percent` | `number` | いいえ | `10` | `0–` | メモリの使用量が、この割合と`limit_bytes`の両方を超えて増えたら、悪くなったとする |
| `limit_bytes` | `number` | いいえ | `128` | `0–` | `limit_percent`を参照 |
| `limit_cpu` | `number` | いいえ | `1` | `0–` | CPU使用率が、このポイント数を超えて増えたら、悪くなったとする |

### `GET /api/history/run`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `run` | `integer` | はい | - | `0–9223372036854775807` | 記録の番号。`GET /api/history`で分かる |

### `GET /api/history/falls`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `run` | `integer` | はい | - | `0–9223372036854775807` | 記録の番号 |

長い記録では、時間がかかります。

### `GET /api/history/points`

| 名前 | 型 | 必須 | 既定値 | 範囲 | 意味 |
|---|---|---|---|---|---|
| `run` | `integer` | はい | - | `0–9223372036854775807` | 記録の番号 |
| `source` | `string` | はい | - | - | `source`、`id`、`name`、`field`の4つで、`GET /api/history/run`の`values`の1つを指定する。ほかの組や、値がない時間では、点のない応答になる |
| `id` | `string` | はい | - | - | `source`を参照 |
| `name` | `string` | はい | - | - | `source`を参照 |
| `field` | `string` | はい | - | - | `source`を参照 |
| `from_ms` | `integer` | はい | - | `0–9223372036854775807` | 期間の始まり。1970年からのミリ秒。`to_ms`より後にはできない |
| `to_ms` | `integer` | はい | - | `0–9223372036854775807` | 期間の終わり。1970年からのミリ秒 |
| `points` | `integer` | いいえ | `500` | `1–5000` | 応答の点の数の上限 |
| `show` | `string` | いいえ | `value` | `value`, `change` | 値そのもの(`value`)か、1つ前の回からの差(`change`) |

期間を、最大`points`個の同じ長さの区切りに分けます。値のある区切りが、1つの点になります。

## 応答

下の表の書き方は次のとおりです。

- 型の後ろの`| null`: 値が`null`になることがあります。多くは、計測できないか、まだ分からないことを表します。
- 名前の後ろの`?`: 項目がないことがあります。
- 型の後ろの`[]`: 配列です。
- 文字列の日時はISO 8601のUTCで、`2026-12-26T10:00:00.123456+00:00`のような形です。名前が`_ms`で終わるものはミリ秒です。メモリはバイトです。
- `id`などのアドレスは、`0x20000430`のような16進数の文字列です。ほかの数は2^53より大きいことがあり、JavaScriptでは正確に扱えません。

`GET /api/boot`、`/api/threads`、`/api/metrics`は、接続が切れた後も、Targetが最後に送ったデータを返します。いつのデータかは、`Threads`と`Metrics`の`updated`、`Boot`の`time`で分かります。つなぎ直すと、前の接続のデータは消えます。

### `Target`

| 項目 | 型 | 意味 |
|---|---|---|
| `address` | `string \| null` | 接続先の`host:port`。`null`: 指定されていない |
| `state` | `"no_target" \| "disconnected" \| "connected" \| "recording"` | `no_target`: 指定されていない。`disconnected`: 1秒おきにつなぎ直す。`recording`: 記録を依頼したか、Targetが記録中で、その間は何も届かない |
| `error` | `string \| null` | 接続できない理由 |
| `error_reason?` | `Why` | [`error`の種類](#理由) |
| `elf_error` | `string \| null` | `--elf`のファイルから名前が分からない理由。名前の代わりにアドレスを返す |
| `elf_error_reason?` | `Why` | `elf_error`の種類 |
| `firmware` | `Firmware \| null` | Targetで動いているFW。`null`: まだつながっていない |
| `updated` | `string \| null` | 最後に何かを受け取った日時 |
| `uptime_ms` | `number \| null` | 最後のbeatの時点の、Targetの起動からの時間 |
| `gaps` | `Gap[]` | 接続がなかった期間。古いものが先で、新しいものから100件まで |

### `Firmware`

| 項目 | 型 | 意味 |
|---|---|---|
| `fw` | `string` | FWのバージョン |
| `board` | `string` | ボード |
| `zephyr` | `string` | Zephyrのバージョン |
| `can_trace` | `boolean` | FWがトレースを記録できるか |

### `Gap`

| 項目 | 型 | 意味 |
|---|---|---|
| `start` | `string` | 途切れる前の最後のデータを受け取った日時 |
| `end` | `string \| null` | つながり直した日時。`null`: まだ |
| `restarted` | `boolean \| null` | その間にTargetが再起動したか。`null`: まだ分からない |

### `Boot`

| 項目 | 型 | 意味 |
|---|---|---|
| `time` | `string` | 起動の報告を受け取った日時 |
| `fw` | `string` | FWのバージョン |
| `board` | `string` | ボード |
| `zephyr` | `string` | Zephyrのバージョン |
| `lost` | `number` | FWが記録できなかった処理の数 |
| `main_ms` | `number \| null` | `main()`に達した時間 |
| `ready_ms` | `number \| null` | アプリが`zri_app_ready()`を呼んだ時間 |
| `counted_from_step` | `number \| null` | `main_ms`と`ready_ms`を数え始めた処理の番号。最初の処理が1 |
| `steps` | `Step[]` | 初期化の処理。実行した順 |
| `result` | `object \| null` | `zri boot --save`が書く[起動時間の結果](files.md#起動時間の結果)。`null`: ELFファイルから名前が分からない |

### `Step`

| 項目 | 型 | 意味 |
|---|---|---|
| `level` | `string` | 初期化の段階。`POST_KERNEL`など |
| `function` | `string` | 初期化の関数の名前。なければアドレス |
| `device` | `string \| null` | デバイスの名前。`null`: デバイスではない |
| `ms` | `number \| null` | かかった時間。`null`: 計測できない |
| `result` | `number` | 関数の戻り値。0は成功 |

### `Threads`

| 項目 | 型 | 意味 |
|---|---|---|
| `updated` | `string` | この値を受け取った日時 |
| `lost` | `number` | FWが記録できなかったスレッドの数 |
| `threads` | `Thread[]` | CPUを多く使った順 |

### `Thread`

| 項目 | 型 | 意味 |
|---|---|---|
| `id` | `string` | スレッドのアドレス |
| `name` | `string` | スレッドの名前。なければアドレス |
| `priority` | `number` | Zephyrの優先度 |
| `cpu_percent` | `number \| null` | 1つ前の回からの時間のうち、動いていた割合(%)。`null`: 前の回がまだない |
| `stack_size` | `number` | スタックの大きさ |
| `stack_used` | `number \| null` | 起動してからのスタックの最大使用量 |

### `Metrics`

| 項目 | 型 | 意味 |
|---|---|---|
| `updated` | `string` | この値を受け取った日時 |
| `lost_slabs` | `number` | FWが記録できなかったメモリスラブの数 |
| `heaps_full` | `boolean` | Zephyrのヒープの一覧がいっぱいで、ほかにもある可能性がある |
| `sources` | `Sources` | 種類ごとのメトリクス |

### `Sources`

| 項目 | 型 | 意味 |
|---|---|---|
| `cpu` | `Source<Load>` | CPUごとの負荷 |
| `heap` | `Source<Memory>` | ヒープ |
| `slab` | `Source<Memory>` | メモリスラブ |
| `stats` | `Source<Group>` | ZephyrのSTATS |
| `net` | `Source<Group>` | ネットワーク統計 |

### `Source<Item>`

| 項目 | 型 | 意味 |
|---|---|---|
| `collected` | `boolean` | FWがこの種類を集めているか |
| `needs` | `string \| null` | 有効にする設定。集めているときは`null` |
| `needs_reason?` | `Why` | `needs`の種類。設定名だけでは足りないときにある |
| `items` | `Item[]` | 集めていないときは空 |

### `Load`

| 項目 | 型 | 意味 |
|---|---|---|
| `cpu` | `number` | CPUの番号。0から |
| `percent` | `number \| null` | 1つ前の回からの負荷。`null`: 前の回がまだない |

### `Memory`

| 項目 | 型 | 意味 |
|---|---|---|
| `id` | `string` | ヒープかメモリスラブのアドレス |
| `name` | `string` | 変数の名前。なければアドレス |
| `used` | `number \| null` | 使用中のバイト数 |
| `free` | `number \| null` | 空きのバイト数 |
| `most_used` | `number \| null` | 起動してからの最大使用量(バイト) |
| `falling` | `Falling \| null` | 空きが[減り続けている](../host.md#ダッシュボード)ときに入る。`null`: 減り続けていない |

### `Falling`

| 項目 | 型 | 意味 |
|---|---|---|
| `since` | `string` | 減り始めた日時 |
| `left_ms` | `number \| null` | 使い切るまでの時間の目安。`null`: 減り終わったが、ほぼ使い切ったまま戻らない |

### `Group`

| 項目 | 型 | 意味 |
|---|---|---|
| `id` | `string` | STATSのグループのアドレスか、ネットワークインターフェイスの番号 |
| `name` | `string` | グループかインターフェイスの名前 |
| `values` | `Counter[]` | 値の一覧 |

### `Counter`

| 項目 | 型 | 意味 |
|---|---|---|
| `name` | `string` | 値の名前。同じ名前が2つ以上あれば、`reads (1)`のように番号を付ける |
| `value` | `number \| null` | 値 |
| `change` | `number \| null` | 1つ前の回からの差 |

### `Trace`

| 項目 | 型 | 意味 |
|---|---|---|
| `state` | `"none" \| "requested" \| "recording" \| "converting" \| "ready" \| "failed"` | `none`: 何も依頼していない。このときは`cannot_start`だけが続く。`ready`: `/api/trace/file`で受け取れる |
| `cannot_start` | `string \| null` | 今は記録を始められない理由。`null`: 始められる |
| `cannot_start_reason?` | `Why` | `cannot_start`の種類 |
| `ms?` | `number` | 依頼した長さ |
| `events?` | `number` | 記録のイベントの数。`ready`から入り、それまでは0 |
| `lost?` | `number` | FWが残せなかったイベントの数。`converting`から入り、それまでは0 |
| `error?` | `string \| null` | 記録が`failed`になった理由 |
| `error_reason?` | `Why` | `error`の種類 |

### `Comparison`

| 項目 | 型 | 意味 |
|---|---|---|
| `old` | `Origin` | `old`の出どころ |
| `new` | `Origin` | `new`の出どころ |
| `warnings` | `string[]` | 比較が誤解を招くかもしれない理由 |
| `warning_reasons` | `(Why \| null)[]` | `warnings`のそれぞれの種類。同じ順。`null`: 種類がない |
| `worse` | `boolean` | 遅くなったものがあるか、利用可能に達しなくなった |
| `no_longer_ready` | `boolean` | `old`は利用可能に達したが、`new`は達していない |
| `reached` | `TimeChange[]` | `main()`と利用可能までの時間 |
| `changed` | `TimeChange[]` | 時間が変わった処理。遅くなった量の大きい順 |
| `not_comparable` | `TimeChange[]` | どちらかの時間が分からない処理 |
| `same_time` | `number` | 時間が同じだった処理の数 |
| `added` | `Step[]` | `new`にだけある処理 |
| `removed` | `Step[]` | `old`にだけある処理 |
| `results` | `ResultChange[]` | 関数の戻り値が変わった処理 |

### `Origin`

| 項目 | 型 | 意味 |
|---|---|---|
| `time` | `string` | 計測した日時 |
| `fw` | `string` | FWのバージョン |
| `board` | `string` | ボード |
| `zephyr` | `string` | Zephyrのバージョン |

### `TimeChange`

| 項目 | 型 | 意味 |
|---|---|---|
| `name` | `string` | 処理か、`main()`か利用可能 |
| `old_ms` | `number \| null` | `old`の時間 |
| `new_ms` | `number \| null` | `new`の時間 |
| `increase_ms` | `number \| null` | `new_ms` - `old_ms` |
| `slower` | `boolean` | 両方の許容値を超えて増えた |

### `ResultChange`

| 項目 | 型 | 意味 |
|---|---|---|
| `name` | `string` | 処理 |
| `old` | `number` | `old`での戻り値 |
| `new` | `number` | `new`での戻り値 |

### `UsageComparison`

| 項目 | 型 | 意味 |
|---|---|---|
| `old` | `UsageOrigin` | `old`の出どころ |
| `new` | `UsageOrigin` | `new`の出どころ |
| `warnings` | `string[]` | 比較が誤解を招くかもしれない理由 |
| `warning_reasons` | `(Why \| null)[]` | `warnings`のそれぞれの種類。同じ順。`null`: 種類がない |
| `worse` | `boolean` | 許容値を超えて使うようになったものがある |
| `lacking` | `string[]` | `threads`か`heaps`。`old`にだけあるので、判定できない |
| `cpu` | `UsageChange[]` | スレッドごとと全体のCPU使用率(%) |
| `stacks` | `UsageChange[]` | スタックごとの最大使用量(バイト) |
| `heaps` | `UsageChange[]` | ヒープごとの最大使用量(バイト) |
| `stack_sizes` | `UsageChange[]` | 大きさが変わったスタック |
| `added` | `string[]` | `new`にだけあるスレッドとヒープ。`thread work`のような形 |
| `removed` | `string[]` | `old`にだけあるスレッドとヒープ |

### `UsageOrigin`

| 項目 | 型 | 意味 |
|---|---|---|
| `time` | `string` | 計測が終わった日時 |
| `fw` | `string` | FWのバージョン |
| `board` | `string` | ボード |
| `zephyr` | `string` | Zephyrのバージョン |
| `start_ms` | `number` | 測り始めの、起動からの時間 |
| `end_ms` | `number` | 測り終わりの、起動からの時間 |

### `UsageChange`

| 項目 | 型 | 意味 |
|---|---|---|
| `name` | `string` | スレッドかヒープ |
| `old` | `number \| null` | `old`の使用量 |
| `new` | `number \| null` | `new`の使用量 |
| `increase` | `number \| null` | `new` - `old` |
| `worse` | `boolean` | 許容値を超えて増えた |

### `Kept`

| 項目 | 型 | 意味 |
|---|---|---|
| `file` | `string` | [履歴のファイル](files.md#履歴) |
| `size_bytes` | `number` | 使用中の大きさ |
| `limit_bytes` | `number` | `--history-limit`の上限 |
| `error` | `string \| null` | 今は保存できない理由 |
| `error_reason?` | `Why` | `error`の種類。SQLiteのエラーにはない |
| `runs` | `PastRun[]` | 新しいものから |

### `PastRun`

| 項目 | 型 | 意味 |
|---|---|---|
| `run` | `number` | 記録の番号 |
| `address` | `string` | 接続先(`host:port`) |
| `fw` | `string` | FWのバージョン |
| `board` | `string` | ボード |
| `zephyr` | `string` | Zephyrのバージョン |
| `start` | `string` | 最初の回の日時 |
| `end` | `string` | 最後の回の日時 |
| `goes_on` | `boolean` | `zri serve`がまだ追加しているか |

### `PastRunDetails`

| 項目 | 型 | 意味 |
|---|---|---|
| `run` | `number` | 記録の番号 |
| `address` | `string` | 接続先(`host:port`) |
| `fw` | `string` | FWのバージョン |
| `board` | `string` | ボード |
| `zephyr` | `string` | Zephyrのバージョン |
| `start` | `string` | 最初の回の日時 |
| `end` | `string` | 最後の回の日時 |
| `goes_on` | `boolean` | `zri serve`がまだ追加しているか |
| `interval_ms` | `number \| null` | 回の間の普段の時間。直近の中央値。`null`: 回が足りず分からない |
| `gaps` | `PastGap[]` | データがない期間。古いものが先 |
| `values` | `PastValue[]` | 保存した値の一覧 |

### `PastGap`

| 項目 | 型 | 意味 |
|---|---|---|
| `start` | `string` | 期間の前の最後の回の日時 |
| `end` | `string` | 期間の後の最初の回の日時 |
| `reason` | `string` | [欠けた理由](files.md#欠けた理由) |

### `PastValue`

| 項目 | 型 | 意味 |
|---|---|---|
| `source` | `"threads" \| "cpu" \| "heap" \| "slab" \| "stats" \| "net"` | 何の値か |
| `id` | `string` | どれか。[値の名前](files.md#値の名前)を参照 |
| `name` | `string` | 名前 |
| `field` | `string` | どの数か |

### `PastFalls`

| 項目 | 型 | 意味 |
|---|---|---|
| `falls` | `PastFall[]` | 始まりの早い順 |

### `PastFall`

| 項目 | 型 | 意味 |
|---|---|---|
| `source` | `"heap" \| "slab"` | メモリの種類 |
| `id` | `string` | ヒープかメモリスラブのアドレス |
| `name` | `string` | 変数の名前。なければアドレス |
| `since` | `string` | 減り始めた日時 |
| `until` | `string` | 警告が最後に出ていた回 |
| `goes_on` | `boolean` | 記録の最後の回まで警告が出ていた |
| `free` | `number` | `until`での空き(バイト) |

### `PastPoints`

| 項目 | 型 | 意味 |
|---|---|---|
| `points` | `PastPoint[]` | 時間の順 |

### `PastPoint`

| 項目 | 型 | 意味 |
|---|---|---|
| `time_ms` | `number` | 区切りの最初の値の日時。1970年からのミリ秒 |
| `average` | `number` | 区切りの値の平均 |
| `low` | `number` | 最小値 |
| `high` | `number` | 最大値 |
| `starts_segment` | `boolean` | この点の前か、区切りの中でデータが欠けている。前の点と線でつながない |

### `Refusal`

[エラー](#エラー)の番号とともに、応答の代わりに返すものです。

| 項目 | 型 | 意味 |
|---|---|---|
| `error` | `string` | 理由(英語) |
| `error_reason?` | `Why` | `error`の種類 |

### `Why`

| 項目 | 型 | 意味 |
|---|---|---|
| `kind` | `string` | [理由](#理由)の種類の1つ |
| `values` | `Record<string, string \| number>` | 文に入る値。名前ごと |

## エラー

断った要求には、状態の番号と[`Refusal`](#refusal)を返し、接続を閉じます。`error`は人が読むための文で、変わることがあります。プログラムでエラーを区別するときは、番号と`error_reason.kind`を使います。

表の`*`はすべての要求、`none`は`error_reason`がないことを表します。`<…>`は、場合によって変わる部分です。

| 番号 | `error_reason.kind` | 要求 | `error` | 場合 |
|---|---|---|---|---|
| `400` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request is not JSON` | 本文がJSONとして読めない |
| `400` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `expected a JSON object` | 本文がオブジェクトではない |
| `400` | `host_invalid` | `POST /api/target` | `host must be a name or an IPv4 address, without the port` | `host`が正しくないか、ない |
| `400` | `port_invalid` | `POST /api/target` | `port must be a whole number from 1 to 65535` | `port`が正しくない |
| `400` | `none` | `POST /api/trace` | `ms must be a whole number from 1 to 600000` | `ms`が正しくないか、ない |
| `400` | `limit_invalid` | `POST /api/compare`, `POST /api/compare-usage` | `<key> must be a number of at least 0` | 許容値が正しくない |
| `400` | `result_format`, `result_time_format`, `result_time_zone`, `result_not_object`, `result_damaged`, `result_wrong_command` | `POST /api/compare`, `POST /api/compare-usage` | `<old or new>: <why>` | `old`か`new`が、この要求で比べられる結果ではない |
| `400` | `none` | `GET /api/history/points` | `<name> is missing` | `source`、`id`、`name`、`field`のどれかがない |
| `400` | `none` | `GET /api/history/points` | `show must be value or change` | `show`が正しくない |
| `400` | `none` | `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `<key> must be a whole number` | 数が正しくないか、ない |
| `400` | `none` | `GET /api/history/points` | `from_ms must be before to_ms, and points from 1 to 5000` | `from_ms`が`to_ms`より後か、`points`が範囲の外 |
| `400` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the length of the request must not be negative` | `Content-Length`が負の数。本文は読まない |
| `403` | `none` | `*` | `the request is for another host` | `Host`が違う |
| `403` | `none` | `*` | `the request comes from another web site` | `Origin`が違う |
| `404` | `none` | `GET <other>`, `POST <other>` | `there is no <method> <path>` | そのパスがないか、そのメソッドでは使えない |
| `404` | `none` | `GET /` | `this copy of the Host has no dashboard. Build it as web/README.md says. The API works without it.` | ダッシュボードをビルドしていない |
| `404` | `lacks_option` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics`, `POST /api/trace` | `the firmware does not report this. Build it with <option>.` | FWにこの機能がない |
| `404` | `no_finished_trace` | `GET /api/trace/file` | `there is no finished trace` | `state`が`ready`ではない |
| `404` | `no_history` | `GET /api/history`, `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `zri serve runs with --no-history` | 履歴がない |
| `404` | `no_such_run` | `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `there is no such run. It may have been deleted for newer ones` | この番号の記録がない |
| `409` | `no_target_chosen`, `not_connected`, `trace_needs_zephyr`, `trace_unfinished`, `zephyr_version` | `POST /api/trace` | `<why>` | 今は記録を始められない |
| `411` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request must tell its length` | `Content-Length`がない |
| `413` | `request_too_large` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request is larger than 16777216 bytes` | 本文が大きすぎる |
| `415` | `none` | `POST /api/target`, `POST /api/trace`, `POST /api/compare`, `POST /api/compare-usage` | `the request must be application/json` | `Content-Type`が違う |
| `500` | `history_unreadable` | `GET /api/history`, `GET /api/history/run`, `GET /api/history/falls`, `GET /api/history/points` | `cannot read the history in <file>: <detail>` | 履歴のファイルを読めない |
| `503` | `no_target_chosen` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics` | `no target has been chosen` | `POST /api/target`で指定する |
| `503` | `not_sent_yet` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics` | `the Target has not sent this yet` | 後でもう一度要求する |
| `503` | `connection_refused`, `no_address`, `no_answer`, `target_silent`, `target_closed`, `unsupported_protocol`, `bad_message`, `none` | `GET /api/boot`, `GET /api/threads`, `GET /api/metrics` | `<why>` | まだ何も届かず、接続もない。OSのエラーには種類がない |

## 理由

一部の文には、プログラムが区別したり、ほかの言語で表示したりできるように、種類が付きます。`error_reason`、`elf_error_reason`、`cannot_start_reason`、`needs_reason`、`warning_reasons`で、どれも[`Why`](#why)です。種類のない文には、この項目がありません。比較の2つの結果の一方についての理由は、`values`に`side`(`old`か`new`)も持ちます。

表の「接続」は、[`Target`](#target)の`error`、番号503、それに、記録が届く前に接続が切れたときの[`Trace`](#trace)の`error`を指します。

| `kind` | `values` | 現れる場所 |
|---|---|---|
| `connection_refused` | `host`, `port`, `detail` | 接続 |
| `no_address` | `host`, `detail` | 接続 |
| `no_answer` | `host`, `detail` | 接続 |
| `target_silent` | `seconds` | 接続 |
| `target_closed` | - | 接続 |
| `unsupported_protocol` | `got`, `supported` | 接続 |
| `bad_message` | `detail` | 接続 |
| `elf_other_build` | - | `elf_error` |
| `elf_no_functions` | - | `elf_error` |
| `elf_no_variables` | - | `elf_error` |
| `elf_not_elf` | - | `elf_error` |
| `elf_unsupported_layout` | - | `elf_error` |
| `elf_damaged` | - | `elf_error` |
| `elf_not_linked` | - | `elf_error` |
| `trace_needs_zephyr` | - | `cannot_start`、番号409 |
| `not_connected` | - | `cannot_start`、番号409 |
| `trace_unfinished` | - | `cannot_start`、番号409 |
| `another_target_chosen` | - | `Trace`の`error` |
| `zephyr_version` | `expected`, `root`, `version` | `cannot_start`、番号409 |
| `trace_not_decoded` | `path`, `detail` | `Trace`の`error` |
| `trace_partly_decoded` | `decoded`, `size` | `Trace`の`error` |
| `trace_not_converted` | `detail` | `Trace`の`error` |
| `no_finished_trace` | - | 番号404 |
| `lacks_option` | `option` | 番号404、`cannot_start` |
| `no_target_chosen` | - | 番号409と503 |
| `not_sent_yet` | - | 番号503 |
| `host_invalid` | - | 番号400 |
| `port_invalid` | - | 番号400 |
| `request_too_large` | `bytes` | 番号413 |
| `limit_invalid` | `key` | 番号400 |
| `result_not_json` | - | JSONではない結果のファイル。本文を先に読むので、このAPIは返さない |
| `result_format` | `version`, `supported` | 番号400 |
| `result_time_format` | `time` | 番号400 |
| `result_time_zone` | `time` | 番号400 |
| `result_not_object` | `got` | 番号400 |
| `result_damaged` | `detail` | 番号400 |
| `result_wrong_command` | `command` | 番号400 |
| `no_history` | - | 番号404 |
| `history_unreadable` | `file`, `detail` | 番号500 |
| `no_such_run` | - | 番号404 |
| `boards_differ` | `old`, `new` | `warnings` |
| `steps_lost` | `title`, `count` | `warnings` |
| `origins_differ` | `old_step`, `old_name`, `new_step`, `new_name` | `warnings` |
| `periods_differ` | `old_seconds`, `old_start`, `new_seconds`, `new_start` | `warnings` |
| `threads_lost` | `title`, `count` | `warnings` |
| `heaps_lacking` | `title` | `warnings` |
| `needs_cpu` | - | `needs` |
| `needs_heap` | - | `needs` |
| `needs_net` | - | `needs` |

`detail`は、OSやライブラリの英語の文です。
