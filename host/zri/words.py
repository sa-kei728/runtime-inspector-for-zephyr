"""The words of the terminal screen and the window, in English and Japanese.

They are those of the page in the browser where it says the same. A test compares the reasons with web/src/reasons.ts.
"""

import locale
import os
import sys
from datetime import datetime
from fractions import Fraction

from .overview import FallingMemory, LowStack, Missing, NoNames, NotCollected, Overview, Restarted, Warning
from .reason import Reason

LANGUAGES = ("en", "ja")
LANGUAGE_NAMES = {"en": "English", "ja": "日本語"}  # each in itself, for those who cannot read the other

TEXTS = {
    "no_target": ("No target", "接続先なし"),
    "disconnected": ("Disconnected", "切断"),
    "connected": ("Connected", "接続中"),
    "recording": ("Recording a trace", "トレースを記録中"),
    "firmware": ("Firmware {fw} on {board}, Zephyr {zephyr}", "FW {fw}、ボード {board}、Zephyr {zephyr}"),
    "uptime": (", running for {time}", "、起動から{time}"),
    "no_firmware": ("No firmware yet", "FWの情報はまだありません"),
    "no_connection": ("No connection to the target: {why}", "Targetに接続できません: {why}"),
    "not_yet": ("not connected yet", "まだ接続していません"),
    "silent": ("The target sends nothing while it records a trace.", "Targetは、トレースの記録中は何も送りません。"),
    "stale": ("The values below are from {time}.", "下の値は{time}のものです。"),
    "simulator": (
        "Simulator: these times and loads do not represent the performance of real hardware.",
        "シミュレーター: ここに表示する時間と負荷は、実機の性能ではありません。",
    ),
    "warning": ("Warning: {text}", "警告: {text}"),
    "low_stack": (
        "{name} has used {share} of its stack ({used} of {size}).",
        "{name}は、スタックの{share}を使いました({size}のうち{used})。",
    ),
    "used_up": (
        "{name} is nearly used up: its free memory has been falling since {since}, and does not come back. "
        "{free} are free.",
        "{name}は使い切りそうです。空きが{since}から減り続け、戻りません。空きは{free}です。",
    ),
    "running_out": (
        "{name} is running out: its free memory has been falling since {since}. "
        "At this rate, it will be used up in {time}.",
        "{name}の空きが{since}から減り続けています。このままだと、{time}で使い切ります。",
    ),
    "restarted_once": (
        "The target has started again once. Last time, there was no data from {start} to {end}.",
        "Targetが1回再起動しました。直近では、{start}から{end}までのデータがありません。",
    ),
    "restarted": (
        "The target has started again {count} times. Last time, there was no data from {start} to {end}.",
        "Targetが{count}回再起動しました。直近では、{start}から{end}までのデータがありません。",
    ),
    "now": ("now", "現在"),
    "no_names": (
        "Names are not shown, because of the ELF file: {why}",
        "ELFファイルに問題があるため、名前を表示しません: {why}",
    ),
    "no_data": ("No data: {why}", "データがありません: {why}"),
    "not_collected": (
        "Not collected. The firmware needs {needs}.",
        "集めていません。FWに必要な設定: {needs}",
    ),
    "load": ("Load of CPU {cpu}: {load} (last 10 minutes)", "CPU {cpu}の負荷: {load} (直近10分)"),
    "threads": ("Busiest threads ({shown} of {all})", "CPUを使っているスレッド ({all}件のうち{shown}件)"),
    "memory": ("Fullest memory ({shown} of {all})", "使用率の高いメモリ ({all}件のうち{shown}件)"),
    "stack": ("Stack", "スタック"),
    "used": ("Used / size", "使用量 / 大きさ"),
    "heap": ("heap", "ヒープ"),
    "slab": ("slab", "メモリスラブ"),
    "falling": ("falling", "減少中"),
    "not_measured": ("not measured", "未計測"),
    "not_measurable": ("not measurable", "計測不可"),
    "under_a_minute": ("less than a minute", "1分未満"),
    "minute": ("about 1 minute", "約1分"),
    "minutes": ("about {n} minutes", "約{n}分"),
    "hours": ("about {n} hours", "約{n}時間"),
    "days": ("about {n} days", "約{n}日"),
    "quit": ("quit", "終了"),
    "target": ("Target", "接続先"),
    "port": ("Port", "ポート"),
    "connect": ("Connect", "接続"),
    "language": ("Language", "言語"),
    "column_thread": ("Thread", "スレッド"),
    "column_cpu": ("CPU", "CPU"),
    "column_stack": ("Stack", "スタック"),
    "column_used": ("Used / size", "使用量 / 大きさ"),
    "column_name": ("Name", "名前"),
    "column_kind": ("Kind", "種類"),
    "column_share": ("In use", "使用率"),
    "column_change": ("Change", "変化"),
}

