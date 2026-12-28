# Feasibility findings

**28 December 2026 · Blood 0.0.25 · Linux x86-64 · PostgreSQL 17**

Blood can carry Moskito. One typed, database-backed route runs unchanged on SQLite and PostgreSQL, a failed transaction rolls back on both, and the route describes itself as JSON without starting a server. The [posts example](../examples/posts/posts.blood) and its [tests](../examples/posts/posts_tests.blood) are the evidence.

Blood also ships more than the PRD assumed: typed tables, a query builder, transactions, checksummed migrations, pooling, OpenAPI and typed clients. **Moskito should not rebuild these.** Its job is the layer above: contracts agents can trust, correct defaults, and one workflow across HTTP and data.

## Answers to the open questions

| Question | Answer |
| --- | --- |
| Can Blood expose enough metadata? | Yes. `@derive(http.Api)` generates `Posts.Http.contract()`, and a third-party package can add its own derives to the same service. No handwritten second schema is needed. Gaps are listed below. |
| Can route closures keep typed dependencies and failures? | No. A stored `fn` cannot capture, and its type accepts neither `needs` nor `fails`. **Services with `@derive(http.Api)` are the default syntax.** They also took half the code of the closure version in our probe (12 lines against 24). |
| Can malformed parameters be told apart from missing paths? | Yes. `moskito.StrictParams` rechecks parameters only after a 404 on a matched route, so successful requests pay nothing, and it reads types from the generated contract. |
| Which SQL features are reliable? | See [SQL](#sql). |
| How will CLI and package versions negotiate metadata? | They need not for inspection. The CLI reflects on the project's sources with the project's own compiler and packages, so no metadata format crosses between CLI and package versions. Its output carries `schema_version`. |

## Gaps in Blood that Moskito has to cover

- **Contract type names are short.** `Post.Draft` is reported as `Draft`, so two types can share a name. Closed: `moskito inspect` reads full names, fields, defaults and refinements from a derive.
- **Mounted routes are under-described.** The contract omits captures in the mount path and names operations without their resource. Closed for inspection: the mount's own signature gives the capture types and ids such as `posts.create`. With mounts, `route_id` is also not an index into the contract, so Moskito finds routes by pattern. `StrictParams` still skips mount captures.
- **OpenAPI output is a summary.** It has no parameters, request bodies, schemas or error responses.
- **No source locations in derives.** `blood map --json` gives a file for each definition but no line. Closed: the CLI finds the text from `blood show` in that file and claims a line only for exactly one match.
- **A derive cannot be applied from outside.** Reflection needs the derive on the service, so the CLI adds it to a copy of the project.
- **Method calls are missing from `blood show --callers`.** A test that calls `api.create(..)` is not listed as a caller of the client method, so tests are matched to services, not routes.
- **No effect inference.** A derive cannot see what the implementing layer needs. Effects are declared with `@moskito.effects`, labelled `declared`, and `null` when absent.
- **`http.serve` stops abruptly.** SIGTERM drops open requests and skips cleanup. The kernel also held the port for 20 to 30 ms after exit, so an immediate restart failed to bind. `moskito.serve` shuts down cleanly, and 20 of 20 immediate restarts then succeeded.
- **A trap ends the process.** An out-of-range index in one handler stops the whole server. A sanitized 500 for unexpected failures, as the PRD asks, is only possible for declared failures.
- **Invalid JSON bodies answer 422,** with the field and expected type. Moskito keeps this and answers 400 for malformed paths, queries and headers.

## SQL

Observed on both engines unless noted. Every type below survived insert, find, update and delete.

| Blood type | SQLite | PostgreSQL |
| --- | --- | --- |
| `i64`, `u64` | `INTEGER` | `BIGINT` |
| `i32` | `INTEGER` | `INTEGER` |
| `f64` | `REAL` | `DOUBLE PRECISION` |
| `bool` | `INTEGER` | `BOOLEAN` |
| `str`, `Option<str>` | `TEXT` | `TEXT` |
| `Vec<u8>` | `BLOB` | `BYTEA` |

**Reliable:** two-write rollback, savepoints, migration checksums, rollback of a half-failed migration, and a bounded PostgreSQL pool. A full pool fails with `Busy` or `Timeout` as configured, and closing it leaves no connections behind.

**Needs work from Moskito:**

- **Generated keys are not portable.** `T.insert` always writes the primary key, and the key's SQL differs per database. The posts example writes both by hand.
- **There is no timestamp type.** A `str` field with a `sql_type` override works.
- **`create_table_sql` has no foreign keys, indexes, composite uniques or checks.**
- **`u64` values above the `i64` maximum are refused.**
- **Errors do not name the constraint or column.** The variants for unique, foreign key and null violations match on both engines. PostgreSQL details are available from `Pg.last_server_error()`, which is shared by the whole pool, so concurrent errors can overwrite each other. SQLite offers no details.
- **A missing table is reported differently:** `Usage` on PostgreSQL, `NotFound` on SQLite. Mapping `sql.Error.NotFound` straight to 404 would hide a broken schema.
- **Migrations take no lock.** With two migrators racing on PostgreSQL, one failed with a bare `Usage`. The PRD requires detecting concurrent application, so Moskito needs a lock.

PostgreSQL works locally without TLS using SCRAM. From the source, MD5 is refused, and so are cleartext passwords without TLS. Blood's cryptography is unaudited, so PostgreSQL support cannot be called production-ready yet.

## Concurrency

Blood has OS threads, scoped tasks, typed channels and compile-time checks on shared state, but its default server handles one request at a time. We compared three designs as prototypes on 4 cores, with three 500 ms requests running in the background:

| Design | Median latency of a fast request | 8 requests of 500 ms each | Requests per second, trivial handler |
| --- | --- | --- | --- |
| One thread (`http.serve`) | not measured | not measured | 133,000 to 139,000 |
| 4 threads, each with its own listener | 394 ms | 2.51 s | 51,000 to 72,000 |
| **`moskito.serve`: one I/O thread, 16 workers** | **3 ms** | **0.51 s** | 58,000 to 68,000 |

Separate listeners tie each connection to one thread, so it waits behind whatever that thread is doing. `moskito.serve` passes requests over a channel to whichever worker is free. The handoff costs throughput when handlers do almost nothing, and pays off as soon as they wait on a database. The load generator shared the machine, so treat throughput as a rough comparison.

With 2 threads and 4 admitted requests, 12 simultaneous slow requests gave 4 successes and 8 clean 503s. After SIGTERM, all running requests finished before the process exited.

## Binary size

Release builds, in bytes:

| Program | Size |
| --- | --- |
| Router example, HTTP only | 808,600 |
| Posts with both database drivers, without Moskito | 7,284,184 |
| Posts with both database drivers and Moskito, one thread | 7,316,008 |
| Posts with both database drivers and Moskito, worker threads | 7,702,936 |
| Minimal program, no drivers | 101,928 |
| Minimal program, PostgreSQL driver | 1,776,104 |
| Minimal program, SQLite driver | 5,379,616 |

Moskito’s HTTP layers add about 32 KB, measured against the same program with its features removed. Serving on worker threads adds another 387 KB. The database drivers are nearly all of the rest, and SQLite is three times the size of PostgreSQL, so an application should link only the one it uses. Choosing the driver at run time, as the posts example does, links both.

## What this changes in the plan

1. Wrap `sql` instead of designing a query builder or model layer. Spend that effort on schema comparison, migration previews and drift detection, which Blood does not have.
2. Make services the only documented routing style.
3. Generate a full OpenAPI document from a Moskito derive.
4. Pick the database driver at build time in generated projects.
5. Add a migration lock and portable generated keys early, because every generated resource depends on them.
