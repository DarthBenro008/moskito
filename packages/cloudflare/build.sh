#!/bin/sh
# Run from the worker folder: compiles its `worker` package to dist/worker.wasm.
set -eu
find_tool() { for v in -23 -21 -20 -19 ""; do command -v "$1$v" && return; done; echo "$1"; }
export BLOOD_CC="${BLOOD_CC:-$(find_tool clang)}" BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(find_tool wasm-ld)}"
mkdir -p dist
blood build worker.moskito_root --emit cdylib --target wasm32-unknown-unknown --opt z --lto full -o "$PWD/dist/worker.wasm"
echo "dist/worker.wasm: $(wc -c <dist/worker.wasm) bytes, $(gzip -9 -c dist/worker.wasm | wc -c) compressed"
