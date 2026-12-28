# インターフェイスの仕様

[English](../../interfaces/README.md)

このリポジトリの外のプログラムや利用者が頼りにするものと、別々に入れ替わる2つの部品の間の約束です。コードを読まなくても使えるように、種類ごとに1つの文書にします。理由は[D-188](../../decisions/D-188.md)にあります。

| 文書 | 説明するもの |
|---|---|
| [cli.md](cli.md) | `zri`のコマンド、引数、終了コード |
| `http-api.md` | `zri serve`のHTTP API |
| [protocol.md](protocol.md) | HostとFWが送り合うもの |
| [files.md](files.md) | Hostが保存するファイル |
| [target.md](target.md) | アプリが呼ぶCの関数と、`CONFIG_ZRI_`の設定 |

リンクのない文書は、まだありません。できるまでは、[ルール](../../rules.md#インターフェイスの仕様)に並べた場所が正本です。
