// The reasons and warnings of zri serve in Japanese. host/zri/reason.py has their kinds, and a test compares both.

import type { Why } from "./api.ts";

type Values = Why["values"];

const side = (value: unknown) => (value === "old" || value === "OLD" ? "前の結果" : "後の結果");

const period = (seconds: unknown, start: unknown) => `起動の${start} s後から${seconds} s間`;

export const JAPANESE_REASONS: Record<string, (values: Values) => string> = {
  connection_refused: ({ host, port, detail }) =>
    `${host}がポート${port}への接続を拒否しました。FWが動いていること、CONFIG_ZRI_AGENT=yでビルドしたこと、ポート(--port)がCONFIG_ZRI_AGENT_TCP_PORTと同じことを確認してください。(${detail})`,
  no_address: ({ host, detail }) => `名前'${host}'のアドレスが見つかりません。入力の誤りを確認してください。(${detail})`,
  no_answer: ({ host, detail }) =>
    `${host}から応答がありません。電源とネットワークのケーブル、IPアドレス、このPCが同じネットワークにあること、ファイアウォールを確認してください。(${detail})`,
  target_silent: ({ seconds }) =>
    `Targetから${seconds} s間、何も届いていません。停止したか、接続が切れたか、zri serveなど別のHostの相手をしている可能性があります。beatの間隔がこれより長いときは、--timeoutを大きくしてください。`,
  target_closed: () => "Targetが接続を閉じました",
  unsupported_protocol: ({ got, supported }) =>
    `Targetはproto ${got}を使っていますが、このHostが対応するのは${supported}だけです`,
  bad_message: ({ detail }) => `Targetから届いたデータが正しくありません: ${detail}`,
  elf_other_build: () =>
    "ELFファイルは、動作中のFWと別のビルドのものです。--elfには、動作中のビルドのファイルを指定してください。",
  elf_no_functions: () => "ELFファイルに関数のシンボルがありません",
  elf_no_variables: () => "ELFファイルに変数のシンボルがありません",
  elf_not_elf: () => "ELFファイルではありません",
  elf_unsupported_layout: () => "32ビットか64ビットの、リトルエンディアンのELFファイルではありません",
  elf_damaged: () => "ELFファイルが壊れています",
  elf_not_linked: () => "ELFファイルがまだリンクされていません(native_simでは、zephyr.exeを指定してください)",
  trace_needs_zephyr: () => "トレースを記録するには、--zephyrを指定するか、ZEPHYR_BASEを設定して、zri serveを起動してください",
  not_connected: () => "Targetに接続していません",
  trace_unfinished: () => "別のトレースがまだ終わっていません",
  another_target_chosen: () => "トレースが終わる前に、接続先が変えられました",
  zephyr_version: ({ expected, root, version }) =>
    `FWはZephyr ${expected}でビルドされていますが、${root}はZephyr ${version}です`,
  trace_not_decoded: ({ path, detail }) => `${path}でトレースを読み取れません: ${detail}`,
  trace_partly_decoded: ({ decoded, size }) => `トレースの${size} bytesのうち、${decoded} bytesしか読み取れません`,
  trace_not_converted: ({ detail }) => `トレースをPerfettoの形式に変換できません: ${detail}`,
  no_finished_trace: () => "記録し終えたトレースはありません",
  lacks_option: ({ option }) => `FWがこの情報を送っていません。${option}を付けてビルドしてください。`,
  no_target_chosen: () => "接続先が選ばれていません",
  not_sent_yet: () => "Targetからまだ届いていません",
  host_invalid: () => "接続先は、ポートを除いた名前かIPv4アドレスにしてください",
  port_invalid: () => "ポートは1から65535までの整数にしてください",
  request_too_large: ({ bytes }) => `送る内容が${bytes} bytesを超えています`,
  limit_invalid: ({ key }) => `${key}は0以上の数にしてください`,
  result_not_json: () => "JSONではないか、壊れています",
  result_format: ({ version, supported }) => `ファイルの形式は${version}ですが、このHostが対応するのは${supported}だけです`,
  result_time_format: ({ time }) => `時刻がISO 8601の形式ではありません: ${time}`,
  result_time_zone: ({ time }) => `時刻がUTCではありません: ${time}`,
  result_not_object: ({ got }) => `オブジェクトではありません: ${got}`,
  result_damaged: ({ detail }) => `ファイルの内容が正しくありません: ${detail}`,
  result_wrong_command: ({ command }) => `${command}の結果ではありません`,
  no_history: () => "zri serveは、--no-historyで動いています",
  history_unreadable: ({ file, detail }) => `${file}の履歴を読めません: ${detail}`,
  no_such_run: () => "この記録はありません。新しい記録のために消された可能性があります",
  boards_differ: ({ old, new: now }) => `ボードが違います: ${old}と${now}`,
  steps_lost: ({ title, count }) =>
    `${side(title)}には、記録されなかった処理が${count}件あります。CONFIG_ZRI_BOOT_RECORDSを大きくしてください。`,
  origins_differ: ({ old_step, old_name, new_step, new_name }) =>
    `main()と利用可能までの時間は、前の結果では${old_step}番目の処理(${old_name})から、後の結果では${new_step}番目の処理(${new_name})から数えています。差の大きさは当てにしないでください。`,
  periods_differ: ({ old_seconds, old_start, new_seconds, new_start }) =>
    `測った期間が違います。前は${period(old_seconds, old_start)}、後は${period(new_seconds, new_start)}です。両方で同じ--fromと--secondsを使ってください。`,
  threads_lost: ({ title, count }) =>
    `${side(title)}には、記録されなかったスレッドが${count}本あります。CONFIG_ZRI_THREADS_MAXを大きくしてください。`,
  heaps_lacking: ({ title }) =>
    `${side(title)}には、記録されなかったヒープがある可能性があります。CONFIG_SYS_HEAP_ARRAY_SIZEを大きくしてください。`,
  needs_cpu: () => "CONFIG_THREAD_RUNTIME_STATS=y(native_simでは使えません)",
  needs_heap: () => "CONFIG_SYS_HEAP_RUNTIME_STATS=yと、0より大きいCONFIG_SYS_HEAP_ARRAY_SIZE",
  needs_net: () => "CONFIG_NET_STATISTICS=yとCONFIG_NET_STATISTICS_USER_API=y",
};

/** null: a kind that this page does not know, such as one of a newer zri serve. */
export function japaneseReason({ kind, values }: Why): string | null {
  const sentence = JAPANESE_REASONS[kind];
  if (!sentence) return null;
  // With a side, it is about one of the two results of a comparison.
  return values.side ? `${side(values.side)}: ${sentence(values)}` : sentence(values);
}
