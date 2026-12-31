# 現在の状況

作業を再開するときは、最初にこのファイルを読みます。作業を終えるときは、現在の状況か次の一手が変わっていれば、このファイルを修正します。

最終更新: 2026-12-31

## 現在地

`native_sim`で動くアプリにTCPでつなぎ、起動時の初期化処理ごとの時間、順番、戻り値を表示できます。結果をファイルに保存し、2つのFWを比べて遅くなった処理を見つけることもできます。QEMUでは、スレッドごとのCPU使用率、スタックの使用量、優先度も表示できます。スレッドと割り込みの動きを記録して、周期処理が遅れた原因を調べることもできます。Zephyrが標準で集めているメトリクス(メモリ、CPUの負荷、STATS、ネットワーク統計)も表示できます。これらはブラウザーのダッシュボードでも見られます(`zri serve`)。自分のアプリには、ファイルを変えずに組み込めます。起動時間の比較とトレースの記録も、ダッシュボードからできます。動作中のFWと別のビルドのELFファイルを渡すと、誤った名前を出さずに知らせます。接続先のTargetは画面から選べ、Targetがなくても履歴と比較を使えます。`zri serve`は、メトリクスとスレッドの状態をファイルに保存するので、過去の記録もダッシュボードで見返せます。ビルド済みの画面とHostをzipと`.deb`で配り、[v0.10.0](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases/tag/v0.10.0)までを公開しました。プレリリースの印は`v0.10.0`だけ外しました。次のバージョンからは、プレリリースではなく普通のリリースにします([D-302](decisions/D-302.md))。実機(FRDM-MCXN947)は、設定を用意してビルドできることを確認しましたが、まだ動かしていません。

| 機能 | 内容 | 状態 |
|---|---|---|
| [F01](features/F01-connection.md) | native_simとTCP接続の土台 | 完了 |
| [F02](features/F02-boot-time.md) | 起動時間の分析 | 完了 |
| [F03](features/F03-compare.md) | FW間の比較と性能劣化の検出 | 完了 |
| [F04](features/F04-thread-monitor.md) | ネットワーク経由のスレッド監視 | 完了 |
| [F05](features/F05-scheduling.md) | スケジューリング分析 | 完了 |
| [F06](features/F06-hardware.md) | 実機対応 | 作業中 |
| [F07](features/F07-standard-metrics.md) | Zephyr標準のメトリクス | 完了 |
| [F08](features/F08-backend.md) | WebUIのバックエンド | 完了 |
| [F09](features/F09-dashboard.md) | Webダッシュボード | 完了 |
| [F10](features/F10-history.md) | メトリクスの履歴 | 完了 |
| [F11](features/F11-target-choice.md) | 接続先の選択と、取り違えの防止 | 完了 |
| [F12](features/F12-large-firmware.md) | 値の多いFWへの対応 | 完了 |
| [F13](features/F13-easy-setup.md) | 簡単な組み込み | 完了 |
| [F14](features/F14-demo-apps.md) | 動きのあるデモ | 完了 |
| [F15](features/F15-site.md) | 文書のWebサイト | 完了 |
| [F16](features/F16-e2e.md) | リリース前のE2Eテスト | 完了 |
| [F17](features/F17-package.md) | `zri`コマンドとパッケージ | 完了 |
| [F18](features/F18-compare-usage.md) | 使用量の比較 | 完了 |
| [F19](features/F19-memory-warning.md) | 減り続けるメモリの警告 | 完了 |
| [F20](features/F20-language.md) | WebUIの日本語と英語 | 完了 |
| [F21](features/F21-help.md) | WebUIのヘルプのページ | 完了 |
| [F22](features/F22-metric-hints.md) | メトリクスの見出しの説明 | 完了 |
| [F23](features/F23-terminal-screen.md) | 端末の画面 | 完了 |
| [F24](features/F24-window.md) | デスクトップのウィンドウ | 完了 |

