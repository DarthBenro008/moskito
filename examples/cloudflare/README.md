# Moskito on Cloudflare Workers

A minimal Moskito application (`examples/cloudflare/app/app.blood`) using the standard `moskito.web.Stack` (request IDs, JSON request logging, security headers, 500 redaction) and `moskito.StrictParams`, compiled unchanged to both:

1. **Cloudflare Workers (`wasm32-unknown-unknown`)** — stateless routes + Durable Object SQLite (`PostsDO`) with `moskito.db.migrate`, real transactional rollback, and lossless 64-bit integers.
2. **Native server (`examples/cloudflare/native/`)** — the exact same typed `@derive(http.Api)` service on `moskito.serve` + `sql.sqlite`.

To add Cloudflare support to your own `moskito new` project directly, run `moskito generate cloudflare` (see [`cli/README.md`](../../cli/README.md)).

## Prerequisites

- Blood `0.0.25` (`blood` on `PATH`)
- WebAssembly-capable Clang and `wasm-ld` (e.g. `clang-19` and `wasm-ld-19`; set `BLOOD_CC` and `BLOOD_WASM_LD` if not auto-detected)
- Node.js 20+ and npm

## Quick start (local)

```sh
cd examples/cloudflare
WRANGLER_SEND_METRICS=false npm install
npm run dev
```

Try the endpoints once Wrangler prints `Ready on http://localhost:8787`:

```sh
curl -i http://127.0.0.1:8787/health
curl http://127.0.0.1:8787/info
curl -X POST -H 'Content-Type: application/json' \
  -d '{"title":"First","body":"Hello from Blood on Workers","published":true,"big":9223372036854775807}' \
  http://127.0.0.1:8787/posts
curl http://127.0.0.1:8787/posts/1
```

## Verify parity, persistence, trap recovery, and 100k soak

```sh
examples/cloudflare/smoke.sh
```

`smoke.sh` builds both targets, starts `wrangler dev --local` and the native server on ports `18856`–`18858`, verifies HTTP and `changes()` parity, checks 1,000 concurrent unique `X-Request-Id`s, 500 log-only causes, trap recovery without stale state, Durable Object SQLite persistence across restart, and runs a 100,000-request memory soak test in Node.

## Deploying to Cloudflare

This repository never logs in or deploys. To deploy to your own Cloudflare account:

1. Authenticate with Cloudflare (`npx wrangler login` or set `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`).
2. Add your secrets (`npx wrangler secret put APP_SECRET`) and remove any development secrets from `[vars]` in `wrangler.toml`.
3. SQLite-backed Durable Objects require a Cloudflare Workers plan supporting `new_sqlite_classes` migrations.
4. Check the bundle with `npx wrangler deploy --dry-run`, then run `npx wrangler deploy`. Both build the Worker first.

Cloudflare enforces a **64 MiB uncompressed** bundle size limit across both Free and Paid plans and a **1 second** startup CPU limit. The compiled `worker.wasm` (`--opt z --lto full`) is ~348 KB raw (~142 KB gzipped), under 0.6% of the limit.
