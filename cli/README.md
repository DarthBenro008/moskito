# Moskito CLI

Install it with [`install.sh`](../install.sh), then:

```sh
moskito new blog && cd blog
moskito generate resource users email:string:unique name:string
moskito generate resource posts title:string body:text author:users published:bool --dry-run
moskito generate resource posts title:string body:text author:users published:bool
blood check && blood lint && blood test
blood run app.main -- db plan       # what the migrations would do, and how risky it is
blood run app.main -- db migrate
PORT=8000 blood run app.main
```

`new` accepts `--moskito <checkout>`, defaulting to `MOSKITO_ROOT`, then the checkout that `install.sh` built from, then the current directory. Blood path dependencies must belong to the workspace. Until Moskito is published, new projects get a source snapshot of the required packages and the matching Blood dependencies from the checkout's lockfile. The copied `moskito/LICENSE` is Moskito's MIT notice. Commit these with the app. To update them later, commit your work, then run `moskito upgrade` in the project: it replaces only `moskito/`, `web/` and `db/`, and lists every file first with `--dry-run`.

- `--db sqlite` (default) uses the file `DATABASE_PATH`, named after the project unless set.
- `--db postgres` needs `DATABASE_URL`. Generated database tests need `TEST_DATABASE_URL`, a disposable database ending in `_test`. Without one, run `blood test --skip-tag postgres`.
- `--db none` serves HTTP without a driver. It refuses persistent resource generation.

Every app answers `GET /` on loopback, and comes with request IDs, one JSON log line per request and security headers ([`moskito.web`](../web/web.blood)). `Settings` in `app/main.blood` holds its configuration, read from the environment or `.env` with Blood's `config` package: a wrong value stops the server with a message that names the setting and never prints a secret.

A server never changes the schema. With migrations pending it refuses to start and names them. `db plan` and `db migrate` are part of the app, so a deployed binary can run them too ([details](../db/README.md)).

## Resources

`moskito generate resource <name> <field>...` writes `app/<name>.blood`, its tests, and a migration. Each field is `name:type`:

| Type | Blood | Filter |
| --- | --- | --- |
| `string`, `text` | `str` | `string` only |
| `int`, `float`, `bool` | `i64`, `f64`, `bool` | not `float` |
| an existing resource, such as `author:users` | `author_id: i64` | yes |

Add `?` for a value that may be missing (`bio:text?`) and `:unique` for one that may not repeat (`email:string:unique`).

- `GET` on the collection returns up to 100 rows in ID order. Pass the last ID as `?after=` for the next page. The filters above match exact values: `?author_id=3&published=true`.
- `POST` creates a row. `GET`, `PUT` (full replacement) and `DELETE` take an ID in the path.
- A reference is a foreign key with an index. It adds `GET /posts/{id}/author`, one query with a join. A missing author, a duplicate of a unique value and deleting a row still referred to are all 409.
- A failed query is logged with its cause and the request ID. The client gets only 409, 500 or 503.
- Tests use `Posts.fixture`, which gives different valid values on each call and creates the rows it refers to. Each test runs in a transaction that is rolled back.

Resource names are literal paths and table names. Use lowercase ASCII names starting with a letter and containing only letters, digits and underscores, up to 63 bytes. The primary key `id` is automatic.

Generate from the workspace root. Keep the five indented `// moskito:` lines in `app/main.blood`. They mark routes, service dependencies, handlers, migrations and layers. Migration versions count existing `.migration(_dialect)` registrations in that file. Keep them in order. Review versions when adding manual migrations or merging branches.

`new` and `generate` accept `--dry-run` and `--json`. Their schema version 1 includes `ok`, `code`, `message`, `dry_run`, `create` (paths) and `edits` (insertions with their markers). Exit 0 means success, 1 means refusal or I/O failure, 2 means usage error. Each file is published atomically on filesystems supporting hard links. A write failure can leave some new files in place. Avoid concurrent manual edits while generating.

## Inspect

```sh
moskito inspect                  # table of every route
moskito inspect --json           # the same as JSON
moskito inspect posts            # one resource, in detail
moskito inspect posts.create --json
```

Run it in a project directory. No edits to the project are needed, including projects created earlier. It never starts a listener, runs a handler or opens a database, and needs no `DATABASE_URL`.

**It does run code from the project:** compile-time derives, and a small generated program that reads each service's contract and calls your `http.Status` impls. Inspect only projects you trust.

The CLI copies the sources to `~/.cache/moskito/inspect` (`XDG_CACHE_HOME` or `MOSKITO_CACHE` change this), adds a derive to each `@derive(http.Api)` service there, and compiles that copy. Your files are never written. The first run compiles the whole project. An unchanged project then answers from the last result, and a change recompiles what it touched. Delete the directory to reclaim space.

- **Routes** come from each service that code outside tests serves (`.Http.App`, `.Http.handle` or `.Routes.register`), plus what it mounts. Other services are listed as `unserved`. Routes registered by hand are not reported.
- **Ids** follow the mounts (`posts.create`, `teams.notes.get`). A route of the served service itself takes its name (`root.health`).
- **Errors** list every value of each error type with its status. A status is `null` when the value carries data, so it cannot be built.
- **Effects** are what `@moskito.effects` states. `null` or `unknown` means nothing is stated, not that nothing happens.
- **Types** give wire names and whether a field may be omitted. `exact: false` means `@std.Json` settings such as `rename_all` or `flatten` may change the shape.
- **Source lines** are `null` when the declaration cannot be matched to exactly one place in the file.
- **Tests** are those that install the service or one of its layers. Whether each calls a given route is not checked. An empty list does not prove a route is untested.

The JSON uses `schema_version` 2 with `ok`, `code`, `message` and `data` (`routes`, `types` for a named route or resource, and `unserved`). Codes are `ok`, `compile`, `not_found`, `refused`, `unsupported`, `usage`, `io` and `internal`. Exit 0 means success, 1 refusal or failure, 2 usage error. A project that does not compile reports the compiler's message and no routes.

## API contract

```sh
moskito openapi > openapi.json    # OpenAPI 3.1, commit it with the app
moskito api diff openapi.json     # compares it with the code: exit 1 if a client would break
moskito api diff old.json new.json
```

Both use what `inspect` finds, so the document cannot drift from the code. It includes field types and limits, the status of every declared error, and declared effects as `x-moskito-effects`. What it cannot describe exactly is marked `x-moskito-inexact`.

A change is **breaking** when a client that worked before can fail or silently get different data: a removed route, field or parameter, a new required input, a narrower request type, a wider response type, a new response enum value or a renamed operation. With `--json`, `data` lists `{breaking, route, at, message}` and `code` is `breaking`.

## Cloudflare Workers

`moskito generate cloudflare [--moskito <checkout>] [--dry-run] [--json]` adds a `worker/` folder that serves the project's `app/` on Cloudflare Workers, with its data in a SQLite Durable Object. Run it with `cd worker && npm install && npm run dev`. PostgreSQL projects are refused. See [`cloudflare/README.md`](../cloudflare/README.md), above all on migrations.

## Tests

Run `cli/smoke.sh` for SQLite, `cli/smoke.sh none` for HTTP only, or set `DATABASE_URL` to an empty, disposable PostgreSQL database ending in `_test` for the PostgreSQL run. Override the test port with `MOSKITO_SMOKE_PORT`. `cli/inspect_smoke.sh` checks `inspect` against a running app (needs `python3`). `cli/cloudflare_smoke.sh` verifies `moskito generate cloudflare` end to end under `wrangler dev --local`.
