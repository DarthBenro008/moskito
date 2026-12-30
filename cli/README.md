# Moskito CLI

Install it with [`install.sh`](../install.sh), then:

```sh
moskito new blog && cd blog
moskito generate resource users email:string:unique name:string
moskito generate resource posts title:string body:text author:users published:bool --dry-run
moskito generate resource posts title:string body:text author:users published:bool
moskito generate field posts rating:int:1..5 --default 3
moskito dev                         # builds, migrates, serves, and reloads when you edit
moskito call GET /posts             # in another terminal
moskito check && moskito test
```

`new` accepts `--moskito <checkout>`, defaulting to `MOSKITO_ROOT`, then the checkout that `install.sh` built from, then the current directory. Blood path dependencies must belong to the workspace. Until Moskito is published, new projects get a source snapshot of the required packages and the matching Blood dependencies from the checkout's lockfile. The copied `vendor/moskito/LICENSE` is Moskito's MIT notice. Commit these with the app. To update them later, commit your work, then run `moskito upgrade` in the project: it replaces only `vendor/`, and lists every file first with `--dry-run`.

- `--db sqlite` (default) uses the file `DATABASE_PATH`, named after the project unless set.
- `--db postgres` needs `DATABASE_URL`. Generated database tests need `TEST_DATABASE_URL`, a disposable database ending in `_test`. Without one, `moskito test` skips them.
- `--db none` serves HTTP without a driver. It refuses persistent resource generation.

`AGENTS.md` in the project tells coding agents which commands to use and how the code is organized. Edit it as you like; `upgrade` leaves it alone.

Every app answers `GET /` on loopback, and comes with request IDs, one JSON log line per request and security headers ([`moskito.web`](../packages/web/web.blood)). `Settings` in `app/main.blood` holds its configuration, read from the environment or `.env` with Blood's `config` package: a wrong value stops the server with a message that names the setting and never prints a secret.

A server never changes the schema. With migrations pending it refuses to start and names them. `db plan` and `db migrate` are part of the app, so a deployed binary can run them too ([details](../packages/db/README.md)).

## Resources

`moskito generate resource <name> <field>...` writes `app/<name>.blood`, its tests, and a migration. Each field is `name:type`:

| Type | Blood | Filter |
| --- | --- | --- |
| `string`, `text` | `str` | `string` only |
| `int`, `float`, `bool` | `i64`, `f64`, `bool` | not `float` |
| an existing resource, such as `author:users` | `author_id: i64` | yes |

Add `?` for a value that may be missing (`bio:text?`), `:unique` for one that may not repeat (`email:string:unique`), and limits for an `int` or for the length in bytes of a string (`rating:int:1..5`, `title:string:1..80`, `pages:int:1..`). A value outside its limits is answered with 422. The API enforces limits, not the database.

`moskito generate field <resource> <name:type> [--default <value>]` adds one field to a resource that exists: to its types, queries, limits and tests, with a new migration. Rows that exist get the default, which is empty, `false`, 0 or the lower limit unless you pass one, and no value for a field with `?`. It edits the code that is there, so your own changes stay. Every query for whole rows gets the column and other queries stay as they are. When it does not recognize a part, it says which and writes nothing. A reference has to be added by hand, and lists do not filter by the new field.

- `GET` on the collection returns up to 100 rows in ID order. Pass the last ID as `?after=` for the next page. The filters above match exact values: `?author_id=3&published=true`.
- `POST` creates a row. `GET`, `PUT` (full replacement) and `DELETE` take an ID in the path.
- A reference is a foreign key with an index. It adds `GET /posts/{id}/author`, one query with a join. A missing author, a duplicate of a unique value and deleting a row still referred to are all 409.
- A failed query is logged with its cause and the request ID. The client gets only 409, 500 or 503.
- Tests use `Posts.fixture`, which gives different valid values on each call and creates the rows it refers to. Each test runs in a transaction that is rolled back.

Resource names are literal paths and table names. Use lowercase ASCII names starting with a letter and containing only letters, digits and underscores, up to 63 bytes. The primary key `id` is automatic.

Generate from the workspace root. `app/` may be moved: update `members` in `workspace.blood`, and every command finds the member that is package `app`. Keep the five indented `// moskito:` lines in `app/main.blood`. They mark routes, service dependencies, handlers, migrations and layers. A new migration gets the version after the highest one in `app/`. Keep them in order. Review versions when adding manual migrations or merging branches.

