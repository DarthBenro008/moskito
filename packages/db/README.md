# moskito.db

Migrations that several processes can start at once, and tools that show what a migration will do before it runs. Works on SQLite and PostgreSQL over Blood's `sql` package, and links no driver itself.

## In a server

```blood
moskito.db.ensure_current(migrations)?   // fails and lists what is pending or edited
```

It only reads, so starting a server never changes a schema. `moskito.db.migrate(migrations)?` still applies everything pending without a review, which suits tests and disposable databases.

## The `db` commands

Call `command` from your `main`. It needs a `Scratch`, a place where migrations can be tried out.

```blood
// PostgreSQL
provide { sql.pg.Pooled(pool), moskito.db.ScratchDb } { moskito.db.command(args, migrations)? }

// SQLite: the outer in-memory database is the scratch space
provide { sql.sqlite.Memory } { provide { moskito.db.ScratchDb } {
    provide { sql.sqlite.Open("app.db", .{}) } { moskito.db.command(args, migrations)? }
} }
```

| Arguments | Effect |
| --- | --- |
| `schema` | Print the live schema |
| `diff` | Report drift: edited migrations, unknown or late versions, manual changes. Exits 1 when there is any |
| `plan`, `migrate --dry-run` | Show target, SQL, effect and risk of what is pending |
| `migrate [--approve <hash>]` | Apply it |

All accept `--json` and then print one object with `schema_version`, `ok`, `code`, `message` and `data`. Codes: `ok`, `usage`, `drift`, `unverified`, `blocked`, `approval_required`, `approval_mismatch`, `changed`, `failed`, `database`. Exit status: 0 success, 1 refusal or failure, 2 wrong usage.

The same is available as functions: `schema`, `diff`, `drift`, `plan` and `apply`.

## Risk

| Risk | Meaning | Needs approval |
| --- | --- | --- |
| `safe` | Fully understood and harmless | no |
| `caution` | Loses nothing, but can block other work or fail on existing rows | no |
| `unknown` | Not fully understood, or the starting point is uncertain | yes |
| `destructive` | Existing data, or a name that running code uses, can be lost | yes |

Statements are checked against a list of known forms. Anything else is `unknown`: triggers, functions, `DO` blocks, `PRAGMA`, extensions and calls to functions that are not known built-ins. Any `DELETE`, and any `UPDATE` that can overwrite a value, is destructive even with a `WHERE`. Filling NULLs is not. Triggers that already exist in the database are not considered: an `INSERT` into a table with a trigger is judged as a plain insert.

The approval is a hash of the whole plan: target, server, history, SQL, live schema differences and risks. If any of them changes, it no longer matches. SQLite files are told apart by the path the program opened, so open an absolute path when copies of a database exist.

## How a plan is made

Pending migrations never run on live tables before you approve them. They run on an empty scratch database that is rolled back, and the schemas before and after are compared.

- **SQLite** uses a separate empty database. `sql.sqlite.Memory` is simplest, but adds 2 MB to the program because Blood compiles its engine a second time for it. `sql.sqlite.Open` on a new temporary file avoids that.
- **PostgreSQL** uses a temporary schema inside a transaction on the target server. It locks no existing table. The user needs `CREATE` on the database. SQL that names a schema (`public.posts`) or is `unknown` could reach live tables, so it is not run, and the plan says so.

Running them on the live tables and rolling back would be stronger evidence, but on PostgreSQL that blocks readers and advances sequences for good.

An empty scratch database cannot show failures that depend on rows, such as duplicates under a new unique index. Those fail when applied, and roll back.

## After a failure

All pending migrations share one transaction, so a failure keeps none of them. The report names the migration, the last completed version and what to do next. The reason is only a `sql.Error` variant, because Blood's drivers keep the server's own message to themselves; the PostgreSQL log has it. If the connection breaks during the commit, the outcome is unknown and `plan` shows it.

PostgreSQL cannot do some things in one transaction: `CREATE INDEX CONCURRENTLY`, using an enum value added by the same run, or altering a table that has unchecked deferred constraints. Deploy those in separate runs, or by hand.

## Not compared

Views, triggers, functions, enum values, CHECK constraints, and PostgreSQL schemas other than the current one. A manual change to these is not reported as drift.

## Tests

```blood
provide { sql.pg.Pooled(pool) } { provide { moskito.db.TestDb(migrations) } { /* clean, migrated */ } }
```

`TestDb` wraps one test in a transaction with its own schema and always rolls back. It refuses a PostgreSQL database whose name does not end in `_test`, and a SQLite database that already has tables. `Sequence` gives factories values that repeat in every run.

The PostgreSQL tests of this package create and drop databases named `moskito_plan_*_test` on the server in `TEST_DB_DATABASE_URL`.
