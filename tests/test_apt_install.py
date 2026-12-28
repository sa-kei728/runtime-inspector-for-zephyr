import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / ".github/actions/zephyr/apt_install.sh"

# apt-get that only writes down how it was called. While the sources name Azure, a download behaves as AZURE says.
APT_GET = """#!/bin/sh
echo "$*" >> "$LOG"
case "$*" in *--no-download*) exit 0 ;; esac
grep -q azure.archive "$ZRI_APT_ETC/apt-mirrors.txt" || exit 0
case "$AZURE" in
  slow) sleep 60 ;;
  broken) exit 100 ;;
esac
"""


@unittest.skipUnless(sys.platform == "linux", "the script runs only on the Ubuntu runners")
class AptInstallTest(unittest.TestCase):
    def install(self, azure):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for name, content in (("apt-get", APT_GET), ("sudo", '#!/bin/sh\nexec "$@"\n')):
                (folder / name).write_text(content)
                (folder / name).chmod(0o755)
            mirrors = folder / "apt-mirrors.txt"
            mirrors.write_text("http://azure.archive.ubuntu.com/ubuntu/\tpriority:1\n")
            sources = folder / "ubuntu.sources"
            sources.write_text("URIs: http://azure.archive.ubuntu.com/ubuntu/\n")
            env = dict(os.environ, PATH=f"{folder}{os.pathsep}{os.environ['PATH']}", LOG=str(folder / "log"),
                       AZURE=azure, ZRI_APT_ETC=str(folder), ZRI_APT_LIMIT="2")
            subprocess.run(["bash", str(SCRIPT), "gperf", "ninja-build"], env=env, check=True,
                           capture_output=True, timeout=30)
            calls = [line.split()[0] + (" --download-only" if "--download-only" in line else "")
                     for line in (folder / "log").read_text().splitlines()]
            return calls, mirrors.read_text() + sources.read_text()

    def test_keeps_a_server_that_is_fast_enough(self):
        calls, sources = self.install("fast")
        self.assertEqual(calls, ["update", "install --download-only", "install"])
        self.assertIn("azure.archive.ubuntu.com", sources)

    def test_changes_the_server_when_it_is_slow_or_fails(self):
        for azure in ("slow", "broken"):
            with self.subTest(azure):
                calls, sources = self.install(azure)
                self.assertEqual(calls[-3:], ["update", "install --download-only", "install"])
                self.assertNotIn("azure", sources)
                self.assertEqual(sources.count("http://archive.ubuntu.com/ubuntu/"), 2)


if __name__ == "__main__":
    unittest.main()
