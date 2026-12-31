"""docs/interfaces/cli.md and its translation describe the command line of host/zri/.

The names of the commands and arguments, whether they can be left out, their choices, and their defaults are compared
with the parser. The exit codes are compared with what commands really return, and the environment variables with
those that the Host reads.
"""

import argparse
import ast
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))

from zri import __main__ as cli  # noqa: E402
from zri import history  # noqa: E402

# The document, its words for "yes" and "no", and the headings of the options that are not of one command.
DOCUMENTS = {
    "docs/interfaces/cli.md": ("yes", "no", "Options of every command", "Connection options"),
    "docs/ja/interfaces/cli.md": ("はい", "いいえ", "すべてのコマンドのオプション", "接続のオプション"),
}
CONNECTION = {"port", "timeout"}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def sections(text):
    """Return {heading: its lines up to the next heading}."""
    found, lines = {}, []
    for line in text.splitlines():
        if line.startswith("#"):
            lines = found.setdefault(line.lstrip("# "), [])
        else:
            lines.append(line)
    return found


def table(lines):
    """Return the rows of the table in these lines, without its head."""
    rows = [line.strip("|").split("|") for line in lines if line.startswith("|")]
    return [[cell.strip() for cell in row] for row in rows[2:]]


def names(cell):
    return re.findall(r"`([^`]+)`", cell)


def commands(parser):
    [found] = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    return found.choices


def usual_history():
    """Return the file of the history as the documents write it, for Linux and for Windows."""
    found = []
    for platform, variables, home in (("linux", {}, "~"), ("win32", {"LOCALAPPDATA": "%LOCALAPPDATA%"}, "~")):
        with (
            mock.patch.object(history.sys, "platform", platform),
            mock.patch.dict(os.environ, variables, clear=True),
            mock.patch.object(history.Path, "home", return_value=Path(home)),
        ):
            found.append(history.default_file().as_posix())
    return [found[0], found[1].replace("/", "\\")]


def defaults(action):
    """Return what the cell of the default has to name."""
    if action.dest == "history":
        return usual_history()
    if action.dest == "zephyr":  # the parser has none: the command reads the variable
        return ["ZEPHYR_BASE"]
    if action.default is None or action.nargs == 0:
        return []
    return [format(action.default, "g") if isinstance(action.default, float) else str(action.default)]


def described(action):
    """Return (names, is required, choices, defaults) of an argument of the parser."""
    if action.option_strings:
        value = "" if action.nargs == 0 else f" {action.metavar or action.dest.upper()}"
        written = [name + value for name in action.option_strings]
    else:
        written = [action.metavar or action.dest]
    return tuple(written), action.required, list(action.choices or ()), defaults(action)


def listed(rows, yes, no):
    """Return the same of the rows of a table of arguments."""
    required = {yes: True, no: False}
    return [(tuple(names(row[0])), required[row[1]], names(row[3]), names(row[2])) for row in rows]


class ArgumentsTest(unittest.TestCase):
    def setUp(self):
        # As the package starts it.
        with mock.patch.object(cli, "program", return_value="zri"):
            self.parser = cli.make_parser()
        self.commands = commands(self.parser)

    def test_the_commands_are_those_of_the_parser(self):
        for document in DOCUMENTS:
            with self.subTest(document):
                found = sections(read(document))
                headings = [match[1] for heading in found if (match := re.fullmatch(r"`zri (\S+)`", heading))]
                self.assertEqual(headings, list(self.commands))
                first_table = table(found[list(found)[1]])
                self.assertEqual([names(row[0])[0] for row in first_table], list(self.commands))

    def test_the_options_of_every_command(self):
        every = [self.parser, *self.commands.values()]
        actions = [action for parser in every for action in parser._actions]
        common = [a for a in actions if isinstance(a, (argparse._HelpAction, argparse._VersionAction))]
        expected = {(tuple(a.option_strings), False, (), ()) for a in common}
        for document, (yes, no, heading, _) in DOCUMENTS.items():
            with self.subTest(document):
                rows = listed(table(sections(read(document))[heading]), yes, no)
                self.assertEqual({(n, r, tuple(c), tuple(d)) for n, r, c, d in rows}, expected)

    def test_the_arguments_are_those_of_the_parser(self):
        for document, (yes, no, _, heading) in DOCUMENTS.items():
            found = sections(read(document))
            shared = listed(table(found[heading]), yes, no)
            anchor = f"(#{heading.lower().replace(' ', '-')})"
            for command, parser in self.commands.items():
                with self.subTest(document, command=command):
                    lines = found[f"`zri {command}`"]
                    takes_shared = any(anchor in line for line in lines)
                    actions = [a for a in parser._actions if not isinstance(a, argparse._HelpAction)]
                    self.assertEqual(takes_shared, CONNECTION <= {a.dest for a in actions}, "connection options")
                    rows = listed(table(lines), yes, no) + (shared if takes_shared else [])
                    self.assertCountEqual(rows, [described(action) for action in actions])

    def test_the_shared_section_names_the_commands_that_take_it(self):
        expected = {name for name, p in self.commands.items() if CONNECTION <= {a.dest for a in p._actions}}
        for document, (_, _, _, heading) in DOCUMENTS.items():
            with self.subTest(document):
                [line] = [line for line in sections(read(document))[heading] if "`watch`" in line]
                self.assertEqual(set(names(line)), expected)


