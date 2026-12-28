<img src="assets/icon.svg" width="64" height="64" alt="">

# moskito

An AI-first, batteries-included backend framework for Blood. Early development: the API will change.

[Product requirements](docs/PRD.md) · [Feasibility findings](docs/feasibility.md) · [Posts example](examples/posts/posts.blood)

```sh
blood test --skip-tag postgres      # SQLite only; drop the flag with PostgreSQL running
blood run posts.main -- inspect     # routes, inputs, errors and declared effects as JSON
examples/posts/smoke.sh             # live create, restart and read back
```

Start a disposable PostgreSQL with:

```sh
docker run -d --name moskito-pg -e POSTGRES_PASSWORD=moskito -e POSTGRES_DB=moskito_test \
  -p 127.0.0.1:55432:5432 postgres:17-alpine
```

The PostgreSQL test uses `TEST_DATABASE_URL`, or `postgres://postgres:moskito@127.0.0.1:55432/moskito_test` by default. The database name must end in `_test`, because the test drops its `posts`, `titles` and `schema_migrations` tables.

Created in [T3 Code](https://t3.codes).
