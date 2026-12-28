# moskito.work

Add `Dep { name: "moskito.work", caps: [.Scheduler] }` and provide
`std.tasks.PoolTasks` at the entry point. The package uses only Blood's standard library.

```blood
fn start() -> bool needs { Store, std.tasks.Tasks } {
    moskito.work.run<u64, bool>(2, 64, |move id: u64| { Store.save(id) },
        |q: std.sync.Sink<u64>| { q.try_send(7).is_ok() })
}
```

Two workers consume up to 64 buffered IDs while the body runs. Both sizes must
be positive. Here the body returns admission status. It could instead provide a
layer taking `q` and run a server. The inline handler can call ordinary services
through `needs` when their concrete layer state is safe to share across threads.

- `q.try_send(move job)` returns `.Ok(())`, `.Err(.Full { item })` (e.g. answer
  503) or `.Err(.Closed { item })`. Both errors give the job back. `q.send(move job)`
  waits for space. Avoid blocking sends if all workers could wait on their own queue.
- Borrow the sink in a layer or use `q.share()` for an owned handle and release
  it when done. Returning or failing from the body closes all handles, drains
  accepted jobs and joins every worker before forwarding the result or failure.
  Use `?` on the failing call inside the inline body, as in `failing` in the tests.
- Handle typed failures per job, for example with `try { process(id)? } catch {
  Stopped {} => Counter.add(1) }`. The handler must return unit. A runtime trap
  kills the entire process. The queue is in memory and shutdown waits for handlers
  to finish, so bound external waits.

## One reply per request

Use a fresh one-slot channel and move its only sink into a linear request.
The worker releases the sink even if it cannot reply. See [the tests](work_tests.blood)
for the full sender, including how to release a refused request.

```blood
linear struct Request { n: u64, reply: std.sync.Sink<u64> }

fn respond(move req: Request) {
    let Request { n, reply } = move req
    defer reply.release()
    if n > 0 { let _ = reply.send(n * 2) }
}
```

The sender keeps `let ch = std.sync.Channel.new<u64>(1)`, schedules
`defer ch.release()`, and sends `Request { n, reply: ch.sink() }`.
After admission, `ch.recv_timeout(ns)` returns `.Ok(value)`, `.Err(.Timeout)`
or `.Err(.Closed)` if the last responder released its sink without replying.
Blood also reports closure for a cancelled wait. Timeout leaves the job running.
Releasing the channel makes a late send return the reply to the worker.
