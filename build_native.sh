#!/usr/bin/env bash
# Compile the native bidi accelerator as a plain shared library (no Python
# headers needed); the Python side loads it through ctypes.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="$HERE/bidiproof/_native"
OUT="$OUT_DIR/libbidinative.so"

gcc -O3 -fPIC -shared "$OUT_DIR/bidi_native.c" -o "$OUT"

echo "built $OUT"
