# F17: zriコマンドとパッケージ

| 項目 | 内容 |
|---|---|
| 状態 | 完了 |
| 対応する要求 | REQ-059, REQ-060, REQ-061 |
| テスト | `tests/test_f17_package.py`, `tests/installed_package.sh`, `tests/shell_completion.py` |

開発アイテムは[issue #79](https://github.com/sa-kei728/runtime-inspector-for-zephyr/issues/79)にあります。

## 目的

Hostを、OSの普段の方法で入れ、更新し、削除できるようにします。zipを展開したフォルダーに移って`python3 -m zri`と打つ手間をなくします。

## 仕様

### パッケージ

- リリースに、zipと一緒に`.deb`を1つ付ける。例は`zri_1.2.3_all.deb`([D-064](../decisions.md))。zipも今までどおり付ける。
- `scripts/make_deb.py`が、配布用のzipから作る。Hostと画面のファイルは、zipとまったく同じになる。
- 必要なのは、OSの`python3`の3.12以降だけ。aptが調べ、足りなければ入れる。3.12以降のないUbuntu 22.04とDebian 12では、aptが断る。
- 入れる場所は次のとおり。

| 場所 | 内容 |
|---|---|
| `/usr/bin/zri` | `zri`コマンド |
| `/usr/share/zri/zri/` | Hostとビルド済みの画面 |
| `/usr/share/bash-completion/completions/zri` | bashの補完 |
| `/usr/share/zsh/vendor-completions/_zri` | zshの補完 |
| `/usr/share/doc/zri/copyright` | ライセンス |

- `zri`は、OSの`python3`だけで動く。作業中のフォルダー、`PYTHONPATH`、有効な仮想環境の影響を受けない。Zephyrの開発では、`west`を入れた仮想環境を有効にしたまま使うことが多いため。
- `zri`は、コンパイル済みのファイルを`/usr/share`に書かない。管理者が実行したときに、削除で消えないファイルが残るため。
- 履歴は利用者のファイルなので、パッケージを削除しても残す。
- 試作版の番号は、`v1.2.3-rc.1`なら`1.2.3~rc.1`にする。`~`は、`1.2.3`より古いとaptに伝える記号。

### コマンド

- `zri --version`は、`zri 1.2.3`のように、リリースの版を表示する。zipの中の`zri/VERSION`から読む。このファイルがないcloneでは、`zri (not a release)`と表示する。
- `zri`で起動したときは、使い方と案内の中のコマンドも`zri`と表示する。それ以外では`python3 -m zri`と表示する。

### 補完

- `zri completion bash`と`zri completion zsh`が、補完のスクリプトを出力する。コマンドとオプションの定義から作るので、書き足し忘れが起きない。パッケージには、その出力を入れる。
- 補完するのは、コマンド、オプション、ファイル名、フォルダー名。アドレスや数値は補完しない。

## 受け入れ条件

| 番号 | 条件 | 要求 |
|---|---|---|
| F17-1 | PythonもないまっさらなUbuntu 24.04、Ubuntu 26.04、Debian 13に`.deb`を1つ入れると、どのフォルダーからでも`zri`で画面と比較を使え、Hostのテストが通る | REQ-059 |
| F17-2 | `.deb`のHostと画面のファイルが、同じ版のzipとすべて同じ | REQ-059 |
| F17-3 | 作業中のフォルダーに同じ名前のモジュールがあっても、仮想環境が有効でも、`zri`が動く | REQ-059 |
| F17-4 | パッケージを削除すると、利用者の履歴のほかに何も残らない。入れたファイルは、管理者だけが変えられる | REQ-059 |
| F17-5 | `zri --version`が、リリースではその版を、cloneではリリースでないことを表示する | REQ-060 |
| F17-6 | `.deb`を入れると、bashとzshで、コマンド、オプション、ファイル名がTabキーで補完される。空白を含む名前も正しく渡る | REQ-061 |

F17-1、F17-3からF17-6は、`tests/installed_package.sh`が、使い捨てのコンテナーの中で確かめます。GitHub Actionsでは、リリースに付けるファイルそのものを使います。開発PCで動かすにはDockerが必要で、ないときは省かれます。補完は、本物のbashとzshでTabキーを送って確かめます。

## 確かめた結果

2026-12-27に、GitHub Actionsで確かめた。Ubuntu 24.04(Python 3.12.3)、Ubuntu 26.04(Python 3.14.4)、Debian 13(Python 3.13.5)のコンテナーで、インストールから削除まで通った。3つを同時に動かして約90秒かかる。

公開した`v0.5.0`は、WSL2のUbuntu 24.04にも入れ、クイックスタートと補完が動き、削除で何も残らないことを確かめた。デスクトップのあるPCへのインストールは、まだ試していない。

## 未決事項

- PyPIでの公開。Ubuntu 22.04、Debian 12、Windowsでも1つのコマンドで入れられるようになる。アカウントの用意と、進めるかの決定が要る。
- aptリポジトリ。今は、新しい版を自動で受け取れない。要望が出たら検討する。
