#!/usr/bin/env bash
# Installs Ubuntu packages, and starts again when the download hangs. On 30 Dec 2026 one of the free computers hung here
# for 49 minutes and the whole video was lost.   Use: bash tools/install.sh ffmpeg fonts-liberation
quick="-o Acquire::Retries=3 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 -o DPkg::Lock::Timeout=60"
for try in 1 2 3 4 5; do
  if sudo timeout -k 10 120 apt-get $quick update &&
     sudo env DEBIAN_FRONTEND=noninteractive timeout -k 10 240 apt-get $quick install -y --no-install-recommends "$@"; then
    exit 0
  fi
  echo "Installing hung or failed, try $try"
  sudo dpkg --configure -a
  sleep $((try * 10))
done
exit 1
