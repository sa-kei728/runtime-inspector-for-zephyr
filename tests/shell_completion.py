"""Presses Tab in a real bash or zsh, to test the completion of zri."""

import os
import re
import select
import shutil
import signal
import tempfile
import time
from pathlib import Path

START = {"bash": ["bash", "--norc", "--noprofile", "-i"], "zsh": ["zsh", "-f", "-i"]}
FILES = ("old result.json", "new.json")
FOLDER = "my trace"

CASES = {  # what somebody types, with \t for Tab, and the arguments that zri then gets
    "zri compl\tba\t": ["completion", "bash"],
    "zri serve --http\t1": ["serve", "--http-port", "1"],
    "zri boot x --by\t--el\tne\t": ["boot", "x", "--by-time", "--elf", "new.json"],
    "zri compare ol\tne\t": ["compare", "old result.json", "new.json"],
    "zri intervals m\t": ["intervals", "my trace/"],
    "zri trace x --save m\t": ["trace", "x", "--save", "my trace/"],
}


def complete(shell, setup, timeout=20):
    """Return for each line of CASES the arguments that zri got. setup is what the shell reads first."""
    import pty  # not on Windows

    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        (folder / "work" / FOLDER).mkdir(parents=True)
        for name in FILES:
            (folder / "work" / name).touch()
        # Instead of the real command, show what it would get.
        (folder / "setup").write_text(setup + "\nzri() { printf 'GOT'; printf '<%s>' \"$@\"; printf 'END\\n'; }\n")
        environment = {"PATH": os.environ["PATH"], "HOME": directory, "TERM": "dumb", "LC_ALL": "C.UTF-8"}
        process, terminal = pty.fork()
        if process == 0:
            os.chdir(folder / "work")
            os.execvpe(shutil.which(START[shell][0]), START[shell], environment)
        try:
            os.write(terminal, f". '{folder / 'setup'}'\n".encode())
            got = []
            for line in CASES:
                os.write(terminal, line.encode() + b"\n")
                got.append(_answer(terminal, line, time.monotonic() + timeout))
            return got
        finally:
            os.kill(process, signal.SIGKILL)
            os.waitpid(process, 0)
            os.close(terminal)


def _answer(terminal, line, end):
    text = ""
    while time.monotonic() < end:
        if select.select([terminal], [], [], 0.1)[0]:
            text += os.read(terminal, 65536).decode(errors="replace")
            if found := re.search(r"GOT((?:<[^>]*>)*)END", text):
                # zsh adds "/" to a folder and takes it away again before the end of the line.
                return re.findall(r"<([^>]*)>", found.group(1))
    raise AssertionError(f"{line!r} did not run. The terminal shows:\n{text}")
