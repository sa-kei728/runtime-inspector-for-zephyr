終わった項目だけに印を付けます。確認しなかった項目は、理由を書いてください。すぐに終わらないことは、別のissueにします。ルールは`docs/rules.md`にあります。

### 依存パッケージ

- [ ] Dependabotのプルリクエストを確認し、チェックが通ったものをマージした
- [ ] Dependabotの警告と、`web/`と`site/`の`npm audit`が0件である
- [ ] Dependabotが見ないものを確認した: ワークフローのNode.jsとUbuntuとWindowsのバージョン、`site/package.json`の`overrides`、`web/package.json`がESLintのために入れるTypeScript 6、`.claude/settings.json`のpstackのバージョン

### 対応環境

- [ ] [Zephyrの新しいバージョン](https://github.com/zephyrproject-rtos/zephyr/releases)が出ていないか、今のバージョンのサポートが続いているかを確認した。出ていたら、Taskのissueを作った
- [ ] 対応しているUbuntu、Debian、Windows、Pythonに、サポートの終わりが近いものがないかを確認した

### issueとリリース

- [ ] 3か月動きのないissueを、続ける、待つ、閉じるのどれかに決めた
- [ ] 脆弱性の報告と、返事をしていないissueやプルリクエストがない
- [ ] ラベル`upstream:bug`の付いた開いているissueについて、相手のプロジェクトでの状況を読み、変わったことをissueに書いた(相手のプロジェクトには書き込まない)
- [ ] 前のリリースの後の変更を見て、新しいバージョンをリリースするかを決めた

### ルールと設定

- [ ] GitHubの設定が、`docs/rules.md`の表と同じである
- [ ] この1か月に守れなかったルールや、不要になったルールがないかを見直した
