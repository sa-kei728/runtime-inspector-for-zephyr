# 全体仕様

Targetで計測したデータを、Hostが受け取って分析し、表示します。用語の意味は[要求仕様](requirements.md#用語)に、機能ごとの進み具合は[現在の状況](STATUS.md)に書きます。実装しながら更新します。

## 構成

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph target["Target(Zephyr)"]
    hooks["起動とトレースのフック"] --> buf["RAMバッファ"] --> agent["Agent"]
    state["スレッドの状態と<br>標準のメトリクス"] --> agent
  end
  subgraph host["Host(開発PC)"]
    backend["バックエンド(zri serve)"] --> db[("SQLite")]
    cli["CLI、端末の画面、ウィンドウ"]
    web["ブラウザーの画面"]
  end
  agent -- "TCP/IP(1本)" --> backend
  agent -. "TCP/IP" .-> cli
  backend -- "HTTP" --> web
```

Targetは一度に1つの相手だけを扱います。バックエンドがその1本を持ち、複数の画面に配ります。つなぐ相手は、起動時か画面で指定します([F11](features/F11-target-choice.md))。バックエンドの実行中は、CLI、端末の画面([F23](features/F23-terminal-screen.md))、ウィンドウ([F24](features/F24-window.md))のどれからも、同じTargetにつなげません。どれも、受信と分析に同じ処理を使います。

| Targetが行うこと | Hostが行うこと |
|---|---|
| 起動とトレースのイベントの収集、時刻の付与、RAMへの一時保存 | 受信とデータの解釈 |
| スレッドの状態と標準のメトリクスの読み取り | 割合や1つ前との差の計算、単位の変換 |
| JSONにして送信。トレースの中身はCTFのまま | 保存、FW間の比較、警告、表示 |

FWへの影響を抑えるため、Targetは読んだ値をそのまま送ります。割合や1つ前との差の計算、単位の変換、表の作成はHostで行います。

## OSI参照モデルで見たソフトウェア構成

HostとTargetのファイルを、OSI参照モデルの層に当てはめた図です。実際のプロトコルはTCP/IPなので、第5層から第7層の境目ははっきりしません。1つのファイルが複数の層の役割を持つこともあります。青いところがこのプロジェクトのコードで、灰色のところはOSやZephyrが受け持ちます。

HostとTargetの間で、同じ層どうしがやり取りする内容は次のとおりです。

| 層 | Target ⇔ Host | Host ⇔ ブラウザー |
|---|---|---|
| 第7層 アプリケーション | `hello`、`boot`、`threads`、`metrics`、`trace`、`beat`などのメッセージ(`proto` 7)。Hostからの依頼は`trace 時間`だけ | HTTP/1.1。画面のファイルと`/api/...` |
| 第6層 プレゼンテーション | JSON(UTF-8、1行に1つ)。トレースの中身はCTFのバイナリ | JSON(UTF-8) |
| 第5層 セッション | 1つの接続が1つのセッション。最初に`hello`を送り、`beat`が届き続けることで生きていると分かる(トレースの記録中は届かない)。同時に1つだけ | なし。要求は1つずつ独立している |
| 第4層 トランスポート | TCP。Targetのポート4243 | TCP。Hostのポート8243 |
| 第3層 ネットワーク | IPv4 | IPv4。`127.0.0.1`だけ |
| 第2層と第1層 | イーサネット、またはシミュレーターの中の通信 | PCの中のループバック |

認証と暗号化は、どの層にもありません([D-023](decisions.md))。

### Host側

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph out["層の外: 分析、保存、操作"]
    cli["CLI<br>__main__.py<br>シェルの補完<br>completion.py<br>端末の画面<br>top.py<br>デスクトップのウィンドウ<br>window.py<br>閉じた出力先の見分け<br>output.py"]
    analysis["分析と表の作成<br>measurement.py、boot.py、<br>compare.py、threads.py、<br>metrics.py、intervals.py、<br>usage.py、compare_usage.py、<br>falling.py"]
    store["保存と名前の検索<br>history.py(SQLite)、<br>result_file.py、elf.py"]
    reason["失敗と警告の理由の種類<br>reason.py"]
  end
  subgraph l7["第7層 アプリケーション"]
    http["HTTPのAPIと画面の配信<br>server.py、api.py"]
    keep["最新の値の保持<br>backend.py<br>概要と日英の文<br>overview.py<br>words.py"]
    msg["メッセージの種類と項目<br>protocol.py<br>trace依頼の送信<br>connection.py"]
  end
  subgraph l6["第6層 プレゼンテーション"]
    ctf["CTFの解釈と変換<br>zephyr_tree.py"]
    json["JSONの解釈と検査<br>protocol.py"]
    apijson["JSONの作成と解釈<br>api.py、server.py"]
  end
  subgraph l5["第5層 セッション"]
    session["接続、切断、無通信の検出<br>connection.py<br>1本の維持とつなぎ直し<br>backend.py"]
    none["なし"]
  end
  subgraph l4["第4層 トランスポート"]
    client["TCPクライアント<br>Pythonのsocket"]
    server["TCPサーバー 127.0.0.1:8243<br>Pythonのhttp.server"]
  end
  subgraph l3["第3層 ネットワーク"]
    ip["IPv4<br>OS"]
    loop3["IPv4のループバック<br>OS"]
  end
  subgraph l21["第2層 データリンク、第1層 物理"]
    nic["イーサネット<br>OSとLANアダプター<br>(シミュレーターでは<br>PCの中だけの通信)"]
    loop2["PCの中だけの通信<br>OS"]
  end
  cli --- analysis
  cli --- store
  analysis --- http
  analysis --- msg
  store --- keep
  http --- keep --- msg
  msg --- ctf --- json
  msg --- json --- session --- client --- ip --- nic
  http --- apijson --- none --- server --- loop3 --- loop2
  nic === target(["Target"])
  loop2 === browser(["ブラウザーの画面<br>web/(React)"])
  classDef ours fill:#dbeafe,stroke:#2563eb,color:#111827
  classDef os fill:#f3f4f6,stroke:#9ca3af,color:#111827
  class cli,analysis,store,reason,msg,keep,http,ctf,json,apijson,session,browser ours
  class none,client,server,ip,loop3,nic,loop2,target os
```

- CLIと`zri serve`は、同じ処理でTargetとつながります。`server.py`と`api.py`を通るのは`zri serve`だけです。`backend.py`は`zri top`と`zri window`も使います。この2つは、`overview.py`が作った内容を描くだけで、HTTPを使いません([D-333](decisions/D-333.md))。
- `output.py`は、標準出力か標準エラー出力の読み手が先に閉じたことを、Targetとの接続の失敗と分けます。`backend.py`と`server.py`も使います。
- `reason.py`は、失敗と警告の理由に、画面がほかの言語で表示するための種類を付けます([F20](features/F20-language.md))。日本語になるのは画面とコマンド`zri top`、`zri window`だけで、CLIのほかの文は変わりません。どの層からも使います。
- `server.py`は、`Host`と`Origin`のヘッダーを第7層で検査し、ほかのWebサイトからの要求を断ります。

### Target側

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
  subgraph out["層の外: アプリとZephyrのカーネル"]
    app["アプリ<br>zri_app_ready()を呼ぶ"]
    hooks["起動とトレースのフック<br>Zephyrのカーネル"]
    api["スレッド、メモリ、CPU、<br>統計の公開API<br>Zephyr"]
  end
  subgraph l7["第7層 アプリケーション"]
    boot["起動の記録<br>boot.c"]
    trace["トレースの記録<br>trace.c"]
    state["スレッドとメトリクス<br>threads.c、metrics.c"]
    agent["hello、beat、送る順番、<br>trace依頼の解釈<br>agent.c、build_id.ld"]
  end
  subgraph l6["第6層 プレゼンテーション"]
    json["JSONの作成<br>上の各ファイル、json.h"]
    ctf["CTFの作成<br>Zephyrのトレース機能"]
  end
  subgraph l5["第5層 セッション"]
    session["Hostを1つずつ受け付け、<br>切れたら次を待つ<br>agent.c"]
  end
  subgraph l4["第4層 トランスポート"]
    port["通信方式の境目<br>transport.h<br>TCPサーバー(4243)<br>transport_tcp.c"]
    tcp["ソケットとTCP<br>Zephyr<br>(native_simではLinux)"]
  end
  subgraph l3["第3層 ネットワーク"]
    ip["IPv4<br>Zephyr<br>(native_simではLinux)"]
  end
  subgraph l21["第2層 データリンク、第1層 物理"]
    eth["イーサネット<br>Zephyrとボード<br>(シミュレーターでは<br>PCの中だけの通信)"]
  end
  app --- boot
  hooks --- boot
  hooks --- trace
  api --- state
  boot --- agent
  trace --- agent
  state --- agent
  agent --- json
  trace --- ctf
  json --- session
  ctf --- session
  session --- port --- tcp --- ip --- eth
  eth === host(["Host"])
  classDef ours fill:#dbeafe,stroke:#2563eb,color:#111827
  classDef os fill:#f3f4f6,stroke:#9ca3af,color:#111827
  class boot,trace,state,agent,json,session,port ours
  class app,hooks,api,ctf,tcp,ip,eth,host os
```

- 別の通信方式を加えるときは、`transport.h`の関数を実装したファイルに差し替えます。第5層より上は変えません(REQ-002)。
- `boot.c`、`threads.c`、`metrics.c`、`trace.c`は互いに独立していて、使わないものはビルドから外せます。
- `build_id.ld`は、リンカーが付けるビルドIDをFWに入れます。`agent.c`が`hello`で送り、HostがELFファイルと照合します([F11](features/F11-target-choice.md))。

第4層から第1層を受け持つものは、動かす環境で変わります。

| 層 | native_sim | QEMU(`qemu_x86`) | FRDM-MCXN947(実機では未確認) |
|---|---|---|---|
| 第4層 | LinuxのTCP | ZephyrのTCP | ZephyrのTCP |
| 第3層 | LinuxのIPv4、`127.0.0.1` | ZephyrのIPv4、`10.0.2.15`。QEMUがPCの`127.0.0.1:4243`から転送する | ZephyrのIPv4、`192.168.10.2`かDHCP |
| 第2層と第1層 | PCの中だけの通信 | QEMUの仮想のLANアダプター(e1000) | ボードのイーサネット(`enet`)とLANケーブル |

## 設計の方針

- **Zephyr本体は変更しない。** Zephyrモジュールとして組み込み([F13](features/F13-easy-setup.md))、できるだけ公開されたフックとAPIを使います。公開されたものだけでは足りない次のところは、Zephyrの内部に頼っています。対象のZephyrのバージョンを上げるときは、動作を確認し直します。
  - 起動の記録は、リンカーの`--wrap`で`main()`と初期化処理のフックを捉える([D-010](decisions.md))
  - ビルドIDは、Zephyrがリンカーに渡す`--build-id=none`を、後から指定し直して付ける([D-043](decisions.md))
  - トレースの記録は、Zephyrの内部のヘッダー(`ctf_top.h`、`tracing_backend.h`、`tracing_core.h`)を使う([F05](features/F05-scheduling.md))
  - STATSの値の大きさは、内部用とされている`s_size`から読む([F07](features/F07-standard-metrics.md))
  - トレースの解読には、公開APIではない`trace_viewer.py`を使う([D-020](decisions.md))
- **TargetがTCPサーバーになる。** Hostが機器のアドレスを指定して接続します。Targetが待ち受けるのはIPv4だけです。
- **Zephyr標準のメトリクスは作り直さない。** 公開APIで読んだ値を、そのまま送ります([D-030](decisions.md))。
- **収集と通信を分ける。** UARTやRTTに対応するときに、収集側を書き直さずに済むようにします(REQ-002)。
- **データに形式のバージョン番号を含める。** TargetとHostのバージョンが違うことを検出できるようにします。

## 起動時の流れ

ネットワークが使えるようになるのは、起動処理の後半です。そのため、起動中のイベントはRAMに記録し、Hostが接続した後にまとめて送ります(REQ-006)。バッファがあふれた場合は、失った件数を数えて送ります。

## 異常な場合の動作

外とのやり取りごとに、異常な場合の動作と、それを決めている文書を示します。やり取りを加えたり変えたりしたら、この表も直します。

| やり取り | ない | 遅い | 途中で止まる | 重なる | 大きすぎる | 内容やバージョンが違う | 相手が違う |
|---|---|---|---|---|---|---|---|
| Targetのデータ → Host | CLIは理由と次に確認することを示して終わる(F01-6、F11-3)。バックエンド、`zri top`、`zri window`も同じことを示し、つなぎ直す(F08-4、F11-3、F23-2、F24-3) | 10秒まで待つ(REQ-032) | エラーにする。バックエンドはつなぎ直す(F08-3) | 順番の違うメッセージはエラー(F01) | 長すぎる行と、バッファより大きいトレースはエラー(F05) | エラーにする(F01-4) | `hello`でなければエラー。成りすましは防がない(D-023) |
| Hostの依頼 → Target | `beat`などを送り続ける(F01) | いつ届いてもよい(F01) | 行の終わりまで待ち、その間も`beat`などを送る(F05) | 終わってから次を記録する(F05-6) | 32バイト以上の行と、10分を超える時間は無視する(F05) | 無視する(F05) | 防がない。信頼できるネットワークで使う(D-023) |
| ブラウザーの要求 → バックエンド | 何もしない | 60秒で接続を閉じる | 60秒で接続を閉じる | 2つ目の記録の依頼は断る(F08)。接続先は、最後に指定されたものにする(F11-2) | 16メガバイトを超えたら断る(F08) | 理由を示して断る(F08) | 断る(F08-5、F11-5) |
| バックエンドの答え → 画面 | 答えがないことを示し、推移を途切れさせる(F09) | 待つのをやめ、答えがないときと同じにする | 答えがないときと同じ | 問い合わせは1つずつ行う(F09) | 値500個、スレッド64本まで確認した(F12-1) | 値を消し、再読み込みを促す(F09-9) | 同じアドレスの答えだけを使う(F09) |
| ファイル(保存した結果、ELF、履歴、Zephyrのソース) | 理由を示す(F03、F08、F10) | 待つ。Targetからの受信は、その間進まない | 壊れたファイルはエラーにする(F02、F03) | 今あるファイルは上書きしない(F03)。履歴は複数の`zri serve`で共有できる(F10) | 履歴は上限で古いものから消す(REQ-027)。画面から送る結果は16メガバイトまで | 前のバージョンのHostが保存した結果と履歴は読む(F03-8、F10-7)。新しいバージョンの形式はエラー(F03、F10)。Zephyrのソースのバージョンの違いもエラー(F05)。別のビルドのELFの名前は使わず、違うことを示す(F11-4) | 利用者が選んだファイルを信じる。別のプログラムの履歴ファイルは断る(F10) |

## 実行環境

| 環境 | 用途 | 使えないもの |
|---|---|---|
| native_sim | F01、F02、F03、F05、F07、F08、F10、F11、F13と、F06の起動の信号の自動テスト | スレッドの状態(`depends on !ARCH_POSIX`のため)、CPUの負荷(時間が進まないため) |
| QEMU(`qemu_x86`) | F02、F04、F05、F07、F08、F13、F14、F19と、F06のIPアドレスの自動テスト。リリース前のE2Eテスト(F16) | なし |
| QEMU(`qemu_cortex_m3`) | F02とF04の自動テスト | メトリクスとトレースは未確認 |
| 実機(FRDM-MCXN947) | F06。性能の計測と、各機能の確認。自動テストでは、ビルドだけを確認する | `POST_KERNEL`より前の処理の時間は計測不可。ソースから読み取ったもので、実機では未確認 |

**native_simとQEMUの計測値は、実機の性能を表しません。** 特にnative_simの時間はシミュレーション上のもので、通常のコードを実行しても進みません。シミュレーターは、ツールが正しく動くかを確認するために使います。

対象のZephyrは**v4.5.1**に固定します([D-009](decisions.md))。

## フォルダー構成

```text
target/    ZephyrモジュールとAgent(C)。snippets/は組み込み用の設定、app/は全機能の確認用のアプリ、samples/は動きのあるデモ
host/      CLI、分析、バックエンド(Python)
web/       ダッシュボードの画面(TypeScript)。ビルドするとhost/zri/web/にできる
site/      文書のWebサイトの設定(Docusaurus)。文書そのものは元の場所にある
tests/     自動テスト
docs/      文書
scripts/   開発用スクリプト。配布用のzip、.deb、Windows用のzipも作る
```

TargetとHostの間のメッセージは[通信の仕様](ja/interfaces/protocol.md)にまとめています。バックエンドのAPIは[HTTP APIの仕様](ja/interfaces/http-api.md)にまとめています。保存するファイルは[保存するファイルの仕様](ja/interfaces/files.md)にまとめています。