# In Japanese, by kind. The English text is the Reason itself.
REASONS = {
    "connection_refused": (
        "{host}がポート{port}への接続を拒否しました。FWが動いていること、CONFIG_ZRI_AGENT=yでビルドしたこと、"
        "ポート(--port)がCONFIG_ZRI_AGENT_TCP_PORTと同じことを確認してください。({detail})"
    ),
    "no_address": "名前'{host}'のアドレスが見つかりません。入力の誤りを確認してください。({detail})",
    "no_answer": (
        "{host}から応答がありません。電源とネットワークのケーブル、IPアドレス、このPCが同じネットワークにあること、"
        "ファイアウォールを確認してください。({detail})"
    ),
    "target_silent": (
        "Targetから{seconds} s間、何も届いていません。停止したか、接続が切れたか、zri serveなど別のHostの相手をしている"
        "可能性があります。beatの間隔がこれより長いときは、--timeoutを大きくしてください。"
    ),
    "target_closed": "Targetが接続を閉じました",
    "unsupported_protocol": "Targetはproto {got}を使っていますが、このHostが対応するのは{supported}だけです",
    "bad_message": "Targetから届いたデータが正しくありません: {detail}",
    "elf_other_build": (
        "ELFファイルは、動作中のFWと別のビルドのものです。--elfには、動作中のビルドのファイルを指定してください。"
    ),
    "elf_no_functions": "ELFファイルに関数のシンボルがありません",
    "elf_no_variables": "ELFファイルに変数のシンボルがありません",
    "elf_not_elf": "ELFファイルではありません",
    "elf_unsupported_layout": "32ビットか64ビットの、リトルエンディアンのELFファイルではありません",
    "elf_damaged": "ELFファイルが壊れています",
    "elf_not_linked": "ELFファイルがまだリンクされていません(native_simでは、zephyr.exeを指定してください)",
    "lacks_option": "FWがこの情報を送っていません。{option}を付けてビルドしてください。",
    "no_target_chosen": "接続先が選ばれていません",
    "not_sent_yet": "Targetからまだ届いていません",
    "host_invalid": "接続先は、ポートを除いた名前かIPv4アドレスにしてください",
    "port_invalid": "ポートは1から65535までの整数にしてください",
    "needs_cpu": "CONFIG_THREAD_RUNTIME_STATS=y(native_simでは使えません)",
    "needs_heap": "CONFIG_SYS_HEAP_RUNTIME_STATS=yと、0より大きいCONFIG_SYS_HEAP_ARRAY_SIZE",
    "needs_net": "CONFIG_NET_STATISTICS=yとCONFIG_NET_STATISTICS_USER_API=y",
}


def language_of_this_computer() -> str:
    """Return ja where Japanese is the language, or en."""
    if sys.platform == "win32":
        name = locale.getlocale()[0]
    else:
        # getlocale() knows only a language that is installed, and without it Python sets LC_CTYPE by itself.
        name = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG")
    return "ja" if (name or "").lower().startswith("ja") else "en"


class Words:
    """Says everything in one of the LANGUAGES."""

    def __init__(self, language: str):
        self.language = language
        self._at = LANGUAGES.index(language)

    def text(self, key: str, **values: str | int) -> str:
        return TEXTS[key][self._at].format(**values)

    def reason(self, reason: str) -> str:
        """Return a reason that has no translation as it is."""
        if self.language == "ja" and isinstance(reason, Reason) and reason.kind in REASONS:
            return REASONS[reason.kind].format(**reason.values)
        return reason

    def missing(self, why: Missing) -> str:
        if isinstance(why, NotCollected):
            return self.text("not_collected", needs=self.reason(why.needs))
        return self.text("no_data", why=self.reason(why))

    def firmware(self, overview: Overview) -> str:
        hello = overview.hello
        if not hello:
            return self.text("no_firmware")
        said = self.text("firmware", fw=hello.fw, board=hello.board, zephyr=hello.zephyr)
        return said + (self.text("uptime", time=uptime(overview.uptime_ms)) if overview.uptime_ms is not None else "")

    def connection(self, overview: Overview) -> list[str]:
        """Return why the values are old or missing. Nothing while the Target reports."""
        said = []
        if overview.state == "disconnected":
            said.append(self.text("no_connection", why=self.reason(overview.error or self.text("not_yet"))))
        if overview.state == "recording":
            said.append(self.text("silent"))
        if overview.is_stale and overview.time:
            said.append(self.text("stale", time=date_and_time(overview.time)))
        return said

    def warning(self, warning: Warning) -> str:
        match warning:
            case LowStack(name, share, used, size):
                return self.text("low_stack", name=name, share=percent(share), used=f"{used:,}", size=in_bytes(size))
            case FallingMemory():
                return self._falling(warning)
            case Restarted(count, start, end):
                last = clock(end) if end else self.text("now")
                key = "restarted_once" if count == 1 else "restarted"
                return self.text(key, count=count, start=clock(start), end=last)
            case NoNames(why):
                return self.text("no_names", why=self.reason(why))

    def _falling(self, memory: FallingMemory) -> str:
        since = date_and_time(datetime.fromtimestamp(memory.since))
        if memory.seconds_left is None:
            return self.text("used_up", name=memory.name, since=since, free=in_bytes(memory.free))
        return self.text("running_out", name=memory.name, since=since, time=self.roughly(memory.seconds_left))

    def roughly(self, seconds: float) -> str:
        minutes = seconds / 60
        if minutes < 1:
            return self.text("under_a_minute")
        if minutes < 90:
            n = round(minutes)
            return self.text("minute" if n == 1 else "minutes", n=n)
        hours = minutes / 60
        return self.text("hours", n=round(hours)) if hours < 48 else self.text("days", n=round(hours / 24))


def percent(share: Fraction) -> str:
    return f"{float(share):.1f}%"


def in_bytes(size: int) -> str:
    return f"{size:,} B"


def clock(time: datetime) -> str:
    return f"{time.astimezone():%H:%M:%S}"


def date_and_time(time: datetime) -> str:
    return f"{time.astimezone():%Y-%m-%d %H:%M:%S}"


def uptime(ms: int) -> str:
    """Return the two largest units, such as 1 h 5 min."""
    seconds = ms // 1000
    units = (("d", seconds // 86400), ("h", seconds // 3600 % 24), ("min", seconds // 60 % 60), ("s", seconds % 60))
    first = next((at for at, (_, n) in enumerate(units) if n), len(units) - 1)
    return " ".join(f"{n} {unit}" for unit, n in units[first : first + 2])
