#!/usr/bin/env bash
# Build the optional native accelerator (if a C compiler is available) and
# run the full proofing test suite.  Pure-Python fallback keeps everything
# working when the build step is skipped or fails.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

if command -v gcc >/dev/null 2>&1; then
    ./build_native.sh || echo "native build failed; using pure-Python fallback"
else
    echo "gcc not found; using pure-Python fallback"
fi

python3 -I -m unittest discover -s tests -t . -v
