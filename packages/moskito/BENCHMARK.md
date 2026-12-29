# Raw engine measurements (Linux loopback)

> For the full cross-framework comparison (Linux `io_uring`, macOS `kqueue`, Blood `http.serve`, Rust Axum, Bun, Go Fiber, Go `net/http`, Fastify, Express, hardware counters, `io_uring` vs `epoll`, and binary sizes), see [`web/content/docs/benchmarks.mdx`](../../web/content/docs/benchmarks.mdx).

Server CPU microseconds per request: the median of all rounds, then the lowest and highest. Lower is
better. Blood 0.0.25, Linux 6.12, a shared virtual machine with 4 cores: one I/O thread on core 0 and
wrk on the other three. Rounds are interleaved and last two seconds each: three at 64 and 1000
connections, two at 4000 and 10,000. Every request has a different `X-Request-Id`, and every server
returns the same 13-byte text. No request failed.

| Plain requests | 64 | 1000 | 4000 | 10,000 |
| --- | --- | --- | --- | --- |
| **moskito.net** | **4.1** (4.1–4.2) | **5.9** (4.9–8.3) | **9.7** (8.4–11.1) | **10.1** (9.2–11.0) |
| moskito.net before | 4.7 (4.0–4.8) | 6.5 (6.3–8.0) | 17.9 (16.5–19.3) | 32.6 (28.3–36.9) |
| Blood `http.serve` | 5.0 (4.9–6.2) | 7.9 (6.3–8.8) | 11.7 (11.3–12.0) | 11.6 (11.0–12.3) |
| Rust `may_minihttp` | 5.7 (5.7–5.8) | 10.0 (9.1–10.1) | 11.8 (11.6–11.9) | 14.7 (13.0–16.5) |
| Rust io_uring probe | 3.8 (3.6–4.4) | 6.8 (5.4–9.7) | 9.8 (8.2–11.4) | 10.1 (9.4–10.8) |

| 16 pipelined | 64 | 1000 | 4000 | 10,000 |
| --- | --- | --- | --- | --- |
| **moskito.net** | **0.40** (0.40–0.42) | **0.58** (0.47–0.72) | **0.77** (0.77–0.78) | **0.80** (0.69–0.90) |
| moskito.net before | 0.61 (0.58–0.74) | 0.87 (0.82–0.90) | 1.68 (1.45–1.90) | 2.81 (2.79–2.84) |
| Blood `http.serve` | 0.56 (0.51–0.62) | 0.79 (0.75–0.80) | 0.93 (0.86–1.00) | 1.01 (0.98–1.05) |
| Rust `may_minihttp` | 0.49 (0.46–0.49) | 0.77 (0.74–0.99) | 0.94 (0.94–0.94) | 1.25 (1.20–1.30) |
| Rust io_uring probe | 0.65 (0.63–0.66) | 1.29 (1.05–1.31) | 1.29 (1.27–1.30) | 1.47 (1.46–1.49) |

The slowest 1% of plain requests took at least this many milliseconds, in the best and the worst round:

| | 64 | 1000 | 4000 | 10,000 |
| --- | --- | --- | --- | --- |
| **moskito.net** | 1.9–42 | 9–19 | 45–62 | 119–139 |
| moskito.net before | 1.1–64 | 15–70 | 202–332 | 862–1100 |
| Blood `http.serve` | 1.3–25 | 13–291 | 55–63 | 115–134 |
| Rust `may_minihttp` | 1.6–6.4 | 15–16 | 64–79 | 345–518 |

- Where it does not win: the probe is faster for plain requests at 64 connections. In the slowest 1%,
  Blood is level at 4000 and 10,000, and at 64 no server is clearly best.
- The probe is not a real server: it has no limits, timeouts or live Date.
- The server core was busy all the time, so wrk was not the limit. wrk reports no useful latency for
  pipelined requests.
- Another job ran during some rounds at 64. The worst times there say more about the machine.
- Shared machines vary a lot. Instructions per request vary by about 1% and are the better guide:
  20.8k, 23.3k, 25.0k and 25.8k plain, against 22.7k, 31.6k, 97.1k and 209.3k before.

