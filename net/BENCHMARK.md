# Linux loopback measurements

Server CPU microseconds per request, lowest to highest over all rounds. Lower is better. Blood
0.0.25, Linux 6.12, 4 shared cores: one reactor on core 0 and wrk on cores 1 to 3. Rounds are
interleaved and last two seconds each: six for the first two servers at 64 connections, three for
the others, and two at 1000. Every request has a
different `X-Request-Id`, and every server returns the same 13-byte text.

| Server | 64, plain | 64, 16 pipelined | 1000, plain | 1000, 16 pipelined |
| --- | --- | --- | --- | --- |
| **moskito.net** | **3.7–5.8** | 0.48–0.67 | 6.6–8.0 | 0.87–0.88 |
| Blood `http.serve` | 4.9–5.8 | 0.49–0.57 | 7.6–8.6 | 0.76–1.16 |
| Rust `may_minihttp` | 5.2–6.2 | 0.46–0.55 | 9.9–11.8 | 0.73–1.01 |
| Rust io_uring probe | 3.6–3.8 | 0.65–0.69 | 5.2–5.7 | 1.00–1.23 |

- At 64 connections the median plain request costs 4.0 µs, against 5.3 for Blood and 5.5 for may.
- At 1000 connections the ranges are close, but the slowest 1% of requests took 16 to 28 ms, against
  47 to 811 ms for Blood.
- Pipelined, it is level with Blood or slightly behind.
- The probe is not a real server: it has no limits, timeouts or live Date. Its generic parser is why
  it loses when pipelined.

Runs on a shared machine vary a lot. Send varying requests when benchmarking: a server can skip parsing
identical ones, as an earlier version of this one did, and real clients would see none of that gain.

Separate kernel tracepoint counts on the reactor thread at 64 showed
15,131 syscall entries (15,001 io_uring_enter) for 576,980 plain requests
and 17,226 (17,070 io_uring_enter) for 7,433,200 pipelined requests.
That is 0.0262 and 0.00232 syscalls per request, excluding signal supervision.

## Ring choice

In disposable probes at 64, std.sys.Uring took 3.99–4.09 µs plain and
0.315–0.328 µs pipelined versus 3.95–4.24 and 0.281–0.375 for a raw C ring
with multishot accept and 4096 × 2 KiB buffers. At 1000, follow-up plain runs
were 5.08–5.96 versus 5.56–6.14, pipelined 0.363–0.487 versus 0.317–0.431.
The C probe sent from static storage and the Blood probe built its output.
These are transport experiments with minimal parsing. They do not establish
a 5% equivalence bound. Kept Blood's owned sends and cancellation machinery
to avoid native code and FFI grants. Its single-shot accept and fixed receive
pool remain limitations, particularly at high concurrency.
