# moskito.work

Add `Dep { name: "moskito.work", caps: [.Process, .Scheduler] }` and provide
`std.sys.Host` and `std.tasks.PoolTasks` at the entry point. The package uses only Blood's standard library.

```blood
fn start() -> bool needs { Store, std.tasks.Tasks, std.sys.Signals } {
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

## Replies

`ask` queues a job and waits for its typed answer. The worker calls `answer`, or `drop_ask` to give up.

```blood
moskito.work.run<moskito.work.Ask<u64, u64>, ()>(2, 16,
    |move job: moskito.work.Ask<u64, u64>| { moskito.work.answer(move job, |n: u64| { n * 2 }) },
    |q: std.sync.Sink<moskito.work.Ask<u64, u64>>| {
        assert moskito.work.ask<u64, u64>(q, 5, 1000000000) is .Ok(10)
    })
```

The error says what happened: `.Full` (the job never ran, answer 503), `.Timeout` (the job is still
running, and its late answer is ignored) or `.Closed` (shutting down, or the job was dropped).

## Signals

`run` keeps SIGINT and SIGTERM off its workers, so they reach the calling thread and a server there can
drain. Threads you start yourself before `moskito.serve` do not have this protection, and a signal
delivered to one of them ends the process at once. The [jobs example](../../examples/jobs/main.blood)
combines both and its smoke test checks that every accepted job survives SIGTERM.
