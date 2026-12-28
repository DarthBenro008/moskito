#!/bin/sh
# Live check: a whole quote, then one with a failed source and one with a late source.
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
pid=
trap '[ -z "$pid" ] || kill "$pid" 2>/dev/null || :; rm -rf "$dir"' EXIT
blood build parallel.main --dev -o "$dir/parallel"
export PORT="${PORT:-8080}"
"$dir/parallel" & pid=$!
check() { # sku text
    body=$(curl -sS --retry 5 --retry-connrefused --max-time 3 "http://127.0.0.1:$PORT/quotes/$1")
    kill -0 "$pid"
    echo "$1 $body"
    case $body in *"$2"*) ;; *) return 1 ;; esac
}
check 2 '"price":200,"stock":3,"rating":5,"missing":[]'
check 7 '"missing":[{"source":"Stock","problem":"Failed"}]'
check 13 '"missing":[{"source":"Rating","problem":"Late"}]'
