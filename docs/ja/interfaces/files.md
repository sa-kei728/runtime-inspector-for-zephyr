# Hostが保存するファイル

[English](../../interfaces/files.md) | [インターフェイスの仕様](README.md)

`zri`がパソコンに書き、読み戻すファイルです。自分のプログラムで読むときや、`zri compare`が受け付ける結果のファイルを作るときは、この文書だけで足ります。使い方は[Host側](../host.md)の文書にあります。

| もの | 書くもの | 読むもの | 形式の番号 |
|---|---|---|---|
| [起動時間の結果](#起動時間の結果) | `zri boot --save`と、ダッシュボード | `zri compare`と、ダッシュボード | `format` **1** |
| [使用量の結果](#使用量の結果) | `zri usage --save` | `zri compare`と、ダッシュボード | `format` **2** |
| [トレースのフォルダー](#トレースのフォルダー) | `zri trace --save` | `zri intervals`と[Perfetto](https://ui.perfetto.dev) | なし |
| [履歴](#履歴) | `zri serve` | `zri serve` | `user_version` **1** |

## 結果のファイル

結果のファイルは、UTF-8の1つのJSONオブジェクトです。`zri`は、空白2つの字下げと`\n`の改行で書き、ASCII以外の文字は`\uXXXX`にします。

- **名前。** `--save`で指定します。同じ名前のファイルは上書きせず、エラーにします。フォルダーは先に必要です。`--save`には`--elf`が必要で、動いているビルドのファイルでなければなりません。
- **ダッシュボードから。** 起動の画面は、同じ内容を`boot-<fw>-<time>.json`として保存します。ASCIIの英数字、`_`、`.`、`+`、`-`以外の文字は`-`になります。ELFファイルから名前が分かるときだけ保存できます。ASCII以外の文字は、そのまま書きます。2^53より大きい数は、ブラウザーが丸めます。

### 読み込み

- 下の表の項目は、すべて必要です。型の後ろに`?`があるものは`null`にできますが、省けません。
- `zri`は、知らない項目を無視します。
- `integer`は、小数部も指数もないJSONの数です。`1.0`は断ります。2^53より大きい数もあり、JSONのライブラリによっては正確に扱えません。
- `string`には、制御文字などの表示できない文字を入れられません。`time`はISO 8601のUTCで、`2026-12-25T10:00:00+00:00`のように書きます。秒の小数部が付くこともあります。
- 新しい`zri`は、前のバージョンの結果のファイルを読み、書き換えません。形式を変えるときは、新しい番号にします。
- ほかの番号のファイルは、`the file has format 3, but this Host supports only 1 and 2`のように断ります。v0.6.0より前の`zri`は形式1だけを知っていて、使用量の結果をこのように断ります。
- 2^32-1を超えるサイクル数を持つ起動時間の結果は、それを数えられるようになる前の`zri`では、範囲外として断られます。
- `zri compare`は、ファイルを読めないときと、起動時間の結果と使用量の結果を1つずつ渡したときに、1で終了します。

## 起動時間の結果

```json
{
  "format": 1,
  "time": "2026-12-25T13:41:41+00:00",
  "fw": "0.1.0",
  "board": "native_sim",
  "zephyr": "4.5.1",
  "hz": 1000000,
  "lost": 0,
  "main": 15000,
  "ready": 22000,
  "steps": [
    {"level": "EARLY", "function": "step_early", "device": null, "start": 0, "end": 1000, "result": 0}
  ]
}
```

時刻は起動からのサイクル数で、FWが[送る値](protocol.md#boot)のままです。`zri`は`hz`でミリ秒に直し、`main`と`ready`は、`start`がある最初の処理の`start`から数えます。

### `boot`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `format` | `integer` | `1` | ファイルの形式 |
| `time` | `string` | - | 計測した日時 |
| `fw` | `string` | - | FWのバージョン |
| `board` | `string` | - | ボード |
| `zephyr` | `string` | - | Zephyrのバージョン |
| `hz` | `integer` | `1–2^32-1` | 1秒あたりのサイクル数 |
| `lost` | `integer` | `0–2^32-1` | FWが記録しきれなかった処理の数 |
| `main` | `integer?` | `0–2^64-1` | `main()`に着いた時刻。`null`: まだ |
| `ready` | `integer?` | `0–2^64-1` | アプリが`zri_app_ready()`を呼んだ時刻。`null`: まだ |
| `steps` | `array` | - | 初期化処理。実行した順。各要素は[`steps[]`](#steps) |

### `steps[]`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `level` | `string` | - | `EARLY`、`PRE_KERNEL_1`、`PRE_KERNEL_2`、`POST_KERNEL`、`APPLICATION`、`SMP`のどれか |
| `function` | `string` | - | 初期化関数の名前。ELFファイルに名前がなければ、`0x2185`のようなアドレス |
| `device` | `string?` | - | デバイス名。`null`: デバイスではない |
| `start` | `integer?` | `0–2^64-1` | 始まったサイクル数。`null`: 計測不可 |
| `end` | `integer?` | `0–2^64-1` | 終わったサイクル数。`start`が`null`のときだけ`null` |
| `result` | `integer` | `-2^31–2^31-1` | 関数の戻り値。0は成功 |

`end`が`start`より小さいのは、32ビットのカウンターが0に戻った、前のバージョンのFWの結果です。`zri`は2^32を足します。

## 使用量の結果

```json
{
  "format": 2,
  "time": "2026-12-27T12:50:32+00:00",
  "fw": "0.1.0",
  "board": "qemu_x86",
  "zephyr": "4.5.1",
  "start_ms": 5000,
  "end_ms": 15000,
  "threads": {
    "cycles": 10000,
    "lost": 0,
    "items": [{"name": "work", "cycles": 1500, "stack": 1000, "used": 400}]
  },
  "heaps": {"full": false, "items": [{"name": "demo_heap", "most_used": 1000, "size": 4000}]}
}
```

### `usage`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `format` | `integer` | `2` | ファイルの形式 |
| `time` | `string` | - | 計測を終えた日時 |
| `fw` | `string` | - | FWのバージョン |
| `board` | `string` | - | ボード |
| `zephyr` | `string` | - | Zephyrのバージョン |
| `start_ms` | `integer` | `0–2^64-1` | 測り始めの、FWの起動からの時間(ms) |
| `end_ms` | `integer` | `start_ms–2^64-1` | 測り終わりの、起動からの時間(ms) |
| `threads` | `object?` | - | [`threads`](#threads)を参照。`null`: FWが送らない |
| `heaps` | `object?` | - | [`heaps`](#heaps)を参照。`null`: FWが送らない |

### `threads`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `cycles` | `integer` | `0–2^64-1` | 測った間に全スレッドが使ったサイクル数。アイドルスレッドを含む |
| `lost` | `integer` | `0–2^32-1` | FWが記録しきれなかったスレッドの数 |
| `items` | `array` | - | 各要素は[`threads.items[]`](#threadsitems) |

### `threads.items[]`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `name` | `string` | - | スレッドの名前。なければELFファイルの変数名、それもなければアドレス |
| `cycles` | `integer` | `0–2^64-1` | 測った間にこのスレッドが使ったサイクル数 |
| `stack` | `integer` | `1–2^32-1` | スタックの大きさ(バイト) |
| `used` | `integer?` | `0–stack` | 起動してからの、スタックの最大使用量(バイト)。`null`: 計測不可 |

スレッドのCPU使用率(%)は、そのスレッドの`cycles` × 100 / [`threads`](#threads)の`cycles`です。

### `heaps`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `full` | `boolean` | - | Zephyrのヒープの一覧が満杯で、ほかにもヒープがあるかもしれない |
| `items` | `array` | - | 各要素は[`heaps.items[]`](#heapsitems) |

### `heaps.items[]`

| 項目 | 型 | 範囲 | 意味 |
|---|---|---|---|
| `name` | `string` | - | ヒープの変数名。なければアドレス |
| `most_used` | `integer?` | `0–2^64-1` | 起動してからの最大使用量(バイト)。`null`: 取得していない |
| `size` | `integer?` | `0–2^64-1` | 使用量と空きの合計(バイト)。`null`: 取得していない |

## トレースのフォルダー

`zri trace --save フォルダー`は、親のフォルダーも含めて、新しいフォルダーを作ります。フォルダーが既にあればエラーです。

| 名前 | 中身 |
|---|---|
| `channel0_0` | [CTF](https://docs.zephyrproject.org/latest/services/tracing/index.html)のトレース。FWが[送ったまま](protocol.md#trace) |
| `metadata` | 形式の説明。指定したZephyrの`subsys/tracing/ctf/tsdl/metadata`で、ネットワークアドレスの長さだけをFWに合わせる |
| `trace.json` | 同じイベントを[Perfetto](https://ui.perfetto.dev)向けにしたもの。指定したZephyrの`scripts/tracing/ctf2perfetto.py`で変換する |

- データを解読または変換できないと、`zri`はエラーを表示し、`channel0_0`と`metadata`を残します。`trace.json`はないことがあります。
- `zri intervals`は、`channel0_0`と`metadata`を読みます。
- **形式の番号はありません。** 3つのファイルは、FWをビルドしたZephyrのバージョンの形式です。新しい`zri`は、前のフォルダーを読めます。`intervals`には、同じバージョンのZephyrを`--zephyr`で指定してください。バージョンは確認できず、データをすべて解読できないときに失敗します。
- ダッシュボードが保存するのは`trace.json`だけで、名前も同じです。

### `serve`の一時ファイル

`zri serve`は、最後のトレースをメモリにだけ持ちます。変換するときは、システムの一時フォルダー(`TMPDIR`。指定がなければ、Linuxでは`/tmp`)に新しいフォルダー(`tmp1a2b3c4d/trace`など)を作り、この3つのファイルを書いて、変換が終わるとフォルダーを消します。Linuxでは、変換中にCtrl+C、SIGTERM、SIGHUP(端末を閉じたとき)で止まるときも、フォルダーを消して、変換を終わらせます。`nohup`のように、起動した側がSIGHUPを無視させているときは、`serve`は動き続け、変換も止まりません。`serve`は、フォルダーを消して変換を終わらせている間に届いたCtrl+C、SIGTERM、SIGHUPを無視し、後片付けを始めたものに従って終わります。

SIGKILLと、WindowsのCtrl+Cでは、プログラムが後片付けをできません。SIGQUIT(端末のCtrl+\)は、調べるためにプログラムをそのまま異常終了させるシグナルなので、`zri`は後片付けをしません。これらの場合は、トレースのデータが入ったフォルダーが残り、変換が自分で終わるまで続くことがあります。`zri`は後からこのフォルダーを消さないので、手で消してください。

## 履歴

`zri serve`は、受け取ったメトリクスとスレッドの状態を、1つの[SQLite](https://www.sqlite.org)のファイルに保存します。`--history ファイル`で指定し、`--no-history`で保存をやめます。`--history`を省くと、次の場所です。

| OS | 環境変数 | 変数があるときのファイル | ないときのファイル |
|---|---|---|---|
| Windows | `LOCALAPPDATA` | `%LOCALAPPDATA%\zri\history.sqlite` | `~\AppData\Local\zri\history.sqlite` |
| そのほか | `XDG_DATA_HOME` | `$XDG_DATA_HOME/zri/history.sqlite` | `~/.local/share/zri/history.sqlite` |

フォルダーがなければ、`zri`が作ります。使っている間は、SQLiteがファイルの横に、次の名前を足したファイルを置きます。

| 足す名前 | 中身 |
|---|---|
| `-wal` | まだ本体に入っていない変更 |
| `-shm` | ファイルを開いているもの同士の共有メモリ |

`zri serve`の実行中に、これらを残して本体だけをコピーしたり消したりしないでください。

- **共有フォルダー。** Windowsでは、`\\server\share\history.sqlite`のようなUNCパスを指定できます。履歴はSQLiteの[WAL(write-ahead log)](https://www.sqlite.org/wal.html)を使い、SQLiteは、WALはネットワークのファイルシステムでは使えないとしています。そのため、別のPCにあるフォルダーに置くときは、書くのも読むのも、複数のPCから同時に使わないでください。そのフォルダーを割り当てたドライブ文字でも同じです。テストで使うのは、同じPCの共有フォルダー(`\\localhost\C$\...`)だけです。別のPCのフォルダーは、1台から使う場合も含めて、確認していません。
- **大きさ。** 上限は1000 MB(1 MBは10^6バイト)か、`--history-limit`の値です。超えると、すべての記録の中で最も古いものから消します。上の2つのファイルは上限に含めません。
- **形式。** データベースの`user_version`は**1**です。形式を変えるときは番号を新しくし、新しい`zri`は、前の形式のファイルを開いたときに直します。直した後は、前のバージョンの`zri`では開けません。1より前の番号はありません。
- **ほかのファイル。** データベースでない、番号が違う、番号がないのにテーブルがある、番号は1だが下のテーブルと列がそろっていない、のどれかなら、`zri serve`は起動せず、1で終了します。そのファイルは1バイトも変えず、ジャーナルモードも変えません。横に`-wal`ファイルがあるときは、読むために、SQLiteが`-shm`ファイルを作るか書き換えることがあります。書いている途中で止まったプログラムが、途中の書き込みの取り消しに必要な`-journal`ファイルを残したときも、取り消すとファイルが変わるため、起動しません。そのファイルを作ったプログラムで一度開くか、`--history`に別のファイルを指定してください。
- **自分のプログラム**は、`zri serve`が書いている間も読めます。書き込まないでください。時刻はすべて、パソコンの時計による、1970年からのミリ秒(UTC)です。

**記録(run)** は、Targetの1回の起動から次の起動までです。**look**は、ある時点にTargetが送った内容で、スレッドかメトリクスのどちらかです。**layout**は、lookの数値の名前です。

### `runs`

| 列 | 型 | 意味 |
|---|---|---|
| `id` | `INTEGER` | 記録の番号 |
| `address` | `TEXT` | Target。`host:port`の形 |
| `fw` | `TEXT` | FWのバージョン |
| `board` | `TEXT` | ボード |
| `zephyr` | `TEXT` | Zephyrのバージョン |
| `beat_time` | `INTEGER` | 最後に保存した[beat](protocol.md#beat)の時刻 |
| `uptime_ms` | `REAL` | そのbeatでの、Targetの起動からの時間(ms) |

記録の開始と終了の列はありません。そのlookの最初と最後の`time`です。

### `layouts`

| 列 | 型 | 意味 |
|---|---|---|
| `id` | `INTEGER` | layoutの番号 |
| `run` | `INTEGER` | 記録の`id` |
| `kind` | `TEXT` | `threads`か`metrics` |
| `names` | `TEXT` | 名前のJSONの配列。各要素は4つの文字列の配列: `source`、`id`、`name`、`field` |

### `looks`

| 列 | 型 | 意味 |
|---|---|---|
| `id` | `INTEGER` | lookの番号。後のものほど大きい |
| `layout` | `INTEGER` | layoutの`id` |
| `time` | `INTEGER` | 届いた時刻 |
| `data` | `TEXT` | layoutの名前ごとに1つの、数か`null`を同じ順に並べたJSONの配列。`null`: 取得していないか、分からない |
| `missing_since` | `INTEGER?` | このlookの前に欠けがあるとき、同じ種類の1つ前のlookの時刻。それ以外は`null` |
| `missing_because` | `TEXT?` | 欠けた理由。`missing_since`が`null`なら`null` |

### 値の名前

| `source` | `kind` | `id` | `name` | `field` |
|---|---|---|---|---|
| `threads` | `threads` | スレッドのアドレス。`0x20000430`など | スレッドの名前。なければアドレス | `cpu_percent`、`stack_used`、`stack_size`、`priority` |
| `cpu` | `metrics` | CPUの番号。`0`など | 同じ番号 | `percent` |
| `heap` | `metrics` | ヒープのアドレス | 変数名。なければアドレス | `used`、`free`、`most_used` |
| `slab` | `metrics` | メモリスラブのアドレス | 変数名。なければアドレス | `used`、`free`、`most_used` |
| `stats` | `metrics` | グループのID | グループの名前 | [値](protocol.md#metric)の名前 |
| `net` | `metrics` | ネットワークインターフェイスのID | インターフェイスの名前 | [値](protocol.md#metric)の名前 |

- 割合は小数第2位までです。メモリはバイトです。
- `stats`と`net`は、Targetが送った値のままで、1つ前との差ではありません。1つのグループに同じ名前が2つあると、`reads (1)`のように番号を付けます。

### 欠けた理由

| `missing_because` | 意味 |
|---|---|
| `disconnected` | Targetとの接続が切れていた |
| `stopped` | `zri serve`が動いていなかった |
| `recording` | トレースを記録していた |
| `not_saved` | 保存できなかった |
