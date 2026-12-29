#!/bin/sh
# Run from the worker folder: compiles its `worker` package to dist/worker.wasm.
set -eu
find_tool() {
    for d in "" /opt/homebrew/opt/llvm/bin/ /usr/local/opt/llvm/bin/; do
        for v in -23 -22 -21 -20 -19 ""; do
            command -v "$d$1$v" && return
        done
    done
    echo "$1"
}
export BLOOD_CC="${BLOOD_CC:-$(find_tool clang)}" BLOOD_WASM_LD="${BLOOD_WASM_LD:-$(find_tool wasm-ld)}"
mkdir -p dist
blood build worker.moskito_root --emit cdylib --target wasm32-unknown-unknown --opt z --lto full -o "$PWD/dist/worker.wasm"
echo "dist/worker.wasm: $(wc -c <dist/worker.wasm) bytes, $(gzip -9 -c dist/worker.wasm | wc -c) compressed"
