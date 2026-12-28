#!/usr/bin/env bash
# Package a source release that can be installed directly after extraction.
set -euo pipefail

project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
release=voltpulse-1.0.0-linux
destination="$project/dist"
mkdir -p -- "$destination"
archive=$(mktemp -- "$destination/.$release.XXXXXX")
trap 'rm -f -- "$archive"' EXIT

tar -czf "$archive" -C "$project" \
  --exclude=__pycache__ --exclude='*.pyc' --exclude='*.pyo' \
  --transform="s,^,$release/,r" \
  voltpulse assets scripts/install.sh scripts/uninstall.sh voltpulse-app README.md README.zh-CN.md LICENSE
chmod 644 "$archive"
mv -f -- "$archive" "$destination/$release.tar.gz"
printf '%s\n' "$destination/$release.tar.gz"
