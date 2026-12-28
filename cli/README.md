# Moskito CLI

With Blood 0.0.25, from the Moskito checkout, build the executable and tell it where to find the local packages.

```sh
export MOSKITO_ROOT=$PWD
blood build moskito.cli.main --release -o "$HOME/.local/bin/moskito"
cd /tmp
moskito new blog
cd blog
moskito generate resource posts title:string body:text published:bool --dry-run
moskito generate resource posts title:string body:text published:bool
blood check && blood lint && blood test
PORT=8000 blood run app.main
```

`new` accepts `--moskito <checkout>`, defaulting to `MOSKITO_ROOT` or the current directory. Blood path dependencies must belong to the workspace. Until Moskito is published, new projects get a source snapshot of the required packages and the matching Blood dependencies from the checkout's lockfile. Commit these with the app. Updating the checkout does not update a generated project.

- `--db sqlite` (default) uses a local file named after the project.
- `--db postgres` needs `DATABASE_URL` at startup. Generated database tests need `TEST_DATABASE_URL`, a disposable database ending in `_test`. Without one, run `blood test --skip-tag postgres`.
- `--db none` serves HTTP without a driver. It refuses persistent resource generation.

Every app answers `GET /` on loopback. The server applies migrations before listening. Resource names are literal paths and table names. Use lowercase ASCII names starting with a letter and containing only letters, digits and underscores, up to 63 bytes. Fields support `string`, `text`, `bool`, `int` and `float`. The primary key `id` is automatic. GET on the collection returns up to 100 rows in ID order. Pass the last ID as `?after=` for the next page. POST creates a row. GET, PUT (full replacement) and DELETE take an ID in the path.

Generate from the workspace root. Keep the five indented `// moskito:` lines in `app/main.blood`. They mark routes, service dependencies, handlers, migrations and layers. Migration versions count existing `.migration(_dialect)` registrations in that file. Keep them in order. Review versions when adding manual migrations or merging branches.

Both commands accept `--dry-run` and `--json`. Schema version 1 includes `ok`, `code`, `message`, `dry_run`, `create` (paths) and `edits` (insertions with their markers). Exit 0 means success, 1 means refusal or I/O failure, 2 means usage error. Each file is published atomically on filesystems supporting hard links. A write failure can leave some new files in place. Avoid concurrent manual edits while generating.

Run `cli/smoke.sh` for SQLite, `cli/smoke.sh none` for HTTP only, or set `DATABASE_URL` to an empty disposable PostgreSQL database ending in `_test` for the PostgreSQL run. Override the test port with `MOSKITO_SMOKE_PORT`.
