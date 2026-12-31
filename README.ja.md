# Runtime Inspector for Zephyr

[English](README.md)

> Zephyr® RTOS向けに、起動時間の内訳表示、FWバージョン間の性能比較、ネットワーク経由の実行時監視を行うツールです。既存のトレース・プロファイリングツールを使い始めるための手引きも載せています。非公式・開発中です。

**現在の状況:** 開発の初期段階です。以下の機能はすべて、Zephyrのシミュレーター(`native_sim`とQEMU)で動きます。実機ではまだ動かしていません。

![ダッシュボードのOverview画面。直近1分のCPUの負荷、使用率の高いメモリ、CPUをよく使うスレッドが並ぶ](docs/images/dashboard-overview.png)

*デモの[`pipeline`](docs/ja/demos.md)を、QEMUで動かした様子です。シミュレーターの値は、実機の性能を表しません。*

## クイックスタート

実機なしで、デモの様子をブラウザーで見られます。Ubuntu 24.04、Ubuntu 26.04、Debian 13のどれか(WSL2でもよい)と、`~/zephyrproject`に入れた[Zephyr v4.5.1とSDK](https://docs.zephyrproject.org/4.5.0/develop/getting_started/index.html)が必要です。

**端末1: Board側。** デモの[`pipeline`](docs/ja/demos.md#pipeline-増えたり減ったりする負荷)にAgentを組み込んでビルドし、QEMUで動かします。

```sh
git clone --branch v0.10.0 https://github.com/sa-kei728/runtime-inspector-for-zephyr.git ~/zri-quickstart
cd ~/zephyrproject && source .venv/bin/activate
west build -p -S zri -b qemu_x86 -d ~/zri-qemu ~/zri-quickstart/target/samples/pipeline -- -DEXTRA_ZEPHYR_MODULES=$HOME/zri-quickstart/target
west build -d ~/zri-qemu -t run
```

**端末2: Host側。** Hostを入れ、ダッシュボードを起動します。

```sh
cd ~/zri-quickstart
curl -LO https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases/download/v0.10.0/zri_0.10.0_all.deb
sudo apt install ./zri_0.10.0_all.deb
zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --zephyr ~/zephyrproject/zephyr
```

<http://127.0.0.1:8243/>を開きます。WSL2の場合は、Windowsのブラウザーでも開けます。CPUの負荷が15秒ごとに変わり、2段階で上がってから元に戻ります。

終えるときは、端末2でCtrl+C、端末1でCtrl+Aに続けてXを押します。Hostを削除するには、`sudo apt remove zri`を実行します。ほかのOSでは、パッケージの代わりに[zipを使います](docs/ja/host.md#用意する)。

## できること

| 機能 | 答えたい疑問 | 画面 | コマンド |
|---|---|---|---|
| ブラウザーを使わずに見る概要 | 端末かウィンドウで見て、機器に今問題がないか | - | `top`、`window` |
| 起動時間の内訳 | どの初期化処理のせいで起動が遅いのか | Boot | `boot` |
| FW間の比較 | 今回の更新で何が遅くなったのか、何がCPUやメモリを多く使うようになったのか | Boot | `compare`、`usage` |
| スレッド監視 | デバッグプローブのない機器で、各スレッドがCPUとスタックをどれだけ使っているか | Threads | `threads` |
| Zephyr標準のメトリクス | メモリ、CPUの負荷、ネットワーク統計、自分で定義したカウンターがどう変わるか | Metrics | `metrics` |
| メモリの警告 | メモリの返し忘れで、ヒープがなくなりかけていないか | Overview、Metrics、History | `serve` |
| スケジューリング分析 | 周期処理のスレッドがなぜ遅れるのか | Trace | `trace`、`intervals` |
| 履歴 | 見ていなかった間に、メトリクスがどう変わったか | History | `serve` |
| 日本語と英語 | ダッシュボードを日本語で読めるか | すべて | `serve` |
| ヘルプ | その値は何を表し、次に何を確認するか | Help | `serve` |

| Threads | Boot | History |
|---|---|---|
| [![Threads画面。各スレッドのCPU使用率、優先度、スタックの使用量](docs/images/dashboard-threads.png)](docs/images/dashboard-threads.png) | [![Boot画面。初期化処理ごとの時間が、かかった順に並ぶ](docs/images/dashboard-boot.png)](docs/images/dashboard-boot.png) | [![History画面。Targetの起動ごとの記録と、1つの値の推移](docs/images/dashboard-history.png)](docs/images/dashboard-history.png) |

実機ではまだ動かしていないので、実機の写真はありません。コマンドの表示例は、[Host側](docs/ja/host.md)の文書にあります。

これらの疑問の多くには、Zephyrの既存ツールで答えられます。このプロジェクトは、それらの置き換えを目指しません。目的に合うツールは、[既存ツールの手引き](docs/ja/guide/README.md)で選べます。たとえば、デバッグプローブがあってスレッドの様子を見たい場合は、[ZView](docs/ja/guide/zview.md)が向いています。

## Board側とHost側

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph host["Host側: 自分のPC"]
    browser["ブラウザー"] -- "HTTP(同じPCの中だけ)" --> zri["zri<br>(Python)"]
  end
  subgraph board["Board側: 自分のFW"]
    agent["ZRIのAgent<br>(Zephyrモジュール、C)"] --- app["自分のアプリ"]
  end
  zri -- "TCPポート4243" --> agent
```

| | Board側 | Host側 |
|---|---|---|
| 何のことか | ボードやシミュレーターで動くFW | FWの様子を見るPC |
| 必要なもの | LinuxまたはWSL2、Zephyr v4.5.1とSDK | Python 3.12以降、ブラウザー(端末だけでも使える) |
| やること | 1. Agentを加えて、自分のアプリをビルドする(`west build`に指定を2つ足す)<br>2. FWにIPアドレスを設定する<br>3. 動かす | 1. [リリース](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases)を[入れる](docs/ja/host.md#用意する)<br>2. `zri serve アドレス`を実行する<br>3. 画面を開く |
| 詳しい手順 | **[Board側](docs/ja/board.md)** | **[Host側](docs/ja/host.md)** |

接続に認証と暗号化はありません。Agentは、開発用のビルドでだけ有効にし、信頼できるネットワークで使ってください。

## 対応環境

「確認済み」は、テストか人が動かして確認したことを表します。「ビルドのみ」は、まだ誰も動かしていないことを表します。

**Board側。** Zephyr v4.5.1とSDK 1.0.1を、Ubuntu 24.04(WSL2を含む)で使います。接続はIPv4のTCPです。

| ボード | 状態 | 起動、比較 | スレッド | メトリクス | トレース |
|---|---|---|---|---|---|
| `qemu_x86` | 確認済み | 可 | 可 | 可 | 可 |
| `native_sim` | 確認済み | 可。ただし処理の時間は0 ms | 不可 | CPUの負荷は不可、ネットワークの件数は0のまま | 可 |
| `qemu_cortex_m3` | `tests/`のアプリで確認済み。デモは未確認 | 可 | 可 | 未確認 | 未確認 |
| `frdm_mcxn947/mcxn947/cpu0` | ビルドのみ | - | - | - | - |
| ほかのボード | 未確認 | - | - | - | - |

複数のCPUを使うFW(`CONFIG_SMP`)でのトレースの記録には対応していません。

**Host側。**

| 項目 | 確認済み | 未確認 |
|---|---|---|
| OS | Ubuntu 24.04(WSL2を含む)、Ubuntu 26.04とDebian 13(コンテナー)、Windows 11、Windows Server 2025 | macOS、ほかのLinux |
| Python | 3.12、3.13、3.14。追加のパッケージはいらない | それより新しいバージョン |
| ブラウザー | Chromium | Firefox、Safari |
| 端末(`top`を使う場合だけ) | Linuxの端末(Ubuntu 24.04)、Windows 11のWindows Terminalとコンソールウィンドウ | SSHの接続先、macOS |
| デスクトップ(`window`を使う場合だけ) | Windows 11、WSL2のUbuntu 24.04 | macOS、ほかのデスクトップ |
| Node.js(画面を自分でビルドする場合だけ) | 26 | 22から25(動く見込み) |

## 開発

確認用のスクリプトには、Python 3.12以降が必要です。追加のパッケージはいりません。デモアプリを動かすテストには上記のZephyrも必要で、ない場合はスキップされます。

```sh
python3 scripts/check_docs.py          # 要求、機能、テスト、リンクの整合を確認
python3 -m unittest discover tests     # テスト
```

ダッシュボードと文書のWebサイトの検査は別にあり、Node.jsが必要です。[web/README.md](web/README.md)と[site/README.md](site/README.md)(どちらも英語)を参照してください。GitHub Actionsでも、プルリクエストごとに実行します。変更の影響を受けない検査は省きます。Zephyrがいらないテストは、Windowsでも実行します。

作業を始める前に、[現在の状況](docs/STATUS.md)を読んでください。

## ドキュメント

[Webサイト](https://sa-kei728.github.io/runtime-inspector-for-zephyr/ja/)なら、メニューからたどって読めます。

- [Board側](docs/ja/board.md)と[Host側](docs/ja/host.md): このツールの使い方
- [デモ](docs/ja/demos.md): ボードがなくても試せる、値が変わるアプリ
- [既存ツールの手引き](docs/ja/guide/README.md)
- [開発ツール](docs/ja/tools.md)
- [エージェントハーネス](docs/ja/harness.md)
- [AGENTS.md](AGENTS.md): コーディングエージェントへの指示(英語)
- [SECURITY.md](SECURITY.md): 脆弱性の報告方法

開発の文書は、[現在の状況と次の作業](docs/STATUS.md)、[要求仕様](docs/requirements.md)、[全体仕様](docs/architecture.md)、[機能仕様](docs/features/)、[決定記録](docs/decisions.md)、[開発と運用のルール](docs/rules.md)です。このうちWebサイトに載せているのは、全体仕様だけです。

## ライセンス

[Apache License 2.0](LICENSE)

これは非公式のプロジェクトです。Zephyr ProjectおよびThe Linux Foundationとの提携関係はなく、承認も受けていません。ZephyrはThe Linux Foundationの登録商標です。
