#!/usr/bin/env bash
# Install packages of Ubuntu. When the server of the runner, azure.archive.ubuntu.com, is slow or fails, get them
# from archive.ubuntu.com instead. apt itself changes the server only after an error, not when it is slow.
# Usage: apt_install.sh PACKAGE...
set -euo pipefail

limit=${ZRI_APT_LIMIT:-300} # seconds. The downloads take about one minute when the server is fast.
apt_etc=${ZRI_APT_ETC:-/etc/apt}
# Only downloads, so that the limit never stops dpkg in the middle of an installation.
download='apt-get update && apt-get install --download-only --no-install-recommends -y "$@"'

if ! sudo timeout --kill-after=10 "$limit" sh -c "$download" sh "$@"; then
  echo "::warning::The download failed or took more than $limit s. Changing to archive.ubuntu.com."
  # For the rest of the job, also for what installs packages later.
  sudo find "$apt_etc" -type f \( -name apt-mirrors.txt -o -name '*.list' -o -name '*.sources' \) \
    -exec sed -i 's|//azure\.archive\.ubuntu\.com/|//archive.ubuntu.com/|g' {} +
  # No limit: there is no third server, and the job has its own.
  sudo sh -c "$download" sh "$@"
fi
sudo apt-get install --no-download --no-install-recommends -y "$@"
