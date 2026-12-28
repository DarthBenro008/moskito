#!/bin/sh
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
blood build -o "$dir/router"
"$dir/router" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; rm -rf "$dir"' EXIT
base=http://127.0.0.1:8080
check_response() {
    status=$(curl -sS --retry 3 --retry-connrefused -o "$dir/body" -w '%{http_code}' "$base$1")
    kill -0 "$pid"
    echo "$1 $status $(cat "$dir/body")"
    test "$status" = "$2"
}
check_response /hello/42 200
grep -q 'Hello, 42!' "$dir/body"
check_response /hello/abc 404
grep -q "expected u64" "$dir/body"
check_response /missing 404
