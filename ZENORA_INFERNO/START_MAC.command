#!/bin/sh
cd "$(dirname "$0")" || exit 1
for p in python3.13 python3.12 python3.14 python3; do
  if command -v "$p" >/dev/null 2>&1; then exec "$p" start.py "$@"; fi
done
echo "Python is not installed. Get Python 3.13 from https://www.python.org/downloads/ and open this file again."
