# Security Policy

[日本語](#日本語)

## Supported versions

Only the [newest release](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases) gets fixes. If you use an older one, please update first.

## Report a vulnerability

Please do not write it in a public issue. Use [the private form](https://github.com/sa-kei728/runtime-inspector-for-zephyr/security/advisories/new) of GitHub, and say:

- which version you use, and on which system
- how to reproduce it
- what somebody could do with it

This is a personal project, so there is no promised time for an answer. A vulnerability is published together with the version that fixes it.

## Known limits

The connection between the board and the host has [no authentication and no encryption](docs/board.md). Enable the agent only in development builds, on a network you trust. This is a decision, not a vulnerability.

## 日本語

修正するのは、[最新のリリース](https://github.com/sa-kei728/runtime-inspector-for-zephyr/releases)だけです。古い版を使っている場合は、先に更新してください。

脆弱性は、公開のissueに書かず、GitHubの[非公開のフォーム](https://github.com/sa-kei728/runtime-inspector-for-zephyr/security/advisories/new)で報告してください。使っている版と環境、再現する手順、悪用されると何が起きるかを書いてください。個人のプロジェクトなので、返答の期限は約束できません。脆弱性は、直した版と同時に公開します。

ボードとHostの間の接続に、[認証と暗号化はありません](docs/ja/board.md)。開発用のビルドで、信頼できるネットワークでだけ使ってください。これは決めた仕様で、脆弱性としては扱いません。