`new` and `generate` accept `--dry-run` and `--json`. Their schema version 1 includes `ok`, `code`, `message`, `dry_run`, `create` (paths) and `edits` (insertions with their markers). Exit 0 means success, 1 means refusal or I/O failure, 2 means usage error. Each file is published atomically on filesystems supporting hard links. A write failure can leave some new files in place. Avoid concurrent manual edits while generating.

## Every day

| Command | Does |
| --- | --- |
| `moskito dev` | Builds, applies pending migrations, serves, and does it again when a `.blood` file, `.env` or `package.lock` changes |
| `moskito call <METHOD> </path> [--body JSON] [--header 'Name: value']` | Sends one request to the running `dev`, or to the app started just for it |
| `moskito call [--fresh \| --copy] 'POST /posts {"title":"a"}' 'GET /posts'` | Sends several, in order. `--fresh` uses an empty database, `--copy` a copy of yours, both with every migration applied |
| `moskito review <change.patch>` | What a patch [breaks for clients and in the data](#review-a-change), without applying it |
| `moskito routes`, `moskito explain <route id or resource>` | The table and the detail view of [`inspect`](#inspect) |
| `moskito db <args>` | Runs the app's own [`db` commands](../packages/db/README.md), such as `db plan` and `db migrate` |
| `moskito check` | `blood check`, `blood lint` and, with an `openapi.json`, [`api diff`](#api-contract). Runs and reports all of them |
| `moskito test [args]` | `blood test`. Skips the PostgreSQL tests, and says so, when `TEST_DATABASE_URL` is not set |
| `moskito doctor` | Checks Blood, clang, the project, its dependencies, settings, database and port, with a fix for each problem |

- **`dev` keeps the last good version running.** A failed build or a refused migration is shown, and the old server goes on. A destructive migration needs your approval: run the `db migrate --approve` it shows as `moskito db ...`, then save a file. Migrations run before the old server stops, so for a moment it works with the new schema.
- **Port:** `PORT`, then `.env`, then the default in `Settings`. `dev` and `call` pass it to the app as `PORT`.
- **`call`** exits 0 below status 400 and 1 otherwise. With `--json`, `data` is `{status, headers, body, duration_ms}`, and `body` is JSON when the response is. It gives up after 60 seconds, so it does not suit streams. The log of an app started just for the request goes to stderr. That app uses the real database unless you pass `--fresh` or `--copy`, which need SQLite and are deleted afterwards. A copy made while another program writes can be inconsistent. With several requests, exit 0 means that all were answered, whatever the status, and `data` is a list.
- **Ctrl-C or SIGTERM** ends `dev` and `call` with everything they started. After `kill -9`, the server stays and has to be stopped by hand.
- **`doctor`** builds the app and asks it, which creates an empty SQLite file when there is none. It never prints the value of a setting.
- Builds are kept beside the copies that `inspect` makes, not in the project.

All accept `--json` and then print one object, with the codes and exit statuses [below](#inspect) and `not_started`, `no_answer`, `http_error`, `timeout`, `stopped` and `failed`. `dev` prints text. `db` prints the app's own object and keeps its exit status, and `test` keeps that of `blood test` without `--json`.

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

### Review a change

```sh
moskito review change.patch
git diff main | moskito review -
```

This applies the patch to a private copy and prints what `api diff` finds, and `db plan` against a copy of the SQLite data. With PostgreSQL the plan reads the database that `DATABASE_URL` names. The project and its data stay as they are. Exit 1 means that clients break, stored data can be lost or a migration cannot be applied; with `--json`, `data` is `{api, database}`. Changes to hidden files are left out.

**It builds and runs the changed app**, so review only code that you would run. It does not run the tests, and it cannot see changes in behaviour that keep the types.

## Cloudflare Workers

`moskito generate cloudflare [--moskito <checkout>] [--dry-run] [--json]` adds a `worker/` folder that serves the project's `app/` on Cloudflare Workers, with its data in a SQLite Durable Object. Run it with `cd worker && npm install && npm run dev`. PostgreSQL projects are refused. See [`packages/cloudflare/README.md`](../packages/cloudflare/README.md), above all on migrations.

## Tests

Run `cli/tests/new.sh` for SQLite, `cli/tests/new.sh none` for HTTP only, or set `DATABASE_URL` to an empty, disposable PostgreSQL database ending in `_test` for the PostgreSQL run. Override the test port with `MOSKITO_SMOKE_PORT`. `cli/tests/inspect.sh` checks `inspect` against a running app, and `cli/tests/commands.sh` the everyday commands (both need `python3`). The latter takes `use`, `check`, `review`, `dev` or `drivers` to run one part. `cli/tests/cloudflare.sh` verifies `moskito generate cloudflare` end to end under `wrangler dev --local`.