No fast path depends on requests being alike. Send varying requests when benchmarking: a server can
skip parsing identical ones, and real clients would see none of that gain.

## What was slow

Blood's ring shares 128 receive buffers between all connections. A receive that finds none fails, and
the old code asked again at once. With 1000 connections, half a second had 341,165 failed receives
and 67,193 successful ones. That was about a sixth of the kernel's work, and at 10,000 connections
most of it. Now such a connection waits in a line until all buffers are free again. The rest of the
gain is in our own code: a head is scanned once with SIMD instructions, and cleared buffers are
reused while they are still in the processor's cache.

A ring of our own, with 4096 buffers of 2 KiB, was tried in C. It gained 5 to 8% for plain requests at
1000 connections. At 4000 and 10,000 it lost, and pipelined requests cost up to 2.5 times as much. So
there is no native code.

## Typed services and workers

The same typed service, one thread, three rounds. The JSON reply has about 4 KB, and most of its cost
is the encoding, which all three share.

| | 64, text | 64, JSON | 1000, text | 1000, JSON |
| --- | --- | --- | --- | --- |
| **moskito.nethttp** | 4.7 (4.0–5.9) | 10.5 (10.3–12.8) | 5.6 (5.0–5.7) | 13.3 (12.4–14.7) |
| before the head was parsed only once | 4.6 (4.4–5.0) | 10.4 (9.8–13.1) | 6.0 (5.4–6.5) | 15.1 (13.8–22.0) |
| Blood `http.serve` | 4.8 (4.7–5.0) | 10.0 (10.0–12.0) | 6.1 (6.0–6.7) | 17.0 (15.3–18.8) |

At 64 connections the times are level. The instructions in our own code are not: 4.5k against 5.3k
before and 6.0k for Blood. At 1000 JSON connections Blood's slowest 1% took over 1.2 seconds,
against 20 ms.

The same service with 16 worker threads against the retired `http.BoundServer`-based server (server on CPUs 0–1, wrk on CPU 2, three rounds). The sleeping handler waits 5 ms, so 16 workers cap at 3,200 req/s:

| Workload | Connections | New `moskito.serve` | Retired server |
| --- | ---: | ---: | ---: |
| Fast handler | 64 | **140,971 req/s**, 3.8 ms p99, **9.8 µs CPU** (44k inst) | 103,742 req/s, 2.4 ms p99, 12.6 µs CPU (86k inst) |
| Fast handler | 1000 | **117,249 req/s**, **14.2 ms p99**, **10.2 µs CPU** (37k inst) | 94,483 req/s, 19.8 ms p99, 14.7 µs CPU (93k inst) |
| Sleeping 5 ms | 64 | 3,118 req/s, **21.4 ms p99**, **39.9 µs CPU** (64k inst) | 3,116 req/s, 21.8 ms p99, 67.9 µs CPU (86k inst) |
| Sleeping 5 ms | 1000 | 2,968 req/s, 325.5 ms p99, **57.6 µs CPU** (73k inst) | 3,011 req/s, 323.4 ms p99, 67.2 µs CPU (88k inst) |

With a quick handler, handing each request to a worker still costs roughly 2.5× more CPU than inline execution (`workers: 0`), so use `workers: 0` only when handlers never block. For blocking queries, the new engine uses ~40% less CPU and half the instructions of the retired server.

## Memory

Process memory for each of 10,000 idle connections that had each sent one request:

| moskito.net | before | io_uring probe | Blood `http.serve` | `may_minihttp` |
| --- | --- | --- | --- | --- |
| **0.5 KB** | 0.6 KB | 1.1 KB | 4.9 KB | 20.4 KB |

The kernel needs about 4 KB more for each end of a connection, whatever the server.

## Not measured

Windows (`WSAPoll`) cross-compiles cleanly and shares the same poll/shared-listener code path as macOS, but has not been benchmarked on Windows hardware yet. Multi-thread `io_uring` scaling (`io_threads > 1`) needs more dedicated server cores beside `wrk`.
