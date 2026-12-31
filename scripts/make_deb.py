#!/usr/bin/env python3
"""Make the package for Debian and Ubuntu from an archive that make_release.py has written.

Usage: python3 scripts/make_deb.py ARCHIVE

Writes the package next to the archive, with the same files in it. Needs dpkg-deb, which Debian and Ubuntu have.
"""

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

LIBRARY = "usr/share/zri"
# -I: neither the current folder nor an active virtual environment can replace a module.
# -B: root would leave compiled files behind, which the removal of the package does not know.
COMMAND = f"""\
#!/usr/bin/python3 -IB
import sys

sys.path.insert(0, "/{LIBRARY}")

from zri.__main__ import main

sys.exit(main())
"""
CONTROL = """\
Package: zri
Version: {version}
Section: devel
Priority: optional
Architecture: all
Depends: python3 (>= 3.12)
Suggests: python3-tk
Installed-Size: {size}
Maintainer: sa-kei728 <46880264+sa-kei728@users.noreply.github.com>
Homepage: https://github.com/sa-kei728/runtime-inspector-for-zephyr
Description: Runtime Inspector for Zephyr
 Measures the boot time of Zephyr firmware, compares versions, and monitors
 threads and metrics over TCP/IP, in the terminal or in a browser.
 .
 The firmware needs the agent of this project. The notes of each release say
 whether you have to build it again. This project is not part of the Zephyr
 Project.
"""
COPYRIGHT = f"""\
{{license}}
----
The dashboard contains software of others. Their licenses are in /{LIBRARY}/zri/web/licenses.md.
"""


def make(archive: Path) -> Path:
    """Write the package and return its path."""
    with tempfile.TemporaryDirectory() as directory, zipfile.ZipFile(archive) as release:
        release.extractall(directory)
        [unpacked] = Path(directory).iterdir()
        # "~" sorts before the release itself, so that 1.2.3 replaces 1.2.3-rc.1.
        version = (unpacked / "zri/VERSION").read_text(encoding="utf-8").strip().replace("-", "~", 1)
        files = {f"{LIBRARY}/{p.relative_to(unpacked).as_posix()}": p.read_bytes()
                 for p in (unpacked / "zri").rglob("*") if p.is_file()}  # fmt: skip
        files |= {
            "usr/bin/zri": COMMAND.encode(),
            "usr/share/bash-completion/completions/zri": _completion(unpacked, "bash"),
            "usr/share/zsh/vendor-completions/_zri": _completion(unpacked, "zsh"),
            "usr/share/doc/zri/copyright": COPYRIGHT.format(license=(unpacked / "LICENSE").read_text("utf-8")).encode(),
        }
        size = sum(len(content) for content in files.values()) // 1024 + 1
        files["DEBIAN/control"] = CONTROL.format(version=version, size=size).encode()

        root = Path(directory) / "package"
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            path.chmod(0o755 if name.startswith("usr/bin/") else 0o644)
        for folder in (root, *(p for p in root.rglob("*") if p.is_dir())):
            folder.chmod(0o755)
        package = archive.parent / f"zri_{version}_all.deb"
        command: list[str | Path] = ["dpkg-deb", "--root-owner-group", "--build", root, package]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    return package


def _completion(unpacked: Path, shell: str) -> bytes:
    command = [sys.executable, "-B", "-m", "zri", "completion", shell]
    return subprocess.run(command, cwd=unpacked, check=True, capture_output=True).stdout


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(make(Path(sys.argv[1])))
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
