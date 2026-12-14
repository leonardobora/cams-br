#!/usr/bin/env bash
# serve local do cams-br
set -euo pipefail
cd "$(dirname "$0")"
[ -f data/cameras.json ] || { echo "sem data/cameras.json — rode: python3 build.py"; exit 1; }
echo "http://127.0.0.1:${PORT:-8777}"
exec python3 -m http.server "${PORT:-8777}" --bind 127.0.0.1
