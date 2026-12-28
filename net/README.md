# moskito.net

Buffered HTTP/1.1 for Blood 0.0.25. Add
`Dep { name: "moskito.net", caps: [.Clock, .Net, .Process, .Scheduler] }`.
Run the [example](../examples/nethello/main.blood) with `blood run nethello.main`
and request `http://127.0.0.1:9204/`.

```blood
layer Hello: moskito.net.Handler {
    fn handle(_method: [u8], target: [u8], _head: [u8], _body: [u8]) -> moskito.net.Response {
        if std.bytes.eq(target, "/") { moskito.net.Response { body: .Text("Hello, World!") } }
        else { moskito.net.Response { status: 404 } }
    }
}

pub fn main() fails { std.sys.IoError } {
    provide { std.sys.Host, std.tasks.PoolTasks, Hello } {
        moskito.net.serve(std.sys.SocketAddr.localhost(9204), moskito.net.Options { threads: 2 })?
    }
}
```

The handler borrows the method, request target including query, complete original head,
and decoded body until it returns. Responses own their text or byte vector. Set
`content_type` and `headers` (a vector of `moskito.net.Header { name, value }`).
The writer controls Date, Connection, Content-Length and framing. Invalid fields
cause a closing 500.

## Scheduling and limits

Each reactor owns one listener and its connections. Multiple threads use SO_REUSEPORT
and divide the connection budget between listeners. A busy shard may reject a connection
even when another has space. The defaults in [Options](server.blood) are one thread,
4096 connections and 30 seconds idle. A request head must arrive within 10 seconds. A
body may take longer if it never pauses for 10 seconds, and a response if the client
never stops reading for 60 seconds. Timers are checked about every 50 ms. SIGINT and SIGTERM stop admission
and allow up to five seconds to drain. Code already executing in a handler cannot be
preempted. Choose a fixed port for multiple reactors.

A blocking handler stalls **every connection on its reactor**. For background work
use [moskito.work.run](../work/README.md) around `serve`, provide the queue sink
to the handler layer and use `try_send` with owned data. Return 202 on admission
or 503 when full. Waiting for a worker reply still blocks this reactor. For blocking
request/response services use [moskito.serve](../moskito/serve.blood).

[Limits](request.blood) defaults to 16 KiB for the head, 8 KiB for the target
and 1 MiB for the decoded body. Chunk metadata has a separate head-sized budget.
The parser accepts origin-form and OPTIONS *, HTTP/1.0 and HTTP/1.1. It discards
validated trailers and supports only chunked transfer coding. Bodies and individual
responses must fit in memory. The reactor batches replies up to a 64 KiB threshold,
then pauses dispatch and limits extra input while writing. An extreme read-ahead
burst racing a receive cancellation can close the connection.

## Typed apps

Add `moskito.nethttp` with caps `[.Clock, .Fs, .Net, .Process, .Random, .Scheduler]`
and keep the normal HTTP dependency and grants. For a generated service named
`Hello` use the following inside a function that propagates `std.sys.IoError` and
`http.RouteConflict`.

```blood
provide { std.sys.Host, std.tasks.PoolTasks, Hello.Live, Hello.Http.App } {
    moskito.nethttp.serve(std.sys.SocketAddr.localhost(9204))?
}
```

The [adapter](../nethttp/app.blood) compiles routes once and dispatches a buffered
`http.Request`. It reparses the head under HTTP's own parser limits and copies
the head and decoded body. Configure admission limits in `moskito.net.Options`.
It does not implement Exchange streaming, route-specific transport policy, or upgrades.

## Backends and tests

Linux uses `std.sys.Uring` with eight outstanding single-shot accepts, multishot
receive, the standard 128 provided buffers and batched sends. A send buffer belongs
to the ring until its completion. Closing slots wait for terminal completions before
reuse. If opening the ring fails or `poll_only` is set, `std.sys.Poll` supplies
epoll on Linux. The same fallback targets kqueue on macOS and WSAPoll on Windows
(one thread). Only Linux has been run. Blood 0.0.25 has no BSD target.

Run `blood test --skip-tag postgres`, `blood test --fuzz 500 -k "random header"`
and `python3 net/live.py`. The live suite builds temporary fixtures on loopback
ports 9221 and 9222. Add `--asan` to it with a matching Clang sanitizer runtime.