状態は各機能仕様が正です。この表との食い違いは`scripts/check_docs.py`が検出します。

## 次の一手

要求と仕様の見直しが終わった。矛盾の修正、要求への理由と非機能要求と対応環境の追加、足りない受け入れ条件とテストの追加、[F11](features/F11-target-choice.md)(接続先の選択と、取り違えの防止)、[F12](features/F12-large-firmware.md)(値の多いFWへの対応)まで済み、`v0.3.0`として公開した。

ボードの到着を待つ間に進めた[F15](features/F15-site.md)(文書のWebサイト)まで済み、[サイト](https://sa-kei728.github.io/runtime-inspector-for-zephyr/)を公開した。[F16](features/F16-e2e.md)(リリース前のE2Eテスト)も、自動の12項目が開発PCとGitHub Actionsで動く。

[`v0.10.0`](releases/v0.10.0.md)まで公開した(`v0.8.0`は欠番)。クイックスタートは、このバージョンの`.deb`と`pipeline`を使う。

[F06](features/F06-hardware.md)の実機はFRDM-MCXN947に決まった。ボード、ネットワークの部品、計測器は、[issue #8](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/8#issuecomment-8081434977)のリストのとおり購入済み。届く前にできる準備は終わった。

ボードを待つ間に、[F18](features/F18-compare-usage.md)(FW間で、スタック、ヒープ、CPUの使用量を比べる)まで済み、`v0.6.0`で公開した。許容値の既定は仮の値で、F06で実機の揺れを測って決め直す。

[F19](features/F19-memory-warning.md)(減り続けるメモリの警告)も、履歴を含めて済み、`v0.8.1`で公開した。判定の数値は仮で、F06で決め直す。

[F20](features/F20-language.md)(WebUIを日本語と英語で使う)、[F21](features/F21-help.md)(WebUIのヘルプのページ)、[F22](features/F22-metric-hints.md)(メトリクスの見出しの説明)まで済み、`v0.9.0`で公開した。日本語の文と画面は、開発者が確認した。画面の画像も撮り直した。

`v0.10.0`には、ヘルプの画面の写真、スクロールしても残るメニューと、`v0.9.0`の後の修正が入っている。確認したことと結果は、[issue #271](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/271)にある。

利用者の依頼で、ブラウザーを使わずに概要を見る手段を2つ加えた。端末の画面([F23](features/F23-terminal-screen.md))と、デスクトップのウィンドウ([F24](features/F24-window.md))である。まだ公開していない。ウィンドウには、Pythonを入れていないWindowsで使うzipもある([#335](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/335))。リリースの後に、利用者がダウンロードしたzipで確認する。

残りは、次のとおり。

1. ボードが届いたら、F06の「ボードが届いたときの手順」を進める。動いたら、実機の写真をREADMEに加え、対応環境の表を直す。
2. 起動時間の一覧を取得できたら、Raspberry Pi Pico Hを使って、F06の「時間を比べる手順」を進める。

別のPCで再開するときは、先にF01の手順1と2で環境を作る。

## 未解決事項

不具合、開発アイテム、後でやることは、[GitHubのissue](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues)にあります。型(Bug、Feature、Task)で絞り込めます。書き方はスキル[`track-work`](../.claude/skills/track-work/SKILL.md)で決めています。1つの機能だけに関わる未決事項は、各機能仕様にあります。

## 再開の手順

1. リポジトリのフォルダーをVS Codeで開く。初めてのPCでは、先にcloneする。

   ```sh
   git clone https://github.com/sa-kei728/runtime-inspector-for-zephyr.git
   ```

2. この文書の「次の一手」を読み、対象の機能仕様を開く。Claude Codeには「STATUS.mdを読んで続きを進めて」と頼めばよい。
3. 文書に不整合がないことを確認する。Python 3.12以降があれば動く。

   ```sh
   python3 scripts/check_docs.py
   python3 -m unittest discover tests
   ```

Windowsでは、フォルダーをWindows側に置いたまま編集し、**ビルドとテストだけをWSL2のUbuntuで動かす**。`native_sim`がLinuxでしか動かないため。リポジトリのフォルダーで`wsl -d Ubuntu-24.04`を実行すると、同じフォルダーをWSL2側で開ける。Zephyr本体とビルド結果は、読み書きの速いWSL2側(`~/`以下)に置く。

## 文書の地図

| 知りたいこと | 文書 |
|---|---|
| 何を実現するのか | [要求仕様](requirements.md) |
| 全体の仕組み | [全体仕様](architecture.md) |
| 各機能の動作と受け入れ条件 | [features/](features/) |
| リリースの前に確認すること | [E2Eテスト仕様書](e2e.md) |
| なぜそう決めたのか | [決定記録](decisions.md)。新しいものは[decisions/](decisions/) |
| 開発、リリース、保守のルール | [開発と運用のルール](rules.md) |
| このツールの使い方 | [Board側](ja/board.md)、[Host側](ja/host.md)、[デモ](ja/demos.md) |
| 既存ツールの使い方 | [手引き](ja/guide/README.md) |

## 作業記録

issueのない作業だけを、新しいものを上にして、1回につき1、2行で書きます。issueのある作業は、issueとプルリクエストに残ります([ルール](rules.md#変更の記録))。

- 2026-12-28: [コードの保守のルール](rules.md#14-コードの保守)と、型、複雑度、書式の検査を加えた([D-180](decisions/D-180.md))。残りは[#177](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/177)から[#179](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/179)で進める。
- 2026-12-28: どのAIが何をしているかと、利用者の返事待ちを、ラベル`agent:chat`と`needs:user`で示すことを、[ルール](rules.md#誰が何をしているか)に加えた([D-184](decisions/D-184.md))。
- 2026-12-28: `v0.9.0`をプレリリースとして公開した。クイックスタートの版を変え、公開した`.deb`のファイルとタグからビルドしたFWで、手順どおりに動くことを確かめた。`.deb`のインストールは、GitHub Actionsのコンテナーだけで確かめた。
- 2026-12-28: 起動中に32ビットのカウンターが一周しても、`zri boot`が正しい時間を表示するようにした([F02](features/F02-boot-time.md)のF02-9、[D-079](decisions.md)、[issue #123](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/123))。`native_sim`で確かめ、実機では未確認。
- 2026-12-28: `v0.8.1`をプレリリースとして公開した。クイックスタートの版を変え、公開した`.deb`のファイルとタグからビルドしたFWで、手順どおりに動くことを確かめた。`.deb`のインストールは、GitHub Actionsのコンテナーだけで確かめた。
- 2026-12-28: 文書のサイトが、公開しなかった`v0.8.0`を最新のリリースとして表示し、ノートの改名で作れなくなる不具合を直した。リリースノートのあるタグだけから選ぶ([D-080](decisions.md)、[issue #135](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/135))。
- 2026-12-28: `v0.8.1`の[リリースノート](releases/v0.8.1.md)を書いた。公開しなかった`v0.8.0`の内容を引き継ぐ。`v0.8.0`のタグの後に変えたのはテストと文書だけなので、手動のE2E-11からE2E-14の結果をそのまま使う。
- 2026-12-28: `v0.8.0`のタグを付けたが、リリース用のテストで、履歴のテストが1件、保存の前の値を読んで失敗した。製品の不具合ではない。テストを直し、`v0.8.0`は公開せずに`v0.8.1`で出し直すことにした([issue #132](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/132))。
- 2026-12-28: `v0.8.0`のリリースノートを書いた。リリース前のE2Eテストは、自動の項目と手動のE2E-11からE2E-14に合格した。`v0.7.0`が保存した履歴でも、減り続けたメモリが分かることを確かめた。
- 2026-12-28: `zri serve`をCtrl+Cで終えるとき、切断の表示と重なるとPythonの致命的なエラーで終わることがある不具合を直した([issue #121](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/121))。
- 2026-12-28: 履歴の画面でも、減り続けたメモリと、減り始めた時刻が分かるようにした([F19](features/F19-memory-warning.md)のF19-8、[D-078](decisions.md))。保存済みの値から判定するので、前の版の記録でも分かる。
- 2026-12-28: 空きが減り続けるヒープとメモリスラブを、ダッシュボードで警告するようにした([F19](features/F19-memory-warning.md)のF19-1からF19-7、[D-077](decisions.md)、[issue #125](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/125))。QEMUのデモ`leak`で、使い切る約80秒前に警告が出る。実機では未確認。
- 2026-12-28: `scripts/check_docs.py`で、壊れた表も見つけるようにした([D-076](decisions.md)、[issue #124](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/124))。テンプレートの新しいルールは、外部に接続できず確かめていない。
- 2026-12-28: `v0.7.0`をプレリリースとして公開した。クイックスタートの版を変え、公開した`.deb`のファイルとタグからビルドしたFWで、手順どおりに動くことを確かめた。`.deb`のインストールは、GitHub Actionsのコンテナーだけで確かめた。
- 2026-12-28: `v0.7.0`の[リリースノート](releases/v0.7.0.md)を書いた。`main`でE2Eテストの自動の11項目が通り、手動の4項目も確かめた。`v0.3.0`のタグからビルドしたFWとつながることも、QEMUで確かめた。
- 2026-12-28: `agent:ready`の付いたissueをAgent Dispatcherに任せることを、[ルール](rules.md#agent-dispatcherのissue)に加えた([D-075](decisions.md))。
- 2026-12-28: 利用者が不在の時間帯の進め方を、[ルール](rules.md#4-プルリクエストとmain)に加えた([D-074](decisions.md))。
- 2026-12-28: Targetのテストのジョブの上限を、部品の配布元が遅くても打ち切られないように40分に延ばした([D-073](decisions.md)、[issue #108](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/108))。
- 2026-12-28: `zri metrics`でも、端末の高さに収まらないときは、行の多い表から短くして書き換えるようにした([F07](features/F07-standard-metrics.md)のF07-10とF07-11、[D-072](decisions.md)、[issue #112](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/112))。
- 2026-12-28: `zri threads`で、端末の高さより長い表は、CPUの使用が少ないスレッドを省いて書き換えるようにした([F04](features/F04-thread-monitor.md)のF04-8からF04-11、[issue #106](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/106))。疑似端末のテストのほか、QEMUのFWにつなぎ、WindowsのConsoleでも確かめた。
- 2026-12-28: STATSの1つのグループに同じ名前の値が2つ以上あっても、番号を付けてすべて表示するようにした([issue #105](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/105))。
- 2026-12-28: `zri compare`で、`main()`と`ready`を数え始める処理が前後で違うときに警告するようにした([issue #104](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/104))。
- 2026-12-28: 新しい記録が始まった直後に、履歴の一覧がその記録を継続中と返さないことがある不具合を直した([issue #107](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/107))。
- 2026-12-28: E2Eテストのジョブが、部品の配布元が遅くても打ち切られないようにした([issue #96](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/96))。上限を40分に延ばし、使わない`gcc-multilib`を入れるのをやめた。
- 2026-12-28: `v0.6.0`をプレリリースとして公開した。クイックスタートの版を変え、公開した`.deb`のファイルとタグからビルドしたFWで、手順どおりに動くことを確かめた。`.deb`のインストールは、GitHub Actionsのコンテナーだけで確かめた。
- 2026-12-27: `v0.6.0`の[リリースノート](releases/v0.6.0.md)を書いた。`main`でE2Eテストの自動の11項目が通り、手動の4項目も確かめた。
- 2026-12-27: `main`の保護で、管理者だけを例外にした。`main`の削除は、管理者にも禁じたままにした。AIは、明示的に頼まれたときだけ例外を使う([D-071](decisions.md))。
- 2026-12-27: テンプレートに加わったルールを、作業の前に確かめて取り込むようにした([D-070](decisions.md)、[issue #97](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/97))。了承されたプルリクエストをAIがマージするルールも取り込んだ。
- 2026-12-27: ダッシュボードでも使用量の結果を比べられるようにし([D-069](decisions.md))、E2Eテストに項目E2E-20を加えた。[F18](features/F18-compare-usage.md)を完了にした。
- 2026-12-27: `zri usage`を加え、`zri compare`で使用量の結果も比べられるようにした([F18](features/F18-compare-usage.md)のF18-1からF18-8)。デモの`leak`の間違いを、スタックとヒープの増加として見つけられる。
- 2026-12-27: FW間の使用量の比較([F18](features/F18-compare-usage.md)、[D-068](decisions.md)、[issue #92](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/92))の要求と仕様の案を書いた。QEMUで4回ずつ測り、同じFWの揺れが小さいことを確かめた。
- 2026-12-27: 定期点検のissueが重なって作られる不具合を直した([issue #90](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/90))。ワークフローを動かし、issueができることと、開いたままなら作らないことを確かめた。Wikiは無効にした。
- 2026-12-27: 決まっていたルールと、保守のルールを[1つの文書](rules.md)にまとめた。月に1回の部品の更新と定期点検、脆弱性の報告方法を加え、リリースのタグの変更と削除を禁止した([D-067](decisions.md)、[issue #87](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/87))。
- 2026-12-27: 待つしかないときに要求を見直すルールと、作業のルールをテンプレートにも反映するルールを加えた([D-066](decisions.md))。
- 2026-12-27: PyPIでは、今は公開しないと決めた([D-065](decisions.md))。
- 2026-12-27: `v0.5.0`をプレリリースとして公開した。クイックスタートと使い方の文書を、`.deb`と`zri`コマンドを使う形に変えた。
- 2026-12-27: `v0.5.0`の[リリースノート](releases/v0.5.0.md)を書いた。`main`でE2Eテストの自動の10項目が通り、手動の4項目も確かめた。まっさらなUbuntu 24.04、26.04、Debian 13で`.deb`のインストールから削除までが通ったので、F17を完了にした。
- 2026-12-27: `zri`コマンド、`zri --version`、bashとzshの補完を加え、DebianとUbuntuの`.deb`を作れるようにした([F17](features/F17-package.md)、[D-064](decisions.md)、[issue #79](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/79))。`.deb`の付いたリリースはまだない。
- 2026-12-27: 文書のサイトのどのページにも、最新のリリースの版と、未公開の変更を含むかを表示するようにした(F15-7、[D-063](decisions.md)、[issue #77](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/77))。
- 2026-12-27: 前の版のHostが保存した結果と履歴を、新しい版でも読むと決めた(REQ-056、REQ-057、[D-062](decisions.md)、[issue #51](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/51))。v0.1.0とv0.2.0が保存したファイルを、テストに加えた。
- 2026-12-27: `zri serve`を別の版に入れ替えたとき、開いたままの画面が値を消して再読み込みを促すようにした(F09-9、[D-061](decisions.md)、[issue #50](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/50))。
- 2026-12-27: 計測機能によるCPU使用率の差を、Zephyr標準の`CONFIG_CPU_LOAD`で測ると決め、手順をF06に書いた([D-060](decisions.md)、[issue #48](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/48))。「なし」のFWの指定に、スレッドの計測が残っていたのも直した。実機では未確認。
- 2026-12-27: GitHub Actionsのキャッシュの効果を測り、入れないと決めた([D-059](decisions.md)、[issue #62](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/62))。プルリクエストの最初の実行が、かえって遅くなるため。
- 2026-12-27: 計算機が混むと失敗するテスト(F05-2、F05-3、F14-3)を、基準に合う記録が取れるまで繰り返すように直した([D-058](decisions.md)、[issue #46](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/46)、[#71](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/71))。[issue #47](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/47)は523回動かしても再現しなかったので、次に起きたときにHostの説明が出るようにした。
- 2026-12-27: F16を完了にした。残っていたF16-5とF16-6を、`v0.4.0`の下書きと、ワークフローの設定を調べるテストで確かめた。
- 2026-12-27: `v0.4.0`をプレリリースとして公開した。下書きには、E2Eテストの結果の一覧と、テストしたzipが付いた。クイックスタートをこの版と`pipeline`に書き換え、新しいフォルダーで書いてあるとおりに動かして確かめた。
- 2026-12-27: リリース前のE2Eテストを`main`で動かすと、E2E-02とE2E-06が失敗した。どちらもテストの間違いで、直した([issue #66](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/66)、[#67](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/67)、[D-057](decisions.md))。
- 2026-12-27: `v0.4.0`のリリースノートを書いた。手動のE2E項目では、Windows 11からの接続、Perfettoでの記録の表示、写真と画面の一致を確かめた。v0.3.0で作ったFW(QEMU)にも、新しいHostからつながった。
- 2026-12-27: 日本語の文書の2か所で、太字の記号`**`がそのまま表示されていたのを直した([issue #63](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/63))。サイトのテストで見つかるようにした。
- 2026-12-27: 文書のサイトを英語と日本語に分け、どのページからも切り替えられるようにした([D-056](decisions.md)、[issue #57](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/57))。日本語のページのアドレスが変わった。
- 2026-12-27: リリース前のE2Eテストを、1つのコマンドとGitHub Actionsで実行できるようにした([D-055](decisions.md))。最初の実行で、切断の直前のグラフが途切れる不具合が見つかり、直した([issue #58](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/58))。
- 2026-12-27: F16(リリース前のE2Eテスト)の要求と仕様、[テスト仕様書](e2e.md)を書いた。自動10項目、手動4項目、今はできない5項目([issue #53](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/53))。
- 2026-12-27: GitHub Actionsで、結果が変わらないテストを省くようにした([D-054](decisions.md)、[issue #54](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/54))。`main`の保護も有効にした([D-053](decisions.md))。
- 2026-12-27: 不具合、開発アイテム、後でやることを、型(Bug、Feature、Task)の付いたGitHubのissueで管理するルールを決めた。人のためのフォームと、エージェントのためのスキル`track-work`を用意した。この文書にあった未解決事項7件は、issueに移した。
- 2026-12-27: 文書のWebサイトを公開し、F15を完了にした。F04-2がまれに失敗する原因は、割り込みで`logging`のスタックの使用量が増えることだったので、テスト用アプリを直した([issue #44](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/44))。
- 2026-12-27: GitHub ActionsのTargetのチェックを2つに分け、同時に動かすようにした。上限20分のうち17分27秒かかっていたため。
- 2026-12-27: F15のサイトを`site/`に作り、文書を変えずに全ページを載せられることを確かめた。脆弱性のある部品は直った版に差し替えた([D-052](decisions.md))。公開はまだ。
- 2026-12-27: F14の後半。周期に遅れるデモ`late`と、起動が遅くなるデモ`slow_boot`を作った。文書の手順をQEMUとブラウザーで確かめ、テストの判定方法を混雑させて測って決めた([D-051](decisions.md))。実機では未確認。
- 2026-12-27: F14の前半。負荷が変わるデモ`pipeline`と、メモリを返し忘れるデモ`leak`を作り、READMEの写真を`pipeline`で撮り直した。QEMUで確かめ、実機では未確認。
- 2026-12-27: ツールの名前を「Runtime Inspector for Zephyr」に、リポジトリの名前を`runtime-inspector-for-zephyr`に変えた([D-050](decisions.md))。`zri`コマンドと`CONFIG_ZRI_`の設定名は変わらない。
- 2026-12-27: F13を実装した。ビルドコマンドに2つの指定を足すだけで、アプリを変えずに組み込める。Zephyr付属のサンプル3つで、起動、スレッド、メトリクス、トレースを確かめた。実機では未確認。
- 2026-12-27: F13(簡単な組み込み)、F14(動きのあるデモ)、F15(文書のWebサイト)の要求と仕様の案を作った。組み込みとサイトは試作で確かめた([D-048、D-049](decisions.md))。公開しているものの権利関係も調べ、名前の問題を未解決事項に加えた。
- 2026-12-26: `v0.3.0`をプレリリースとして公開した。クイックスタートをこの版に書き換え、書いてあるとおりに動かして確かめた。
- 2026-12-26: `v0.3.0`のリリースノートを書いた。v0.2.0で保存した起動結果と履歴を読めることと、手元で作ったzipが同じ版のFW(QEMU)につながることを確かめた。
- 2026-12-26: F12を完了にした。値500個、スレッド64本を10分続けて表示し、更新と操作の時間が条件に収まることを確かめた。測って見つけた、`zri serve`の応答ごとの約44 msの待ちをなくした([D-047](decisions.md))。
- 2026-12-26: F11の後半を実装し、F11を完了にした。`zri serve`をTargetなしで起動でき、画面から接続先を選んで変えられる([D-046](decisions.md))。シミュレーターで確かめ、実機では未確認。
- 2026-12-26: テストのビルドがWSL2のメモリーを使い切ったので、同時に動かす数をPC全体で制限した。ビルドの規則をスキル`firmware-build`にした([D-045](decisions.md))。
- 2026-12-26: F11の前半を実装。`proto`を7に上げ、ELFファイルがFWと同じビルドのものかをビルドIDで照合し、つながらない理由と次に確かめることを示すようにした。v0.2.0までのFWは、この版のHostとつながらないので、クイックスタートのFWとHostの版をそろえた([D-044](decisions.md))。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: F11の仕様を決めた。ELFファイルの取り違えを見分ける方法は、試作で比べてビルドIDにした([D-043](decisions.md))。
- 2026-12-26: REQ-002(通信方式の差し替え)とREQ-003(無効にすると組み込まれない)などの足りない条件とテストを加えた。要求と条件の対応を`check_docs.py`で検査する。メッセージの一覧、状態の表、異常な場合の表も加えた([D-042](decisions.md))。
- 2026-12-26: すべての要求に理由を付け、非機能要求、異常なときの動作、対応環境を加えた(REQ-028からREQ-044)。まだない動作は、F11とF12として仕様の案を作った。見直しの手順と指標を、スキル`refine-requirements`にした([D-041](decisions.md))。
- 2026-12-26: 要求仕様、全体仕様、機能仕様の矛盾と古い記述を直し、用語集を加えた。F06の範囲をF07からF10まで広げた。機能を作るたびに矛盾を調べるスキル`spec-consistency`と、受け入れ条件とテストの対応の検査を加えた([D-040](decisions.md))。
- 2026-12-26: READMEをクイックスタート、画面の例、対応環境に絞り、使い方をBoard側とHost側の文書に分けた。全体仕様に、OSI参照モデルに沿ったHostとTargetの構成図を加えた。この形を保つスキル`user-docs`も作った([D-039](decisions.md))。
- 2026-12-26: `v0.2.0`をプレリリースとして公開した。リリースノートをGitHub Actionsで作る流れと、`v0.1.0`のFW(`native_sim`)がこの版のHostにつながることを確かめた。
- 2026-12-26: F10の2回目。過去の記録を見る画面を作った。QEMUのデモで確かめ、実機では未確認。
- 2026-12-26: F10の1回目。`zri serve`がメトリクスとスレッドの状態をSQLiteに保存し、APIで返すようにした([D-038](decisions.md))。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: `v0.1.0`をプレリリースとして公開した。リリースノートを、手作業でも同じ内容で作れるようにした([D-037](decisions.md)、[手順](releases/README.md))。
- 2026-12-26: F09の2回目。起動と比較、トレースの画面を作り、Hostとビルド済みの画面をzipで配る仕組みを加えた([D-036](decisions.md))。リリースはまだ。
- 2026-12-26: F09の1回目。ダッシュボードの土台と、概要、メトリクス、スレッドの画面を作った([D-035](decisions.md))。`zri serve`が画面も返す。APIの`updated`を、データごとの時刻に直した。
- 2026-12-26: F08を実装。`zri serve`がTargetへの接続を1本だけ持ち、HTTPで答える。画面への通知はせず、問い合わせに答えるだけにした([D-034](decisions.md))。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: F07を実装。`proto`を6に上げ、`zri metrics`を加えた。`native_sim`とQEMUで確かめ、実機では未確認。
- 2026-12-26: 要求仕様を見直し、Zephyr標準のメトリクスとWebダッシュボードを加えた(REQ-015からREQ-027、F07からF10、[D-030からD-033](decisions.md))。実装はまだ。
- 2026-12-26: 実機を、ルーターのない閉じたネットワークでも使えるように、固定のIPアドレスを加えた([D-029](decisions.md))。QEMUで確かめ、実機では未確認。
- 2026-12-26: F06の購入物を組み立てた状態で確かめ直し、配線とPicoのファームウェアの指定を直した。部品を確かめる手順をスキルにした([D-028](decisions.md))。
- 2026-12-26: F06-2の計測器をRaspberry Pi Pico Hに決め、起動の信号を`target/app`に加えた([D-027](decisions.md))。`native_sim`で確かめ、実機では未確認。
- 2026-12-26: F06に着手。実機をFRDM-MCXN947に決め([D-026](decisions.md))、ボードの設定、RAMとROMの増加、届いたときの手順を用意した。実機では未確認。
- 2026-12-26: HostをWindowsで確かめ、`threads`の表示、Ctrl+C、文字コードの問題を直した([D-025](decisions.md))。
- 2026-12-26: 文書の検査とすべてのテストを、GitHub Actionsで動かすようにした([D-024](decisions.md))。
- 2026-12-26: 手引きのコマンドを`native_sim`とQEMUで実行して確かめた。ZViewをQEMUで使う手順が抜けていたので加えた。
- 2026-12-26: Targetが黙ったらHostが終了するようにし([D-022](decisions.md))、認証は付けないと決めた([D-023](decisions.md))。F06の実機の候補を比べ、[issue #8](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/8)に記録。
- 2026-12-26: F05を実装。`proto`を5に上げた。記録中にスタックがあふれる問題を見つけ、既定値を上げて直した([D-021](decisions.md))。
- 2026-12-26: F04を実装。`proto`を4に上げ、Zephyr自身のTCPスタックで接続を繰り返せるように、Hostの切断方法を変えた([D-018](decisions.md))。
- 2026-12-25: 利用可能にならなくなったFWを、`compare`で劣化とするように変更([D-015](decisions.md))。
- 2026-12-25: プルリクエストを日本語で書く規則を`AGENTS.md`に追加([D-014](decisions.md))。
- 2026-12-25: F03を実装。`hello`にZephyrの版を加え、`proto`を3に上げた。残る課題はF03の未決事項に記録。
- 2026-12-25: F02を実装。信頼できない時間は「計測不可」と表示する([D-010、D-011](decisions.md))。残る課題はF02の未決事項に記録。
- 2026-12-25: F01を実装。受け入れ条件のテストがすべて通った。残る課題はF01の未決事項に記録。
- 2026-12-25: WSL2にZephyr v4.5.1とSDK 1.0.1を導入し、`echo_server`とのTCP通信を確認。Zephyrの版を固定([D-009](decisions.md))。
- 2026-12-25: Windows側で編集し、ビルドとテストはWSL2で動かす形に決定。再開と環境構築の手順を具体化。
- 2026-12-25: 文書のひな型を作成。Zephyr v4.5.1のソースを読み、Thread Analyzerがnative_simで使えないことなどを確認し、[決定記録](decisions.md)に反映。
