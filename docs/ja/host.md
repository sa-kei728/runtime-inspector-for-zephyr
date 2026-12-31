# Host側

[English](../host.md) | [READMEに戻る](../../README.ja.md)

FWの様子を見るPCの側で行うことをまとめています。FWにはAgentが必要です。[Board側](board.md)を参照してください。

以下のコマンドは、QEMUのデモ(アドレスは`127.0.0.1`)を見る場合の例です。ボードを見る場合は、コンソールに表示されるアドレスに変えてください。

## 用意する

Python 3.12以降が必要です。追加のパッケージはいりません。入れ方は3つあります。このほかに、[Windowsでウィンドウだけを使う方法](#pythonなしでウィンドウを使う)があります。

- **Ubuntu 24.04、Ubuntu 26.04、Debian 13のパッケージを使う。** [下の説明](#パッケージ)を参照してください。
- **リリースのzipを使う。** どのOSでも使えます。[Releases](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases)からzipをダウンロードして展開します。ダッシュボードの画面も入っています。コマンドは、展開したフォルダーで実行します。
- **リポジトリをcloneする。** コマンドは、`host`フォルダーで実行します。ダッシュボードを使うには、Node.js 22以降で一度だけ画面をビルドします。手順は[web/README.md](../../web/README.md)(英語)にあります。

FWとHostは、同じバージョンを使ってください。FWは、`v0.10.0`のようなリリースのタグか、同じcloneからビルドします。

文書のコマンドは、パッケージを入れた場合の`zri`で書いています。zipやcloneを使う場合は、上のフォルダーで、`zri`の代わりに`python3 -m zri`と打ってください。Windowsでは、Pythonの入れ方に応じて、`py -m zri`か`python -m zri`になります。

### パッケージ

[Releases](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases)から、名前が`.deb`で終わるファイルをダウンロードして入れます。

```sh
sudo apt install ./zri_*_all.deb
```

- `zri`は、どのフォルダーでも使えます。仮想環境が有効でも、OSのPythonで動きます。
- `zri --version`でバージョンが分かります。FWは、同じバージョンからビルドしてください。
- bashとzshでは、Tabキーでコマンド、オプション、ファイル名を補完できます。入れた後に、新しい端末を開いてください。bashでは`bash-completion`パッケージが必要です。Ubuntuには最初から入っています。
- 更新するには、新しいリリースのファイルを同じように入れます。削除するには、`sudo apt remove zri`を実行します。[履歴](#履歴)のファイルは、自分で消すまで残ります。

## ダッシュボード

```sh
zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

表示されたアドレス`http://127.0.0.1:8243/`をブラウザーで開きます。画面は1秒ごとに更新されます。画面を開いたままzriを別のバージョンに入れ替えると、再読み込みを求める表示が出ることがあります。

画面は日本語と英語で使えます。上の**English**か**日本語**で選びます。初めはブラウザーの言語に合わせ、選んだ言語はブラウザーに保存します。名前、設定名、コマンド、ファイル名、単位は、どちらの言語でも同じです。OSのエラーも英語のままです。ほかのコマンドのうち、日本語でも表示するのは[`top`](#targetの概要)と[`window`](#同じ概要をウィンドウで見る)だけです。

アドレスを付けずに`serve`を起動し、画面で入力することもできます。履歴と、保存した起動結果の比較は、Targetがなくても使えます。別のTargetを見るには、どの画面でも、上にある**接続先を変える**(英語では**Change target**)を選びます。

- 開いているすべての画面がそのTargetに変わり、前のTargetの値は消えます。メトリクスとスレッドの状態は[履歴](#履歴)に残ります。必要なトレースと起動結果は、先に保存してください。
- `--elf`は変わりません。別のビルドのFWなら、名前の代わりにアドレスが表示されます。そのときは、そのFWのファイルを付けて`serve`を起動し直してください。

- `--elf`を付けると、関数、ヒープ、スラブを名前で表示します。Targetで動いているFWをビルドしたときの`zephyr.elf`を指定します。`native_sim`では`zephyr.exe`です。別のビルドのファイルなら、誤った名前の代わりにアドレスを表示します。
- トレースを記録するには、`--zephyr`か`ZEPHYR_BASE`で、FWのビルドに使ったバージョンのZephyrのソースを指定します。
- 画面のポートの変更など、すべての引数は[`zri serve`](interfaces/cli.md#zri-serve)にあります。

| 画面 | 見られるもの |
|---|---|
| 概要(Overview) | 警告、CPUの負荷、使用率の高いメモリ、CPUをよく使うスレッド |
| メトリクス(Metrics) | Zephyr自身が集めている値。ヒープ、メモリスラブ、CPUの負荷、統計、ネットワーク |
| スレッド(Threads) | 各スレッドのCPU使用率、優先度、スタックの使用量 |
| 履歴(History) | メトリクスとスレッドの状態の推移。Targetの以前の起動の分も見られる |
| 起動(Boot) | 初期化処理ごとの時間と、保存した結果より遅くなったものや、[使用量が増えたもの](#増えた使用量) |
| トレース(Trace) | スレッドと割り込みの動きを記録する |

画面の見方は、各画面の**この画面の見方**(英語では**How to read this screen**)か、メニューの**ヘルプ**(**Help**)で読めます。各画面の写真を付けて、値の意味と、画面に現れることから考えられる状態、次に確認することを説明します。Targetへの接続も、インターネットへの接続もなしで読めます。

メトリクスの画面の見出し(**ヒープ**など)には、`?`の印があります。何の値で、どうなったら注意が必要かは、見出しにマウスを重ねるか、印を押すと読めます。キーボードでは印に移動すると表示し、Escキーで消します。FWが集めていない種類でも読めます。

ヒープかメモリスラブの空きが減り続けて戻らないと、概要とメトリクスの画面に、警告と、使い切るまでの時間の目安が出ます。警告が出るまでには、少なくとも100秒分の値が必要です。ゆっくり減るときは、もっとかかります。Targetか`zri serve`を起動し直すと、最初から見直します。何時間もかけて増減するメモリでは、初めて減っている間に警告が出ることもあります。デモの[leak](demos.md#leak-戻ってこないメモリ)で、警告が出る様子を見られます。

![Threads画面。各スレッドのCPU使用率、優先度、スタックの使用量](../images/dashboard-threads.png)

![Boot画面。初期化処理ごとの時間が、かかった順に並ぶ](../images/dashboard-boot.png)

- 概要、メトリクス、スレッドの画面の推移は、直近の10分です。ページを再読み込みすると消えますが、履歴の画面には残ります。
- 画面をいくつ開いても、`serve`がTargetにつなぐ接続は1本だけです。Targetが再起動すると、自動でつなぎ直します。
- 画面を開けるのは、同じPCからだけです。

### 履歴

`serve`は、後から見返せるように、メトリクスとスレッドの状態をファイルに保存します。履歴の画面で、Targetの起動ごとの記録と、データが途切れた期間を見られます。空きが減り続けたヒープとメモリスラブと、減り始めた時刻も一覧に出ます。何週間も続いた記録では、この一覧が出るまでに時間がかかることがあります。

![History画面。Targetの起動ごとの記録と、1つの値の推移](../images/dashboard-history.png)

ファイルは`~/.local/share/zri/history.sqlite`、Windowsでは`%LOCALAPPDATA%\zri\history.sqlite`です。1 GB(デモなら約30日分)まで増え、その後は古いものから消えます。場所は`--history`、上限は`--history-limit`で変えられ、`--no-history`で止められます。

前のバージョンのzriが保存した履歴と起動結果は、新しいバージョンでも使えます。逆に、新しいバージョンのものを前のバージョンでは使えないことがあります。すべてのファイルと中身は、[保存するファイルの仕様](interfaces/files.md)にあります。

## コマンド

ブラウザーを使わずに見ることもできます。Targetの概要を、`top`は端末の1画面に、`window`はウィンドウに表示します。ほかのコマンドは、それぞれ1つのことを表示します。Targetは一度に1つのHostしか扱わないので、先に`serve`を止めてください。以下の表示例は、QEMUで動かしたデモの[`pipeline`](demos.md#pipeline-増えたり減ったりする負荷)で、負荷が少ないときのものです。**実機の性能を表しません。**

| コマンド | 内容 |
|---|---|
| [`top`](#targetの概要) | CPUの負荷、スレッド、メモリ、警告を1画面に表示する |
| [`window`](#同じ概要をウィンドウで見る) | 同じ内容をウィンドウに表示する |
| [`boot`](#起動時間) | 起動の各処理にかかった時間を表示する |
| [`usage`](#増えた使用量) | 一定の時間の、CPU、スタック、ヒープの使用量を測る |
| [`compare`](#遅くなった処理) | 保存した2つの結果を比べ、遅くなったものや、[使用量が増えたもの](#増えた使用量)を表示する |
| [`threads`](#スレッド) | 各スレッドのCPUとスタックの使用量を表示する |
| [`metrics`](#メトリクス) | Zephyr自身が集めている値を表示する |
| [`trace`、`intervals`](#スレッドが遅れる原因) | スレッドの動きを記録し、遅れた原因を表示する |
| `watch` | 1秒ごとにメッセージを表示し、接続を確認する |

コマンドの後に`--help`を付けると、オプションの一覧が出ます。すべてのコマンドと引数、終了コード、環境変数は[`zri`のコマンド](interfaces/cli.md)にあります。接続するコマンドは、Targetから10秒間何も届かないと終了します。`serve`、`top`、`window`は終了せず、つなぎ直します。この時間は`--timeout`で変えられます。

### Targetの概要

```sh
zri top 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

```text
zri top  127.0.0.1:4243  接続中
FW 0.1.0、ボード qemu_x86、Zephyr 4.5.1、起動から10 min 16 s
シミュレーター: ここに表示する時間と負荷は、実機の性能ではありません。
CPU 0の負荷: 66.1% (直近10分)
100% ⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
     ⣀⣸⠉⢣⠀⢀⣀⡏⠉⡇⠀⣀⣸⠉⢹⠀⢀⣀⡏⠉⡇⠀⣀⣀⠏⢹⠀⢀⣀⣸⠉⡇⠀⣀⣀⡏⠉⡇⠀⣀⣸⠉⢹⠀⢀⣀⡏⠉⡇⠀⣀⣰⠉⢹⠀⢀⣀⡜⠉⡇⠀⣀⣀⡏⠹⡀⢀⣀⣸⠉⢣⠀⢀⣀⡇
  0% ⠀⠀⠀⠸⠤⠇⠀⠀⠀⠧⠴⠁⠀⠀⠸⠤⠎⠀⠀⠀⠧⠤⠇⠀⠀⠘⠤⠼⠀⠀⠀⠱⠤⠇⠀⠀⠀⠧⠴⠁⠀⠀⠸⠤⠎⠀⠀⠀⠧⠤⠃⠀⠀⠸⠤⠼⠀⠀⠀⠸⠤⠇⠀⠀⠀⠧⠼⠀⠀⠀⠸⠤⠇⠀⠀
CPUを使っているスレッド (9件のうち7件)
                 CPU             スタック             使用量 / 大きさ
process_thread 50.3% █████▌·····    52.7% █████▊·····   540 / 1,024 B
idle           34.0% ███▊·······    42.5% ████▋······     272 / 640 B
send_thread    15.1% █▋·········    45.7% █████······   468 / 1,024 B
zri_agent       0.4% ···········    69.3% ███████▋··· 1,596 / 2,304 B
rx_q[0]         0.1% ···········    76.5% ████████▍·· 1,148 / 1,500 B
measure_thread  0.1% ···········    43.4% ████▊······   444 / 1,024 B
net_mgmt        0.0% ···········    47.6% █████▎·····     400 / 840 B
使用率の高いメモリ (7件のうち5件)
                                              使用量 / 大きさ
results_heap         ヒープ 77.2% ████████▌·· 6,208 / 8,040 B
samples_slab   メモリスラブ 70.0% ███████▊···   896 / 1,280 B
tcp_conns_slab メモリスラブ 33.3% ███▋······· 1,360 / 4,080 B
_system_heap         ヒープ  0.0% ···········       0 / 284 B
z_malloc_heap        ヒープ  0.0% ···········    0 / 16,300 B
L: English  q: 終了
```

この例は、負荷が多いときのものです。端末の全体を使って表示し、1秒ごとに更新します。スレッドは最大7件、メモリは最大5件です。端末が小さいと、表示する件数が減ります。グラフは直近の10分です。Targetが再起動したときや接続が切れたときは、その理由と、最後の値とその時刻を表示し、自動でつなぎ直します。`L`で日本語と英語を切り替え、`q`で終了します。

`top`はPCのポートを開かず、何も保存しません。履歴、トレース、2つのバージョンの比較には、[ダッシュボード](#ダッシュボード)かほかのコマンドを使ってください。

### 同じ概要をウィンドウで見る

```sh
zri window
```

`top`と同じ内容をウィンドウに表示します。上の欄にTargetのアドレスを入れて、**接続**を押します。`top`と同じように、アドレスと`--elf`をコマンドに付けることもできます。言語は右上で選びます。ウィンドウを閉じると、コマンドも終わります。

- ウィンドウには`tkinter`を使います。WindowsのPythonには付いています。UbuntuとDebianでは別のパッケージなので、`sudo apt install python3-tk`で入れます。
- 画面読み上げソフトは、このウィンドウを読み上げられません。ダッシュボードかほかのコマンドを使ってください。
- `top`と同じく、PCのポートを開かず、何も保存しません。

#### Pythonなしでウィンドウを使う

x64のPCのWindows 11には、Pythonのいらないzipがあります。使えるのはウィンドウだけで、ダッシュボードとほかのコマンドは入っていません。

1. [Releases](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases)から、名前が`zri-window-`で始まるファイルをダウンロードします。`v0.10.0`までのリリースにはありません。
2. すべて展開して、展開したフォルダーの`zri-window.exe`を開きます。

- `zri-window.exe`の引数は、`zri window`と同じです。`.\zri-window.exe 192.0.2.1 --elf zephyr.elf`のように、アドレスを先頭に書きます。オプションを先頭に書くと、何も表示せずに終わります。
- エラーはダイアログに表示します。
- `zri-window.exe`は、Pythonの名前を変えたものです。そのため、署名はPython Software Foundationのものです。このプロジェクトのファイルには署名していません。
- PCには何もインストールしません。削除するには、フォルダーを消します。

開発用のPCとGitHub Actionsで作って展開したzipで確認しました。リリースからダウンロードしたzipでは、まだ確認していません。

### 起動時間

```sh
zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --by-time
```

```text
firmware 0.1.0 on qemu_x86
  #  LEVEL                   TIME  FUNCTION
 13  APPLICATION        10.337 ms  tracing_init
 11  POST_KERNEL        10.135 ms  net_init
 10  POST_KERNEL         1.367 ms  e1000_probe (eth0)
 ...
  1  PRE_KERNEL_1  not measurable  statics_init
 ...
main(): 23.552 ms
ready:  zri_app_ready() has not been called
Counted from the start of step 9 (malloc_prepare), not from power-on.
```

`--by-time`を付けなければ、動いた順に並びます。時刻を信頼できない段階で動いた処理は、時間の代わりに`not measurable`(計測不可)と表示されます。

### 遅くなった処理

それぞれのFWの起動結果を保存し、2つのファイルを比べます。

```sh
# 前のFWを動かした状態で
zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/old.json
# ビルドし直して、新しいFWを動かした後
zri boot 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/new.json
zri compare ~/old.json ~/new.json
```

遅くなった量の大きい順に表示されます。増加が10%と1 msの両方を超えた時間があれば、`compare`は終了コード3で終わるので、CIを失敗させられます。許容範囲は`--limit-percent`と`--limit-ms`で変えられます。

前のFWでは`zri_app_ready()`が呼ばれ、新しいFWでは保存した時点でまだ呼ばれていない場合も、終了コードは3です。`boot --save`は、アプリが利用可能になってから実行してください。

`main()`と`ready`の時間は、時間を測れた最初の処理から数えます。その処理が新しいFWで変わっていると、`compare`が警告します。そのときは処理ごとの時間を見て、この2つの時間の差は当てにしないでください。

### 増えた使用量

スレッドのスタックが足りなくなってきたことや、ヒープが埋まってきたことは、起動時間には表れません。それぞれのFWを一定の時間測り、2つのファイルを比べます。

```sh
# 前のFWを動かした状態で
zri usage 127.0.0.1 --from 10 --seconds 30 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/old-usage.json
# ビルドし直して、新しいFWを動かした後
zri usage 127.0.0.1 --from 10 --seconds 30 --elf ~/zri-qemu/zephyr/zephyr.elf --save ~/new-usage.json
zri compare ~/old-usage.json ~/new-usage.json
```

次は、デモの[`leak`](demos.md#leak-戻ってこないメモリ)で、間違いを直したものを前のFW、間違いのあるものを新しいFWとして比べた結果です。

```text
 ...
           OLD             NEW  DIFFERENCE  CPU
                                            about the same: 8

           OLD             NEW  DIFFERENCE  STACK MOST USED, BYTES
           552            1152        +600  reader_thread  MORE
                                            about the same: 6

           OLD             NEW  DIFFERENCE  HEAP MOST USED, BYTES
            44            3256       +3212  messages_heap  MORE
                                            about the same: 2

USES MORE than allowed (CPU: 1 points, memory: 10% and 128 bytes): stack of reader_thread, messages_heap
```

- 次のどちらかのとき、`compare`は終了コード3で終わります。スタックかヒープの最大使用量の増加が、10%と128バイトの両方を超えた。または、スレッドごとのCPU使用率か、アイドル以外の合計が、1ポイントを超えて増えた。許容範囲は`--limit-percent`、`--limit-bytes`、`--limit-cpu`で変えられます。既定の値は、実機で確認するまでの仮のものです。
- `--from 10`を付けると、FWが起動してから10秒後に測り始めます。値は、その間にFWが何をしたかで変わるので、`--from`と`--seconds`は両方で同じにしてください。違うときは、`compare`が警告します。
- 前の結果にスレッドかヒープがあり、新しい結果にないときは、終了コード1で終わります。設定が変わっただけで、検査が通ってしまわないようにするためです。
- 同じ内容をダッシュボードでも見られます。起動(Boot)の画面の**何が遅くなったか**(英語では**What got slower?**)で2つのファイルを選び、**比較する**(**Compare**)を選びます。

### スレッド

```sh
zri threads 127.0.0.1
```

```text
firmware 0.1.0 on qemu_x86
    CPU  PRIORITY        STACK USED  STACK SIZE  NAME
  89.3%        15       272 (42.5%)         640  idle
   5.2%         5       540 (52.7%)        1024  process_thread
   5.1%         6       468 (45.7%)        1024  send_thread
   0.2%        14      1596 (69.3%)        2304  zri_agent
 ...
```

表は1秒ごとに更新され、CPUを最も使ったスレッドが先頭に並びます。端末の高さにすべてのスレッドが収まらないときは、CPUの使用が少ないスレッドを省き、表の下に省いた件数を表示します。警告には、省いたスレッドの名前も出ます。ファイルやパイプへの出力では、すべてのスレッドが出ます。スタックの80%を超えて使ったスレッドには`STACK LOW`と表示されます。この値は`--stack-limit`で変えられます。

### メトリクス

```sh
zri metrics 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf
```

```text
            CPU LOAD  CPU
               11.1%  0

     HEAP BYTES USED          FREE       MOST USED  NAME
          576 (7.2%)          7464             612  results_heap
 ...
     SLAB BYTES USED          FREE       MOST USED  NAME
        1360 (33.3%)          2720            1360  tcp_conns_slab
 ...
               STATS        CHANGE  NAME
                 471          +101  pipeline: measured
 ...
             NETWORK        CHANGE  NAME
               28176         +4553  eth0: bytes_sent
 ...
```

`CHANGE`は1秒前との差です。`STATS`の1つのグループに同じ名前の値が複数あれば、`reads (1)`、`reads (2)`のように番号が付きます。FWが集めていない種類については、必要な設定名が表示されます。端末の高さにすべての行が収まらないときは、行の多い表を短くし、省いた行数を種類ごとに表の下へ表示します。ファイルやパイプへの出力では、すべての行が出ます。ネットワーク統計には、このツール自身の通信も含まれます。このデモでは、毎秒約3キロバイトです。

### スレッドが遅れる原因

```sh
zri trace 127.0.0.1 --save ~/trace --zephyr ~/zephyrproject/zephyr
zri intervals ~/trace measure_thread --zephyr ~/zephyrproject/zephyr
```

```text
measure_thread: started 16 times in 155.316 ms
Interval: shortest 9.945 ms, average 9.997 ms, longest 10.027 ms
The longest ended at 34.751 ms. The thread was ready at 34.717 ms, and waited 0.034 ms for the CPU while these ran:
     0.020 ms  interrupts
     0.012 ms  idle
```

`trace`は1秒間(`--ms`で変更可)記録し、フォルダーに保存します。その中の`trace.json`を[ui.perfetto.dev](https://ui.perfetto.dev)で開くと、すべてのスレッドと割り込みの動きを時系列で見られます。`intervals`は、スレッドが動き始める間隔と、最も長い間隔で待たされていた間に何が動いていたかを表示します。デモの`measure_thread`は、10 msごとに動きます。この例では、155 msでFWのバッファーがいっぱいになりました。そのことは`trace`が表示します。

通信の遅いネットワークでは、`zri`自身の通信の処理が、記録に混ざることがあります。Targetは、送ったデータの受信確認を最大1秒待ってから記録します。それより遅れた確認は記録中に届き、その受信にCPUの時間を使います。

もっと長く記録するには、[Board側](board.md#トレースが途中で切れる場合)を参照してください。

## 自分のプログラムから使う

`serve`の実行中は、自分のプログラムからも、同じデータをJSONで受け取れます。画面がなくても使えます。

```sh
curl http://127.0.0.1:8243/api/metrics
```

`/api/target`、`/api/boot`、`/api/threads`、`/api/metrics`が最新のデータを、`/api/history`が保存した記録を返します。接続先の変更、2つの起動結果の比較、トレースの記録を含むすべての要求と応答は、[`zri serve`のHTTP API](interfaces/http-api.md)にあります。

## 何も表示されないとき

| 症状 | 確認すること |
|---|---|
| 接続を拒否される、応答がない、名前に合うアドレスがない | メッセージに、確認することが出る。指定するアドレスは[Board側](board.md#ネットワークにつなぐ)にある |
| Targetから10秒間何も届かない | ほかのコマンドや`serve`が使っていないか。Targetは一度に1つのHostしか扱わない。または、[CPUを使い続けるスレッド](board.md#cpuを使い続けるスレッドがある場合)がないか |
| Targetのプロトコルが違うと表示される | FWとHostのバージョンが違う。[同じバージョンを使う](#用意する)。2つが送り合うものは[通信の仕様](interfaces/protocol.md)にある |
| 名前の代わりにアドレスが出て、ELFファイルの警告が出る | 動作中のFWと別のビルドのファイルを使っている。ビルドし直したら、新しいFWを書き込むか起動し、そのファイルを`--elf`に指定する |
| FWがその内容を報告しないと表示される | メッセージに必要な設定名が出る。[報告する内容を選ぶ](board.md#報告する内容を選ぶ)を参照 |
| このバージョンに画面がないと表示される | cloneを使っている。画面をビルドするか、リリースを使う |
