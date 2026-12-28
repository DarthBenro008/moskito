# Moskito product requirements

**Draft 0.3 · 28 December 2026 · Early development**

Moskito is an AI-first, batteries-included backend framework for Blood. A developer or coding agent should be able to enter an unfamiliar project, discover how it works, add a database-backed feature and prove it works using local tools.

**The first release succeeds when an agent can add a persistent posts API to an existing application, explain the database and HTTP changes, and verify them on SQLite and PostgreSQL without a human repairing its work.**

## 1. Who we’re building for

| User | Job to be done | Evidence of success |
| --- | --- | --- |
| Developer starting a backend | Get from an empty directory to tested CRUD with minimal setup | A generated project runs locally with SQLite and no external services |
| Coding agent changing an existing app | Find relevant contracts and dependencies, make a focused change and recover from errors | Scoped queries identify source files, actionable failures and verification commands |
| Maintainer reviewing a change | Understand what could break before applying it | API and migration previews distinguish safe, destructive and uncertain changes |
| Agent consuming an API | Discover permitted operations and correct invalid requests | Typed contracts and stable errors are available without exposing development metadata |

Coding agents are the first priority. API consumption follows, then optional features for building AI applications. Ordinary applications must build, run and serve requests without model credentials, model calls or a hosted Moskito service.

## 2. Decisions we’ve made

1. **Typed queries and lightweight models, built on Blood’s `sql` package.** Blood already provides typed tables, query building, transactions, checksummed migrations and pooling, so Moskito wraps them and does not add its own query builder. It adds what is missing: safe concurrent migrations, portable generated keys, schema comparison, migration previews and drift detection. Models describe persisted data. Queries make reads, writes and transaction boundaries explicit. Parameterized SQL remains available for database-specific work. Defer lazy loading, implicit relationship queries and a full ORM.
2. **Opinionated defaults with overrides.** A predictable project layout, naming conventions and generated tests give agents a reliable starting point. Projects can override paths and compose handlers manually. Inspection reports the effective configuration.
3. **Modular packages under one `moskito` namespace and a standalone CLI.** A single entry point exposes optional batteries. HTTP-only applications must be able to omit database drivers. Generated code is ordinary, editable Blood and can run without the CLI.
4. **Services are the routing syntax.** Routes are declared on a service with `@derive(http.Api)`. Blood’s stored closures cannot carry typed dependencies or failures, so closure routing is not offered.
5. **Concurrent by default.** Requests run on several threads without the application asking for it, and applications can pass typed messages between threads. Threading modules are separate packages, so an application that skips them pays nothing.

Use Blood’s native types, services, layers, declared dependencies and typed failures wherever practical. Prefer a single typed definition that feeds routing, validation, inspection, testing and documentation. Keep persistence models separate from public input and response types so adding a private column cannot silently publish it.

The [HTTP experiment](../examples/router/main.blood) demonstrates a typed service, implementation layer, generated client and loopback test. Its [smoke test](../examples/router/smoke.sh) records Blood’s current handling of malformed numeric paths. The sections below describe the product we want. The [command reference](../cli/README.md) and the package READMEs describe what exists.

## 3. First complete workflow

A maintainer asks an agent to add posts with a title, body and publication flag. The agent inspects existing conventions before writing files. It can preview generated changes, run migrations against a disposable database and return a reviewable diff.

```sh
moskito new blog
cd blog
moskito inspect --json
moskito openapi > openapi.json
moskito db schema --json
moskito generate resource posts title:string body:text published:bool --dry-run
moskito generate resource posts title:string body:text published:bool
moskito db plan --json
moskito db migrate
moskito check --json
moskito test --json
moskito api diff openapi.json --json
moskito dev
```

The API comparison needs a saved contract. Commit `openapi.json` with the application and compare against it. A missing baseline must produce an actionable diagnostic.

**Expected result**

- The scaffold includes a model, migration, public input and output types, handlers, registration and tests. Repeating generation reports collisions and preserves edits.
- Create, list, fetch, update and delete work. Lists are bounded. A created post survives a server restart. Invalid input leaves the database unchanged.
- The agent can locate the handler and tests for a route without reading the entire repository. The reviewer can see the schema and API changes before merging.
- The same behavior suite runs against PostgreSQL with a configured test database. SQLite remains the default for local development.

## 4. P0 requirements

P0 defines the first complete developer experience. Smaller experimental releases may deliver individual parts.

### 4.1 Application intelligence and CLI

Every feature must support discovery, execution and verification. A local, versioned application description connects routes to types, source locations, middleware, declared dependencies, errors and tests. Use it for CLI output and OpenAPI generation. Detect stale metadata and never silently report an outdated contract.

