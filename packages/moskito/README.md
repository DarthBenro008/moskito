# moskito

Typed apps on a small and fast HTTP/1.1 server for Blood 0.0.25. Add
`Dep { name: "moskito", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }`.

```blood
provide { std.sys.Host, std.tasks.PoolTasks, Hello.Live, Hello.Http.App } {
    moskito.serve(8080, .{})?
}
```

`moskito.serve` listens on 127.0.0.1. Use `.{ addr: .V4(std.sys.Ipv4Addr.UNSPECIFIED) }` to accept
connections from other machines. All settings are in [ServeOptions](serve.blood). `workers` is how many
requests run at the same time (16). With `workers: 0` handlers run on the I/O threads, which costs
much less if none of them ever waits.

A route's `max_body` replaces the general limit, also upwards, and a larger body gets 413 before it is
read. Replies follow the rules of Blood's own server, and a handler may also send `Connection: close`.
Typed routes cannot stream. To add streams, write a `moskito.net.Handler` whose `handle` calls
`moskito.handle` with the router from `http.compile_app`, as the [live example](../../examples/live/main.blood) does.

## The engine alone

`moskito.net` is the engine without routes. Run the [example](../../examples/engine/main.blood) with
`blood run engine.main` and request `http://127.0.0.1:9204/`.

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
cause a closing 500. Headers that are already text go in `lines`, where bad lines are left out instead.

## Threads, workers and limits

By default the handler runs on the I/O thread that read the request. This is the fastest way, but
a handler that waits also stalls **every other connection of that thread**. If handlers wait for a
database, a file or another service, set `workers`:

```blood
moskito.net.Options { threads: 2, workers: 32, queue: 1024 }
```

Then handlers run on 32 worker threads and may block. Pipelined replies keep their order, because
a connection has at most one request on a worker. When `queue` requests are waiting, further ones
get 503 with `Retry-After: 1`. With `workers: 0` this costs almost nothing. A request that a client has
given up on still takes its turn. For work that should continue after the reply use
[moskito.work](../work/README.md).

`threads` is the number of I/O threads. Each has its own connections. On Linux each also has its own
listener, and the kernel spreads new connections over them (SO_REUSEPORT). Elsewhere the first thread
accepts connections and deals them out. All of them share the limit of `connections` (16384). Clients
beyond it get 503. When 64 of those are still being told so, further ones are closed at once.

A connection may be idle for 30 seconds. A request head must arrive within 10 seconds. A body may
take longer if it never pauses for 10 seconds, and a response if the client never stops reading
for 60 seconds. Timers are checked about every 50 ms. All of this is in [Options](server.blood).
Check `ulimit -n`: out of descriptors, the server waits until some are free.

On SIGINT or SIGTERM the server refuses new clients and closes idle connections. Active sockets
get up to `drain_ms` (default 5000) from when the I/O thread observes shutdown, checked on the
same timer. Once all I/O threads finish, the server cancels its task scope and skips queued jobs.
Long-running workers can check `std.tasks.scope_cancelled()` between steps and return promptly.
Bound external waits separately. `serve` waits for running handlers before cleanup, so process exit
can take longer. With `workers: 0`, a blocking handler also delays the I/O thread's timer.

[Limits](request.blood) defaults to 16 KiB for the head, 8 KiB for the target
and 1 MiB for the decoded body. Chunk metadata has a separate head-sized budget.
The parser accepts paths, whole URLs and OPTIONS *, HTTP/1.0 and HTTP/1.1. It discards
validated trailers and supports only chunked transfer coding. One empty line before a
request is ignored. Bodies and responses of `handle` must fit in memory; stream larger ones.
Replies are batched up to 64 KiB, then dispatch pauses, and so does reading while more than
64 KiB of further input wait.

## Streaming

For large uploads, large downloads and server-sent events, answer `true` from `streams`. A worker
then runs `stream` as soon as the head has arrived, so this needs `workers`. The body is not
limited by `Limits.body`, and neither side is ever held in memory as a whole.

```blood
layer App: moskito.net.Handler {
    fn handle(_method: [u8], _target: [u8], _head: [u8], _body: [u8]) -> moskito.net.Response {
        moskito.net.Response { status: 404 }
    }
    fn streams(_method: [u8], target: [u8], _head: [u8]) -> bool { std.bytes.eq(target, "/echo") }
    fn stream(_method: [u8], _target: [u8], _head: [u8], move io: moskito.net.Exchange) {
        let piece = std.bytes.Bytes.new()
        while (try io.read(mut piece)) is .Ok(true) {
            if (try io.write(piece.view_of())) is .Err(_) { break }
            piece.clear()
        }
        io.finish()
    }
}
```

`streams` runs on the I/O thread, so it must not wait. So does `plan`, which can also set the body limit of one request. An `Exchange` has these operations:

- `read(mut into)` appends the next piece of the body. It returns false after the last one.
- `start(response, length)` sends the head, with `response.body` as the first piece. Without a
  length the reply is chunked. This call is optional.
- `write(data)` waits while the client is slower than the handler. `try_write(data)` returns false
  instead. At most four pieces wait in each direction, so choose their size.
- `finish()` ends the reply. `reply(response)` sends a whole one. `cancel()` closes the connection,
  so that the client can tell that the reply is not complete.

They fail with `Gone` when the client has left or the server is stopping. A silent client that has
left is noticed by the next write, so send something now and then to an event stream.

A stream uses its worker until `stream` returns. To serve many event streams from one thread, send
the `Exchange` there through a channel, return, and use `try_write`. Start such a thread while SIGINT
and SIGTERM are blocked, as [moskito.work](../work/work.blood) does. `http.sse_event` writes the
text of an event into a `Bytes`.

## Backends and tests

Linux uses `std.sys.Uring` (`io_uring`) exclusively with 64 outstanding accepts, multishot receive,
the 128 receive buffers of Blood's ring, and batched sends. When all buffers are in use, connections
wait in line for one. An idle connection holds no buffer. A send buffer belongs to the ring until
its completion. Closing slots wait for their last completions before reuse. Containers running under
restricted seccomp profiles must allow `io_uring_setup` (Linux 5.15+). macOS uses `kqueue` and
Windows uses `WSAPoll` via `std.sys.Poll`. Linux and macOS have been run, Windows only compiled.

Run `blood test --skip-tag postgres`, `blood test --fuzz 500 -k "random header"`
and `python3 packages/moskito/live.py`. The live suite builds temporary fixtures on loopback
ports 9221 to 9226. Add `--asan` to it with a matching Clang sanitizer runtime.
