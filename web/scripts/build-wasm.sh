#!/usr/bin/env bash
# Build the C++ core as WebAssembly and copy it into web/src/wasm.
# Needs the Emscripten SDK on PATH (source emsdk_env.sh first).
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
core="$here/../core"
emcmake cmake -S "$core" -B "$core/build-wasm" -DCMAKE_BUILD_TYPE=Release
cmake --build "$core/build-wasm" -j
mkdir -p "$here/src/wasm"
cp "$core/build-wasm/deco_core.mjs" "$core/build-wasm/deco_core.wasm" "$here/src/wasm/"
echo "WebAssembly core copied to $here/src/wasm"
