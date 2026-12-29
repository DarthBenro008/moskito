# Moskito Benchmarks

Comprehensive HTTP server benchmarks comparing Moskito's native engine (`io_uring` on Linux, `kqueue` on macOS) against Blood's built-in `http.serve`, Rust Axum, Bun, Go Fiber (`fasthttp`), Go `net/http`, Fastify, and Express.

<img src="../assets/benchmarks.svg" width="100%" alt="Moskito HTTP engine benchmarks on Linux io_uring and macOS kqueue">

## Methodology

- **Workload:** One typed JSON endpoint, `GET /posts/{id}`, parsing an `i64` path parameter and serializing `{"id":N,"title":"Hello from the benchmark","published":true}`.
- **No request caching:** Every request uses a different `X-Request-Id` header and rotates through 100,000 post IDs ([`bench/requests.lua`](../bench/requests.lua)), so no server can short-circuit repeated requests.
- **Fair single-core cap:** On Linux, each server runs pinned to CPU 0 (`taskset -c 0`) while `wrk -t2` runs on CPUs 1–2. Go servers run with `GOMAXPROCS=1`; Rust Axum runs on `tokio::runtime` `current_thread`.
- **Interleaved rounds:** Five interleaved 2-second rounds per server after a 1-second warmup (`ROUNDS=5 bench/run.sh`). All tables report medians; zero HTTP or socket errors occurred in the Linux shootout.
- **What this measures (and doesn't):** Logging and databases are disabled everywhere to isolate HTTP parsing, routing, serialization, and socket I/O. In a real application, database queries dominate latency — which is why `moskito.serve` defaults to `workers: 16` so blocking queries never stall unrelated clients. Pass `.{ workers: 0 }` only when handlers never block.

---

## 1. Linux (`io_uring`, AMD EPYC 9355P, Linux 6.12)

Blood `0.0.25`, Rust `1.100.1` (`axum 0.8`), Go `1.24.4` (`fiber v2.52.6` / `fasthttp v1.51.0` and `net/http`), Bun `1.4.5`, Node `26.15.0` (`fastify 5`, `express 5`).

| Server | Req/s (64 conns) | Req/s (1,000 conns) | Slowest 1% (1,000) | CPU/req (64) |
| --- | ---: | ---: | ---: | ---: |
| **Moskito (`workers: 0`, `io_uring`)** | **263,062** | **201,491** | **9.9 ms** | **3.7 µs** |
| Blood `http.serve` | 216,680 | 170,921 | 11.4 ms | 4.6 µs |
| Rust axum 0.8 | 153,316 | 95,107 | 13.1 ms | 6.5 µs |
| Bun 1.4 | 139,714 | 120,658 | 13.8 ms | 7.1 µs |
| Go Fiber (`fasthttp`) | 127,118 | 83,984 | 17.6 ms | 7.7 µs |
| **Moskito (16 workers, default)** | **107,440** | **100,387** | **14.9 ms** | **9.3 µs** |
| Fastify 5 (Node 26) | 85,936 | 56,957 | 1,250.0 ms | 11.7 µs |
| Go 1.24 `net/http` | 83,043 | 47,176 | 31.2 ms | 12.1 µs |
| Express 5 (Node 26) | 40,016 | 29,417 | 1,100.0 ms | 24.8 µs |

At 64 / 1,000 connections, inline Moskito delivers:
- **+21% / +18%** over Blood's built-in `http.serve`
- **+72% / +112%** over Rust Axum 0.8
- **+88% / +67%** over Bun 1.4
- **2.07× / 2.40×** Go Fiber (`fasthttp`)
- **3.17× / 4.27×** Go `net/http`

Even in its safe-by-default **16-worker** configuration, Moskito outpaces Rust Axum, Go Fiber, Go `net/http`, Fastify, and Express at 1,000 concurrent connections (`100,387 req/s`, `14.9 ms` p99).

### Hardware performance counters (`perf_event_open`)

Shared VMs exhibit run-to-run throughput jitter; hardware instruction counts vary by ~1% and are the steadiest indicator of engine efficiency. Medians of five runs per configuration:

| Server | Conns | Total cycles/req | Total inst/req | User cycles/req | User inst/req |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Moskito (`io_uring`)** | 64 | **15,925** | **23,843** | **2,625** | **6,387** |
| Blood `http.serve` | 64 | 20,280 | 26,673 | 4,348 | 8,502 |
| Rust axum 0.8 | 64 | 25,066 | 30,577 | 7,235 | 12,880 |
| Bun 1.4 | 64 | 29,219 | 30,449 | 11,039 | 13,209 |
| Go Fiber (`fasthttp`) | 64 | 30,981 | 33,929 | 9,630 | 14,901 |
| Go 1.24 `net/http` | 64 | 52,384 | 64,096 | 28,257 | 44,871 |
| **Moskito (`io_uring`)** | 1,000 | **20,550** | **26,180** | **2,612** | **6,795** |
| Blood `http.serve` | 1,000 | 25,274 | 27,636 | 4,201 | 8,196 |
| Bun 1.4 | 1,000 | 40,404 | 30,944 | 12,835 | 13,133 |
| Rust axum 0.8 | 1,000 | 45,962 | 31,325 | 15,166 | 12,977 |
| Go Fiber (`fasthttp`) | 1,000 | 51,334 | 35,016 | 19,035 | 15,215 |
| Go 1.24 `net/http` | 1,000 | 84,492 | 71,411 | 46,297 | 51,251 |

Moskito executes **25% fewer user instructions** than Blood `http.serve`, **50% fewer** than Rust Axum, **57% fewer** than Go Fiber, and **86% fewer** than Go `net/http`.

---

## 2. macOS (`kqueue`, Apple M5 Pro)

Five interleaved 2-second rounds on loopback (`wrk -t2`), running alongside desktop workloads. Blood `0.0.25`, arm64.

| Server | Req/s (64 conns) | Req/s (1,000 conns) | Slowest 1% (1,000) | CPU/req (64) |
| --- | ---: | ---: | ---: | ---: |
| **Moskito (`workers: 0`, `kqueue`)** | **195,417** | **178,820** | **7.4 ms** | **4.7 µs** |
| Blood `http.serve` | 191,173 | 168,846 | 8.0 ms | 4.8 µs |
| Rust axum 0.8 | 165,024 | 137,964 | 10.2 ms | 5.6 µs |
| Bun 1.4 | 161,453 | 142,161 | 9.6 ms | 5.8 µs |
| Go Fiber (`fasthttp`) | 161,212 | 135,434 | 9.6 ms | 5.7 µs |
| **Moskito (16 workers, default)** | **129,589** | **110,103** | **17.1 ms** | **16.2 µs** |
| Go `net/http` (`GOMAXPROCS=1`) | 114,512 | 93,813 | 15.7 ms | 8.1 µs |
| Fastify 5 (Node 26) | 99,667 | 66,179 | 1,050.0 ms | 9.5 µs |
| Express 5 (Node 26) | 67,017 | 58,476 | 1,040.0 ms | 14.4 µs |

In quiet P-core rounds, Moskito `kqueue` reached **231,575 req/s** (`4.17 µs` CPU) at 64 connections and **216,439 req/s** (`5.52 ms` p99) at 1,000 connections.

---

## 3. Why Linux uses `io_uring` (vs `epoll`)

Moskito ships one backend per OS: **`io_uring`** on Linux, **`kqueue`** on macOS, and **`WSAPoll`** on Windows. Before removing `epoll` on Linux, we benchmarked both backends head-to-head across every workload (three interleaved rounds each):

| Workload | `io_uring` | `epoll` | Winner |
| --- | ---: | ---: | --- |
| Inline JSON, 64 conns | **254,908 req/s**, **0.54 ms** p99, **3.79 µs** | 200,656 req/s, 0.91 ms p99, 4.96 µs | **`io_uring` (+27%)** |
| Inline JSON, 1,000 conns | **176,222 req/s**, 10.7 ms p99, **5.21 µs** | 170,601 req/s, **8.7 ms** p99, 5.69 µs | **`io_uring` (+3%, -15% cycles)** |
| Inline JSON, 4,000 conns | **101,469 req/s**, 51.4 ms p99, **9.43 µs** | 99,932 req/s, **47.2 ms** p99, 9.58 µs | **`io_uring` (+1.5%)** |
| 16× pipelined, 64 / 1,000 conns | 1.05M / **988k req/s** | **1.09M** / 965k req/s | Level |
| **Default 16 workers, fast (64 conns)** | **118,672 req/s**, **9.84 µs CPU** | 101,987 req/s, 14.49 µs CPU | **`io_uring` (+16%, -32% CPU)** |
| **Default 16 workers, fast (1,000 conns)** | **101,558 req/s**, **10.9 ms** p99, **11.17 µs CPU** | 87,493 req/s, 19.9 ms p99, 16.93 µs CPU | **`io_uring` (+16%, -34% CPU)** |
| Default 16 workers, 5 ms wait (64 conns) | **3,098 req/s**, **43.1 µs CPU** | 3,091 req/s, 52.6 µs CPU | **`io_uring` (-18% CPU)** |
| 200 KB uploads (16 conns) | **36,367 req/s (7.27 GB/s)**, **27.1 µs CPU** | 31,120 req/s (6.22 GB/s), 32.0 µs CPU | **`io_uring` (+17%)** |
| Idle memory / connection (4,000 idle) | 282.6 B/conn (5.4 MiB base RSS) | 281.6 B/conn (**3.2 MiB** base RSS) | `epoll` (-2.2 MiB base) |
| Release binary size (`bench`) | **1,032,096 B** | 1,041,312 B | **`io_uring` (-9.2 KB)** |

`io_uring` won throughput and CPU efficiency on every workload — most notably **32–34% less CPU** in the default 16-worker mode and **+27% inline throughput** (the margin that puts Moskito comfortably ahead of Blood's `http.serve`). Because `if std.os.linux()` lets Blood dead-code-eliminate `poll.blood` on Linux, shipping `io_uring`-only also shrank the Linux binary by **23.5 KB** vs keeping both backends.

> **Container note:** Some restricted container seccomp profiles (such as older Docker defaults) block `io_uring_setup` with `EPERM`. Allow `io_uring_setup` / `io_uring_enter` / `io_uring_register` in your seccomp profile (Linux 5.15+).

---

## 4. Default 16-worker mode vs retired server

Comparing the new `moskito.serve` (`io_uring` + 16 workers) against the retired Blood `http.BoundServer` wrapper (server on CPUs 0–1, `wrk` on CPU 2, three rounds):

| Workload | Conns | New `moskito.serve` | Retired server |
| --- | ---: | ---: | ---: |
| Fast handler | 64 | **140,971 req/s**, 3.8 ms p99, **9.8 µs CPU** (44k inst) | 103,742 req/s, 2.4 ms p99, 12.6 µs CPU (86k inst) |
| Fast handler | 1,000 | **117,249 req/s**, **14.2 ms p99**, **10.2 µs CPU** (37k inst) | 94,483 req/s, 19.8 ms p99, 14.7 µs CPU (93k inst) |
| Sleeping 5 ms | 64 | 3,118 req/s, **21.4 ms p99**, **39.9 µs CPU** (64k inst) | 3,116 req/s, 21.8 ms p99, 67.9 µs CPU (86k inst) |
| Sleeping 5 ms | 1,000 | 2,968 req/s, 325.5 ms p99, **57.6 µs CPU** (73k inst) | 3,011 req/s, 323.4 ms p99, 67.2 µs CPU (88k inst) |

---

## 5. Binary sizes & Cloudflare Workers footprint

| Binary / Artifact | Linux (`x86_64`) | macOS (`arm64`) |
| --- | ---: | ---: |
| `bench` (Moskito + Blood `http.serve`) | **1,032,096 B** | **914 KB** |
| `bench` (Moskito engine only) | — | **786,104 B** |
| Rust axum 0.8 | 1,089,008 B | 955 KB |
| Go 1.24 `net/http` | 8,495,965 B | 7.8 MB |
| Go Fiber (`fasthttp`) | 9,731,010 B | 9.0 MB |
| `examples/posts` (full SQLite + PostgreSQL CRUD app) | 7,902,952 B | 7,137,688 B |
| Cloudflare Worker (`moskito new --db sqlite` + CRUD, `wasm32`) | **353,448 B raw / 146,671 B gzipped** | (universal Wasm) |

---

## 6. How to reproduce

Requirements: `blood` (`0.0.25`), `wrk`, `cargo`, `node`, `bun`, and `go` (`1.22+`).

```sh
bench/run.sh build
ROUNDS=5 bench/run.sh
```

Low-level raw engine microbenchmarks (pipelining, 10,000 idle connections, SIMD head scanning, and buffer pool tuning) are kept in [`packages/moskito/BENCHMARK.md`](../packages/moskito/BENCHMARK.md).