def run(*arguments, **streams):
    environment = os.environ | {"PYTHONPATH": str(ROOT / "host")}
    command = [sys.executable, "-m", "zri", *map(str, arguments)]
    streams = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} | streams
    return subprocess.run(command, env=environment, timeout=60, **streams).returncode


def exit_codes(document):
    heading = {"docs/interfaces/cli.md": "Exit codes", "docs/ja/interfaces/cli.md": "終了コード"}[document]
    return {int(row[0]) for row in table(sections(read(document))[heading])}


class ExitCodesTest(unittest.TestCase):
    def results(self, folder):
        """Return the files of two boots, of which the second is slower."""
        files = []
        for name, end in (("old.json", 1000), ("new.json", 9000)):
            step = {"level": "EARLY", "function": "a", "device": None, "start": 0, "end": end, "result": 0}
            result = {
                "format": 1, "time": "2026-01-01T00:00:00+00:00", "fw": "1", "board": "b", "zephyr": "4.5.1",
                "hz": 1_000_000, "lost": 0, "main": end, "ready": None, "steps": [step],
            }  # fmt: skip
            files.append(Path(folder, name))
            files[-1].write_text(json.dumps(result), encoding="utf-8")
        return files

    def code_of_main(self, error, run=None):
        """Return what main() returns when the command raises this. run: the command to pretend to be."""
        command = mock.Mock(side_effect=error)
        if run:
            patch = mock.patch.object(cli, run, command)
            patch.start()
            self.addCleanup(patch.stop)
        args = argparse.Namespace(run=command)
        parser = mock.Mock(**{"parse_args.return_value": args})
        with (
            mock.patch.object(cli, "make_parser", return_value=parser),
            mock.patch.object(cli.sys, "stdout"),
            mock.patch.object(cli.signal, "signal"),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            return cli.main()

    def test_the_commands_return_the_codes_of_the_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            old, new = self.results(folder)
            returned = {
                "nothing worse": (run("compare", old, old), 0),
                "Ctrl+C on a command that runs until then": (self.code_of_main(KeyboardInterrupt(), "watch"), 0),
                "Ctrl+C before the result": (self.code_of_main(KeyboardInterrupt()), 130),
                "a missing file": (run("compare", old, Path(folder, "none.json")), 1),
                "an error of a command": (self.code_of_main(OSError("broken")), 1),
                "no command": (run(), 2),
                "a value out of range": (run("trace", "host", "--save", folder, "--ms", "0"), 2),
                "--save without --elf": (run("boot", "host", "--save", Path(folder, "x.json")), 2),
                "worse": (run("compare", old, new), 3),
            }
            reading, writing = os.pipe()
            os.close(reading)  # as head does when it has what it wants
            try:
                returned["a closed pipe"] = (run("compare", old, old, stdout=writing), 141)
            finally:
                os.close(writing)
        for case, (code, expected) in returned.items():
            with self.subTest(case):
                self.assertEqual(code, expected)
        seen = {code for code, _ in returned.values()}
        for document in DOCUMENTS:
            with self.subTest(document):
                self.assertEqual(exit_codes(document), seen)

    def test_the_code_of_the_host_returns_no_other_code(self):
        """A new number in a return statement, or given to sys.exit(), has to be in the documents."""
        tree = ast.parse(read("host/zri/__main__.py"))
        returned = [node.value for node in ast.walk(tree) if isinstance(node, ast.Return) and node.value]
        returned += [
            argument
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "sys.exit"
            for argument in node.args
        ]
        found = set()
        for node in (part for value in returned for part in ast.walk(value)):
            if isinstance(node, ast.Constant) and type(node.value) is int:
                found.add(node.value)
            elif isinstance(node, ast.Name) and node.id in ("WORSE", "OUTPUT_CLOSED", "INTERRUPTED"):
                found.add(getattr(cli, node.id))
        for document in DOCUMENTS:
            with self.subTest(document):
                self.assertLessEqual(found, exit_codes(document))


class EnvironmentTest(unittest.TestCase):
    def test_the_variables_are_those_that_the_host_reads(self):
        code = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "host/zri").glob("*.py"))
        read_by_host = set(re.findall(r"""(?:environ\.get\(|environ\[|getenv\()["'](\w+)""", code))
        if "get_terminal_size" in code:  # it reads these two
            read_by_host |= {"COLUMNS", "LINES"}
        for document in DOCUMENTS:
            with self.subTest(document):
                found = sections(read(document))
                heading = {"docs/interfaces/cli.md": "Environment variables", "docs/ja/interfaces/cli.md": "環境変数"}
                rows = table(found[heading[document]])
                self.assertEqual({name for row in rows for name in names(row[0])}, read_by_host)


if __name__ == "__main__":
    unittest.main()
