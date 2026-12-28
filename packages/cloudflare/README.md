# moskito.cloudflare

Run typed Blood `@derive(http.Api)` services on Cloudflare Workers (compiled to `wasm32-unknown-unknown`), with zero runtime JS dependencies.

## What it provides

| File | Purpose |
| --- | --- |
| [`http.blood`](http.blood) | Binary HTTP wire adapter (`init`, `handle`, `read_response`, `close`), compiling routes once per isolate and recycling buffers |
| [`host.blood`](host.blood) | `std.sys.Env`, `std.sys.Clock`, `std.sys.Random`, and `moskito.web.Log` (`ConsoleLog`) over Worker host imports |
| [`db.blood`](db.blood) | `sql.Db` (SQLite dialect) over Durable Object SQLite (`ctx.storage.sql` + `ctx.storage.transaction`) |
| [`worker.mjs`](worker.mjs) | Single-file, dependency-free JS runtime (`createHandler`, `createWorker`, `createDurableObject`) |

## Moving a Moskito app to Cloudflare

In a project created with `moskito new --db sqlite` or `--db none`:

```sh
moskito generate cloudflare
cd worker && npm install && npm run dev
```

This adds a `worker/` folder that serves `app/` as it is. Wrangler rebuilds the Worker when `app/` changes. You need clang and `wasm-ld` 19 or later; set `BLOOD_CC` and `BLOOD_WASM_LD` if they are not found.

- **`--db sqlite`**: all requests go to one Durable Object with its own SQLite database, one request at a time. To spread the load, choose the object per tenant in `worker/worker.mjs`.
- **`--db none`**: a stateless Worker.
- **PostgreSQL** projects are refused.

**Migrations run by themselves here.** A Durable Object applies pending migrations on its first request after a deploy, destructive ones included, because no command can reach its database. Review them with `<app> db plan` before you deploy. If one fails, nothing of it is kept, requests answer 500 and the log says why.

`moskito upgrade` also updates `vendor/cloudflare/`.

## Memory and trap contract

- **Zero `unsafe` in Blood.** The JS host keeps two reusable Wasm scratch buffers (`inBuf`, `outBuf`) allocated via `blood_alloc`/`blood_free` and capped at 64 KiB; oversized requests and responses allocate exact temporary buffers and free them immediately.
- **Linear memory growth.** Every `Uint8Array` / `DataView` is created fresh from `exports.memory.buffer` after each Wasm call, so `memory.grow` never leaves stale views.
- **Size limits.** Defaults: 4 MiB request body (`413`), 64 KiB request headers (`431`), 16 MiB response.
- **Trap recovery.** A Blood trap (`WebAssembly.RuntimeError`) is decoded from `__blood_last_trap_ptr`, logged to `console.error`, any open SQL transactions are rolled back, the poisoned instance is discarded and lazily re-instantiated, and the client receives a sanitized `500` with no stale state left behind.

## Database design: Durable Object SQLite vs D1

We tested both locally on `workerd`:

- **D1 (even with JSPI)** rejects interactive `BEGIN` / `COMMIT` / `ROLLBACK` / `SAVEPOINT` and exposes only upfront `db.batch([...])`. Multi-write transactions where the second statement depends on the first cannot run atomically on D1.
- **Durable Object SQLite (`ctx.storage.sql`)** executes queries synchronously in-process, enforces `PRAGMA foreign_keys = ON`, and supports real nested transactions via `ctx.storage.transaction` bridged with JSPI (`WebAssembly.Suspending`) on a serialized per-DO queue, so `sql.tx_write`, `sql.savepoint`, and `moskito.db.migrate` work unchanged.
- **Accurate `exec()` row counts.** `cur.rowsWritten` counts secondary index writes too; `worker.mjs` reads `SELECT changes()` after DML so `exec()` matches native `sql.sqlite`.
- **64-bit integers without precision loss.** `workerd`'s SQLite JS bridge rejects `BigInt` bind values and converts returned `SQLITE_INTEGER` values to IEEE-754 `number` (corrupting integers past `±(2^53 - 1)`). `worker.mjs` rewrites out-of-range integer bind parameters to `CAST(? AS INTEGER)` with decimal strings and wraps `SELECT` / `RETURNING` queries with `typeof()` + `CAST(... AS TEXT)` so every `i64` from `i64.MIN` to `i64.MAX` round-trips losslessly and `REAL` values like `1.0` stay `Val.Real`.

## Limits and notes

- `std.sys.Clock.sleep` is a no-op (synchronous Wasm cannot block the Worker event loop).
- In Cloudflare Workers, `Date.now()` advances across I/O boundaries (Spectre mitigation).
- `RETURNING *` / `table.*` bypasses expression rewriting and fails with `sql.Error.Decode` rather than silently truncating integers outside `±(2^53 - 1)`; list columns explicitly in `RETURNING`.
- `moskito.cloudflare` is strictly optional; packages that do not depend on it pay zero bytes.

See [`examples/cloudflare/README.md`](../../examples/cloudflare/README.md) for a complete runnable example.
