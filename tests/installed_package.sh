# Installs, uses, and removes /zri.deb. Only for a system that is thrown away: tests/test_f17_package.py runs it in Docker.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
apt() { apt-get -qq -o Dpkg::Use-Pty=0 "$@"; }

echo "F17-1: one package brings everything, and works in any folder"
cp /zri.deb /tmp/zri.deb
# The server of the packages gives no usable list while it is being updated. Any: a list that is missing is an error too.
for pause in 10 30 60 0; do
  apt -o APT::Update::Error-Mode=any update && break
  test "$pause" != 0
  sleep "$pause"
done
apt install -y --no-install-recommends /tmp/zri.deb
cd /tmp
zri compare /repository/tests/saved/boot-v0.1.0.json /repository/tests/saved/boot-v0.1.0.json
zri serve --http-port 8243 > serve.log 2>&1 &
serve=$!
python3 - << 'PYTHON'
import time, urllib.request
for _ in range(100):
    try:
        page = urllib.request.urlopen("http://127.0.0.1:8243/", timeout=5).read().decode()
        break
    except OSError:
        time.sleep(0.1)
assert '<div id="root">' in page, page
PYTHON
kill $serve # not -INT, which a program in the background of a script ignores
wait $serve || true

echo "F17-3: other modules in the folder and a virtual environment do not matter"
mkdir -p other/zri
echo 'raise SystemExit("the wrong module")' | tee other/zri/__init__.py other/zri/__main__.py other/json.py other/argparse.py > /dev/null
(cd other && PYTHONPATH=$PWD zri --help > /dev/null)
apt install -y --no-install-recommends python3-venv zsh bash-completion > /dev/null
python3 -m venv --without-pip venv
(. venv/bin/activate && zri --help > /dev/null)

echo "F17-1: the tests of the Host, with this Python and the installed files"
export ZRI_HOST_DIR=/usr/share/zri
cd /repository
ls tests | grep '^test_f.*_host[.]py$' |
  xargs -P 4 -I{} sh -c 'python3 -m unittest discover tests -p {} > /tmp/{}.log 2>&1 || { cat /tmp/{}.log; exit 1; }'
cd /tmp

echo "F17-5: the version"
test "$(zri --version)" = "zri $(dpkg-query -W -f '${Version}' zri | sed 's/~/-/')"

echo "F17-6: completion without any setup by the user"
PYTHONPATH=/repository/tests python3 - << 'PYTHON'
from shell_completion import CASES, complete
def bare(lines):
    return [[argument.rstrip("/") for argument in line] for line in lines]
for shell, setup in (("bash", ". /usr/share/bash-completion/bash_completion"), ("zsh", "autoload -Uz compinit; compinit -D")):
    got = bare(complete(shell, setup))
    assert got == bare(CASES.values()), (shell, got)
PYTHON

echo "F17-4: nothing stays but the history of the user"
apt remove -y zri > /dev/null
left=$(find / -xdev -name '*zri*' -not -path '/proc/*' -not -path '/tmp/*' -not -path '/zri.deb')
test "$left" = "$HOME/.local/share/zri"
echo "everything has passed with $(. /etc/os-release && echo "$PRETTY_NAME"), $(python3 --version)"
