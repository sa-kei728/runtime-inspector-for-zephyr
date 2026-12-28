"""docs/interfaces/target.md and its translation name what target/include/zri/ and target/Kconfig define."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = ("docs/interfaces/target.md", "docs/ja/interfaces/target.md")
ENTRY = re.compile(r"(?:menuconfig|config|configdefault) (\w+)")
OTHER_BLOCK = re.compile(r"(?:choice|endchoice|menu|endmenu|if|endif|comment)\b")
ATTRIBUTE = re.compile(r"(bool|int|hex|string|tristate|def_bool|def_int|default|range|prompt)\b *(.*)")
QUOTED = re.compile(r'"[^"]*"')


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def without_help(text):
    """Return the lines of a Kconfig file without comments and help texts, which may look like attributes."""
    help_indent = None
    for line in text.expandtabs().splitlines():
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if not stripped or stripped.startswith("#") or (help_indent is not None and indent > help_indent):
            continue
        help_indent = indent if stripped == "help" else None
        yield stripped


def add_attribute(symbol, keyword, value):
    if keyword == "default":
        symbol["defaults"].append(value)
    elif keyword == "range":
        symbol["range"] = "–".join(value.split())
    elif keyword == "prompt":
        symbol["prompt"] = True
    else:
        symbol["type"] = keyword.removeprefix("def_")
        if keyword.startswith("def_"):
            symbol["defaults"].append(value)
        else:
            symbol["prompt"] = symbol["prompt"] or bool(QUOTED.match(value))


def kconfig_symbols(text):
    """Return {name: type, defaults, range, prompt} of every symbol that a Kconfig file defines or changes."""
    symbols = {}
    symbol = None
    for line in without_help(text):
        entry = ENTRY.fullmatch(line)
        attribute = ATTRIBUTE.fullmatch(line)
        if entry:
            empty = {"type": None, "defaults": [], "range": "-", "prompt": False}
            symbol = symbols.setdefault(entry.group(1), empty)
        elif OTHER_BLOCK.match(line):
            symbol = None
        elif symbol and attribute:
            add_attribute(symbol, *attribute.groups())
    return symbols


def settings(symbols):
    """Return what the documents have to say about each setting that a user chooses."""
    found = {}
    for name, symbol in symbols.items():
        if name.startswith("ZRI_") and symbol["prompt"]:
            defaults = symbol["defaults"] or (["n"] if symbol["type"] == "bool" else ["-"])
            found[f"CONFIG_{name}"] = (symbol["type"], "; ".join(defaults), symbol["range"])
    return found


def internal_settings(symbols):
    return {f"CONFIG_{name}" for name in symbols if f"CONFIG_{name}" not in settings(symbols)}


def public_c_names(header):
    """Return the functions and macros of a header, without its include guard."""
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", header, flags=re.DOTALL)
    guards = set(re.findall(r"#ifndef (\w+)\s+#define \1\b", code))
    macros = set(re.findall(r"^\s*#\s*define\s+(\w+)", code, re.MULTILINE)) - guards
    functions = set(re.findall(r"\b(zri_\w+)\s*\(", code))
    return functions | macros


def headers():
    folder = ROOT / "target/include"
    return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8") for path in folder.rglob("*.h")}


def table_rows(text):
    """Return the cells of each table row that begins with a name in code."""
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in text.splitlines() if line[:1] == "|"]
    return [row for row in rows if re.fullmatch(r"`\w+`", row[0])]


def documented_settings(text):
    return [
        (row[0].strip("`"), (row[1], row[2].strip("`"), row[3]))
        for row in table_rows(text)
        if len(row) == 6
    ]


class TargetInterfaceTest(unittest.TestCase):
    def test_every_c_function_and_macro_is_listed(self):
        defined = {(name, header) for header, text in headers().items() for name in public_c_names(text)}
        self.assertTrue(defined)
        for document in DOCUMENTS:
            with self.subTest(document):
                rows = [row for row in table_rows(read(document)) if len(row) == 2]
                self.assertEqual({(row[0].strip("`"), row[1].strip("`")) for row in rows}, defined)

    def test_every_setting_has_its_type_default_and_range(self):
        expected = settings(kconfig_symbols(read("target/Kconfig")))
        self.assertTrue(expected)
        for document in DOCUMENTS:
            with self.subTest(document):
                rows = documented_settings(read(document))
                self.assertEqual(len(rows), len(dict(rows)), "a setting is listed twice")
                self.assertEqual(dict(rows), expected)

    def test_what_a_user_does_not_choose_is_listed_as_internal(self):
        expected = internal_settings(kconfig_symbols(read("target/Kconfig")))
        for document in DOCUMENTS:
            with self.subTest(document):
                rows = [row for row in table_rows(read(document)) if len(row) == 3]
                self.assertEqual({row[0].strip("`") for row in rows}, expected)

    def test_the_documents_name_no_setting_that_does_not_exist(self):
        defined = {f"CONFIG_{name}" for name in kconfig_symbols(read("target/Kconfig"))}
        for document in DOCUMENTS:
            with self.subTest(document):
                named = set(re.findall(r"\bCONFIG_ZRI_\w*[A-Z0-9]\b", read(document)))
                self.assertEqual(named - defined, set())

    def test_the_kconfig_of_the_module_is_in_one_file(self):
        """The other tests read this file only."""
        self.assertNotRegex(read("target/Kconfig"), r"(?m)^\s*[or]*source ")


class ReadingTest(unittest.TestCase):
    def test_kconfig_help_is_not_read_and_conditions_are_kept(self):
        text = 'menuconfig ZRI_A\n\tbool "A"\n\thelp\n\t  default 9\n\n\t  range 1 2\n\nconfig ZRI_B\n\tint "B"\n'
        text += "\tdefault 5 if ZRI_A\n\trange 0 8\nconfigdefault OTHER\n\tdefault 1\n"
        symbols = kconfig_symbols(text)
        self.assertEqual(settings(symbols), {"CONFIG_ZRI_A": ("bool", "n", "-"), "CONFIG_ZRI_B": ("int", "5 if ZRI_A", "0–8")})
        self.assertEqual(internal_settings(symbols), {"CONFIG_OTHER"})

    def test_c_names_leave_out_the_guard_and_the_comments(self):
        header = "#ifndef A_H\n#define A_H\n/* zri_old() */\n#define ZRI_MAX 1\nvoid zri_go(void);\n#endif\n"
        self.assertEqual(public_c_names(header), {"ZRI_MAX", "zri_go"})


if __name__ == "__main__":
    unittest.main()
