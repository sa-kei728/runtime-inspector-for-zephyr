終わった項目だけに印を付けます。確かめなかった項目は、理由を書いてください。すぐに終わらないことは、別のissueにします。ルールは`docs/rules.md`にあります。

### 部品

- [ ] Dependabotのプルリクエストを確かめ、チェックが通ったものをマージした
- [ ] Dependabotの警告と、`web/`と`site/`の`npm audit`が0件である
- [ ] Dependabotが見ないものを確かめた: ワークフローのNode.jsとUbuntuとWindowsの版、`site/package.json`の`overrides`、`web/package.json`がESLintのために入れるTypeScript 6、`.claude/settings.json`のpstackの版

### 対応環境

- [ ] [Zephyrの新しい版](https://github.com/zephyrproject-rtos/zephyr/releases)が出ていないか、今の版のサポートが続いているかを確かめた。出ていたら、Taskのissueを作った
- [ ] 対応しているUbuntu、Debian、Windows、Pythonに、サポートの終わりが近いものがないかを確かめた

### issueとリリース

- [ ] 3か月動きのないissueを、続ける、待つ、閉じるのどれかに決めた
- [ ] 脆弱性の報告と、返事をしていないissueやプルリクエストがない
- [ ] 前のリリースの後の変更を見て、新しい版を出すかを決めた

### ルールと設定

- [ ] GitHubの設定が、`docs/rules.md`の表と同じである
- [ ] この1か月に守れなかったルールや、要らなくなったルールがないかを見直した
