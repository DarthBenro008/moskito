<img src="assets/banner.png" width="100%" alt="moskito: backends in Blood that people and coding agents can verify">

**Moskito is a backend framework for [Blood](https://github.com/anomalyco/blood). Name a few fields and you get a typed API with a database, migrations and tests, in one native binary. Everything you can run and check, your coding agent can too.**

[![Docs](https://img.shields.io/badge/docs-moskito.dev-ea580c)](https://moskito.dev/docs) [![CI](https://github.com/DarthBenro008/moskito/actions/workflows/ci.yml/badge.svg)](https://github.com/DarthBenro008/moskito/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/DarthBenro008/moskito?color=ea580c&label=release)](https://github.com/DarthBenro008/moskito/releases) [![Blood 0.0.25](https://img.shields.io/badge/Blood-0.0.25-ea580c)](https://github.com/anomalyco/blood) [![License: MIT](https://img.shields.io/badge/license-MIT-ea580c)](LICENSE)
[![BloodPkg](https://bloodpkg.org/badge/darthbenro008/moskito.svg)](https://bloodpkg.org/pkg/darthbenro008/moskito/)

> [!WARNING]
> Moskito is **alpha** and pre-production, and its API will change. Blood itself is pre-alpha, and its TLS and cryptography are unaudited. We are waiting for that TLS audit before anyone should call Moskito production-ready. Until then, run it behind a trusted TLS-terminating proxy, for experiments, not for data you cannot lose.

## Install

Paste this into your coding agent:

```text
Install Moskito, a backend framework for the Blood language, and start a project with me.
1. Check that `blood` and `clang` are installed. If not, follow https://github.com/anomalyco/blood#get-started. Ask me before installing system packages.
2. Run: curl -fsSL https://raw.githubusercontent.com/DarthBenro008/moskito/main/install.sh | sh
3. Run `moskito new my-app`, go into it, read AGENTS.md, then run `moskito doctor` and fix what it reports.
4. Ask me what I want to build. Create the data with `moskito generate resource`, write the rest, and finish with `moskito check && moskito test`.
5. Start it with `moskito dev` and show me one working request with `moskito call`.
```

Already have a Blood app? Add Moskito with Blood's package manager:

```sh
blood pkg add https://github.com/DarthBenro008/moskito.git --branch main --path packages/moskito --caps Clock,Fs,Net,Process,Random,Scheduler
```

Blood asks you to approve what a package may access. If it prints `Grant` lines, copy them into `package.blood` (or `workspace.blood`) and run the command again. The other packages install the same way:

| Package | Add to the command |
| --- | --- |
| Login guard, request IDs, logs, CORS, security headers | `--path packages/web --name moskito.web --caps Clock,Fs,Net,Process,Random,Scheduler,Stdio` |
| Migrations and test databases | `--path packages/db --name moskito.db --caps Clock,Stdio` |
| Background jobs and messages between threads | `--path packages/work --name moskito.work --caps Process,Scheduler` |

Or install the command yourself. You need [Blood](https://github.com/anomalyco/blood#get-started) and Clang first.

```sh
curl -fsSL https://raw.githubusercontent.com/DarthBenro008/moskito/main/install.sh | sh
```

## A short tour

Make a project and add a resource. That writes the table, the migration, five routes and a test.

```console
$ moskito new blog && cd blog
$ moskito generate resource posts title:string body:text published:bool
create app/posts.blood
create app/posts_tests.blood
app/main.blood before // moskito:routes
@http.mount(path: "/posts")
…
```

Start it. `dev` builds, migrates, serves, and reloads when you edit. The first build takes a while.

```console
$ moskito dev
moskito: migrations: Applied 1.
moskito: http://127.0.0.1:8080 ready in …
```

In another terminal, call it:

```console
$ moskito call POST /posts --body '{"title":"Hi","body":"First","published":true}'
201 Created
{"id":1,"title":"Hi","body":"First","published":true}

$ moskito call GET /posts/abc
400 Bad Request
{"title":"Bad Request","status":400,"detail":"path parameter `id` must be i64","code":"invalid_path_parameter","field":"id","expected":"i64"}
The app answered 400 Bad Request.
```

## Benchmarks

<img src="assets/benchmarks.svg" width="100%" alt="Moskito HTTP engine benchmarks on Linux io_uring and macOS kqueue">

One typed JSON route (`GET /posts/{id}`), each server on one CPU core (`GOMAXPROCS=1` for Go), median of five interleaved rounds. Higher is better, except latency, CPU, and instructions.

| Server | Linux `io_uring` (64 / 1k conns) | Linux CPU / user inst | macOS `kqueue` (64 / 1k conns) | Binary (Linux) |
| --- | ---: | ---: | ---: | ---: |
| **Moskito (`workers: 0`)** | **193k / 122k** | **4.9 µs / 6.0k** | **190k / 173k** | **1.03 MB** |
| Bun 1.5 (`Bun.serve`) | 164k / 124k | 6.1 µs / 10.6k | 160k / 139k | — |
| Blood `http.serve` | 160k / 138k | 5.7 µs / 8.5k | 187k / 171k | — |
| Rust axum 0.8 | 141k / 84k | 7.0 µs / 12.9k | 163k / 138k | 1.09 MB |
| Hyper (Bun 1.5) | 141k / 97k | 7.1 µs / 11.4k | 147k / 127k | — |
| Elysia 2 AoT (Bun 1.5) | 133k / 102k | 7.5 µs / 12.3k | 155k / 137k | 78.2 MB |
| **Moskito (16 workers, default)** | **103k / 86k** | **9.6 µs / —** | **125k / 108k** | **1.03 MB** |
| Go Fiber (`fasthttp`) | 99k / 72k | 10.0 µs / 14.9k | 163k / 134k | 11.0 MB |
| Fastify 5 (Node 26) | 85k / 52k | 11.9 µs / — | 96k / 79k | — |
| Go 1.27 `net/http` | 70k / 47k | 14.1 µs / 44.9k | 113k / 86k | 9.85 MB |
| Express 5 (Node 26) | 42k / 31k | 23.5 µs / — | 68k / 58k | — |

Linux runs on a shared 4-core VM (AMD EPYC 9355P, Linux 6.12); macOS runs on an Apple M5 Pro alongside desktop workloads (December 2026). Logging and databases are off everywhere — in a real app your queries will cost more than any of these servers. By default `moskito.serve` runs handlers on 16 worker threads so a slow query never stalls other clients; pass `.{ workers: 0 }` when handlers never block.

Run it yourself with [`bench/run.sh`](bench/run.sh). Full methodology, hardware counters, `io_uring` vs `epoll` study, worker comparisons, and binary sizes are in [the benchmarks docs](web/content/docs/benchmarks.mdx).

## What a route looks like

A service lists its routes, what each one touches and how each one can fail. A layer implements it. This is generated code, cut down to two routes; the types and helpers around it are left out.

```blood
@derive(http.Api)
service Posts {
    @moskito.effects(reads: "posts")
    @http.get(path: "/{id}")
    fn get(id: i64) -> Posts.Output fails { std.NotFound, Database }

    @moskito.effects(writes: "posts")
    @http.post(path: "/", status: 201)
    @http.body(input)
    fn create(input: Posts.Input) -> Posts.Output fails { Database }
}

layer Posts.Sql: Posts needs { sql.Db, moskito.web.Log, moskito.web.RequestId, std.sys.Clock } {
    fn get(id: i64) -> Posts.Output fails { std.NotFound, Database } {
        let found = stored(try sql"SELECT id, title, body, published FROM posts WHERE id = $id".query_opt<Posts.Row>())?
        let .Some(row) = found else { fail std.NotFound {} }
        row.public()
    }

    fn create(input: Posts.Input) -> Posts.Output fails { Database } {
        stored(try Posts.insert(input))?.public()
    }
}

/// An error type becomes a status. An undeclared failure does not compile.
impl http.Status for Database {
    fn status(e: Self) -> u16 { match e { .Conflict => 409, .Unavailable => 503, .Failed => 500 } }
}
```

`$id` is a bound parameter, not string pasting. Invalid JSON gets a 422 and a bad path value a 400 before your code runs.

## What you get

**Your API**
- Typed routes whose declared errors turn into HTTP statuses.
- Generated CRUD with relations between resources, list filters and tests.
- Limits such as `rating:int:1..5`, and `generate field` to add a field to code you have already changed.
- OpenAPI export, and `api diff` to catch changes that would break a client.

**Your data**
- SQLite by default, or PostgreSQL.
- Migrations you can preview, with a risk rating, and approval required for destructive ones.
- A server never changes the schema on its own; it refuses to start while migrations are pending.

**Running it**
- Request IDs, JSON logs, CORS settings and security headers by default.
- [Authentication for every route](examples/auth/main.blood) with one layer: a new route needs a login until you mark it `public: true`.
- Requests run on several threads, with a clean shutdown.
- [`moskito.work`](packages/work/README.md) for typed background jobs and messages between threads.
- [Our own HTTP engine](packages/moskito/README.md) (`io_uring` on Linux, `kqueue` on macOS, `WSAPoll` on Windows), which also streams large bodies and server-sent events.
- [One command](packages/cloudflare/README.md) to serve the same app from Cloudflare Workers.

Each part is a separate package. Your program compiles only what it uses.

## Built for coding agents

An agent dropped into a Moskito project should not have to read every file to find its way. Every project has an `AGENTS.md`, `routes` lists the API, and `explain` points from a route to its types, errors, source and tests:

```console
$ moskito explain posts.create
posts.create  POST /posts  201
  input   app.Posts.Input
  output  app.Posts.Output
  errors  app.Database.Conflict(409), app.Database.Unavailable(503), app.Database.Failed(500)
  effects writes posts (declared)
  source  app/posts.blood:30
  handler app.Posts.Sql app/posts.blood:60
  test    app.posts CRUD app/posts_tests.blood:8
…
```

Two commands save the most work on an app that already exists. `call` can try several requests on an empty database or on a copy of yours, and `review` tells what a patch breaks without applying it:

```sh
moskito call --copy 'POST /posts {"title":"Hi","body":"First","published":true}' 'GET /posts'
git diff main | moskito review -
```

Every command takes `--json`, with stable codes and exit statuses. The one exception is `dev`, which prints text. `moskito doctor` checks the toolchain, project, settings, database and port, and suggests a fix for what is wrong. No model, key or hosted service is involved: "AI-first" means easy to discover, run and verify.

### Does it save tokens?

For new code, and for new features in an app that already exists, yes. For fixing bugs and reviewing changes it makes no clear difference. We gave Claude Haiku 5.5 the same tasks in a Moskito project and in a plain Blood project with equally detailed notes, five times each, and checked every result with hidden tests. All 50 runs below passed.

| Task | Plain Blood, tokens | Moskito, tokens | Moskito uses |
| --- | ---: | ---: | ---: |
| Build a CRUD API | 4.05M | 500k | **88% fewer** |
| Add an action and a filter to an existing app | 1.19M | 459k | **61% fewer** |
| Add a field to an existing app | 815k | 408k | **50% fewer** |
| Fix two bugs | 317k | 291k | 8% fewer, within the noise |
| Review a risky change | 201k | 201k | the same |

Median tokens, cached input included. Our goal for changes to an existing app is 25% fewer: features meet it, fixes and reviews do not. In a first round Moskito cost more than plain Blood on the last three tasks. We read what the agents did, added `generate field`, `review` and `call --fresh` for exactly that work, and measured those tasks again, so expect them to flatter us. No command was made for the second task. The first row is from the first round. Five runs show large differences, not small ones. [Method, raw results and what went wrong](evals/README.md).

## What's next

| Area | Planned |
| --- | --- |
| Auth & sessions | Sessions, OAuth helpers, and role guards |
| Traffic & caching | Rate limiting and Redis / in-memory caching |
| Background work | Durable queues, retries, and scheduled tasks |
| Platform & security | Windows runtime CI & benchmarks, native TLS after Blood's crypto audit |
| Agent tooling | Impact analysis (`moskito impact`) and request replay |

### Current limits

- **Alpha & no TLS:** Run behind a trusted TLS-terminating proxy until Blood's cryptography and TLS are audited.
- **Platforms:** Linux (`io_uring`) and macOS (`kqueue`) are tested and benchmarked; Windows (`WSAPoll`) cross-compiles cleanly and awaits Windows CI.
- **Distribution:** `moskito new` copies the framework into `vendor/` and `moskito upgrade` updates it in place.
- **Background jobs:** In-memory only today (lost on process restart).
- **Cloudflare Workers:** SQLite via Durable Objects only (no PostgreSQL or OS threads). Migrations run automatically on first request after deploy, so review plans with `db plan` first.

## Working on Moskito

<details>
<summary>Build from a checkout and run the tests</summary>

`./install.sh` builds the `moskito` command from your checkout. Pull and run it again to update.

```sh
blood test --skip-tag postgres      # SQLite only; drop the flag with PostgreSQL running
(cd examples/posts && moskito inspect)
examples/posts/smoke.sh             # live create, restart and read back
python3 packages/moskito/live.py    # live server suite: limits, slow clients, refused requests
examples/jobs/smoke.sh              # live background jobs, overload and shutdown
```

Start a disposable PostgreSQL with:

```sh
docker run -d --name moskito-pg -e POSTGRES_PASSWORD=moskito -e POSTGRES_DB=moskito_test \
  -p 127.0.0.1:55432:5432 postgres:17-alpine
docker exec moskito-pg createdb -U postgres moskito_db_test   # once it accepts connections
```

The PostgreSQL test uses `TEST_DATABASE_URL`, or `postgres://postgres:moskito@127.0.0.1:55432/moskito_test` by default. The database name must end in `_test`, because the test drops its `posts`, `titles` and `schema_migrations` tables. The migration tests drop tables in a second database, `moskito_db_test`, or the one named by `TEST_DB_DATABASE_URL`.

</details>

## Documentation

- [Documentation (`moskito.dev`)](https://moskito.dev) ([source](web/content/docs/index.mdx)) — Fumadocs + TanStack Start with [`/llms.txt`](https://moskito.dev/llms.txt), [`/llms-full.txt`](https://moskito.dev/llms-full.txt), and per-page `.md` endpoints for coding agents
- [Benchmarks](web/content/docs/benchmarks.mdx) · [CLI reference](cli/README.md) · [Examples](examples)
- Packages: [moskito](packages/moskito/README.md), [web](packages/web/web.blood), [db](packages/db/README.md), [work](packages/work/README.md), [cloudflare](packages/cloudflare/README.md)

## License

[MIT](LICENSE)
