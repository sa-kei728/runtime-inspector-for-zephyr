"""F17-1 to F17-6: the command zri, its completion, and the package for Debian and Ubuntu.

ZRI_DEB names a package to install in fresh systems. This needs Docker, and changes nothing on the computer itself.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import finish, start_zri
from shell_completion import CASES, complete

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from make_deb import make  # noqa: E402
from make_release import pack  # noqa: E402

SYSTEMS = ("ubuntu:24.04", "ubuntu:26.04", "debian:13")
PACKAGE = os.environ.get("ZRI_DEB")
# Seconds for the script in a fresh system. It takes about 2 minutes, of which 1 or so is for the packages. A slow
# server of the packages can make that 10 minutes. The job of GitHub Actions ends after 30 minutes or more.
LIMIT = 900


def release(folder, version):
    """Pack the Host with a page that stands in for the built dashboard."""
    shutil.copytree(ROOT / "host", folder / "host", ignore=shutil.ignore_patterns("web", "__pycache__"))
    shutil.copy(ROOT / "LICENSE", folder)
    (folder / "host/zri/web").mkdir()
    for name in ("index.html", "licenses.md"):
        (folder / "host/zri/web" / name).write_text(name)
    return pack(folder, version, folder)


def report(code, output):
    """What to show of a script that failed: when each step started, and the end of the output."""
    lines = output.splitlines()
    steps = [line for line in lines if line.startswith("== ")]
    if code == 124:  # timeout ended it
        steps.append(f"== {LIMIT}s cut off, in the last step above")
    return "\n".join([*steps, "-- the end of the output:", output[-5000:]])


class CommandTest(unittest.TestCase):
    def test_f17_5_a_clone_says_that_it_is_not_a_release(self):
        if "ZRI_HOST_DIR" in os.environ:
            self.skipTest("this is a release")
        self.assertEqual(finish(start_zri("--version")), (0, "zri (not a release)\n", ""))

    def test_f17_6_completion(self):
        for shell, setup in (("bash", ""), ("zsh", "autoload -Uz compinit; compinit -D")):
            with self.subTest(shell):
                if sys.platform == "win32" or not shutil.which(shell):
                    self.skipTest(f"no {shell} with a terminal here")
                code, script, errors = finish(start_zri("completion", shell))
                self.assertEqual((code, errors), (0, ""))
                expected = [[argument.rstrip("/") for argument in arguments] for arguments in CASES.values()]
                got = complete(shell, f"{setup}\n{script}")
                self.assertEqual([[argument.rstrip("/") for argument in line] for line in got], expected)


@unittest.skipUnless(shutil.which("dpkg-deb"), "needs dpkg-deb")
class PackageTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.archive = release(self.folder, "v1.2.3-rc.1")
        self.package = make(self.archive)
        self.root = self.folder / "installed"
        subprocess.run(["dpkg-deb", "-x", self.package, self.root], check=True)

    def test_f17_2_the_package_has_the_files_of_the_archive(self):
        with zipfile.ZipFile(self.archive) as archive:
            packed = {name.partition("/")[2]: archive.read(name) for name in archive.namelist()}
        license = packed.pop("LICENSE").decode()
        library = self.root / "usr/share/zri"
        installed = {p.relative_to(library).as_posix(): p.read_bytes() for p in library.rglob("*") if p.is_file()}
        self.assertEqual(installed, packed)
        self.assertIn(license, (self.root / "usr/share/doc/zri/copyright").read_text("utf-8"))

    def test_f17_1_apt_knows_the_python_that_it_needs(self):
        fields = subprocess.run(["dpkg-deb", "-f", self.package, "Version", "Architecture", "Depends"],
                                check=True, capture_output=True, text=True).stdout  # fmt: skip
        self.assertEqual(fields, "Version: 1.2.3~rc.1\nArchitecture: all\nDepends: python3 (>= 3.12)\n")
        self.assertEqual(self.package.name, "zri_1.2.3~rc.1_all.deb")

    def test_the_description_does_not_ask_for_firmware_of_the_same_version(self):
        """Firmware of an older release still works, as long as its protocol is the same (issue #138)."""
        text = subprocess.run(["dpkg-deb", "-f", self.package, "Description"],
                              check=True, capture_output=True, text=True).stdout  # fmt: skip
        self.assertNotIn("same version", " ".join(text.split()))
        self.assertIn("The notes of each release say whether you have to build it again.", " ".join(text.split()))

    def test_f17_1_a_prerelease_is_older_than_its_release(self):
        subprocess.run(["dpkg", "--compare-versions", "1.2.3~rc.1", "lt", "1.2.3"], check=True)

    def test_f17_4_everybody_can_read_the_files_and_only_root_can_change_them(self):
        listed = subprocess.run(["dpkg-deb", "-c", self.package], check=True, capture_output=True, text=True).stdout
        for line in listed.splitlines():
            mode, owner, *_, name = line.split()
            with self.subTest(name):
                self.assertEqual(owner, "root/root")
                file = "-rwxr-xr-x" if name == "./usr/bin/zri" else "-rw-r--r--"
                self.assertEqual(mode, "drwxr-xr-x" if name.endswith("/") else file)


@unittest.skipUnless(sys.platform == "linux", "the script runs only on Debian and Ubuntu")
class CutOffTest(unittest.TestCase):
    def test_the_output_tells_which_step_took_the_time(self):
        """A server of the packages that does not answer in time, with much output after the start of the step."""
        with tempfile.TemporaryDirectory() as folder:
            # Nothing is copied or installed here: the script stops in the first installation.
            fakes = {"cp": "exit 0", "apt-get": 'case "$*" in *--download-only*) seq 10000; sleep 60 ;; esac'}
            for name, body in fakes.items():
                Path(folder, name).write_text(f"#!/bin/sh\n{body}\n")
                Path(folder, name).chmod(0o755)
            env = dict(os.environ, PATH=f"{folder}{os.pathsep}{os.environ['PATH']}")
            done = subprocess.run(["timeout", "2", "bash", str(ROOT / "tests/installed_package.sh")], env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)  # fmt: skip
        shown = report(done.returncode, done.stdout)
        self.assertEqual(done.returncode, 124, shown)
        self.assertRegex(shown, r"== \d+s apt-get update\n== \d+s download what zri needs\n== 900s cut off")


@unittest.skipUnless(PACKAGE, "ZRI_DEB names no package")
class InstalledTest(unittest.TestCase):
    def test_f17_1_to_f17_6_in_fresh_systems(self):
        """tests/installed_package.sh runs there, and names F17-1, F17-3, F17-4, F17-5, and F17-6."""

        def run(system):
            command = ["docker", "run", "--rm", "-v", f"{Path(PACKAGE).resolve()}:/zri.deb:ro",
                       "-v", f"{ROOT}:/repository:ro", system,
                       "timeout", str(LIMIT), "bash", "/repository/tests/installed_package.sh"]  # fmt: skip
            return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        with ThreadPoolExecutor() as pool:
            for system, done in zip(SYSTEMS, pool.map(run, SYSTEMS)):
                with self.subTest(system):
                    self.assertEqual(done.returncode, 0, report(done.returncode, done.stdout))
                    self.assertIn("everything has passed", done.stdout)
                    print(system, done.stdout.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
