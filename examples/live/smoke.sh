#!/bin/sh
# Live check: subscribers receive messages, and one that leaves or stops reading is dropped.
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
pid= one= two= slow=
trap 'kill $one $two $slow $pid 2>/dev/null || :; rm -rf "$dir"' EXIT
blood build live.main --dev -o "$dir/live"
export PORT="${PORT:-8080}"
"$dir/live" & pid=$!
base="http://127.0.0.1:$PORT"
wait_for() { # file text
    for _ in $(seq 100); do grep -q "$2" "$1" 2>/dev/null && return; sleep 0.05; done
    echo "no '$2' in $1"; return 1
}
publish() { curl -sS --max-time 3 -d "{\"text\":\"$1\"}" "$base/messages"; }
curl -sS --retry 5 --retry-connrefused -o /dev/null "$base/"
kill -0 "$pid"
curl -sN "$base/events" > "$dir/one" & one=$!
curl -sN "$base/events" > "$dir/two" & two=$!
wait_for "$dir/one" connected
wait_for "$dir/two" connected
[ "$(publish first)" = '{"subscribers":2}' ]
wait_for "$dir/one" 'data: first'
wait_for "$dir/two" 'data: first'
kill "$two"; wait "$two" 2>/dev/null || :; two=
publish second; echo
wait_for "$dir/one" 'data: second'
# The hub drops the one that left as soon as a write to it fails.
publish third; echo
wait_for "$dir/one" 'data: third'
for _ in $(seq 50); do left=$(publish last); [ "$left" != '{"subscribers":1}' ] || break; sleep 0.1; done
echo "$left"; [ "$left" = '{"subscribers":1}' ]
# One that reads 1 KB a second fills its buffers, and is dropped without delaying the other.
curl -sN --limit-rate 1k "$base/events" > "$dir/slow" & slow=$!
wait_for "$dir/slow" connected
filler=$(head -c 60000 /dev/zero | tr '\0' x)
for i in $(seq 500); do left=$(publish "$filler"); [ "$left" != '{"subscribers":1}' ] || break; done
echo "slow client dropped after $i messages"; [ "$left" = '{"subscribers":1}' ]
publish end; echo
wait_for "$dir/one" 'data: end'
kill "$pid"; wait "$pid" # a clean shutdown exits 0
