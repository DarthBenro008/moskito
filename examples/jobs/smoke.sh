#!/bin/sh
# Live check: a full queue answers 503, and every accepted email is still sent after SIGTERM.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
dir=$(mktemp -d)
pid=
trap 'kill $pid 2>/dev/null || true; rm -rf "$dir"' EXIT
(cd "$here" && blood build jobs.main -o "$dir/jobs")
"$dir/jobs" 2> "$dir/out" & pid=$!
base=http://127.0.0.1:8080
curl -s --retry 20 --retry-delay 1 --retry-connrefused -o /dev/null "$base/"
[ "$(curl -s "$base/primes/100")" = '{"limit":100,"primes":25}' ]
codes=$(seq 300 | xargs -P 8 -I{} curl -s -o /dev/null -w '%{http_code}\n' -d '{"to":"user{}","subject":"Hi"}' "$base/emails")
kill "$pid"; wait "$pid" # a clean shutdown exits 0
accepted=$(echo "$codes" | grep -c 202)
echo "accepted $accepted, refused $(echo "$codes" | grep -c 503), sent $(sort -u "$dir/out" | wc -l)"
! echo "$codes" | grep -qv -e 202 -e 503
[ "$accepted" -lt 300 ] && [ "$(sort -u "$dir/out" | wc -l)" -eq "$accepted" ]