| Command family | Required behavior |
| --- | --- |
| `new`, `generate resource` | Scaffold projects and resources, preview file changes and detect conflicts |
| `inspect`, `routes`, `explain` | Return compact summaries or focused details for a route, model or service |
| `dev`, `call` | Start a local server or exercise the real request pipeline in process |
| `db schema`, `db diff`, `db migrate` | Inspect the selected database, compare schema state, preview and apply reviewed migrations |
| `check`, `test`, `doctor` | Check types and contracts, run focused tests and diagnose setup failures |
| `openapi`, `api diff` | Export the HTTP contract and compare it with an explicit baseline |

**Machine interface**

- All commands support `--json`. Use a versioned envelope with stable codes, deterministic ordering and documented exit statuses. Keep human progress output off structured stdout. Long-running commands emit newline-delimited events.
- Allow filtering by resource and field. Default summaries omit full schemas, traces and source contents. Provide stable identifiers for follow-up queries.
- Distinguish declared, inferred, observed and unknown effects. A raw SQL query or external service can make analysis incomplete. Missing evidence must never imply that an operation is safe.
- Keep inspection local by default. Inspection must work without starting application listeners or executing handlers. Live database inspection must be explicit and read-only.
- Errors identify the affected field or source location where available, explain the failure and suggest a safe next step. A failed command exits nonzero even when it returns valid JSON.

