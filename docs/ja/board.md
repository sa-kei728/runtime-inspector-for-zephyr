# Board側

[English](../board.md) | [READMEに戻る](../../README.ja.md)

[Host側](host.md)から様子を見られるように、FWの側で行うことをまとめています。ここでの「ボード」には、シミュレーターも含みます。

LinuxまたはWSL2と、`~/zephyrproject`に入れたZephyr v4.5.1とSDKが必要です。Ubuntu 24.04で環境を作るコマンドは、[F01の手順1](../features/F01-connection.md#作業手順)にあります。新しい端末を開くたびに、ビルドの前に次を実行します。

```sh
cd ~/zephyrproject && source .venv/bin/activate
```

`<リポジトリ>`は、このリポジトリをcloneしたフォルダーに読み替えてください。

## デモを動かす

`target/app`のデモでは、すべての機能を有効にしていますが、アプリはほとんど何もしません。負荷が変わる様子や問題の見え方を試すには、ほかの[デモ](demos.md)を使ってください。どちらのシミュレーターもポート4243を使うので、同時には動かせません。

**QEMU**では、すべての機能を試せます。終えるときは、Ctrl+Aに続けてXを押します。

```sh
west build -b qemu_x86 -d ~/zri-qemu <リポジトリ>/target/app
west build -d ~/zri-qemu -t run
```

**native_sim**は、より早く始められます。

```sh
west build -b native_sim -d ~/zri-demo <リポジトリ>/target/app
~/zri-demo/zephyr/zephyr.exe
```

- 通常の処理をしても時間が進まないため、起動の各処理は0 msになり、CPUの負荷は表示できません。
- スレッドの監視はできません。スレッドが、Zephyrの用意したスタックの上で動かないためです。
- Linuxのソケットを使うので、ネットワークの件数は0のままです。
- `zephyr.exe`は、名前は`.exe`ですがLinuxの実行ファイル(ELF形式)です。同じ場所にできる`zephyr.elf`は途中で作られるファイルで、実行できません。

## 自分のアプリに加える

Agentは、独立したアプリではありません。自分のアプリと一緒にビルドする部品で、FWの中で1つのスレッドとして動きます。そのため、FWのソースと、書き込み直しが必要です。ビルドし直せないFWが入ったボードは、調べられません。

### アプリを変えずに試す

いつものビルドコマンドに、2つの指定を加えます。

```sh
west build -S zri -b <ボード> <アプリ> -- -DEXTRA_ZEPHYR_MODULES=<リポジトリ>/target
```

そのボードで使える報告が、すべて有効になります。`-S zri`は[スニペット](https://docs.zephyrproject.org/4.5.0/build/snippets/index.html)の指定で、ビルドに設定を加えるZephyrの仕組みです。新しいフォルダーか`-p`で、2つの指定を付けずにビルドすれば、Agentは何も残りません。

たとえば、Zephyr付属のサンプルをQEMUで調べるには、次のようにします。

```sh
west build -S zri -b qemu_x86 -d ~/zri-try zephyr/samples/philosophers -- -DEXTRA_ZEPHYR_MODULES=<リポジトリ>/target
west build -d ~/zri-try -t run
```

- **ボードには、ネットワークとメモリが必要です。** `qemu_x86`と`native_sim`では、ネットワークの設定もスニペットが加えます。ほかのボードでは、アプリがIPv4で通信できるようになっているか、[ネットワークの設定](#ネットワークにつなぐ)を書いたファイルを`-DEXTRA_CONF_FILE=<ファイル>`で加える必要があります。Zephyrのネットワークには、乱数の供給元も要ります。メモリの量は[FWに加わる負荷](#fwに加わる負荷)を見てください。
- **要らないものを外すには、** `prj.conf`で`CONFIG_ZRI_THREADS=n`のように`n`にします。トレースは、代わりにビルドコマンドに`-DCONFIG_TRACING_USER=y`を加えて外します。[`=n`では無効になりません](interfaces/target.md#一部を外す)。起動の記録は残ります。このときビルドで出る`ZRI_TRACE`のKconfigの警告は、想定どおりです。
- スニペットは、Zephyrのトレースの形式にCTFを選びます。アプリがSystemViewなどの別の形式を使っていると、このビルドではそちらが無効になります。

### さらに詳しく知らせる

どちらも必須ではなく、アプリの変更が必要です。

- **バージョン。** アプリに[`VERSION`ファイル](https://docs.zephyrproject.org/4.5.0/build/version/index.html)を置きます。[デモのもの](../../target/app/VERSION)が参考になります。ないと、FWは`unversioned`と表示され、比較や履歴で2つのビルドを見分けられません。
- **アプリが利用可能になった時点。** その時点で、スレッドから次を呼びます。`CONFIG_ZRI_BOOT`が無効なら、何もしません。モジュールを加えないとファイルが見つからないので、いつもモジュールを加えてビルドするアプリでだけ呼んでください。

  ```c
  #include <zri/boot.h>

  zri_app_ready();
  ```

### アプリに組み込んだままにする

1. アプリの`CMakeLists.txt`で、`find_package(Zephyr)`より前にモジュールを指定します。

   ```cmake
   list(APPEND EXTRA_ZEPHYR_MODULES <リポジトリ>/target)
   ```

2. `prj.conf`で、ネットワークとAgentを有効にします。

   ```
   CONFIG_NETWORKING=y
   CONFIG_NET_IPV4=y
   CONFIG_NET_TCP=y
   CONFIG_NET_SOCKETS=y
   CONFIG_ZRI_AGENT=y
   ```

3. [見たいもの](#報告する内容を選ぶ)と、ボードの[ネットワークの設定](#ネットワークにつなぐ)を加えます。

## 報告する内容を選ぶ

スニペットには、これがすべて入っています。一部だけを使うときに、自分で設定してください。どれも単独で使えます。選ばなかったものは、コンパイルされません。

| 内容 | 設定 |
|---|---|
| 起動時間 | `CONFIG_ZRI_BOOT=y`、`CONFIG_TRACING=y`。トレースも使う場合を除き、`CONFIG_TRACING_USER=y` |
| スレッド | `CONFIG_ZRI_THREADS=y` |
| メトリクス | `CONFIG_ZRI_METRICS=y`と、次の表にある種類ごとのZephyrの設定 |
| トレース | `CONFIG_ZRI_TRACE=y`、`CONFIG_TRACING=y`、`CONFIG_TRACING_CTF=y`、`CONFIG_TRACING_SYNC=y` |

| メトリクスの種類 | Zephyrの設定 |
|---|---|
| ヒープ | `CONFIG_SYS_HEAP_RUNTIME_STATS=y`。`CONFIG_SYS_HEAP_ARRAY_SIZE`にヒープの数を指定する |
| メモリスラブ | `CONFIG_OBJ_CORE=y`。最大の使用量も見るなら`CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION=y` |
| CPUの負荷 | `CONFIG_THREAD_RUNTIME_STATS=y` |
| 自分やドライバーのカウンター | `CONFIG_STATS=y`。名前も見るなら`CONFIG_STATS_NAMES=y`。値は、Zephyrの[統計モジュール](https://github.com/zephyrproject-rtos/zephyr/blob/v4.5.1/include/zephyr/stats/stats.h)に登録する |
| ネットワーク | `CONFIG_NET_STATISTICS=y`、`CONFIG_NET_STATISTICS_USER_API=y` |

デモの[prj.conf](../../target/app/prj.conf)では、すべて有効にしています。モジュールの全設定は、既定値と範囲と一緒に[設定の一覧](interfaces/target.md#設定)にあります。

### CPUを使い続けるスレッドがある場合

Agentの優先度は、アプリをなるべく妨げないように最低にしています。CPUを使い続けるスレッドがほかにあると、Agentが動けず、Host側に何も表示されません。`CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE=y`と`CONFIG_ZRI_AGENT_PRIORITY`で、優先度を上げてください。

### トレースが途中で切れる場合

記録は終わるまでRAMに置くので、記録できる長さは`CONFIG_ZRI_TRACE_BUFFER_SIZE`(既定は16 KB)で決まります。すぐに満杯になる場合は、`CONFIG_TRACING_SYSCALL=n`などで不要なイベントを減らしてください。UARTに出すログは、1文字ごとにこのイベントを2件生みます。

記録中は、各スレッドがスタックを余分に使います(`qemu_x86`では、記録機能を入れないビルドより最大292バイト多い)。記録した後に、余裕があるかをThreads画面で確認してください。

### FWに加わる負荷

FRDM-MCXN947では、すべての機能を加えると、同じアプリよりROMが33,308バイト、RAMが26,344バイト増えます。RAMのうち16,384バイトは、トレース用のバッファです。これはビルド結果の大きさで、CPUの負荷は実機ではまだ測っていません。機能ごとの値は、[F06の仕様](../features/F06-hardware.md)にあります。

## ネットワークにつなぐ

FWは、IPv4のTCPポート4243でHostを待ちます。ポートは`CONFIG_ZRI_AGENT_TCP_PORT`で変えられます。同時につなげるHostは1つです。この接続で送るものは、すべて[通信の仕様](interfaces/protocol.md)にあります。

| 動かす場所 | ネットワーク | Hostで指定するアドレス |
|---|---|---|
| `native_sim` | Linuxのソケットを使う。設定は[native_sim.conf](../../target/app/boards/native_sim.conf)から写す | `127.0.0.1` |
| `qemu_x86` | Zephyr自身のTCP/IPを使い、QEMUがポートを転送する。設定は[qemu_x86.conf](../../target/app/boards/qemu_x86.conf)から写す | `127.0.0.1` |
| FRDM-MCXN947 | イーサネット。DHCPか、固定のアドレス`192.168.10.2`を使う。[設定](../../target/app/boards/frdm_mcxn947_mcxn947_cpu0.conf)を参照 | コンソールに表示されるアドレス |

**認証と暗号化はありません。** ポートに届く相手は、誰でもデータを読み、記録を始められます。Agentは、開発用のビルドでだけ有効にし、信頼できるネットワークで使ってください。

## 実機

実機では、まだ誰も動かしていません。デモは、NXPのFRDM-MCXN947向けにビルドできます。

```sh
west build -b frdm_mcxn947/mcxn947/cpu0 -d ~/zri-frdm <リポジトリ>/target/app
```

つなぎ方、書き込み、確認の手順は、[F06の仕様](../features/F06-hardware.md#ボードが届いたときの手順)にあります。ビルドより後の手順は、まだ確認していません。
