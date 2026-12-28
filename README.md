<img src="assets/icon.svg" width="64" height="64" alt="">

# moskito

An AI-first, batteries-included backend framework for Blood. Early development: the API will change.

[CLI quickstart](cli) · [Product requirements](docs/PRD.md) · [Feasibility findings](docs/feasibility.md) · [Posts example](examples/posts/posts.blood) · [Background jobs example](examples/jobs/main.blood)

| Package | What it adds |
| --- | --- |
| [`moskito`](moskito) | Requests on worker threads with clean shutdown, precise errors for bad path values, declared effects |
| [`moskito.web`](web/web.blood) | Request IDs, one JSON log line per request, CORS, security headers, server errors that keep their cause out of the response |
| [`moskito.db`](db/README.md) | Migrations with a preview, a risk rating and approval of destructive changes, safe when replicas start together. Isolated test databases |
| [`moskito.work`](work/README.md) | Typed background jobs and replies between threads |
| [`moskito.net`](net/README.md) | Experimental HTTP/1.1 server with its own io_uring engine, worker threads for blocking handlers, and streaming ([measurements](net/BENCHMARK.md)) |
| [`moskito.nethttp`](nethttp/app.blood) | Runs typed services on `moskito.net` |
| [`moskito.cloudflare`](cloudflare/README.md) | Runs the same application on Cloudflare Workers, with its data in a SQLite Durable Object |

Each package is separate. An application compiles only what it uses.

Install [Blood](https://github.com/anomalyco/blood#get-started) and Clang, then build the `moskito` command from a checkout. To update it, pull and run the script again:

```sh
./install.sh
moskito new blog && cd blog
moskito generate resource posts title:string body:text published:bool
moskito dev                         # builds, migrates, serves, and reloads when you edit
moskito call POST /posts --body '{"title":"Hi","body":"First","published":true}'
```

To work on Moskito itself:

```sh
blood test --skip-tag postgres      # SQLite only; drop the flag with PostgreSQL running
(cd examples/posts && moskito inspect)  # routes, types, errors and effects
examples/posts/smoke.sh             # live create, restart and read back
python3 net/live.py                 # live server suite: limits, slow clients, refused requests
examples/jobs/smoke.sh              # live background jobs, overload and shutdown
```

Start a disposable PostgreSQL with:

```sh
docker run -d --name moskito-pg -e POSTGRES_PASSWORD=moskito -e POSTGRES_DB=moskito_test \
  -p 127.0.0.1:55432:5432 postgres:17-alpine
docker exec moskito-pg createdb -U postgres moskito_db_test   # once it accepts connections
```

The PostgreSQL test uses `TEST_DATABASE_URL`, or `postgres://postgres:moskito@127.0.0.1:55432/moskito_test` by default. The database name must end in `_test`, because the test drops its `posts`, `titles` and `schema_migrations` tables. The migration tests drop tables in a second database, `moskito_db_test`, or the one named by `TEST_DB_DATABASE_URL`.

[MIT License](LICENSE)

Created in [T3 Code](https://t3.codes).
