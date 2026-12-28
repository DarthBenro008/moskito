#!/bin/bash
# Compares servers on one JSON route: each alone on core 0, wrk on cores 1 and 2. ROUNDS=5 made the README's table.
# Needs wrk, cargo, node and bun. Usage: bench/run.sh [build], then bench/run.sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" = build ]; then
    npm install --silent --no-audit --no-fund
    cargo build --release --quiet --manifest-path axum/Cargo.toml
    blood build bench.main --release -o dist/bench
    exit
fi
ulimit -n 20000
rounds=${ROUNDS:-3} seconds=${SECONDS_EACH:-2} port=9200 out=$(mktemp) pid=
trap '[ -z "$pid" ] || kill "$pid" 2>/dev/null || :' EXIT
measure() { # name command..
    name=$1; shift; port=$((port + 1))
    taskset -c 0 "$@" "$port" >/dev/null 2>&1 & pid=$!
    until curl -sf "http://127.0.0.1:$port/posts/7" | grep -q '"id":7,"title":"Hello from the benchmark","published":true'; do sleep 0.05; done
    taskset -c 1,2 wrk -t2 -c64 -d1s -s requests.lua "http://127.0.0.1:$port" >/dev/null
    for c in 64 1000; do
        before=$(awk '{print $14 + $15}' "/proc/$pid/stat")
        result=$(taskset -c 1,2 wrk -t2 -c$c -d"${seconds}s" --latency -s requests.lua "http://127.0.0.1:$port")
        after=$(awk '{print $14 + $15}' "/proc/$pid/stat")
        echo "$result" | awk -v name="$name" -v c=$c -v ticks=$((after - before)) '
            / 99%/ { p = $2; ms = p + 0; if (p ~ /us$/) ms /= 1000; else if (p !~ /ms$/) ms *= 1000 }
            /requests in/ { n = $1 } /Requests\/sec/ { rps = $2 } /Non-2xx|Socket errors/ { bad = $0 }
            END { print name "|" c "|" rps "|" ms "|" ticks * 10000 / n "|" bad }' | tee -a "$out" >&2
    done
    kill "$pid"; wait "$pid" 2>/dev/null || :; pid=
}
for _ in $(seq "$rounds"); do
    measure "Moskito, io_uring engine" dist/bench net
    measure "Rust axum" axum/target/release/bench-axum
    measure "Moskito, default server" dist/bench serve
    measure "Bun" bun servers.mjs bun
    measure "Fastify (Node)" node servers.mjs fastify
    measure "Express (Node)" node servers.mjs express
done
python3 -I - "$out" <<'PY'
import statistics, sys
rows = {}
for line in open(sys.argv[1]):
    name, c, rps, p99, cpu, bad = line.rstrip('\n').split('|')
    rows.setdefault(name, {}).setdefault(int(c), []).append((float(rps), float(p99), float(cpu)))
    if bad: print(name, c, bad)
print('| | Requests/s, 64 connections | 1000 connections | Slowest 1%, 1000 connections | CPU per request |\n| --- | ---: | ---: | ---: | ---: |')
mid = lambda name, c, i: statistics.median(r[i] for r in rows[name][c])
for name in sorted(rows, key=lambda n: -mid(n, 64, 0)):
    print(f'| {name} | {mid(name, 64, 0):,.0f} | {mid(name, 1000, 0):,.0f} | {mid(name, 1000, 1):.0f} ms | {mid(name, 64, 2):.1f} µs |')
PY
