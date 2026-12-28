#!/bin/sh
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
pid=
trap '[ -z "$pid" ] || kill "$pid" 2>/dev/null || :; rm -rf "$dir"' EXIT
blood build hello.main --dev -o "$dir/hello"
"$dir/hello" & pid=$!
check() { # path status text
    status=$(curl -sS --retry 5 --retry-connrefused -o "$dir/body" -w '%{http_code}' "http://127.0.0.1:8080$1")
    kill -0 "$pid"
    echo "$1 $status $(cat "$dir/body")"
    [ "$status" = "$2" ] && grep -q "$3" "$dir/body"
}
check /hello/42 200 'Hello, 42!'
check /hello/abc 400 'must be u64'
check /missing 404 'Not Found'