The [command reference](../cli/README.md#inspect) documents the result of `inspect`.

### 4.2 HTTP and contracts

- Support method and path routing, groups, parameters, wildcards, ordered middleware, early responses and typed request state. Diagnose conflicting routes during checks.
- Validate path, query, headers and JSON bodies. Provide JSON, text, HTML, redirect and file responses. Apply configurable request size limits and timeouts.
- Map typed failures to documented statuses and stable error codes. Distinguish malformed paths, queries and headers (400), bodies that are not the expected JSON (422), absent resources (404), unsupported methods (405) and conflicts (409). Unexpected failures return a sanitized 500 with a request ID.
- A malformed numeric ID on a matched route should yield 400 with a field-level diagnostic. Blood returns 404 here, and `moskito.StrictParams` corrects it.
- Generate OpenAPI from the same contracts used by handlers. Test that declared status codes and response shapes agree with live behavior. Flag removed operations, newly required inputs and incompatible type changes.
- Support request IDs, structured logs, timing, configurable CORS and secure response headers. Redact credentials, cookies and sensitive fields by default.

### 4.3 Data and migrations

| Capability | Acceptance criteria |
| --- | --- |
| Drivers | SQLite starts without a daemon. PostgreSQL supports bounded pooling, acquisition timeouts and clean shutdown. Document dialect differences. |
| Models | Define keys, types, nullability, defaults, uniqueness, indexes and basic foreign keys. Reject incompatible declarations with source diagnostics. |
| Queries | Typed CRUD, projections, filtering, ordering, pagination and basic joins. Bind values by default. Explicit raw SQL accepts bound parameters and identifies database-specific behavior. |
| Transactions | A failed multi-write operation rolls back all changes. Tests verify rollback and constraint failures on both engines. |
| Migrations | Generate editable, ordered migration files. Show target, SQL, expected changes and risk before execution. Track applied versions and detect drift, concurrent application and modified history. |
| Recovery | Report the last completed step and recovery guidance after failure. Document non-transactional operations. Never promise automatic rollback of lost data. |
| Fixtures | Provide deterministic factories, seeders and isolated test databases. Refuse destructive test setup against a non-test target. |

Reviewable migration files are the deployment history. Model changes can propose a migration. Starting a server must never silently mutate a schema. Ambiguous renames require explicit resolution. Destructive operations require an explicit opt-in tied to the reviewed target and plan. Dry runs must leave both schema and data unchanged.

### 4.4 Concurrency

| Capability | Acceptance criteria |
| --- | --- |
| Request threads | A slow handler does not delay unrelated requests while a worker thread is free. The thread count is configurable. |
| Overload | Admission is bounded. Excess requests get 503 with `Retry-After`, never an unbounded queue. |
| Background work | Handlers can send typed messages to worker threads and continue. A full queue is visible to the sender. |
| Replies | A sender can wait for a typed result with a timeout. |
| Shared state | State shared between threads is checked at compile time. Unsafe sharing does not build. |
| Shutdown | SIGINT and SIGTERM stop new work, finish requests and queued jobs within a limit, then close resources. |
| Failure | One failed job does not stop its worker. Document that a runtime trap ends the process. |

In-process messages are lost if the process dies. Durable queues that survive a restart remain P1. Tests prove overlap with handlers that wait for each other, not with timing.

### 4.5 Conventions and verification

Keep everything about one feature in one file and its tests in the file next to it, so an agent can read a whole feature at once.

```text
workspace.blood  package.lock  .gitignore
app/
  main.blood           routes, settings, migrations and layers
  database.blood       how a failed query is reported
  posts.blood          types, routes, SQL and migration of one resource
  posts_tests.blood
moskito/  web/  db/    framework source, until Moskito is published
```

- Validate typed configuration at startup. Report missing variable names without printing secret values. Use local defaults for development and explicit targets for external databases.
- Support in-process request tests through the same middleware and validation path as live HTTP. Replace services, clocks and external calls with test layers.
- Exercise real sockets separately. Run shared database behavior tests on both drivers and preserve the failing seed for generated cases.
- Include local, version-matched examples and command help. A fresh project should explain how to run, test and inspect itself without an external documentation search.

## 5. Delivery sequence

| Milestone | Deliverable | Exit condition |
| --- | --- | --- |
| M0 · Feasibility | Probe Blood routing, metadata extraction, package layout, SQL drivers and migration behavior | Demonstrate one typed database-backed route on both engines with structured inspection and a rollback test |
| M1 · First working feature | SQLite, HTTP on several threads, background work, validation, CLI inspection, migrations and loopback tests | Scaffold and verify a persistent posts feature locally |
| M2 · Database parity | PostgreSQL pooling, transaction tests, schema comparison, migration safeguards and fixtures | Same feature passes on both engines, including failure and recovery cases |
| M3 · P0 release | Complete CLI, contract export and comparison, diagnostics, docs and agent benchmarks | Pass the release criteria below on a clean checkout |

**P1** adds authentication and sessions, rate limiting, Redis and caching, durable queues, scheduled tasks, file storage, email, streaming helpers, request replay and deeper impact analysis. For example, `moskito impact users.email` should identify affected routes, queries and tests and disclose blind spots. MCP exposure requires explicitly selected operations, authorization and clear side-effect descriptions.

**P2** explores optional model providers, AI streaming protocols, vector integrations, tool workflows and usage accounting. Prioritize these using real applications.

**Cloudflare Workers.** The same typed application also compiles to WebAssembly and runs on Workers, with Durable Object SQLite as its database. This stays an optional package. PostgreSQL, threads and background work are not available there.

**HTTP engine.** Applications run on Blood’s `http` server by default. `moskito.net` is our own engine for workloads that need more connections or lower CPU per request. It becomes the default only if it is at least as good with blocking handlers, and supports TLS.

**Outside the initial scope** are a full ORM, hosted deployment platform, template engine and autonomous production changes. Production readiness requires separate operational and security review.

## 6. How we measure AI-first development

Compare Moskito with plain Blood using the same compiler, model, task prompts, tool permissions, time budget and starting data. Use fresh contexts and record model versions. Keep acceptance tests outside the agent’s editable project. Run each task at least five times per configuration.

| Task | What counts as success |
| --- | --- |
| Build persistent CRUD | Correct HTTP behavior, validation and persistence after restart |
| Modify an unfamiliar project | Add a field and migration, preserve existing rows and keep unrelated contracts stable |
| Diagnose a failure | Reproduce a failing request, fix the cause and add a regression test |
| Review a risky change | Identify a dropped column and a breaking API change without applying either |

Measure completion without human intervention, first-pass compilation, elapsed time, tokens, corrective iterations, external documentation lookups and missed breaking changes. Publish failures alongside successes. Compare cost and time on successful runs and report completion rates separately.

**Proposed P0 gates**, to calibrate after the first baseline run:

- At least four of five independent runs per task pass without human edits or external documentation.
- Reduce median token use by at least 25% on successful unfamiliar-project changes versus plain Blood, without reducing completion rate.
- All seeded destructive migrations and breaking contract fixtures are flagged. No dry run mutates data. No seeded secret appears in default diagnostics.
- Both database suites, live HTTP tests and CLI JSON compatibility tests pass. Record build time, binary size, latency and throughput against the Blood baseline before making performance claims.

## 7. Questions to resolve before stabilizing the API

1. Which SQL features and pooling primitives are reliable on the pinned toolchain? Publish a supported type and dialect matrix.
2. How will a project take a new framework version? Projects hold a copy of the framework source, so an upgrade must replace it without touching the application.

## References

- [Blood language and toolchain](https://github.com/anomalyco/blood)
- [Blood HTTP package](https://github.com/anomalyco/blood/tree/dev/pkg/http)
- [Blood package and capability model](https://github.com/anomalyco/blood/blob/dev/docs/guide/packages.md)
- [Workspace dependency lock](../package.lock)
