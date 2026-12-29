"""Writes what a shell needs to complete the command line, from the options that argparse knows."""

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple, cast


class Value(NamedTuple):
    name: str
    kind: str | None  # files, folders, or None when a shell cannot know it
    choices: tuple[str, ...]


class Option(NamedTuple):
    names: list[str]
    help: str
    value: Value | None


class Command(NamedTuple):
    name: str
    help: str
    options: list[Option]
    arguments: list[Value]


def write(shell: str, parser: argparse.ArgumentParser) -> str:
    """Return the script for bash or zsh."""
    return SHELLS[shell](_commands(parser))


def _commands(parser: argparse.ArgumentParser) -> list[Command]:
    [found] = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    helps = {action.dest: cast(str, action.help) for action in found._choices_actions}  # each command of zri has one
    return [_command(name, helps[name], command) for name, command in found.choices.items()]


def _command(name: str, text: str, parser: argparse.ArgumentParser) -> Command:
    options, arguments = [], []
    for action in parser._actions:
        if action.option_strings:
            value = None if action.nargs == 0 else _value(action)
            short = _short(cast(str, action.help))  # each option of zri has one
            options.append(Option(list(action.option_strings), short, value))
        else:
            arguments.append(_value(action))
    return Command(name, text, options, arguments)


def _value(action: argparse.Action) -> Value:
    kind = None
    if action.type is Path:
        kind = "folders" if action.metavar == "FOLDER" else "files"
    name = cast(str, action.metavar or action.dest)  # zri gives no tuple as metavar
    return Value(name, kind, tuple(action.choices or ()))


def _short(text: str) -> str:
    """Leave out the defaults. Some, such as the home folder, are of the computer that runs this."""
    return text.partition(" (default")[0].replace("%%", "%")


def _bash(commands: list[Command]) -> str:
    names = " ".join(command.name for command in commands)
    after, options, arguments = [], [], []
    for command in commands:
        for option in command.options:
            if option.value:
                patterns = "|".join(f"{command.name}:{name}" for name in option.names)
                after.append(f"    {patterns}) {_bash_value(option.value)}return ;;")
        long = " ".join(name for option in command.options for name in option.names if name.startswith("--"))
        options.append(f"      {command.name}) words='{long}' ;;")
        # The first that a shell can complete. The others of a command are of the same kind, or free text.
        known = next((value for value in command.arguments if value.kind or value.choices), None)
        if known:
            arguments.append(f"      {command.name}) {_bash_value(known)};;")
    return "\n".join([
        "# Completion of zri for bash. Made by: zri completion bash",
        "_zri() {",
        "  local cur=${COMP_WORDS[COMP_CWORD]} words=",
        "  COMPREPLY=()",
        "  if ((COMP_CWORD == 1)); then",
        f"""    COMPREPLY=($(compgen -W '{names} --help --version' -- "$cur"))""",
        "    return",
        "  fi",
        "  case ${COMP_WORDS[1]}:${COMP_WORDS[COMP_CWORD - 1]} in",
        *after,
        "  esac",
        "  if [[ $cur == -* ]]; then",
        "    case ${COMP_WORDS[1]} in",
        *options,
        "    esac",
        """    COMPREPLY=($(compgen -W "$words" -- "$cur"))""",
        "  else",
        "    case ${COMP_WORDS[1]} in",
        *arguments,
        "    esac",
        "  fi",
        "}",
        "complete -F _zri zri",
        "",
    ])  # fmt: skip


def _bash_value(value: Value) -> str:
    if value.choices:
        return f"""COMPREPLY=($(compgen -W '{" ".join(value.choices)}' -- "$cur")); """
    # Without words of ours, bash itself completes the names of files, also with ~ and spaces.
    return {"files": "compopt -o default; ", "folders": "compopt -o dirnames; ", None: ""}[value.kind]


def _zsh(commands: list[Command]) -> str:
    lines = [
        "#compdef zri",
        "# Completion of zri for zsh. Made by: zri completion zsh",
        "_zri() {",
        "  local context state state_descr line",
        "  typeset -A opt_args",
        "  _arguments -C '(- *)'{-h,--help}'[show a help message]' '(- *)--version[show the version]' \\",
        "    '(-)1:command:->command' '(-)*::argument:->argument'",
        "  case $state in",
        "    command)",
        "      local -a commands=(",
        *(f"        {_quote(f'{command.name}:{command.help}')}" for command in commands),
        "      )",
        "      _describe command commands ;;",
        "    argument)",
        "      case $words[1] in",
    ]
    for command in commands:
        parts = [_quote(part) for option in command.options for part in _zsh_option(option)]
        parts += [_quote(f"{i}:{value.name}:{_zsh_value(value)}") for i, value in enumerate(command.arguments, 1)]
        lines.append(f"        {command.name}) _arguments {' '.join(parts)} ;;")
    # As a file of zsh, it is the body of the function. With source, it only defines it.
    lines += ["      esac ;;", "  esac", "}"]
    lines += ['if [[ $funcstack[1] == _zri ]]; then _zri "$@"; else compdef _zri zri; fi', ""]
    return "\n".join(lines)


def _zsh_option(option: Option) -> list[str]:
    text = "".join(f"\\{c}" if c in "[]:\\" else c for c in option.help)
    value = f":{option.value.name}:{_zsh_value(option.value)}" if option.value else ""
    return [f"({' '.join(option.names)}){name}[{text}]{value}" for name in option.names]


def _zsh_value(value: Value) -> str:
    if value.choices:
        return f"({' '.join(value.choices)})"
    # An empty list. The usual " " would also stop the completion of an option in the place of the value.
    return {"files": "_files", "folders": "_files -/", None: "( )"}[value.kind]


def _quote(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


SHELLS: dict[str, Callable[[list[Command]], str]] = {"bash": _bash, "zsh": _zsh}
